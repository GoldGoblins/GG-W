"""Extend a GGS4 atlas without reordering its tree. Offline inputs in GAME.md."""
import argparse
import gzip
import struct
from pathlib import Path

import duckdb
import numpy as np

from build_distance_atlas import LY, PC, SPIRAL, QUASAR, MODEL

# Rebuild from a local snapshot. No queries or credentials in the game.
CF4_URL = 'https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?-source=J/ApJ/944/94/table2&-out.max=unlimited&-out=PGC,1PGC,DM,e_DM,RAJ2000,DEJ2000'
SDSS_SQL = """SELECT specObjID,STR(ra,13,8) AS ra,STR(dec,13,8) AS dec,z,zErr,class FROM SpecObj WHERE zWarning=0 AND zErr>0 AND z>0.01 AND zErr<0.01*z AND class IN ('GALAXY','QSO') AND ra>={i} AND ra<{j}"""
EUCLID_ADQL = """SELECT TOP 15000 g.object_id,m.right_ascension,m.declination,g.spe_z,g.spe_z_err,g.spe_z_rel,g.spe_z_prob,p.phz_median
FROM dr1.spectro_z_spe_galaxy_candidates_wide_survey AS g
JOIN dr1.mer_catalogue_wide_survey AS m ON m.object_id=g.object_id
JOIN dr1.phz_photo_z_wide AS p ON p.object_id=g.object_id
WHERE g.spe_rank=0 AND g.spe_z_rel>=0.80 AND g.spe_z_prob>=0.999
AND g.spe_z BETWEEN 0.9 AND 1.8 AND g.spe_z_err>0 AND g.spe_z_err<0.001
AND m.spurious_flag=0 AND ABS(g.spe_z-p.phz_median)<0.05"""

# 1=CF4, 2=DESI, 3=SDSS, 4=Euclid, 5=DESI stars. CF4 carries DM in mag,
# stars carry parallax and G magnitude, other extragalactic records z and zErr.
OBS = np.dtype([('id', '<u8'), ('ra', '<f8'), ('dec', '<f8'), ('val', '<f8'),
                ('err', '<f8'), ('source', 'u1'), ('qso', '?'), ('bp_rp','f4')])
LAT = 148
SHELLS = 130
ARCSEC = np.pi / 648000
Z = np.linspace(0, 7, 140001)
F = (299792.458/67.4 * 1e6*PC) / np.sqrt(.315*(1+Z)**3+.685)
D = np.r_[0., np.cumsum((F[1:]+F[:-1])*.5*(Z[1]-Z[0]))]


def distance(obs):
    # Invert luminosity distance for a distance modulus, consistent with
    # the comoving chart convention. Peculiar velocities remain unknown.
    v = obs['val']
    if np.all(obs['source'] == 1):
        return np.interp(10**(1+v/5)*PC, D*(1+Z), D)
    return np.interp(v, Z, D)


def rays(obs):
    a, b = np.radians(obs['ra']), np.radians(obs['dec'])
    return np.column_stack((np.cos(a)*np.cos(b), np.sin(a)*np.cos(b), np.sin(b)))


def read_table(db, sql, path, source):
    col = db.execute(sql, [str(path)]).fetchnumpy()
    rows = np.empty(len(col['id']), dtype=OBS)
    for k in col:
        if np.ma.is_masked(col[k]):
            raise ValueError(f'Missing {k} in {path.name}')
        rows[k] = col[k]
    rows['source'] = source
    if not (np.all(rows['id'] != 0) and np.all((rows['ra'] >= 0) & (rows['ra'] < 360))
            and np.all(abs(rows['dec']) <= 90) and np.all(rows['err'] > 0)
            and np.all(np.isfinite(rows['err'])) and np.all(rows['val'] > 0)
            and np.all(rows['val'] <= (45 if source == 1 else Z[-1]))):
        raise ValueError(f'Invalid observations in {path.name}')
    return rows


def load_cf(root):
    path = root/'cf.tsv'
    with path.open(encoding='utf8') as stream:
        for line in stream:
            if line.startswith('PGC\t1PGC\tDM\te_DM\tRAJ2000\tDEJ2000'):
                break
        obs = np.loadtxt(stream, delimiter='\t', skiprows=2)
    if len(obs) != 55877 or len(np.unique(obs[:, 0])) != len(obs) or not np.isfinite(obs).all():
        raise ValueError('Incomplete CF4')
    rows = np.zeros(len(obs), dtype=OBS)
    rows['id'], rows['val'], rows['err'], rows['ra'], rows['dec'] = obs[:, [0,2,3,4,5]].T
    rows['source'] = 1
    return rows


