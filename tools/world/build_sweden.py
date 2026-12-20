"""Compile SMHI SVAR 2016:8 vector hydrography for the local Earth atlas.

Run python -m tools.world.build_sweden. The four CC BY data products
stay in memory. An optional source directory can supply the original
archives offline. See SURVEY-CREDITS.md for source, scale and limits.
"""
import base64
import collections
import io
import json
import math
from pathlib import Path
import struct
import sys
import zipfile

import numpy as np
from PIL import Image, ImageDraw

from tools.world.build_history import ENGINE, download
from tools.world.build_hydrography import LAKES, bisect, centre, h, varint

SOURCE = "https://opendata-download.smhi.se/svar/"
SIDE = 10_000
# Surface centre lines. Lines crossing lakes or the sea still participate
# in the directed channel graph. They never produce extra river banks.
SURFACE = frozenset([10, 11, 12, 13, 20, 23, 24, 30, 31])
TRUNK = (10, 20, 21, 30)
SEA = (26, 27)
LAKE = (21, 22, 25)
NAMES = {"Umeälven": "Ume älv", "Luleälven": "Lule älv",
         "Skellefteälven": "Skellefte älv", "Piteälven": "Pite älv"}
WIDTH = {"Göta älv": 200, "Göteborgsgrenen": 130, "Nordre älv": 210, "Klarälven": 105,
         "Torneälven": 240, "Lule älv": 225, "Ume älv": 165, "Pite älv": 120,
         "Dalälven": 165, "Ångermanälven": 260, "Skellefte älv": 115, "Kalixälven": 125,
         "Indalsälven": 150, "Ljungan": 65, "Ljusnan": 90, "Emån": 26, "Motala ström": 65}


def shapes(source, name):
    """Read the fixed dBase and ESRI PolyLine/Polygon layouts of these products."""
    filename = name + "_2016.zip"
    data = ((source / filename).read_bytes() if source else
            download(SOURCE + filename, 120_000_000))
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        def read(ext):
            member = next(m for m in archive.infolist() if m.filename.endswith("."+ext))
            if member.file_size > 128_000_000:
                raise ValueError("Unexpected product size")
            return archive.read(member)
        if read("cpg").strip().upper() != b"UTF-8" or b"SWEREF99_TM" not in read("prj"):
            raise ValueError("Expected UTF-8 / SWEREF99 TM")
        db, shp = read("dbf"), read("shp")
    count, start, size = struct.unpack_from("<IHH", db, 4)
    if struct.unpack_from("<i", shp, 32)[0] not in (3, 5):
        raise ValueError("Unexpected shape type")
    keys, pos = [], 1
    for i in range(32, start-1, 32):
        key = db[i:i+11].split(b"\0")[0].decode("ascii")
        n = db[i+16]
        if key in {"VDRID","VNAME","RNAME","LINJEKOD","YTKOD","NAME","VYHOJD","SJOID","HARO"}:
            keys.append((key, pos, pos+n))
        pos += n
    assert pos == size
    cursor = 100
    for j in range(count):
        b = start+j*size
        row = {key: db[b+a:b+c].strip().decode("utf-8") for key,a,c in keys}
        length = 8+2*struct.unpack_from(">I", shp, cursor+4)[0]
        n, m = struct.unpack_from("<II", shp, cursor+44)
        assert length == 52 + 4*n + 16*m
        cuts = np.frombuffer(shp, "<i4", n, cursor+52)
        xy = np.frombuffer(shp, "<f8", m*2, cursor+52+n*4).reshape(-1, 2)
        yield row, [xy[l:r] for l,r in zip(cuts, [*cuts[1:], m])]
        cursor += length
    assert cursor == len(shp)


