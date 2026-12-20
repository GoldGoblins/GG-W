"""EMODnet DTM 2024, MSL grid. Not for navigation.

Run python -m tools.world.build_bathymetry. Each zip is read individually
in memory. Discard its overlap with adjacent tiles and preserve fill codes.
"""
import io
import tempfile
import zipfile
from pathlib import Path

import numpy as np

from backend.test_artifact_budget import ArtifactBudget
from .build_history import download, emit, encode as base64
from .build_relief import encode, decode, N


# Grid corners are integers in native grid steps. Inset locations are
# envelopes around mapped SVAR outlets. The W coast includes both arms.
OUTLETS = ((11.78,57.75), (18.12,59.33), (16.35,58.61), (17.44,60.65),
           (24.15,65.67), (20.32,63.74), (21.99,65.12), (16.55,57.13),
           (17.81,63.00), (23.20,65.82), (22.08,65.59), (21.16,64.71),
           (17.44,62.40), (17.13,61.20))
RATE = 960
X0, Y0 = 10*RATE, 54*RATE
W, H, K = 20*RATE, 25*RATE//2, 8


def ocean_tile(name, origin, counts, totals, windows):
    url = f"https://downloads.emodnet-bathymetry.eu/v12/{name}_2024.msl.zip"
    data = download(url, 100_000_000)
    x0, y0 = (round(q*RATE) for q in origin)
    x1, y1 = x0+9480, y0+9000
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        with archive.open(f"{name}_MSL_2024.asc") as f:
            info = dict(f.readline().decode("ascii").lower().split() for _ in range(6))
            west, south = (round(float(info[key])*RATE) for key in ("xllcorner","yllcorner"))
            n, m = int(info["nrows"]), int(info["ncols"])
            if (abs(float(info["cellsize"])*RATE-1)>1.e-9 or west>x0 or west+m<x1 or
                    south>y0 or south+n<y1 or n*m>90_000_000):
                raise ValueError(f"{name}: coverage alignment")
            fill = float(info["nodata_value"])
            lo,hi = max(x0,X0), min(x1,X0+W)
            if (lo-X0)%K or (hi-X0)%K:
                raise ValueError("longitude alignment")
            xs = slice((lo-X0)//K,(hi-X0)//K)
            for i,line in enumerate(f):
                y=south+n-i-1
                if not max(Y0,y0)<=y<min(Y0+H,y1):
                    continue
                z=np.fromstring(line, dtype=float, sep=" ")
                if z.size!=m or not np.isfinite(z).all():
                    raise ValueError(f"{name}: invalid scanline")
                z=z[lo-west:hi-west]
                wet=(z!=fill)&(z<0)
                column=np.where(wet,-z,0.)
                if column.max()>=3000:
                    raise ValueError("depth range")
                j=(y-Y0)//K
                totals[j,xs]+=column.reshape(-1,K).sum(axis=1)
                counts[j,xs]+=wet.reshape(-1,K).sum(axis=1,dtype="u1")
                for x,b,grid in windows:
                    l,r=max(x,lo),min(x+grid.shape[1],hi)
                    if b<=y<b+grid.shape[0] and r>l:
                        row=column[l-lo:r-lo]
                        grid[y-b,l-x:r-x]=np.where(row>0,np.maximum(1,np.rint(row*10)),0)
            if i+1!=n:
                raise ValueError("latitude alignment")
    print(name,len(data),"bytes read",flush=True)


def build():
    counts = np.zeros((H//K,W//K),"u1")
    totals = np.zeros(counts.shape)
    windows = [(round(x*RATE)-240,round(y*RATE)-150,np.zeros((300,480),np.int16))
               for x,y in OUTLETS]
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as budget:
        for name,origin in (("D5",(3.5,52.5)),("D6",(13.375,52.5)),("D7",(23.25,52.5)),
                            ("C6",(13.375,61.875)),("C7",(23.25,61.875))):
            ocean_tile(name,origin,counts,totals,windows)
            budget.check_budget()
        if counts.max()>K*K or not counts.any():
            raise ValueError("duplicate or empty tiles")
        # No propagation of positive land heights into wet pixels.
        # Zero is the wet-sample missing value, never a zero-depth fix.
        coarse = np.where(counts>0,np.maximum(1,np.rint(10*totals/np.maximum(counts,1))),0)
        arrays = [coarse]+[a for _,_,a in windows]
        bounds = [(X0/RATE,Y0/RATE,RATE//K)]+[(x/RATE,y/RATE,RATE) for x,y,_ in windows]
        offsets,raw = encode(arrays)
        boxes=[]
        start=0
        for grid,base in zip(arrays,bounds):
            h,w=grid.shape
            restored=decode(offsets,raw,grid.shape,start)
            if not np.array_equal(grid,restored) or not np.count_nonzero(grid):
                raise ValueError(f"MSL restoration or empty grid {base}")
            boxes.append([*base,w,h,start])
            start+=grid.size//(N*N)
        print("wet",sum(np.count_nonzero(g) for g in arrays),"of",sum(g.size for g in arrays))
        emit("BathymetryData","EMODnet Bathymetry Consortium, DTM 2024, MSL, CC BY 4.0. DO NOT USE FOR NAVIGATION.",
             boxes=boxes,offset=offsets,data=base64(raw))
        print("scratch",budget.check_budget()["artifact_bytes"])


if __name__=="__main__":
    build()