def index(r, arcsec):
    # A Cartesian bin on the unit sphere avoids the RA seam and polar singularity.
    # A query ball fits in two bins per dimension. Use actual chords for acceptance.
    step = 2*arcsec*ARCSEC
    factors = np.array([1, 1 << 19, 1 << 38], dtype='int64')
    def key(v, shift):
        return np.floor(v/step+shift).astype('int64') @ factors
    bins = key(r, 0)
    order = np.argsort(bins, kind='stable')
    bins = bins[order]

    def search(x):
        result = np.full(len(x), -1, dtype='int32')
        for start in range(0, len(x), 65536):
            points = x[start:start+65536]
            lo = key(points, -.5)
            for k in range(8):
                needle = lo + sum(factors[j] for j in range(3) if k & (1 << j))
                i = np.searchsorted(bins, needle)
                a = np.flatnonzero(bins[np.minimum(i,len(bins)-1)] == needle)
                while len(a):
                    b = order[i[a]]
                    delta = points[a]-r[b]
                    good = np.sum(delta**2, axis=1) <= (arcsec*ARCSEC)**2
                    p = a[good]+start
                    result[p] = np.where(result[p] == -1, b[good], -2)
                    i[a] += 1
                    a = a[i[a] < len(bins)]
                    a = a[bins[i[a]] == needle[a]]
        return result
    return search


def sample(rows, count):
    # Fixed integer mixer. Keep a reproducible sky-wide sample, not the
    # first rows in scan order or the objects with the smallest errors.
    if len(rows) <= count:
        return rows
    v = rows['id'] * np.uint64(0x9E3779B97F4A7C15)
    v = (v ^ (v >> 30)) * np.uint64(0xBF58476D1CE4E5B9)
    v = (v ^ (v >> 27)) * np.uint64(0x94D049BB133111EB)
    return rows[np.argpartition(v ^ (v >> 31), count)[:count]]


def desi_rows(root, db, keep_galaxies, keep_quasars, keep_stars):
    """Count every useful target once, retaining precise coordinates for a subset."""
    files = sorted(root.glob('pixel*.parquet'))
    if len(files)!=75:
        raise ValueError('Run import_desi_dr1.py first')
    expected = np.array([[13049402,1553713,4056689],[83961,3624,53888],[1046508,88505,478833]])
    stats = np.zeros_like(expected)
    counts = np.zeros((SHELLS, LAT, 2*LAT), dtype=np.int64)
    g = q = stars = np.empty(0,dtype=OBS)
    for path in files:
        cols = db.execute("""SELECT id,ra,dec,val,err,kind,plx,colour,mag,quality,
                CASE WHEN survey='main' THEN 0 WHEN survey='special' THEN 1 ELSE 2 END AS phase
                FROM read_parquet(?)""",[str(path)]).fetchnumpy()
        if any(np.ma.is_masked(cols[k]) for k in ('id','ra','dec','kind','val','phase')):
            raise ValueError('Missing DESI data')
        a,b,v,kind,plx = [cols[k] for k in ('ra','dec','val','kind','plx')]
        if not (np.all((a>=0)&(a<360)&(abs(b)<=90)) and np.isfinite(v).all()
                and np.isin(kind,[6,9,1]).all() and (cols['id']>0).all()):
            raise ValueError('Bad DESI coordinates')
        for j,k in enumerate((6,9,1)):
            stats[:,j] += np.bincount(cols['phase'][kind==k],minlength=3)
        layer = shells(kind,v,plx)
        np.add.at(counts, (layer,*skycell(a,b)),1)
        good = (v>.01)&(v<7)&(cols['err']>0)&(cols['err']<.01*v)&(cols['quality']>=40)
        def select(prev,mask,size,star=False):
            rows = np.zeros(mask.sum(),dtype=OBS)
            for key in ('id','ra','dec','val','err'):
                rows[key]=cols[key][mask]
            rows['qso']=kind[mask]==9
            rows['source']=5 if star else 2
            if star:
                rows['val']=plx[mask]
                rows['err']=cols['mag'][mask]
                rows['bp_rp']=cols['colour'][mask]
            return sample(np.concatenate((prev,rows)),size)
        g=select(g,good&(kind==6),keep_galaxies)
        q=select(q,good&(kind==9),keep_quasars)
        # Parallax here lacks its uncertainty. Even this cut is not a
        # distance-quality guarantee. Avoid the immediate solar neighbourhood.
        ok=(kind==1)&(plx>=1)&(plx<10)&(cols['mag']>5)&(cols['mag']<19)
        stars=select(stars,ok&(cols['colour']>-.4)&(cols['colour']<4),keep_stars,True)
    print('DR1 counts',stats.tolist(), 'binned',int(counts.sum()),flush=True)
    ids=db.execute("SELECT id FROM read_parquet(?)",[[str(p) for p in files]]).fetchnumpy()['id']
    ids.sort()
    if np.any(ids[1:]==ids[:-1]):
        raise ValueError('DESI duplicate primary')
    if not np.array_equal(stats,expected) or counts.sum()!=expected.sum():
        raise ValueError('DESI DR1 counts disagree with the release')
    return np.concatenate((g,q)),stars,counts