def geographic(points,meridian=15):
    """Inverse transverse Mercator, EPSG 9807, fourth order (GRS 80)."""
    f = 1/298.257222101
    e, n = math.sqrt(f*(2-f)), f/(2-f)
    a = .9996*6378137/(1+n)*(1+n*n/4+n**4/64)
    u, v = (points[:,0]-500000)/a, points[:,1]/a
    eta, xi = u.copy(), v.copy()
    for k,c in enumerate((n/2-2*n*n/3+37*n**3/96-n**4/360,
                          n*n/48+n**3/15-437*n**4/1440,
                          17*n**3/480-37*n**4/840,4397*n**4/161280), 1):
        eta -= c*np.cos(2*k*v)*np.sinh(2*k*u)
        xi -= c*np.sin(2*k*v)*np.cosh(2*k*u)
    beta = np.arcsin(np.sin(xi)/np.cosh(eta))
    q = np.arcsinh(np.tan(beta))
    t = q.copy()
    for _ in range(5):
        t = q + e*np.arctanh(e*np.tanh(t))
    return np.column_stack((meridian + np.degrees(np.arcsin(np.tanh(eta)/np.cos(beta))),
                            np.degrees(np.arctan(np.sinh(t)))))


def write_line(buf, line, x=0, y=0):
    varint(buf, len(line))
    for a,b in line:
        for d in (a-x,b-y):
            varint(buf, 2*d if d>=0 else -2*d-1)
        x,y = a,b


