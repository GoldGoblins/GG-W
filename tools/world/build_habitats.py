"""Land cover in the field of view, in the native 2019 CGLS LC100 grid.
Run python -m tools.world.build_habitats [downloaded.tif]. See SURVEY-CREDITS.
Only the discrete classes are used. A crop type or a species cannot be
identified from this product. Angular spacing is not an accuracy estimate.
"""
from pathlib import Path
import gzip
import mmap
import struct
import sys
import tempfile
import zlib

import numpy as np
from PIL import TiffImagePlugin

from backend.test_artifact_budget import ArtifactBudget
from tools.world.build_lakes import ENGINE, raw_archive, SIZE

LAND = 'https://zenodo.org/records/3939050/files/PROBAV_LC100_global_v3.0.1_2019-nrt_Discrete-Classification-map_EPSG-4326.tif'
SIZE[LAND] = 1713345228
W, H, TILE, SIDE = 362880, 141120, 256, 1024
NX, NY = (W + SIDE - 1)//SIDE, (H + SIDE - 1)//SIDE


def cover(budget, path):
    with path.open('rb') as raw:
        directory = TiffImagePlugin.ImageFileDirectory_v2(raw.read(16))
        raw.seek(directory.next)
        directory.load(raw)
        tags = {256: W, 257: H, 258: (8,), 259: 8, 262: 3, 277: 1, 317: 1, 322: TILE, 323: TILE}
        if (any(directory[k] != v for k, v in tags.items()) or
                max(abs(a*1008-1) for a in directory[33550][:2]) > 1e-10 or
                tuple(directory[33922][3:5]) != (-180, 80)):
            raise ValueError('Grid or TIFF encoding changed')
        offsets, lengths = directory[324], directory[325]
        full = (W+TILE-1)//TILE
        if len(offsets) != full*((H+TILE-1)//TILE) or len(offsets) != len(lengths):
            raise ValueError('Missing blocks')
        records = []
        out_name = lambda j: budget.path / f'RelationCloudHabitat{j}.bin'
        counts = np.zeros(256, dtype=np.int64)
        block = np.empty((SIDE,SIDE),dtype=np.uint8)
        size = 0
        with mmap.mmap(raw.fileno(),0,access=mmap.ACCESS_READ) as src:
            for j in range((NY+15)//16):
                with out_name(j).open('xb') as out:
                    for by in range(j*16,min(NY,(j+1)*16)):
                        iy,h=by*SIDE,min(SIDE,H-by*SIDE)
                        for bx in range(NX):
                            ix,w=bx*SIDE,min(SIDE,W-bx*SIDE)
                            for y in range(0,h,TILE):
                                k = ((iy+y)//TILE)*full + ix//TILE
                                for x in range(0,w,TILE):
                                    b, n = offsets[k], lengths[k]
                                    if n:
                                        data = zlib.decompress(src[b:b+n])
                                        block[y:y+TILE,x:x+TILE] = np.frombuffer(
                                            data,dtype='u1').reshape(TILE,TILE)
                                    else:
                                        block[y:y+TILE,x:x+TILE] = 255
                                    k += 1
                            crop = block[:h,:w]
                            if np.min(crop)==np.max(crop):
                                counts[crop[0,0]]+=w*h
                                records.append(struct.pack('<II',int(crop[0,0]),0))
                                continue
                            data=crop.tobytes()
                            counts+=np.bincount(np.frombuffer(data,dtype='u1'),minlength=256)
                            encoded=gzip.compress(data,compresslevel=5,mtime=0)
                            if gzip.decompress(encoded)!=data:
                                raise ValueError('Land-cover round trip')
                            records.append(struct.pack('<II',out.tell(),len(encoded)))
                            out.write(encoded)
                        if by%4 == 0:
                            budget.check_budget()
                    size += out.tell()
                print('lat', round(80-min(H,(j+1)*16*SIDE)/1008,2),
                      'records', len(records), 'bytes', size, flush=True)
        if sum(counts)!=W*H or len(records)!=NX*NY:
            raise ValueError('Incomplete land cover')
        header=struct.pack('<8sII',b'GGLC1001',NX,NY)
        idx=budget.path/'RelationCloudHabitat.bin'
        idx.write_bytes(header+b''.join(records))
        print('cells',int(sum(counts)),{i:int(v) for i,v in enumerate(counts) if v},
              'scratch',budget.check_budget()['artifact_bytes'],flush=True)
        for j in range((NY+15)//16):
            p=out_name(j)
            p.replace(ENGINE/p.name)
        idx.replace(ENGINE/idx.name)


def overview(budget):
    """Dominant class and tree area fraction in 64×64 angular sample cells."""
    from concurrent.futures import ThreadPoolExecutor

    index = (ENGINE / 'RelationCloudHabitat.bin').read_bytes()
    if struct.unpack_from('<8sII', index) != (b'GGLC1001', NX, NY):
        raise ValueError('Land-cover index')
    data = np.frombuffer(index, offset=16, dtype='<u4').reshape(NY, NX, 2)
    result = np.empty((H//64, W//64, 2), dtype='u1')
    work = {}

    def bins(w, h):
        cell = 256*np.arange(w*h//4096, dtype='i4').reshape(h//64, w//64)
        return cell.repeat(64, axis=0).repeat(64, axis=1)

    for w in (SIDE, W % SIDE):
        for h in (SIDE, H % SIDE):
            work[w, h] = bins(w, h)

    with ThreadPoolExecutor(max_workers=3) as pool:
        for i in range((NY+15)//16):
            path = ENGINE / f'RelationCloudHabitat{i}.bin'
            with path.open('rb') as raw, mmap.mmap(raw.fileno(), 0, access=mmap.ACCESS_READ) as src:
                def process(by):
                    y = by*SIDE
                    h = min(SIDE, H-y)
                    for bx in range(NX):
                        x = bx*SIDE
                        w = min(SIDE, W-x)
                        start, length = map(int,data[by,bx])
                        out = result[y//64:(y+h)//64, x//64:(x+w)//64]
                        if not length:
                            out[:] = start, 255 if 111<=start<=126 else 0
                            continue
                        tile = np.frombuffer(gzip.decompress(src[start:start+length]), dtype='u1').reshape(h,w)
                        hist = np.bincount((work[w,h]+tile).ravel(), minlength=w*h//16).reshape(h//64,w//64,256)
                        hist[:,:,0] = 0
                        hist[:,:,255] = 0
                        out[:,:,0] = hist.argmax(axis=2)
                        total = hist.sum(axis=2)
                        out[:,:,1] = (hist[:,:,111:127].sum(axis=2)*255 + total//2)//np.maximum(1,total)
                list(pool.map(process,range(i*16,min(NY,(i+1)*16))))
            budget.check_budget()
    packed = gzip.compress(result.tobytes(), compresslevel=6, mtime=0)
    if gzip.decompress(packed) != result.tobytes():
        raise ValueError('Overview round trip')
    path = budget.path / 'RelationCloudVegetation.bin'
    path.write_bytes(packed)
    print('overview', result.shape[:2], len(packed), 'tree cover cells', np.count_nonzero(result[:,:,1]))
    path.replace(ENGINE/path.name)


if __name__ == '__main__':
    if sys.argv[1:] == ['--overview']:
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as budget:
            overview(budget)
        sys.exit(0)
    # One 1.71 GB BigTIFF and one tiled copy, with no expanded raster on disk.
    with tempfile.TemporaryDirectory() as tmp, ArtifactBudget(
            Path(tmp).resolve(), byte_cap=4*2**30) as budget:
        cover(budget,raw_archive(budget,LAND,sys.argv[1] if len(sys.argv)>1 else None))
        overview(budget)
        budget.check_budget()