def skycell(ra,dec):
    return np.minimum(LAT-1,((dec+90)*LAT/180).astype(int)),(ra*LAT/180).astype(int)


def shells(kind,z,plx):
    # Ranges in light years. The last two layers preserve direction and
    # class separately when radial distances cannot be used.
    r=np.interp(z,Z,D)
    galaxy=np.where(z>.001,np.minimum(63,(r/2.5e8).astype(int)),128)
    qso=64+np.minimum(47,(r/(32e9/48)).astype(int))
    stars=112+np.minimum(15,(PC/np.maximum(np.nan_to_num(plx),.2)/1.04).astype(int))
    return np.where(kind==1,np.where((plx>=.2)&(plx<32),stars,129),
                    np.where(kind==6,galaxy,qso))


def encode_cells(counts,obs):
    direct=obs[np.isin(obs['source'],[2,5])]
    kinds=np.where(direct['source']==5,1,np.where(direct['qso'],9,6))
    np.add.at(counts,(shells(kinds,direct['val'],direct['val']),*skycell(direct['ra'],direct['dec'])),-1)
    if counts.min()<0 or counts.max()>65535 or counts.sum()+len(direct)!=20415123:
        raise ValueError('DR1 partition')
    # 4 x 4 angular tiles, one radial shell per tile. Byte planes are
    # split for gzip. The JS runtime materialises only nearby tiles.
    ordered=counts.reshape(SHELLS,LAT//4,4,LAT//2,4).transpose(0,1,3,2,4)
    print('DR1 direct, cell members, max tile',len(direct),counts.sum(),ordered.sum(axis=(3,4)).max(),flush=True)
    return struct.pack('<II',LAT,SHELLS)+ordered.astype('u1').tobytes()+(ordered>>8).astype('u1').tobytes()


def read_base(path):
    data = gzip.decompress(path.read_bytes())
    version,count,size = struct.unpack_from('<4sII', data)
    if version in (b'GGS5',b'GGS6'):
        # Remove only the previous extension so the same command can rebuild it.
        old,m = struct.unpack_from('<II', data, 12)
        start = 20+28*count+20*m
        if version==b'GGS6':
            lat,depth=struct.unpack_from('<II',data,start)
            start+=8+4*lat*lat*depth
        else:
            start+=112**3
        data = (struct.pack('<4sII', b'GGS4', old, size) + data[20:20+28*old] + data[start:-4]
                + struct.pack('<I', struct.unpack_from('<I', data, len(data)-4)[0]-start+12+28*old))
        version,count = b'GGS4',old
    if version != b'GGS4' or count != 401979:
        raise ValueError('Expected desktop 183 distance atlas')
    return data, count


def agree(a, b):
    # Only flag corroboration when both direction and depth agree. Do not
    # average redshifts, assume independent errors, or sharpen the sky position.
    z1, z2 = a['val'], b['val']
    window = np.minimum(.002*(1+z1), .0003*(1+z1)+3*np.hypot(a['err'], b['err']))
    return (a['qso'] == b['qso']) & (abs(z1-z2) <= window)



def extend_links(root,db,prim,other,target):
    # Compare every usable extragalactic DR1 direction to the retained
    # non-DESI sample, including targets outside the direct DESI cut.
    candidates=np.flatnonzero(np.isin(prim['source'],[1,3,4]))
    ref=prim[candidates]
    search=index(rays(ref),1.5)
    extra=[]
    for path in sorted(root.glob('pixel*.parquet')):
        rows=read_table(db,"""SELECT id,ra,dec,val,err,kind=9 AS qso FROM read_parquet(?)
            WHERE kind IN (6,9) AND val>.001 AND val<7 AND err>0 AND err<.01*val""",path,2)
        hit=search(rays(rows))
        found=np.flatnonzero(hit>=0)
        a,b=ref[hit[found]],rows[found]
        same=agree(a,b)
        local=a['source']==1
        width=np.clip(a['err'][local]*.46*2,.08,.35)
        same[local]=(~b['qso'][local])&(abs(distance(b[local])/distance(a[local])-1)<width)
        extra.append((candidates[hit[found[same]]],b[same]))
    dest=np.concatenate([i for i,_ in extra])
    obs=np.concatenate([r for _,r in extra])
    occupied=target[other['source']==2]
    single=(np.bincount(dest)[dest]==1)&~np.isin(dest,occupied)
    single &= ~np.isin(obs['id'],np.r_[prim['id'][prim['source']==2],other['id'][other['source']==2]])
    print('additional links',single.sum(),flush=True)
    return np.concatenate((other,obs[single])),np.concatenate((target,dest[single]))


def build(root, old, count, db):
    table = np.frombuffer(old, '<u4', count*7, 12).reshape(count, 7)
    known = np.flatnonzero(np.isin(table[:,5] & 255, [6,9,22,24]))
    xyz = table.view('<f4')[known,:3].astype(float)
    lengths = np.linalg.norm(xyz, axis=1)
    original = index(xyz/lengths[:,None], 4)
    quasar = np.isin(table[known,5]&255, [9,24])
    cf = load_cf(root)
    euclid = read_table(db, """
        SELECT object_id::BIGINT AS id, right_ascension AS ra, declination AS dec,
               spe_z AS val, spe_z_err AS err, false AS qso
        FROM read_csv_auto(?) WHERE spe_z_rel>=0.8 AND spe_z_prob>=0.999
        AND spe_z BETWEEN 0.9 AND 1.8 AND spe_z_err>0 AND spe_z_err<0.001
        AND abs(phz_median-spe_z)<0.05""", root/'eu3.csv', 4)
    if len(euclid) != 15000:
        raise ValueError('Incomplete Euclid cut')
    dr, stars, counts = desi_rows(root,db,126000,18000,7000)
    companions = []
    # Exclude old matches and ambiguous lines of sight from the candidate
    # list. Avoid silently moving an existing named object or assigning it
    # a new shape. Never infer identity from sky separation alone.
    def distinct(rows):
        hit = original(rays(rows))
        i = np.maximum(0,hit)
        near = abs(lengths[i]/distance(rows)-1)<.25
        duplicate = (hit>=0) & near & (quasar[i]==rows['qso'])
        return rows[(hit!=-2) & ~duplicate]

    def match(rows, search):
        found = search(rays(rows))
        a = np.flatnonzero(found>=0)
        b = found[a]
        first, second = prim[b],rows[a]
        same = agree(first,second)
        local = first['source']==1
        if local.any():
            d = distance(first[local])
            width = np.clip(first['err'][local]*.46*2, .08, .35)
            same[local] = (~second['qso'][local]) & (abs(distance(second[local])/d-1)<width)
        # Do not advertise one-to-many or inconsistent associations as verified.
        if len(a):
            companions.append((b[same],second[same]))
        return rows[found==-1]

    # These extended galaxies have different reported centres and already
    # exist in the base tree. Route their CF4 aliases to LMC, SMC, M31, M33 and Cen A.
    prim = distinct(cf[(cf['err']<=.6)&~np.isin(cf['id'],[17223,3085,2557,5818,46957])])
    dr = distinct(dr)
    dr = match(dr,index(rays(prim), 3))
    prim = np.concatenate((prim,dr))
    eu = match(distinct(euclid),index(rays(prim), 1.5))
    prim = np.concatenate((prim,eu))
    cross = index(rays(prim), 1.5)
    sdss, total = [], 0
    for i in range(0,360,15):
        rows = read_table(db, """SELECT sid AS id, ra, dec, z AS val, err, cls='QSO' AS qso
FROM read_csv(?, auto_detect=false,header=false,skip=2,delim=',',parallel=false,
    columns={'sid':'UBIGINT','ra':'DOUBLE','dec':'DOUBLE','z':'DOUBLE','err':'DOUBLE','cls':'VARCHAR'})
WHERE cls IN ('QSO','GALAXY') AND z>0.01 AND z<6 AND err>0 AND err<0.01*z""", root/f'sdss{i:03}-{i+15:03}.csv.gz', 3)
        if not len(rows) or np.any((rows['ra']<i)|(rows['ra']>=i+15)):
            raise ValueError(f'Bad SDSS sector {i}')
        total += len(rows)
        rest = match(rows,cross)
        sdss.append(sample(rest,47000))
    if total != 3372089:
        raise ValueError('Unexpected SDSS selection')
    print('SDSS quality cut',total,flush=True)
    new = distinct(sample(np.concatenate(sdss),47000))
    prim = np.concatenate((prim,new,stars))
    other = np.concatenate([r for _,r in companions])
    target = np.concatenate([i for i,_ in companions])
    # Each catalogue can support a given source at most once.
    pair = target*5+other['source']
    one = np.bincount(pair)[pair]==1
    print('candidate links, excluding ambiguous',len(other),one.sum())
    print('primary by source',np.bincount(prim['source']), 'secondary',np.bincount(other['source'][one]))
    print('total',len(prim),'qso',prim['qso'].sum(),flush=True)
    other,target=extend_links(root,db,prim,other[one],target[one])
    return prim, other, target, encode_cells(counts,np.concatenate((prim,other)))


def pack(old, count, prim, other, target, grid):
    positions = rays(prim)
    for code in (1,2,3,4):
        select = prim['source']==code
        positions[select] *= distance(prim[select])[:,None]
    star = prim['source']==5
    positions[star] *= (1000*PC/prim['val'][star])[:,None]
    positions = positions.astype('<f4')
    order = np.arange(len(prim))
    def tree(lo, hi, axis):
        if hi-lo<2:
            return
        mid = (lo+hi)//2
        ids = order[lo:hi]
        ids[:] = ids[np.argsort(positions[ids,axis],kind='stable')]
        tree(lo,mid,(axis+1)%3)
        tree(mid+1,hi,(axis+1)%3)
    tree(0,len(prim),0)
    # A nominal 40 kly bound covers all new galaxies. No size is
    # inferred from a redshift. Quasars keep the baseline nucleus radius.
    records = np.zeros((len(order),7),dtype='<f4')
    records[:,:3] = positions[order]
    records[:,3] = np.where(prim['qso'][order], 2953.34e8, 40000*LY)
    # Keep nominal nearby dwarf fields from swallowing a neighbour's
    # stellar population. Only a visual cap, not a measured radius.
    local = prim['source'][order]==1
    records[local,3]=np.minimum(records[local,3],.004*LY*np.linalg.norm(records[local,:3],axis=1))
    records[:,4] = 40001
    records.view('<u4')[:,5] = MODEL*256+np.where(prim['qso'][order],QUASAR,SPIRAL)
    # Rough colour temperature from BP-RP and G as a bolometric proxy.
    # This is visual photometry, not a spectroscopic radius measurement.
    mask=star[order]
    sample=prim[order[mask]]
    temp=np.clip(8500/(1+.53*sample['bp_rp']),2300,16000)
    M=sample['err']+5*np.log10(sample['val'])-10
    records[mask,3]=695700000*np.clip(10**(.2*(4.67-M))*(5772/temp)**2,.08,300)
    records.view('<u4')[mask,5]=1+MODEL*256+(np.rint(temp).astype('<u4')<<16)
    # Numeric lookup columns. Sort by survey then raw 64-bit identifier.
    obs = np.concatenate((prim,other))
    idx = np.lexsort((obs['id'],obs['source']))
    obs = obs[idx]
    if np.any((np.diff(obs['source'])==0) & (np.diff(obs['id'])==0)):
        raise ValueError('Duplicate source identifier')
    reverse = np.argsort(order)
    key = np.concatenate((reverse,reverse[target]))[idx].astype('<u4')
    key |= obs['source'].astype('<u4')<<24
    key |= (idx>=len(prim)).astype('<u4')<<31
    low = obs['id'].astype('<u4')
    high = (obs['id']>>32).astype('<u4')
    # Successive differences modulo 2**32, by byte plane. Preserves
    # every identifier bit, including the signed Euclid high word.
    def delta(col):
        return np.diff(col,prepend=np.uint32(0)).view('u1').reshape(-1,4).T
    extra = b''.join(col.tobytes() for col in
                     [key,delta(low),delta(high),obs['val'].astype('<f4'),obs['err'].astype('<f4')])+grid
    original_end = 12+28*count
    offset = 8+records.nbytes+len(extra)
    head = struct.pack('<4sIIII',b'GGS6',count+len(order),struct.unpack_from('<I',old,8)[0],count,len(obs))
    footer = struct.pack('<I',struct.unpack_from('<I',old,len(old)-4)[0]+offset)
    return gzip.compress(head+old[12:original_end]+records.tobytes()+extra+old[original_end:-4]+footer,
                         compresslevel=9,mtime=0)


def dr1_rank(root, atlas, targetid, db):
    """Trace an input row to its DR1 address without shipping a second catalogue.

    Within a cell, sort unretained targets by numeric TARGETID. The game
    stores only cell populations, so this audit needs the imported inputs.
    """
    data=gzip.decompress(atlas.read_bytes())
    version,n,_,_,m=struct.unpack_from('<4sIIII',data)
    if version!=b'GGS6':
        raise ValueError('Expected GGS6')
    offset=20+28*n
    flags=np.frombuffer(data,'<u4',m,offset)
    mask=np.isin((flags>>24)&127,[2,5])
    def word(column):
        b=np.frombuffer(data,'u1',4*m,offset+4*m*column).reshape(4,m)
        diff=b.T.copy().view('<u4').ravel()
        return np.cumsum(diff,dtype='<u4')[mask].astype('uint64')
    direct=word(1)+(word(2)<<32)
    found=np.flatnonzero(direct==targetid)
    if len(found):
        return int(found[0])+1
    offset+=20*m
    lat,depth=struct.unpack_from('<II',data,offset)
    if (lat,depth)!=(LAT,SHELLS):
        raise ValueError('Different DR1 cell geometry')
    paths=[str(p) for p in sorted(root.glob('pixel*.parquet'))]
    if len(paths)!=75:
        raise ValueError('Need all imported DR1 columns')
    row=db.execute('SELECT ra,dec,kind,val,plx FROM read_parquet(?) WHERE id=?',[paths,targetid]).fetchone()
    if not row:
        raise ValueError('Not a DR1 useful target')
    ra,dec,kind,z,plx=row
    y,x=skycell(np.array([ra]),np.array([dec]))
    y,x=int(y[0]),int(x[0])
    shell=int(shells(np.array([kind]),np.array([z]),np.array([plx]))[0])
    tile=(shell*(LAT//4)+y//4)*(LAT//2)+x//4
    cell=16*tile+4*(y%4)+x%4
    planes=np.frombuffer(data,'u1',4*LAT*LAT*SHELLS,offset+8).reshape(2,-1)
    count=int(planes[0,cell])+256*int(planes[1,cell])
    start=len(direct)+int(planes[0,:cell].sum())+256*int(planes[1,:cell].sum())
    step=180/LAT
    rows=db.execute("""SELECT id,ra,dec,kind,val,plx FROM read_parquet(?) WHERE kind=?
        AND ra BETWEEN ? AND ? AND dec BETWEEN ? AND ?""",
        [paths,kind,x*step-1e-8,(x+1)*step+1e-8,y*step-90-1e-8,(y+1)*step-90+1e-8]).fetchnumpy()
    yy,xx=skycell(rows['ra'],rows['dec'])
    ss=shells(rows['kind'],rows['val'],rows['plx'])
    # A mixed int64/uint64 comparison can coerce TARGETIDs to float64.
    ids=rows['id'][(ss==shell)&(yy==y)&(xx==x)].astype('uint64')
    ids=ids[~np.isin(ids,direct)]
    if len(ids)!=count or not np.any(ids==targetid):
        raise ValueError('Cell membership does not agree with the atlas')
    return start+1+int(np.count_nonzero(ids<targetid))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs',type=Path)
    parser.add_argument('base',type=Path)
    parser.add_argument('output',type=Path,nargs='?')
    parser.add_argument('--targetid',type=int)
    args = parser.parse_args()
    if args.targetid is not None:
        with duckdb.connect(config={'threads':2,'memory_limit':'300MB','max_temp_directory_size':'0B'}) as db:
            print('@DR1',dr1_rank(args.inputs,args.base,args.targetid,db))
        raise SystemExit(0)
    if args.output is None:
        parser.error('specify an output file or --targetid')
    base, count = read_base(args.base)
    with duckdb.connect(config={'threads':2,'memory_limit':'300MB','max_temp_directory_size':'0B'}) as db:
        parts = build(args.inputs, base, count, db)
    result = pack(base, count, *parts)
    print('packed bytes',len(result),flush=True)
    if len(result)>32*2**20:
        raise ValueError('Compressed atlas exceeds 32 MiB')
    args.output.write_bytes(result)