def rings(tiles, poly, key):
    """Clip by 10 km SWEREF squares. Even-odd fill retains interior rings."""
    if len(poly)<3:
        return
    xs,ys = zip(*poly)
    x,y = int(min(xs)//SIDE),int(min(ys)//SIDE)
    dx,dy = math.ceil(max(xs)/SIDE)-x, math.ceil(max(ys)/SIDE)-y
    if not dx or not dy:
        return
    if dx==dy==1:
        buf = tiles[y*100+x]
        varint(buf,key)
        write_line(buf, [(round(a),round(b)) for a,b in poly],x*SIDE,y*SIDE)
        return
    a,b = (bisect(poly,0,(x+dx//2)*SIDE) if dx>=dy else bisect(poly,1,(y+dy//2)*SIDE))
    rings(tiles,a,key)
    rings(tiles,b,key)


def coverage(source):
    # Coarse mask only chooses where SVAR takes priority over Natural Earth.
    # Detailed ground-water boundaries come from vectors in the tile itself.
    mask = Image.new("1",(4000,9000))
    draw = ImageDraw.Draw(mask)
    for _,parts in shapes(source,"Avrinningsomraden"):
        for p in parts:
            points = ((p-[200000,6000000])/200).astype("i4")
            draw.polygon([tuple(t) for t in points.tolist()],fill=1)
    return mask.tobytes()


def compact(vertices):
    return [p for i,p in enumerate(vertices) if not i or p != vertices[i-1]]


def node(v):
    # Resolve coincident snapped endpoints in the source precision, before
    # metre quantization. No joining a nearby river by name or by crossing.
    return round(float(v[0])*10000),round(float(v[1])*10000)


def label(r, y):
    name = r["VNAME"]
    if name == "Göta älv":
        if r["RNAME"] == "Göta älv" and y < 6417146.2:
            return "Göteborgsgrenen"
        return r["RNAME"] or name
    if name == "Motala Ström":
        return "Motala ström" if r["RNAME"].lower()=="motala ström" else r["RNAME"] or "Motala ström"
    if name == "Norrström":
        return r["RNAME"] or name
    return NAMES.get(name,name) or r["RNAME"]


def line_length(p):
    return float(np.hypot(*np.diff(p,axis=0).T).sum())


def stations(points):
    return [h(lon,lat) for lon,lat in geographic(np.asarray(points))]


def integer_xy(a):
    return tuple(round(float(x)) for x in a)



def lake_index(coords, info):
    sample = collections.defaultdict(list)
    for i, p in enumerate(coords[1:],1):
        if info[i][0] not in LAKE:
            continue
        j = (len(p)-1)//2
        x,y = .5*(p[j]+p[j+1])
        sample[int(x//2000),int(y//2000)].append((i,x,y))
    return sample


def join_lake(parts, probes, pools, key):
    # The identity attached to an individual management polygon can be
    # a *tributary*. Locate the directed line in the actual lake polygon.
    # Islands and sublakes are treated with the same parity as in the UI.
    for p in parts:
        left,bottom = p.min(axis=0)
        right,top = p.max(axis=0)
        a,b = p[:-1].T
        c,d = p[1:].T
        for u in range(int(left//2000),int(right//2000)+1):
            for v in range(int(bottom//2000),int(top//2000)+1):
                for i,x,y in probes.get((u,v),()):
                    if not (left<=x<right and bottom<=y<top):
                        continue
                    cut=(b>y)!=(d>y)
                    crosses=a[cut]+(c[cut]-a[cut])*(y-b[cut])/(d[cut]-b[cut])
                    if np.count_nonzero(crosses>x)%2:
                        if pools.get(i)==key:
                            del pools[i]
                        else:
                            pools[i]=key


def head_profile(coords,info,links,features,pools,distance,z0,z1,gaps):
    """Fit a projected DEM between mapped upstream and downstream levels.

    Collapse connected lake sections to one node before fitting. Priorities
    are sea / regulated levels, SVAR surface elevations, DEM. The result
    is a non-increasing reference surface, not a simultaneous observation.
    """
    starts=[None]+[node(c[0]) for c in coords[1:]]
    ends=[None]+[node(c[-1]) for c in coords[1:]]
    parent={}
    def find(v):
        while v in parent:
            if parent[v] in parent:
                parent[v]=parent[parent[v]]
            v=parent[v]
        return v
    def merge(a,b):
        a,b=find(a),find(b)
        if a!=b:
            parent[a]=b
    lake_node={}
    outlets=collections.defaultdict(list)
    for i,k in pools.items():
        merge(starts[i],ends[i])
        merge(ends[i],lake_node.setdefault(k,ends[i]))
        j=links[i]
        if j and pools.get(j)!=k and info[j][0] not in SEA:
            outlets[k].append(j)
    for k,index in outlets.items():
        # Prefer natural outlets over canals and secondary branches.
        features[k][9]=max(index,key=lambda j:(info[j][0] in (10,20),
                                                info[j][0] in TRUNK,distance[j],-j))
    starts=[find(v) for v in starts]
    ends=[find(v) for v in ends]
    incoming=collections.defaultdict(list)
    outgoing=collections.defaultdict(list)
    hard,soft,ground={},{},{}
    for i in range(1,len(info)):
        start,end=starts[i],ends[i]
        code,k,_,_=info[i]
        if code in SEA:
            hard[start]=0.
            continue
        if start!=end:
            outgoing[start].append(end)
            incoming[end].append(start)
        ground[start]=max(0.,z0[i])
        ground[end]=max(0.,z1[i])
        if code in SURFACE and features[k][1] in ("Nordre älv","Göteborgsgrenen"):
            hard[start]=.2*min(1.,distance[i]/max(1.,features[k][5]*1000))
    # Prefer the largest adjacent lake if several bodies share a node.
    for k in sorted(lake_node,key=lambda k:features[k][5]):
        v=find(lake_node[k])
        row=features[k]
        head=max(0.,row[8])
        ground[v]=head
        if k not in gaps:
            soft[v]=head
        if row[1] in LAKES and row[8]==LAKES[row[1]][0]:
            hard[v]=head

    def envelope(seeds,adjacent,up,default):
        # A first visit in increasing (decreasing) seed order gives the
        # minimum upstream (maximum downstream) value even across cycles.
        bound={}
        for root in sorted(seeds,key=seeds.get,reverse=up):
            if root in bound:
                continue
            h=seeds[root]
            queue=[root]
            bound[root]=h
            for v in queue:
                for w in adjacent.get(v,()):
                    if w not in bound:
                        queue.append(w)
                        bound[w]=h
        return {v:bound.get(v,default) for v in ground}

    def limit(seeds,targets):
        ceiling=envelope(seeds,outgoing,False,6553.4)
        floor=envelope(seeds,incoming,True,0.)
        # If two survey values conflict, interpolate symmetric bounds.
        return {v:(min(ceiling[v],max(floor[v],h)) if floor[v]<=ceiling[v] else
                   .5*(floor[v]+ceiling[v])) for v,h in targets.items()}

    fixed=limit(hard,soft)
    fixed.update(hard)
    bounded=limit(fixed,ground)
    lower=envelope(bounded,outgoing,False,6553.4)
    upper=envelope(bounded,incoming,True,0.)
    fitted={v:round(.5*(upper[v]+lower[v]),3) for v in ground}
    for i in range(1,len(info)):
        if info[i][0] not in SEA:
            z0[i],z1[i]=fitted[starts[i]],fitted[ends[i]]
            assert z0[i]>=z1[i]
    adjusted=0
    for k,v in lake_node.items():
        h=fitted[find(v)]
        if k not in gaps and abs(h-features[k][8])>.05:
            adjusted+=1
        features[k][8]=h
    print("lake edges",len(pools),"lakes in graph",len(lake_node),
          "linked exits",len(outlets),"fitted by >5 cm",adjusted,flush=True)


def braid(source, features, pointers, wet):
    """One graph for line sampling, forks and traced paths into the sea."""
    origin = collections.defaultdict(list)
    streams = collections.defaultdict(list)
    groups = {}
    coords, info, end, table = [None], [None], [None], {}
    longest = {}
    for r,parts in shapes(source, "Vattendragslinjer_natverk"):
        assert len(parts)==1
        line = parts[0]
        if len(line)<2:
            raise ValueError("Degenerate Swedish reach")
        i = len(coords)
        key = r["VDRID"]
        name = label(r, line[1,1])
        code = int(r["LINJEKOD"])
        if r["VNAME"]=="Göta älv" and r["RNAME"]=="Göta älv":
            name = "Göteborgsgrenen" if line[0,1] < 6417147 else "Göta älv"
        if r["VNAME"] == "Göta älv" and code in LAKE:
            name = r["RNAME"]
        k = groups.get((key,name))
        if not k:
            k = groups[key,name] = len(features)
            features.append(["canal" if code==30 else "river", name,"",0,0,0,0,0,0,0])
        coords.append(line)
        streams[k].append(i)
        origin[node(line[0])].append(i)
        end.append(node(line[-1]))
        info.append((code,k,key,line_length(line)))
        if code in SURFACE and longest.get(key,0) < info[i][3]:
            longest[key],table[key] = info[i][3],k
    count = len(coords)
    links,ties = [0]*count, {}
    for i in range(1,count):
        code,k,key,_ = info[i]
        if code in SEA:
            continue
        options = [j for j in origin.get(end[i],[]) if j!=i]
        if not options:
            continue
        # A continuing channel ID takes precedence over a side arm.
        # Keep every alternative, even when only one route is displayed.
        options.sort(key=lambda j:(info[j][2]!=key, info[j][0] not in TRUNK, j))
        links[i] = options[0]
        if len(options)>1:
            ties[i] = options[1:]
    # Project the two ends of each reach in one batch for the terrain lookup.
    clean = [None] + [compact([tuple(a) for a in np.rint(p).astype("i4").tolist()]) for p in coords[1:]]
    anchors = [None] + [integer_xy(c[0]) for c in coords[1:]]
    elevated = stations(anchors[1:]+[integer_xy(c[-1]) for c in coords[1:]])
    z0 = [0]+elevated[:count-1]
    z1 = [0]+elevated[count-1:]
    for i,link in enumerate(links):
        if link:
            z1[i] = z0[link]
        if i and info[i][0] in SEA:
            z0[i] = z1[i] = 0.
    # Longest connected course of each name, and downstream distance.
    distance = [0.]*count
    for k,index in streams.items():
        name = features[k][1]
        for j in index:
            if distance[j] or info[j][0] in SEA:
                continue
            path,seen = [],set()
            while (j and info[j][1]==k and info[j][0] not in SEA
                   and not distance[j] and j not in seen):
                path.append(j)
                seen.add(j)
                j = links[j]
            m = distance[j] if j and info[j][1]==k else 0
            for i in reversed(path):
                distance[i] = m = m+info[i][3]
        visible = [i for i in index if info[i][0] in SURFACE]
        if not visible:
            continue
        start = max(visible,key=lambda j:(info[j][0] in TRUNK,distance[j]))
        size = distance[start]
        # Use the middle of a mapped segment, away from a tributary node.
        j = max(visible,key=lambda i: min(25000.,info[i][3])/(1+abs(distance[i]-size/2)/max(1.,size)))
        p = coords[j]
        spot = integer_xy(.5*(p[(len(p)-1)//2]+p[(len(p)-1)//2+1]))
        width = WIDTH.get(name,min(150,max(3,round(4*(size/1000)**.55))))
        depth = {"Göta älv":4.81,"Nordre älv":4.8,"Göteborgsgrenen":5.2}.get(name,
                round(max(.25,min(9,.31*math.sqrt(width))),2))
        grade = round(max(.01,(z0[start]-min(z1[i] for i in visible))/max(1,size)*1000),4)
        features[k][3:] = [*spot,round(size/1000,3),depth,width,grade,start]
    # Monotone heights on connected sections with the same regional name.
    # The special Göta profile uses the three
    # approximate regulated drops. The upstream reservoir level is separate.
    for i in range(1,count):
        if links[i] and info[links[i]][0] in SEA:
            z1[i]=0
        z1[i]=max(0.,z1[i])
        z0[i]=max(0.,z0[i])
    falls = []
    for lat,d in [(58.3551,5),(58.281,32),(58.1366,7)]:
        candidates=[]
        for i in range(1,count):
            if info[i][0] not in SURFACE or features[info[i][1]][1]!="Göta älv":
                continue
            xy=geographic(coords[i])
            walk=0.
            for j,(a,b) in enumerate(zip(xy,xy[1:])):
                length=math.dist(coords[i][j],coords[i][j+1])
                if a[1]>=lat>b[1]:
                    candidates.append(distance[i]-walk-length*(a[1]-lat)/(a[1]-b[1]))
                walk+=length
        if not candidates:
            raise ValueError("Missing fall on Göta älv")
        falls.append([round(max(candidates),2),d])
    pools={}
    gaps=surfaces(source,features,table,wet,lake_index(coords,info),pools)
    head_profile(coords,info,links,features,pools,distance,z0,z1,gaps)
    for row in features[1:]:
        if not row[7] or row[0] not in ("river","canal"):
            continue
        i=row[9]
        j=i
        while links[j] and distance[links[j]] < distance[j] and info[links[j]][1]==info[i][1]:
            j=links[j]
        row[8]=round(max(.01,(z0[i]-z1[j])/max(.001,row[5])),4)
    graph,curves = bytearray(24), bytearray()
    for i in range(1,count):
        code,k,key,size = info[i]
        # 24 bytes, including an independently decodable geometry record.
        graph.extend(struct.pack("<IIIffI",k,links[i],len(curves),
                                 z0[i],z1[i],round(distance[i])))
        curves.append(code)
        write_line(curves,clean[i])
        if code not in SURFACE or len(clean[i])<2:
            continue
        radius = max(300,features[k][7]+150)
        xs,ys=zip(*clean[i])
        for x in range((min(xs)-radius)//SIDE,(max(xs)+radius)//SIDE+1):
            for y in range((min(ys)-radius)//SIDE,(max(ys)+radius)//SIDE+1):
                pointers[y*100+x].append(i)
    print("SVAR",count-1,"connections",sum(j>0 for j in links),
          "forks",len(ties),"groups",len(streams),"falls",falls,flush=True)
    return graph,curves,ties,falls,pools


def magnitude(parts):
    # Outer and inner Shapefile rings have opposite orientation.
    return abs(sum(float(np.dot(a[:-1,0]+a[1:,0],np.diff(a[:,1]))) for a in parts))*.5e-6


def surfaces(source, features, table, tiles, probes, pools):
    groups, largest, heights = {},{},{}
    for layer in ("Vattenytor","Havsomraden"):
        count = 0
        for row,parts in shapes(source,layer):
            count += 1
            name = row["NAME"]
            size = magnitude(parts)
            if size < 1.e-6:
                continue
            reach = row.get("YTKOD") == "60"
            # Water polygons are split into management areas. Group
            # named parts of a lake by the lake identity in the product.
            if layer=="Havsomraden":
                kind,grade = "sea",0.
                pair = layer,count
            elif reach:
                kind,grade = "reach",float(row["VYHOJD"])
                pair = layer,count
            else:
                kind,grade = "lake",float(row["VYHOJD"])
                if row["HARO"]=="96000" and name in ("Västra Ringsjön","Östra Ringsjön"):
                    name = "Ringsjön"
                    pair = name,row["HARO"]
                else:
                    pair = (row["SJOID"],name) if name and row["SJOID"].strip("-0 ") else (layer,count)
            if pair not in groups:
                k=groups[pair]=len(features)
                features.append([kind,name,"",0,0,0,0,0,0,table.get(row.get("VDRID"),0)])
                largest[k]=0
            k=groups[pair]
            data=features[k]
            if kind=="lake":
                data[9]=0
                if row["YTKOD"]=="50":
                    join_lake(parts,probes,pools,k)
            data[5]+=size
            pts=[compact([tuple(a) for a in np.rint(p).astype("i4").tolist()]) for p in parts]
            if size > largest[k]:
                pick=max(pts,key=lambda p:(max(a for a,b in p)-min(a for a,b in p))*
                                          (max(b for a,b in p)-min(b for a,b in p)))
                data[3:5]=integer_xy(centre([pick]+[p for p in pts if p is not pick]))
                heights[k]=grade
                largest[k]=size
            for poly in pts:
                rings(tiles,poly,k)
        print(layer,count,flush=True)
    gaps=[k for k,z in heights.items() if z<-400]
    for k,z in zip(gaps,stations([features[k][3:5] for k in gaps])):
        heights[k]=max(0.,z)
    for k,z in heights.items():
        data=features[k]
        area=data[5]=max(.00001,round(data[5],5))
        data[8]=round(z,2)
        data[6]=round(min(38,1.1+2*area**.32),2)
        if data[1] in LAKES and (area>150 or data[1]=="Båven" and area>25 or data[1]=="Ringsjön" and area>30):
            data[8],data[6]=LAKES[data[1]]
        if data[0]=="reach":
            data[7]=30
            if data[9]:
                parent=features[data[9]]
                data[6],data[7]=parent[6],parent[7]
                if not data[1]:
                    data[1]=parent[1]


    return set(gaps)


def rle(data):
    import itertools
    buf=bytearray()
    for b,g in itertools.groupby(data):
        buf.append(b)
        varint(buf,sum(1 for _ in g))
    return buf


def build(source=None):
    wet=collections.defaultdict(bytearray)
    lines=collections.defaultdict(list)
    features=[None]
    graph,curves,ties,falls,pools=braid(source,features,lines,wet)
    mask=rle(coverage(source))
    index={}
    vectors=bytearray()
    for k in sorted(wet.keys()|lines.keys()):
        begin=len(vectors)
        varint(vectors,len(lines[k]))
        for i in lines[k]:
            varint(vectors,i)
        vectors.extend(wet[k])
        size=len(vectors)-begin
        index[k]=(begin//3*4,size)
        vectors.extend(b"\0"*((-size)%3))
    # Decode just the requested tile and its regional curves. Shape names
    # are available without inflating the large numeric tables.
    obj=dict(features=features,links=ties,falls=falls,index=index,pools=pools)
    src=("// SMHI SVAR 2016:8, CC BY 4.0, adapted in tools/world/build_sweden.py.\n"
         "// See tools/world/SURVEY-CREDITS.md for coverage and uncertainty.\n")
    for key,value in obj.items():
        src+="export const "+key+"="+json.dumps(value,separators=(",",":"),allow_nan=False,ensure_ascii=False)+";\n"
    for key,value in dict(graph=graph,curves=curves,footprint=mask,vectors=vectors).items():
        src+="export const "+key+"='"+base64.b64encode(value).decode()+"';\n"
        print(key,len(value))
    print("tiles",len(index),"features",len(features)-1,"JS bytes",len(src.encode()),flush=True)
    (ENGINE/"RelationCloudSwedenData.js").write_text(src,encoding="utf-8",newline="\n")


if __name__=="__main__":
    build(Path(sys.argv[1]) if len(sys.argv)>1 else None)
