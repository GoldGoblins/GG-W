"""Pack Natural Earth 1:10m water and land for the existing globe.

Run from the GG root with a local natural-earth-vector checkout as argument.
Only the GeoJSON files below are needed. No network operations. Metric river
profiles/widths, hydraulic depths and all laws of motion are modelling choices.
"""
import base64
import collections
import json
import math
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2] / "qml/components/engine"
GRIDS = None
SCALE = 100000
KM = 111.195
REGIONS = ("europe", "north_america", "australia")
SHEETS = ("land", "minor_islands", "lakes", *("lakes_" + k for k in REGIONS),
          "rivers_lake_centerlines_scale_rank", *("rivers_" + k for k in REGIONS))
EXTRA = ("glaciated_areas", "antarctic_ice_shelves_polys", "geography_marine_polys", "reefs")
# Mean stage in metres, hydraulic reference depth in metres. See survey credits.
LAKES = {"Vänern": (44.33, 27), "Mälaren": (0.86, 12.8), "Vättern": (88.51, 40),
         # Approximate gauge datums for replay; depths are model priors.
         "Hjälmaren": (21.82, 6), "Siljan": (161.2, 28), "Ringsjön": (53.9, 4),
         "Båven": (21.3, 10), "Storsjön": (292.3, 17),
         "Övre sjön": (183, 147), "Michigansjön": (176, 85), "Huronsjön": (176, 59),
         "Eriesjön": (173, 19), "Ontariosjön": (74, 86), "Bajkalsjön": (455.6, 744)}
WIDTH = [2600, 1800, 920, 660, 480, 320, 200, 125, 70, 45, 28, 16, 8]


def h(x, y):
    global GRIDS
    if GRIDS is None:
        from tools.world.build_relief import read_product
        GRIDS = read_product()
    x = (x + 180) % 360 - 180
    def read(grid, i, j):
        height, width = grid.shape
        u = math.floor(i)
        j = min(height-1, max(0, j))
        v = min(int(j), height-2)
        def row(k):
            return grid[k, u % width] * (1-i+u) + grid[k, (u+1) % width] * (i-u)
        return float((1-j+v)*row(v) + (j-v)*row(v+1))
    v = (90-y)*15-.5
    base = read(GRIDS[0], (x+180)*15-.5, v)
    if v < 0 or v > 2699:
        pole = float(GRIDS[0][0 if v < 0 else -1].mean())
        return base + min(1., 2*max(-v, v-2699))*(pole-base)
    margin = min(x-4,32-x,y-52,72-y)*60-.5
    if margin <= 0:
        return base
    inset = read(GRIDS[1],(x-4)*60-.5,(72-y)*60-.5)
    f = min(1,margin/8)
    return base+f*f*(3-2*f)*(inset-base)


def km(a, b):
    # WGS 84 tangent lengths on short centreline segments. Longitude
    # follows the local arc even for a segment across the date line.
    phi = math.radians((a[1]+b[1])/2)
    d = 1 - .0066943799901413165*math.sin(phi)**2
    n = 6378.137 / math.sqrt(d)
    m = n*.9933056200098587/d
    return math.hypot(n*math.cos(phi)*math.radians((b[0]-a[0]+180)%360-180),
                      m*math.radians(b[1]-a[1]))


def varint(buf, x):
    while x >= 128:
        buf.append((x & 127) | 128)
        x >>= 7
    buf.append(x)


def write(tiles, ix, iy, key, vertices, level=None):
    if not (0 <= ix < 360 and 0 <= iy < 180):
        return
    buf = tiles[iy*360+ix]
    varint(buf, key)
    varint(buf, len(vertices))
    x, y = (ix-180)*SCALE, (iy-90)*SCALE
    for i, (a, b) in enumerate(vertices):
        u, v = round(a*SCALE), round(b*SCALE)
        for d in (u-x, v-y):
            varint(buf, 2*d if d >= 0 else -2*d-1)
        if level is not None:
            varint(buf, round((level[i]+500)*1000))
        x, y = u, v


def bisect(poly, axis, pivot):
    first, second = [], []
    a = poly[-1]
    left = a[axis] < pivot
    for b in poly:
        next_left = b[axis] < pivot
        if left != next_left:
            k = (pivot-a[axis]) / (b[axis]-a[axis])
            t = a[1-axis] + k*(b[1-axis]-a[1-axis])
            edge = (pivot, t) if axis == 0 else (t, pivot)
            first.append(edge)
            second.append(edge)
        (first if next_left else second).append(b)
        a, left = b, next_left
    return first, second


def split(tiles, poly, key):
    """Clip recursively. Even-odd crossings retain all holes, including split rings."""
    if len(poly) < 3:
        return
    xlo = math.floor(min(a[0] for a in poly))
    ylo = math.floor(min(a[1] for a in poly))
    dx = math.ceil(max(a[0] for a in poly)) - xlo
    dy = math.ceil(max(a[1] for a in poly)) - ylo
    if not dx or not dy:
        return
    if dx == 1 and dy == 1:
        write(tiles, xlo+180, ylo+90, key, poly)
        return
    a, b = bisect(poly, 0, xlo+dx//2) if dx >= dy else bisect(poly, 1, ylo+dy//2)
    split(tiles, a, key)
    split(tiles, b, key)


def centre(rings):
    """Choose an actual interior point instead of the centroid of a concave lake."""
    ymin = min(p[1] for p in rings[0])
    ymax = max(p[1] for p in rings[0])
    best, point = 0, rings[0][0]
    for j in range(13):
        y = ymin + (ymax-ymin)*(j+.5)/13
        edges = sorted(x1+(x2-x1)*(y-y1)/(y2-y1) for poly in rings
                       for (x1,y1),(x2,y2) in zip(poly, poly[1:]) if (y1>y) != (y2>y))
        for a,b in zip(edges[::2], edges[1::2]):
            if b-a > best:
                best, point = b-a, ((a+b)/2, y)
    return point


def area(rings):
    def integral(ring):
        return abs(sum((x1-x2)*math.degrees(math.sin(math.radians(y1)) + math.sin(math.radians(y2)))
                       for (x1,y1),(x2,y2) in zip(ring, ring[1:]))) / 2
    return max(.01, (integral(rings[0]) - sum(integral(r) for r in rings[1:])) * KM**2)


def profile(points, lengths, name):
    """Smooth map gradients by isotonic pooling. Source line order can be reversed."""
    # Natural Earth represents the main channel and the northern arm
    # as a single line. Both arms share one head at the bifurcation.
    if name in ("Nordre älv","Göteborgsgrenen"):
        return [.20*(1-l/lengths[-1]) for l in lengths]
    if name == "Göta älv" and points[0][1] < 60:
        # Rounded station falls (Vattenfall). Smooth each over 200 m on
        # the generalised line, assigning 0.13 m to the river above the fork.
        drops = [(58.3551,5), (58.281,32), (58.1366,7)]
        pairs = list(zip(lengths,points,points[1:]))
        positions = [next(l+km(a,b)*(a[1]-lat)/(a[1]-b[1])
                          for l,a,b in pairs if a[1]>=lat>b[1]) for lat,_ in drops]
        hard = sorted({d+r for d in positions for r in (-.1,.1)})
        for s in hard:
            i = next(i for i,d in enumerate(lengths) if d>=s)
            if min(abs(lengths[i]-s),abs(lengths[i-1]-s)) < .001:
                continue
            t = (s-lengths[i-1]) / (lengths[i]-lengths[i-1])
            points.insert(i,tuple(a+(b-a)*t for a,b in zip(points[i-1],points[i])))
            lengths.insert(i,s)
        return [44.33-.13*l/lengths[-1]-sum(d*min(1,max(0,(l-x+.1)/.2))
                for (_,d),x in zip(drops,positions)) for l in lengths]
    vals = [max(0., h(x, y)) for x,y in points]
    if name == "Klarälven" and abs(points[-1][1]-59.36) < .05:
        vals = [max(44.33,v) for v in vals]
        vals[-1] = 44.33
    if vals[-1] > vals[0] + 8:
        points.reverse()
        vals.reverse()
        lengths[:] = [lengths[-1]-v for v in lengths[::-1]]
    blocks = []
    for z in vals:
        n = 1
        while blocks and blocks[-1][0] < z:
            p, q = blocks.pop()
            z = (p*q+z*n)/(n+q)
            n += q
        blocks.append((z,n))
    # A gentle gradient is assumed on noisy, unresolved plains.
    return [v+.015*(lengths[-1]-l) for v,l in zip(
        (height for height,n in blocks for _ in range(n)), lengths)]


def river(tiles, rows, line, name, alt, rank, kind):
    if not line:
        return
    local = [line[0]]
    for x,y in line[1:]:
        local.append((x + 360*round((local[-1][0]-x)/360), y))
    line = local
    if name == "Göta älv" and min(p[1] for p in line) > 61:
        # The primary layer uses the name of the combined watershed
        # along the Norwegian upper reaches too.
        name,alt = "Klarälven","Trysilelva"
    elif name == "Göta älv" and 57 < line[0][1] < 60:
        fork = (12.01196,57.88935)
        if line[0][1] > 58:
            i = min(range(len(line)),key=lambda i:km(line[i],fork))
            if km(line[i],fork) > .05 or not 0 < i < len(line)-1:
                raise ValueError("Check the two arms of Göta älv against the source")
            river(tiles,rows,[fork]+line[i+1:],"Nordre älv","Nordre",rank,kind)
            line = line[:i]+[fork]
        else:
            if km(line[0],fork) > .05:
                raise ValueError("Unexpected southern branch")
            name,alt = "Göteborgsgrenen","Göta älv Göteborg"
            line[0] = fork
    # Adjacent points coincident at the stored precision do not define
    # a flow direction or a separate segment in the transect.
    line = [p for i,p in enumerate(line) if not i or
            any(round(a*SCALE)!=round(b*SCALE) for a,b in zip(p,line[i-1]))]
    lengths = [0.]
    for a,b in zip(line,line[1:]):
        lengths.append(lengths[-1]+km(a,b))
    if lengths[-1] < .01:
        return
    levels = profile(line, lengths, name)
    width = WIDTH[min(12,max(0,int(rank)))]
    k = next(i for i,d in enumerate(lengths) if d >= lengths[-1]/2)
    lon, lat = [(a+b)/2 for a,b in zip(line[k-1],line[k])]
    lon = (lon+180)%360-180
    depth = min(18., max(.35,.34*math.sqrt(width)))
    if name in ("Göta älv","Nordre älv","Göteborgsgrenen"):
        # Hydraulic mean depth and width. These are not dredged depths.
        width,depth = {"Göta älv":(200,4.81),"Nordre älv":(210,4.8),
                       "Göteborgsgrenen":(130,5.2)}[name]
    key = len(rows)
    rows.append([kind,name,alt,round(lon,6),round(lat,6),round(lengths[-1],2),round(depth,2),
                 width, round((levels[0]-levels[-1])/lengths[-1],5)])
    parts = collections.defaultdict(list)
    pad = (width*.5+150)/111195
    for j,((x,y),(a,b)) in enumerate(zip(line, line[1:])):
        d = pad / max(.005,math.cos(math.radians(max(abs(y),abs(b)))))
        for ix in range(math.floor(min(x,a)-d),math.floor(max(x,a)+d)+1):
            for iy in range(math.floor(min(y,b)-pad),math.floor(max(y,b)+pad)+1):
                runs = parts[ix,iy]
                if not runs or runs[-1][1] != j:
                    runs.append([j,j+1])
                else:
                    runs[-1][1] = j+1
    # A compact ordered index reuses the tile geometry for along-stream
    # profiles, even for long, winding rivers crossing a tile repeatedly.
    spans = []
    for (ix,iy),runs in parts.items():
        tile = (ix+180)%360+360*(iy+90)
        for occurrence,(start,end) in enumerate(runs):
            spans.append((start,end,tile,occurrence))
            shift = 360*((ix+180)//360)
            nodes = [(lon-shift,lat) for lon,lat in line[start:end+1]]
            write(tiles, (ix+180)%360, iy+90, key, nodes, levels[start:end+1])
    spans.sort()
    trace = []
    i = cursor = 0
    while cursor < len(line)-1:
        j = i
        while i<len(spans) and spans[i][0]<=cursor:
            i+=1
        left,right,tile,occ = max(spans[j:i],key=lambda q:q[1])
        trace.extend((tile,occ,cursor-left))
        cursor=right
    rows[key].append(trace)


def build(folder):
    tiles = collections.defaultdict(bytearray)
    rows = [["land"]]
    for layer in SHEETS:
        features = json.loads((folder / f"ne_10m_{layer}.geojson").read_bytes())["features"]
        for obj in features:
            geom, p = obj["geometry"], obj["properties"]
            feature = p.get("featurecla") or ""
            if not geom or not geom.get("coordinates") or feature in ("Lake Centerline","Null island"):
                continue
            name = p.get("name_sv") or p.get("name") or ""
            alt = (p.get("name") if p.get("name") != name else p.get("name_en")) or ""
            if alt == name:
                alt = ""
            data = geom["coordinates"]
            for shape in (data if geom["type"].startswith("Multi") else [data]):
                if layer.startswith("rivers"):
                    kind = "canal" if feature == "Canal" else "seasonal" if "Intermittent" in feature else "river"
                    river(tiles, rows, shape, name, alt, p.get("scalerank") or 0, kind)
                    continue
                key = 0
                if layer.startswith("lakes"):
                    key = len(rows)
                    x,y = centre(shape)
                    a = area(shape)
                    # A coarse averaged cell can sample the bottom of a large lake.
                    # Estimate unknown stages by a low shoreline quantile.
                    shore = sorted(h(u,v) for u,v in shape[0][::max(1,len(shape[0])//48)])
                    label = "" if name == "Storsjön" and a < 400 else name
                    level, depth = LAKES.get(label, (max(-440,shore[len(shore)//4]), min(48,.95*a**.32+1)))
                    kind = {"Reservoir":"reservoir","Alkaline Lake":"salt"}.get(feature,"lake")
                    rows.append([kind,name,alt,round(x,6),round(y,6),round(a,2),round(depth,2),0,round(level,3)])
                for ring in shape:
                    split(tiles, ring[:-1] if ring[0] == ring[-1] else ring, key)
    pack(tiles, rows, "Hydrography")
    coastal(folder)


def pack(tiles, rows, module):
    # Word-align the base64 endpoints to decode only the tiles near the viewer.
    offsets = []
    data = bytearray()
    for i in range(360*180):
        offsets.append(len(data)//3)
        data.extend(tiles.get(i,b""))
        data.extend(bytes(-len(data)%3))
    offsets.append(len(data)//3)
    dump = lambda x: json.dumps(x, separators=(",", ":"), ensure_ascii=False)
    output = ("// Natural Earth 1:10m. Generated by tools/world/build_hydrography.py. See SURVEY-CREDITS.md.\n"
              "export const waters=" + dump(rows) + ";\nexport const offsets=" + dump(offsets) +
              ";\nexport const vectors='" + base64.b64encode(data).decode("ascii") + "';\n")
    (ROOT / f"RelationCloud{module}.js").write_text(output,encoding="utf-8",newline="\n")
    print(dict(collections.Counter(r[0] for r in rows)),len(tiles),"tiles",len(output.encode()),"bytes")



def coastal(folder):
    """Cartographic context only. Glaciated areas are not a current ice mask."""
    tiles = collections.defaultdict(bytearray)
    rows = [["none"]]
    for layer, kind in zip(EXTRA, ("glacier","shelf","sea","reef"), strict=True):
        records = json.loads((folder / f"ne_10m_{layer}.geojson").read_bytes())["features"]
        for obj in records:
            geom, p = obj["geometry"], obj["properties"]
            if not geom or not geom.get("coordinates"):
                continue
            shapes = geom["coordinates"] if geom["type"].startswith("Multi") else [geom["coordinates"]]
            if kind == "reef":
                # Lines have neither a bed width nor a hydraulic state.
                for line in shapes:
                    if len(line)<2:
                        continue
                    key = len(rows)
                    rows.append(["reef","","",*line[len(line)//2],0,0,-1])
                    runs = collections.defaultdict(list)
                    for j,((x,y),(a,b)) in enumerate(zip(line, line[1:])):
                        if abs(a-x)>180:
                            a += 360*round((x-a)/360)
                        for ix in range(math.floor(min(x,a)),math.floor(max(x,a))+1):
                            shift = 360*((ix+180)//360)
                            for iy in range(math.floor(min(y,b)),math.floor(max(y,b))+1):
                                chain = runs[(ix+180)%360,iy+90]
                                if not chain or chain[-1][-1]!=(x-shift,y):
                                    chain.append([(x-shift,y)])
                                chain[-1].append((a-shift,b))
                    for (ix,iy), paths in runs.items():
                        for path in paths:
                            write(tiles, ix,iy,key,path)
                continue
            name = p.get("name_sv") or p.get("name") or ""
            alt = p.get("name_en") or p.get("name") or ""
            for shape in shapes:
                key = len(rows)
                x,y = centre(shape)
                rows.append([kind,name,alt if alt!=name else "",round(x,5),round(y,5),
                             round(area(shape),1),p.get("scalerank") or 0,0])
                for ring in shape:
                    split(tiles, ring[:-1] if ring[0] == ring[-1] else ring, key)
    pack(tiles, rows, "CoastalData")



if __name__ == "__main__":
    build(Path(sys.argv[1]) / "geojson")
