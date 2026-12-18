"""Compile local catalogue snapshots into the Logiklabb distance atlas.

No runtime network calls. See docs/LOGIKLABB-176.md for input filenames,
provenance, units, limits and redistribution terms.
"""
import argparse
import csv
from datetime import date, timedelta
import gzip
import json
from math import cos, sin, radians, sqrt, tan, isfinite
from pathlib import Path
import re
import struct
from collections import Counter

LY = 9460730472580800
PC = 3.261563777
SOL = 695700000
# Values are stable shader / catalogue IDs.
STAR, SPIRAL, EMISSION, BLACK_HOLE, QUASAR = 1, 6, 7, 8, 9
PLANETARY, SNR, OPEN, GLOBULAR, CLUSTER, PULSAR, MAGNETAR = range(10, 17)
NOVA, SUPERNOVA, HYPERNOVA, KILONOVA, GRB, ELLIPTICAL, REFLECTION, AGN = range(17, 25)
# Size method: angular extent, published radius, photometry, illustrative, 2GM/c².
ANGLE, RADIUS, PHOTOMETRY, MODEL, HORIZON = range(5)


def table(root, name):
    with gzip.open(root / f'heasarc_{name}.tdat.gz', 'rt', encoding='utf8', errors='replace') as f:
        for line in f:
            if line.startswith('line[1]'):
                keys = line.split('=')[1].split()
            if line.startswith('<DATA>'):
                break
        for line in f:
            if line.startswith('<'):
                break
            yield dict(zip(keys, line.rstrip('\n').split('|')))


def key(s):
    return re.sub(r'\s+', '', s.lower())


def ngc(s):
    return re.sub(r'^(NGC|IC|M)0+(?=\d)', r'\1', s)


def number(s):
    try:
        x = float(s)
        return x if isfinite(x) else 0
    except (TypeError, ValueError):
        return 0


def coords(ra, dec):
    def sex(s):
        a, b, c = map(float, s.split(':'))
        return (-1 if s.startswith('-') else 1) * (abs(a) + b/60 + c/3600)
    return 15*sex(ra), sex(dec)


def comoving(z):
    if not 0 < z < 12:
        return 0
    step = z / 64
    return (299792.458/67.4 * 1e6*PC*step *
            sum(1/sqrt(.315*(1+(i+.5)*step)**3+.685) for i in range(64)))


def angular(d, arcminutes, z=0):
    return d/(1+z) * tan(radians(arcminutes/120)) * LY


def register_observations(root, lookup):
    # A name alone is ambiguous. Require an agreement in pointing as well.
    import duckdb
    logs = {}
    def record(target, ra, dec, when, instrument):
        if not target or not when:
            return
        k = key(target)
        match = re.fullmatch(r'(ngc|ic|m|messier|hd|hip)[-_]?0*(\d+)', k)
        if match:
            k = match[1].replace('messier', 'm') + match[2]
        row = lookup.get(k)
        if not row:
            return
        a, b = row['ra'], row['dec']
        if abs(b-dec) > .3 or abs((a-ra+180)%360-180)*cos(radians(b)) > .3:
            return
        pair = (row['name'], instrument)
        if pair not in logs or when < logs[pair]:
            logs[pair] = when
    for r in table(root, 'hstaec'):
        mjd = number(r['observation_date'])
        if 47000 < mjd < 62000 and number(r['exposure_time']) > 0 and r['ra'] and r['dec']:
            record(r['name'], float(r['ra']), float(r['dec']),
                   str(date(1858, 11, 17)+timedelta(days=int(mjd))), 'HST')
    with duckdb.connect(config={'threads': 2}) as db:
        rows = db.execute("""
            select target_name, round(target_ra, 3), round(target_dec, 3),
                   min(substr(observation_start_date,1,10))
            from read_parquet(?) where intent='science' and not target_moving
            and target_ra is not null and target_dec is not null and total_exposure_sec>0
            group by 1,2,3
        """, [str(root/'jwst_observations.parquet')]).fetchall()
        for row in rows:
            record(*row, 'JWST')
    for (name, instrument), when in logs.items():
        lookup[key(name)]['info'] += f' · {instrument} {when}'
    print('Observation matches', Counter(k[1] for k in logs))


def roman_profile(frame):
    """Unresolved WFI surface brightness. Keep dark lanes and blank margins."""
    from PIL import Image, ImageFilter
    import numpy as np
    with Image.open(frame) as im:
        if im.size != (1808, 2000):
            raise ValueError('Roman registration is for the 1808 x 2000 NASA preview')
        rgb = np.asarray(im.convert('RGB').filter(ImageFilter.MedianFilter(3)).resize((384, 320)))
    return np.dstack((rgb, np.full(rgb.shape[:2], 255, dtype='uint8')))


def fits_table(buf):
    # Only the first BINTABLE of the two pinned releases below is supported.
    start = buf.index(b'XTENSION')
    cards = {}
    for i in range(start, len(buf), 80):
        key = buf[i:i+8].strip()
        if key == b'END':
            return cards, (i // 2880 + 1) * 2880
        cards[key] = buf[i+10:i+80].split(b'/')[0].strip(b" '")
    raise ValueError('Missing FITS END')


def spectral_maps(wham, fermi):
    """Galactic longitude increases right, south at row zero, texel centres."""
    import numpy as np
    cards, offset = fits_table(wham)
    if [cards[k] for k in (b'NSIDE', b'ORDERING', b'COORDSYS', b'TFORM1')] != [b'256', b'NESTED', b'G', b'1024E']:
        raise ValueError('Expected WHAM DR1 Galactic NESTED 256')
    values = np.frombuffer(wham, '>f4', 12*256**2, offset)
    y, x = np.mgrid[:256,:512]
    tt = (x+.5)/128
    z = np.sin(np.pi*((y+.5)/256-.5))
    # HEALPix ang2pix NESTED, equatorial belt and polar caps.
    jp = np.floor(256*(.5+tt-.75*z)).astype(int)
    jm = np.floor(256*(.5+tt+.75*z)).astype(int)
    a, b = jp//256, jm//256
    face = np.where(a==b,a|4,np.where(a<b,a,b+8))
    pole = abs(z)>2/3
    scale = 256*np.sqrt(3*(1-abs(z)))
    sec = np.floor(tt).astype(int)
    u = np.minimum(255,((tt-sec)*scale).astype(int))
    v = np.minimum(255,((1-tt+sec)*scale).astype(int))
    face = np.where(pole,sec+np.where(z>0,0,8),face)
    ix = np.where(pole,np.where(z>0,255-v,u),jm%256)
    iy = np.where(pole,np.where(z>0,255-u,v),255-jp%256)
    index = face*65536
    for bit in range(8):
        index += ((ix>>bit & 1)+2*(iy>>bit & 1)) << (2*bit)
    intensity = values[index]
    alpha = np.where(np.isfinite(intensity) & (intensity > -1e20),
                     1+254*np.log1p(np.clip(intensity,0,200))/np.log(201),0)

    cards, offset = fits_table(fermi)
    if [cards[k] for k in (b'NAXIS1', b'NAXIS2', b'TTYPE4', b'TTYPE5', b'TTYPE16')] != [b'928', b'7224', b'GLON', b'GLAT', b'Flux1000']:
        raise ValueError('Expected Fermi FL16Y v41')
    def column(start):
        return np.ndarray((7224,), '>f4', buffer=fermi, offset=offset+start, strides=(928,))
    lon, lat, flux = column(27), column(31), column(87)
    if not (np.isfinite(lon+lat+flux).all() and (abs(lat)<=90).all() and (flux>=0).all()):
        raise ValueError('Invalid Fermi coordinate or flux')
    # Flux-weighted density for orientation only. A 0.6 degree kernel
    # smooths the catalogue markers. This is not a diffuse photon map.
    gamma = np.zeros_like(z)
    for l, b, f in zip(lon,lat,flux):
        x0, y0 = l*512/360-.5, (b+90)*256/180-.5
        ys = np.arange(max(0,int(y0)-3),min(256,int(y0)+5))
        c = max(.01,cos(radians(b)))
        r = min(255,int(3/c)+1)
        xs = np.arange(int(x0)-r,int(x0)+r+1)
        dist = ((xs-x0)*c)**2 + (ys[:,None]-y0)**2
        gamma[ys[:,None],xs%512] += np.log1p(f*1e11)*np.exp(-.69*dist)
    print('WHAM and LAT',np.percentile(alpha,[0,50,99]),np.percentile(flux,[0,50,99]))
    return np.rint([alpha,255*(1-np.exp(-gamma*.34))]).astype('uint8').tobytes()


def light_profiles(path):
    """Sample diffuse radiance from the supplied views, excluding browser UI."""
    import numpy as np
    from PIL import Image, ImageFilter
    # Field rectangles in the supplied reference set. The game retains
    # only the blurred gas colours, never the surrounding desktop.
    fields = [(32,0,992,792),(64,240,1198,770),(184,68,980,873),(78,53,835,808),
              (146,194,1111,923),(311,166,1250,953),(611,337,1112,781),
              (190,42,764,580),(0,0,324,345),(253,38,507,292),(0,363,281,640),
              (42,62,280,254),(114,66,720,848),(186,115,834,904),
              None,(0,0,323,312),
              (108,70,1118,430),(440,60,801,508),(569,61,757,496),(357,72,1071,567),
              (650,85,1101,526),(351,25,863,390),(432,66,830,439),(431,90,918,444),
              (330,71,875,440),(341,60,899,435),(272,47,930,423),(267,72,1059,444),
              (480,113,975,480),(275,43,921,411),(287,59,958,427),(303,81,995,456),
              (460,160,784,353),(303,74,982,443),(558,109,847,394),(458,109,813,463),
              (405,61,845,437),(168,55,1100,417),(421,61,934,435),(350,91,985,464),
              (224,95,705,448),(714,94,1163,509),(437,52,1113,426),(209,34,1049,408),
              (434,79,929,451),(415,84,901,455),(464,30,943,397),(454,30,933,402)]
    atlas = np.zeros((3840,1536,4),dtype=np.uint8)
    for i,box in enumerate(fields):
        if box is None:
            atlas[960:1280,768:1152] = roman_profile(path/'roman.jpg')
            continue
        with Image.open(path/f'{i}.png') as frame:
            assert frame.width>=box[2] and frame.height>=box[3]
            field = frame.crop(box).convert('RGB')
        # Suppress saturated foreground cores before estimating the gas.
        light = np.asarray(field.filter(ImageFilter.MedianFilter(5)).resize((384,320)),dtype=float)
        y,x = np.mgrid[:320,:384]
        fade = np.clip(np.minimum.reduce((x,383-x,y,319-y))/22,0,1)
        rgb = np.clip((light-[10,11,13])/240,0,1)
        layer = atlas[(i//4)*320:(i//4+1)*320,(i%4)*384:(i%4+1)*384]
        layer[:,:,:3] = np.rint(255*rgb*fade[:,:,None]).astype('uint8')
        layer[:,:,3] = np.rint(255*fade).astype('uint8')
    return atlas.tobytes()+additional_profiles([path/f'{i}.png' for i in range(48,52)])


def compile_atlas(root, output, plate):
    rows, aliases, legacy = [], {}, {}
    def add(name, ra, dec, d, radius, kind, method, info, names=(), value=0):
        name = name.strip()
        if not name or not str(ra) or not str(dec) or not d or not radius:
            return
        ra, dec = float(ra), float(dec)
        if not (0 <= ra <= 360 and -90 <= dec <= 90 and 0 < d < 46.5e9 and 0 < radius < d*LY):
            return
        if key(name) in aliases:
            return
        clean = [name]
        row = dict(name=name, ra=ra, dec=dec, d=d, radius=radius, kind=kind, method=method,
                   info=info, names=clean, value=value)
        rows.append(row)
        aliases[key(name)] = row
        for a in names:
            if a and a.strip() and key(a) not in aliases:
                aliases[key(a)] = row
                clean.append(a.strip())

    # Keep every existing bright/nearby HYG identity and its original J2000
    # position. Attach proper names and HIP/HD numbers to the old point.
    previous = []
    bright, prior = 0, None
    with (root/'hygdata_v41.csv').open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            d = float(r['dist'])
            if not 0 < d < 100000:
                continue
            names = [s for s in (r['proper'], 'HIP '+r['hip'] if r['hip'] else '',
                                 'HD '+r['hd'] if r['hd'] else '', 'HYG '+r['id']) if s]
            previous.append((15*float(r['ra']),float(r['dec']),d))
            if d <= 10 or float(r['mag']) <= 6.25:
                xyz = struct.pack('<3f', *[float(r[k]) for k in 'xyz'])
                for s in names:
                    legacy[key(s)] = bright - int(xyz == prior)
                bright += 1
                prior = xyz
                continue
            m = number(r['absmag'])
            b = .92*max(-.4, min(2, number(r['ci'] or '.6')))
            temp = 4600*(1/(b+1.7)+1/(b+.62))
            radius = SOL*10**(.2*(4.83-m))*(5772/temp)**2
            add(names[0], 15*float(r['ra']), r['dec'], d*PC, radius, STAR, PHOTOMETRY,
                'HYG '+r['spect'], names[1:], round(temp))
    assert bright == 6805

    # Resolve published host IDs before adding a star. Keep orbits in local
    # metre coordinates instead of converting them to float32 parsecs.
    systems = {}
    seen = set()
    with (root/'exo.csv').open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            host = r['hostname']
            ids = [key(v) for v in [r['hip_name'],r['hd_name'],host] if v]
            a, radius = number(r['pl_orbsmax']), number(r['pl_rade'])
            d, star = number(r['sy_dist']), number(r['st_rad'])
            if not (a > 0 and radius > 0 and d > 0 and star > 0 and r['ra'] and r['dec']):
                continue
            if a*149597870700 <= star*SOL+radius*6371000:
                continue
            k = next((s for s in ids if s in legacy or s in aliases),None)
            if k in legacy:
                tag = '#'+str(legacy[k])
                legacy[key(host)] = legacy[k]
            else:
                if k is None:
                    previous.append((float(r['ra']),float(r['dec']),d))
                    add(host,r['ra'],r['dec'],d*PC,star*SOL,STAR,RADIUS,'NASA · värdstjärna',
                        [r['hip_name'],r['hd_name']],round(number(r['st_teff']) or 5400))
                    k = key(host)
                if k not in aliases or aliases[k]['kind'] != STAR:
                    continue
                parent = aliases[k]
                if key(host) not in aliases:
                    aliases[key(host)]=parent
                    parent['names'].append(host)
                parent.update(radius=star*SOL, method=RADIUS)
                tag=parent['name']
            if r['pl_name'] not in seen:
                systems.setdefault(tag,[]).append([r['pl_name'],a,radius,
                    number(r['pl_orbincl'] or '60'),number(r['pl_orbper']),r['disc_year']])
                seen.add(r['pl_name'])
    print('Planets',len(seen),'systems',len(systems))

    # Bright Gaia sources from the fields in the observing list. Avoid
    # painting the same star twice (J2000 vs J2016 is not a strict match).
    def cell(a,b):
        return int(a*180),int((b+90)*180)
    from collections import defaultdict
    bins=defaultdict(list)
    for a,b,d in previous:
        bins[cell(a,b)].append((a,b,d))
    count=0
    with (root/'gaia2.csv').open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            a,b=float(r['ra']),float(r['dec'])
            if number(r['parallax'])<=0:
                continue
            d=1000/float(r['parallax'])
            u,v=cell(a,b)
            if any(((a-x)*cos(radians(b)))**2+(b-y)**2 < (5/3600)**2 and abs(dist-d)<.35*d
                   for i in range(u-1,u+2) for j in range(v-1,v+2) for x,y,dist in bins[i,j]):
                continue
            temp=number(r['teff_gspphot']) or 7000/(.73+.52*max(-.4,number(r['bp_rp'])))
            from math import log10
            absolute=number(r['phot_g_mean_mag'])+5-5*log10(d)
            radius=SOL*10**(.2*(4.67-absolute))*(5772/temp)**2
            add('Gaia DR3 '+r['source_id'],a,b,d*PC,radius,STAR,PHOTOMETRY,
                'Gaia DR3 · G='+r['phot_g_mean_mag']+' · 1/π',[],round(temp))
            count+=1
    print('Gaia',count)
    # Rounded literature distances in ly for nearby galaxies where peculiar
    # velocity makes z unreliable, plus selected nearby nebulae.
    messier = {32:2.49,49:56,51:31,58:62,59:60,60:54,61:52,63:29,64:17,65:35,66:35,
               74:32,77:47,81:12,82:12,83:15,84:60,85:60,86:52,87:55,88:47,89:50,
               90:60,91:63,94:16,95:33,96:35,98:44,99:42,100:55,101:21,104:28,105:32,
               106:24,108:45,109:67,110:2.69}
    distances = {'NGC'+str(k):v for k,v in {
        650:2500,1982:1350,2068:1600,3587:2030,6514:9000,6523:4100,6611:6500,6618:5500,
        6720:2000,6853:1360,7293:650,6543:3300,6302:3400,3372:7500,3324:7600,3132:2500,
        7000:2600,6960:2400,6992:2400,2070:161000,2024:1350,1499:1000,2244:5200,
        1977:1500,602:200000,346:200000,4993:130e6,5128:12e6,5866:44e6,
        5195:31e6,2207:130e6,4038:45e6,4039:45e6,253:11.4e6,891:30e6,1365:56e6,
        6822:1.6e6,1566:60e6,1300:61e6,2392:5000,6888:5000,7635:7100,281:9500
    }.items()}
    distances.update(NGC3239=25e6,NGC7129=3300,IC348=1000,NGC2237=5200, NGC2239=5200, NGC6357=5500, IC486=380e6, IC63=550, NGC1999=1350, NGC4676A=300e6, NGC4676B=300e6, NGC1316=65e6, Mel022=444, IC2163=130e6, IC434=1375, IC1805=7500, IC1848=6500, IC5070=2600, IC4715=10000,
                     IC443=5000, IC405=1500, IC1396=2400, IC2118=900, IC2602=485)
    groups = {}
    for r in table(root, 'mwsc'):
        d = number(r['distance'])*PC
        groups[r['name'].replace(' ','')] = (d, 120*number(r['cluster_radius']),
                                              GLOBULAR if r['broad_type']=='g' else OPEN, 'MWSC')
    for r in table(root, 'globclust'):
        d = number(r['helio_distance'])*1000*PC
        groups[r['name'].replace(' ','')] = (d, 2*number(r['half_light_radius']), GLOBULAR, 'Harris · halvljusradie')
    pn = {}
    for r in table(root, 'plnebulae'):
        ds = sorted(number(r.get('distance_'+str(i))) for i in range(1, 5))
        ds = [x for x in ds if x>0]
        if ds:
            pn[r['name'].replace(' ','')] = (r, ds[len(ds)//2]*1000*PC)
    skip = {'NGC224','NGC598','NGC1952','NGC1976','M102'}
    for path in ['NGC.csv','addendum.csv']:
        with (root/path).open(encoding='utf8') as f:
            for r in csv.DictReader(f, delimiter=';'):
                name = ngc(r['Name'])
                if name in skip or not r['RA'] or not r['Dec']:
                    continue
                m, typ = int(r['M'] or 0), r['Type']
                a, b = coords(r['RA'],r['Dec'])
                size = number(r['MajAx'])
                source = 'OpenNGC'
                d = distances.get(name, messier.get(m, 0)*1e6)
                z = 0
                kind = {'GCl':GLOBULAR,'OCl':OPEN,'PN':PLANETARY,'RfN':REFLECTION,
                        'HII':EMISSION,'Cl+N':EMISSION,'Neb':EMISSION,'SNR':SNR,
                        '*Ass':OPEN}.get(typ)
                if typ == 'G':
                    kind = ELLIPTICAL if r['Hubble'].startswith(('E','S0')) else SPIRAL
                    if not d:
                        z = number(r['Redshift'])
                        d = comoving(z)
                if not kind:
                    continue
                if not d and name in groups:
                    d, width, _, src = groups[name]
                    size = size or width
                    source += ' · '+src
                if not d and name in pn:
                    d = pn[name][1]
                    source += ' · Strasbourg-ESO'
                names = r['Common names'].split(',')
                if name=='NGC3239': names.append('Arp 263')
                if name=='NGC2392': names.append('Lion Nebula')
                if name=='NGC2239':
                    names += ['NGC2244']
                    kind = OPEN
                if name=='NGC2237':
                    names += ['Rosette','Rosette Nebula','Rosettnebulosan']
                if name=='NGC6357':
                    names += ['Pismis 24','Lobster Nebula']
                if m:
                    names.append('M'+str(m))
                if name=='NGC5866':
                    names.append('M102')
                if name=='NGC4486':
                    names.remove('M87')  # @m87 is the existing central black hole
                    names.append('M87 galax')
                if d and size:
                    info = source + (f' · z={z:g}' if z else '')
                    add(name,a,b,d,angular(d,size,z),kind,ANGLE,info,names,round(1000*number(r['MinAx'])/size))
    for name,(r,d) in pn.items():
        add(name,r['ra'],r['dec'],d,angular(d,number(r['opt_diameter'])/60),PLANETARY,
            ANGLE,'Strasbourg-ESO',[r['pn_name']])
    for cat in ['globclust','mwsc']:
        for r in table(root,cat):
            name = r['name'].replace(' ','')
            d, width, kind, src = groups[name]
            add(name,r['ra'],r['dec'],d,angular(d,width),kind,ANGLE,src,[r.get('alt_name','')])
    for r in table(root,'mcxc'):
        z = number(r['redshift'])
        names = [r['alt_name'],*r['other_names'].split(',')]
        names += ['Abell '+s[1:] for s in names if re.fullmatch('A[0-9]+',s)]
        add(r['name'],r['ra'],r['dec'],comoving(z),number(r['radius_500'])*1e6*PC*LY,
            CLUSTER,RADIUS,f'MCXC · R500 · z={z:g}',names)
    for r in table(root,'atnfpulsar'):
        kind = MAGNETAR if 'AXP' in r['pulsar_type'] else PULSAR
        period = number(r['period'])
        add(r['name'],r['ra'],r['dec'],number(r['distance'])*1000*PC,12000,kind,MODEL,
            'ATNF · '+r['pulsar_type']+(f' · P={period:.6g} s' if period else ''),
            [r['alt_name'],r['name'].replace('PSR ','')])

    # A model radius for an event is the extent of the illustrated ejecta.
    # Earth dates are discovery/trigger dates unless marked as peak.
    for r in table(root,'snrgreen'):
        distances = {'Cassiopeia A':11000,'Vela (XYZ)':815,'Tycho':9000,'Kepler':20000,
                     'SN1006':7200,'Cygnus Loop':2400,'IC443':5000}
        names = [s.strip() for s in r['alt_names'].split(',')]
        d = next((distances[s] for s in names if s in distances),0)
        if d and not any(key(s) in aliases for s in names):
            add(r['name'],r['ra'],r['dec'],d,angular(d,number(r['major_diameter'])),SNR,ANGLE,
                'Green · SNR',names)
    for name,ra,dec,d,kind,radius,info,names in [
        ('B33',85.25,-2.46,1375,REFLECTION,1.8*LY,'Barnard · mörk nebulosa',['Horsehead','Horsehead Nebula','Hästhuvudet']),
        ('Cygnus X-1',299.5903,35.2016,7240,BLACK_HOLE,21.2*2953.34,'VLBA · ≈21 solmassor',['Cyg X-1']),
        ('T CrB',239.876,25.920,3000,NOVA,.005*LY,'1866 / 1946',['T Coronae Borealis']),
        ('GK Per',52.800,43.904,1500,NOVA,.43*LY,'1901 · nova',['Nova Persei']),
        ('RS Oph',267.555,-6.707,5000,NOVA,.005*LY,'2021-08-08',['RS Ophiuchi']),
        ('AT2017gfo',197.45037,-23.38149,130e6,KILONOVA,.018*LY,'2017-08-17 · NGC 4993',['GW170817','GRB170817A']),
        ('GRB230307A',60.76,-75.37,comoving(.065),KILONOVA,.027*LY,'2023-03-07 · Webb · z=0.065',[]),
        ('GRB221009A',288.2645,19.7735,comoving(.151),GRB,.12*LY,'2022-10-09 · Fermi · z=0.151',['BOAT']),
        ('SN1998bw',293.763208,-52.846139,comoving(.0085),HYPERNOVA,.13*LY,'1998-04-25 · z=0.0085',['GRB980425']),
        ('SN1987A',83.866708,-69.26989,168000,SUPERNOVA,.8*LY,'1987-02-23 · LMC',[]),
        ('SMACS J0723.3-7327',110.838,-73.455,comoving(.39),CLUSTER,4e6*LY,'Webb · z=0.39',['SMACS 0723','Webb Deep Field']),
    ]:
        add(name,ra,dec,d,radius,kind,HORIZON if kind==BLACK_HOLE else MODEL,info,names)
    for r in table(root,'asiagosn'):
        if r['unconfirmed_flag'] or r['name'] in ('SN 1054','SN 1604','SN 1572'):
            continue
        z = number(r['redshift']) or number(r['radial_velocity'])/299792.458
        info = f"Asiago · {r['sn_type']} · z≈{z:.5g}"
        if r['max_epoch']:
            info += ' · tid '+r['max_epoch'][:10]
        add(r['name'],r['ra'],r['dec'],comoving(z),.04*LY,SUPERNOVA,MODEL,info)
    for cat in ['swiftgrb','fermilgrb','rssgrbag']:
        for r in table(root,cat):
            name = r.get('gcn_name') or r['name']
            z = number(r['redshift'])
            if not z or r.get('redshift_limit') or r.get('redshift_max'):
                continue
            add(name,r['ra'],r['dec'],comoving(z),.09*LY,GRB,MODEL,
                f'{cat} · z={z:g}',[r['name']])
    # K denotes a known ionised-hydrogen region. Never promote unconfirmed
    # candidates to measured objects or infer depth from an image.
    with (root/'WISE_HII_V3.0_website.csv').open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            d = number(r['Distance'])*1000*PC
            if r['Catalog']=='K' and d>0:
                add('WISE '+r['WISE_Name'],r['RA (J2000)'],r['Dec (J2000)'],d,
                    angular(d,number(r['Radius'])/30),EMISSION,ANGLE,
                    'WISE H II · '+r['DMethod'],r['All_Names'].split(';'))
    for name,ra,dec,d,diameter,kind,info,names in [
        ('Treasure Chest',161.4708,-59.9627,7500,4,EMISSION,'Carina · Webb',['Skattkistan']),
        ("Cat's Head",161.4882,-60.1117,7500,7,EMISSION,'Carina · HH 903 · Webb',['Cats Head','HH903','Katthuvudet']),
        ('II Zw 96',314.3517,17.1277,500e6,125000,SPIRAL,'Webb / Chandra',['ZW II 96','II Zw 096']),
        ('IRS 3 Field',266.416,-29.007,26670,10,EMISSION,'Galaktiska centrum · Webb',['IRS3']),
        ('FS Tau',65.5092,26.9584,450,.24,REFLECTION,'Webb · reflektionsfält',[]),
        ('Tau 042021',65.0893,28.2303,450,.01,REFLECTION,'Webb · skiva',[]),
        ('Oph 163131',247.8802,-24.4412,480,.01,REFLECTION,'Webb · skiva',[]),
        ('OMC-2',83.85,-5.17,1344,5,EMISSION,'Webb · Orion',['OMC2']),
        ('MACS J0553.4-3342',88.3543,-33.7086,comoving(.407),8e6,CLUSTER,'Webb · z≈0.407',['MACS0553']),
        ('FRB 20240304B',182.99706,11.813008,comoving(2.148),.01,25,'Webb · z=2.148 · 2024-03-04',['FRB','radioblixt']),
        ('Pillars of Creation',274.71,-13.82,6500,7,EMISSION,'M16 · Hubble / Webb',['Pelarna','Skapelsens pelare']),
        ('M2-9',256.40768,-10.14233,2100,1.4,PLANETARY,'Hubble',['Twin Jet','Tvillingstrålen']),
        ('N44',80.98,-67.95,160000,510,EMISSION,'Hubble · superbubbla',['LHA 120-N 44']),
        ('ESO 350-40',9.4208,-33.7122,500e6,150000,SPIRAL,'Webb · hjulgalax',['Cartwheel','Cartwheel Galaxy','Vagnshjulet']),
        ('LMC',80.89,-69.756,160000,32000,SPIRAL,'Roman · 2026-12-07',['Stora magellanska molnet']),
        ('SMC',13.19,-72.83,200000,14000,SPIRAL,'Lilla magellanska molnet',[]),
    ]:
        add(name,ra,dec,d,diameter*LY/2,kind,MODEL,info,names)
    for r in table(root,'veroncat'):
        z = number(r['redshift'])
        name = r['name']
        if name in ('3C 273.0','M 87') or key(name) in legacy:
            continue
        # The catalogue gives no event-horizon size. Illustrate the nucleus
        # at a reference 100 million solar masses, never claim a measurement.
        kind = QUASAR if r['broad_type']=='QSO' else AGN
        add(name,r['ra'],r['dec'],comoving(z),2953.34e8,kind,MODEL,
            f"Véron · {r['broad_type']} · z={z:g}")
    register_observations(root,aliases)
    for row in rows:
        a,b = radians(row['ra']),radians(row['dec'])
        d = row['d']
        row['xyz'] = [d*cos(a)*cos(b),d*sin(a)*cos(b),d*sin(b)]
    # Astrometric fields have their own centre and angular width. Don't
    # stretch a sub-field across its whole parent galaxy or nebula.
    register_fields(rows)
    supplement(rows)
    with (root/'gaia_w3.csv').open(encoding='utf8') as f:
        fish_head(rows, csv.DictReader(f))
    register_virgo_orion(rows)
    final_fields(rows)
    with (root/'gaia_detail.csv').open(encoding='utf8') as f:
        add_detail_stars(rows,csv.DictReader(f))
    register_extensions(rows)
    with (root/'comb_all.csv').open(encoding='utf8') as f:
        local_volume(rows,csv.DictReader(f))
    base=pack_profiles(light_profiles(plate),plate)
    profiles=extend_profiles(base,[plate/f'{i}.jpg' for i in range(56,64)])
    write_atlas(output, rows, legacy, systems, profiles, spectral_maps(
        (root/'lambda_WHAM_1_256.fits').read_bytes(), (root/'gll_psc_v41.fit').read_bytes()), root/'lggs.tsv')
    print('Messier without separate 3D centre',
          [i for i in range(1,111) if 'm'+str(i) not in aliases and i not in (1,31,33,42,87)])


def fish_head(rows, stars):
    """W3/4/5. Prefer the association's maser scale over kinematic distances."""
    from math import atan2, degrees, log10
    from collections import defaultdict
    ids=set()
    bins=defaultdict(list)
    d=2000*PC
    for row in rows:
        name=row['names'][0]
        if name in ('WISE G133.712+01.221','WISE G134.970+00.699','IC1805','IC1848'):
            ratio=d/sqrt(sum(v*v for v in row['xyz']))
            row.update(xyz=[v*ratio for v in row['xyz']], radius=row['radius']*ratio,
                       info=row['info'].split(' · ')[0]+' · W3/4/5 · ≈2 kpc (komplexet)')
        if row['kind']!=STAR:
            continue
        x,y,z=row['xyz']
        ra=degrees(atan2(y,x))%360
        if abs(ra-36.8)<3:
            dec=degrees(atan2(z,sqrt(x*x+y*y)))
            if abs(dec-61.87)<1.5:
                ids.add(name)
                bins[int(ra*100),int(dec*100)].append((ra,dec,sqrt(x*x+y*y+z*z)))
    def position(ra,dec,r):
        a,b=radians(ra),radians(dec)
        return [r*cos(a)*cos(b),r*sin(a)*cos(b),r*sin(b)]
    for name,a,b,width in [('NGC896','02:25:27.82','+62:01:09.7',10),
                            ('IC1795','02:26:31.96','+62:02:29.9',12)]:
        rows.append(dict(names=[name],xyz=position(*coords(a,b),d),kind=EMISSION,
                         radius=angular(d,width),info='OpenNGC · W3 · @fiskhuvudet',method=ANGLE,value=0))
    rows.append(dict(names=['Fish Head','Fiskhuvudet','Fishhead Nebula','Fish Head Nebula'],
                     xyz=position(36.8,61.87,d),kind=EMISSION,radius=angular(d,96),
                     info='W3 · Gaia DR3 · bildfält kring @IC1795 och @NGC896',method=ANGLE,value=0))
    append_gaia(rows,stars,ids,bins,position)


# Target the reported sightlines. The nearby objects in these cones are
# foreground unless there is independent evidence of association.
DETAIL_CONES = [
    (135.05,-45.95,.49),(.417,23.49,.31),(43.608,-22.503,.17),(161.01,-59.51,.22),
    (274.72,-13.84,.17),(83.86,-5.11,.22),(83.82,-5.39,.31),(36.8,61.87,.52),
    (56.75,24.13,1.05),(97.95,4.94,.39),(161.38,-59.91,.37),(161.5,-60.11,.15),
    (187.7,12.4,.51),(12.65,-33.71,.22),(10.685,41.269,.62),(148.97,69.68,.37),
    (305.43,40.5,.27),(201.37,-43.02,.37),(266.417,-29,.32),(85.42,-1.9,.26),
    (155.99,-57.75,.24),(151.75,-40.44,.22),(350.85,58.81,.22),(85.25,-2.46,.21),
    (97.74,-21.37,.19),(40.67,-.013,.32),(136.4,29.8,.19),(164.8,59.15,.23),
]
DETAIL_QUERY = ("SELECT TOP 90000 source_id,ra,dec,parallax,parallax_over_error,"
                "phot_g_mean_mag,bp_rp,ruwe FROM gaiadr3.gaia_source "
                "WHERE parallax_over_error>8 AND ruwe<1.4 AND phot_g_mean_mag<19 AND (" +
                " OR ".join(f"1=CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{a},{b},{r}))"
                            for a,b,r in DETAIL_CONES)+") ORDER BY phot_g_mean_mag,source_id")


def add_detail_stars(rows, stars):
    from math import atan2, degrees
    from collections import defaultdict
    ids=set()
    bins=defaultdict(list)
    for row in rows:
        if row['kind']!=STAR:
            continue
        x,y,z=row['xyz']
        ra=degrees(atan2(y,x))%360
        dec=degrees(atan2(z,sqrt(x*x+y*y)))
        ids.add(row['names'][0])
        bins[int(ra*100),int(dec*100)].append((ra,dec,sqrt(x*x+y*y+z*z)))
    def position(ra,dec,r):
        a,b=radians(ra),radians(dec)
        return [r*cos(a)*cos(b),r*sin(a)*cos(b),r*sin(b)]
    append_gaia(rows,stars,ids,bins,position)


def append_gaia(rows,stars,ids,bins,position):
    from math import log10
    for r in stars:
        if number(r['parallax_over_error'])<=8 or not 0<number(r['ruwe'])<1.4:
            continue
        a,b=float(r['ra']),float(r['dec'])
        dist=1000/float(r['parallax'])
        name='Gaia DR3 '+r['source_id']
        i,j=int(a*100),int(b*100)
        if name in ids or any(((a-x)*cos(radians(b)))**2+(b-y)**2 < (5/3600)**2 and abs(z/PC-dist)<.35*dist
            for u in range(i-1,i+2) for v in range(j-1,j+2) for x,y,z in bins[u,v]):
            continue
        temp=7000/(.73+.52*max(-.4,number(r['bp_rp'])))
        absolute=number(r['phot_g_mean_mag'])+5-5*log10(dist)
        radius=SOL*10**(.2*(4.67-absolute))*(5772/temp)**2
        rows.append(dict(names=[name],xyz=position(a,b,dist*PC),kind=STAR,method=PHOTOMETRY,
                         radius=radius,value=round(temp),info='Gaia DR3 · G='+r['phot_g_mean_mag']+' · 1/π'))


def register_virgo_orion(rows):
    by_name={r['names'][0]:r for r in rows}
    for name,d,z,ref in [('NGC4522',60e6,.0077,'heic0911b'),('NGC4402',55e6,.00077,'heic0911c')]:
        row=by_name[name]
        ratio=d/sqrt(sum(v*v for v in row['xyz']))
        row.update(xyz=[v*ratio for v in row['xyz']],radius=row['radius']*ratio*(1+z),
                   info=row['info']+' · Virgo · avstånd ESA '+ref+' · gas avskalad av ramtryck')
    row=by_name['OMC-2']
    a,b=map(radians,coords('05:35:26.10','-05:06:38.12'))
    d=1280
    row.update(xyz=[d*cos(a)*cos(b),d*sin(a)*cos(b),d*sin(b)],radius=angular(d,6.69),
               method=ANGLE,info='Orion A · Webb + Chandra/XMM · 2026-12-16 · bildfält 6.69′ · @filter')
    row['names'].extend(['Orion A','Icicles'])


def local_volume(rows, catalogue):
    """Pace LVDB v1.1.3, confirmed dwarfs. Prefer local distance moduli to cz."""
    by_name={r['names'][0]:r for r in rows}
    for primary,other,extra in [('LMC','ESO056-115',[]),('SMC','NGC292',['Lilla magellanska molnet'])]:
        duplicate=by_name[other]
        by_name[primary]['names'].extend(duplicate['names']+extra)
        rows.remove(duplicate)
    galaxies={key(s):r for r in rows if r['kind'] in (SPIRAL,ELLIPTICAL) for s in r['names']}
    used={key(r['names'][0]) for r in rows}
    new=0
    updates=0
    for source in catalogue:
        if not source['table'].startswith('dwarf_') or source['confirmed_galaxy']!='1':
            continue
        name=source['name'].strip()
        dist=number(source['distance'])*1000*PC
        radius=number(source['rhalf_physical'])*PC*LY
        if not name or not dist>0 or not source['ref_distance']:
            continue
        ref='LVDB 1.1.3 · '+source['ref_distance']
        a,b=map(radians,[float(source['ra']),float(source['dec'])])
        unit=[cos(a)*cos(b),sin(a)*cos(b),sin(b)]
        row=galaxies.get(key(name))
        if row:
            x=row['xyz']
            old=sqrt(sum(v*v for v in x))
            if sum(v*u for v,u in zip(x,unit))/old < cos(radians(2)):
                continue
            row['xyz']=[v*dist/old for v in x]
            if row['method']==ANGLE:
                row['radius']*=dist/old
            row['info']+=' · avstånd '+ref
            updates+=1
        elif radius>0 and key(name) not in used:
            rows.append(dict(names=[name],xyz=[v*dist for v in unit],radius=radius,kind=ELLIPTICAL,
                             method=RADIUS,value=0,info=ref+' · dvärggalax · halvljusradie'))
            used.add(key(name))
            new+=1
    # Some cluster cross-identifications use a nearby galaxy's exact name.
    # Preserve the cluster by its own name, without shadowing a dwarf.
    for row in rows:
        if row['kind']==CLUSTER:
            row['names'][1:]=[s for s in row['names'][1:] if key(s) not in used]
    print('LVDB added',new,'updated',updates)


def register_extensions(rows):
    by_name={r['names'][0]:r for r in rows}
    def field(name,aliases,ra,dec,d,span,kind,ref):
        a,b=map(radians,coords(ra,dec))
        row=by_name.get(name)
        if row is None:
            row=dict(names=[name],kind=kind,value=0)
            rows.append(row)
        row['names'].extend(aliases)
        row.update(xyz=[d*cos(a)*cos(b),d*sin(a)*cos(b),d*sin(b)],
                   radius=angular(d,span),method=ANGLE,info=ref+f' · bildfält {span:g}′')
    # Gemini image centre is displaced from the midpoint of the galaxies.
    field('Taffy',[],'00:01:39.6','+23:29:07.9',180e6,4.6,EMISSION,
          'Gemini noirlab2308a · gasbro mellan @UGC12914 och @UGC12915 · djup modellerat')
    by_name['Mystic Mountain']['info']='Carina · ESA heic1007a · PIA15985 · 1.39′'
    by_name['NGC2736']['info']='Velaresten · ESO 1236a · Hubbles utsnitt vid @Pennans front'
    field('Pennans front',['Pencil HST'],'09:00:19.26','-45:54:59.63',800,3.29,SNR,
          'Hubble opo0316a · del av NGC2736')
    field('NGC6543',['Kattögat','Cats Eye'],'17:58:33.30','+66:37:59.20',4400,1.2,PLANETARY,
          'Hubble + Chandra · avstånd ESA ann2601 · @filter')
    field('Cosmic Cliffs',['Klipporna'],'10:36:51.03','-58:37:12.06',7600,7.29,EMISSION,
          'NGC3324 · ESA weic2205a · Webb + Chandra · @filter')


EXTENSIONS = [
    "https://noirlab.edu/public/media/archives/images/screen/noirlab2308a.jpg",
    "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia15/pia15985/PIA15985.jpg",
    "https://assets.science.nasa.gov/dynamicimage/assets/science/missions/hubble/releases/2003/06/STScI-01EVVJQG2A8RMCJQSVYF5SGHHR.tif?fit=clip&h=2000&w=2000",
    "https://chandra.si.edu/photo/2008/catseye/catseye_xray.jpg",
    "https://chandra.si.edu/photo/2008/catseye/catseye_optical.jpg",
    "https://chandra.si.edu/photo/2022/chandrawebb/chandrawebb_ngc3324_comp.jpg",
    "https://chandra.si.edu/photo/2022/chandrawebb/chandrawebb_ngc3324_chandra.jpg",
    "https://chandra.si.edu/photo/2022/chandrawebb/chandrawebb_ngc3324_jwst.jpg"
]


def extend_profiles(previous,files):
    from PIL import Image, ImageFilter
    import numpy as np
    # The first seven rows remain byte-for-byte unchanged.
    extra=np.zeros((320,8,384,4),dtype='uint8')
    for tile,path in enumerate(files):
        with Image.open(path) as im:
            light=im.convert('RGB').resize((768,640)).filter(ImageFilter.MedianFilter(5))
            extra[:,tile,:,:3]=np.asarray(light.resize((384,320)))
            extra[:,tile,:,3]=255
    return previous+extra.tobytes()


def final_fields(rows):
    """TNS and Gaia anchors, ESO 1236a, Hubble 1007a and the Gemini Taffy pair."""
    from math import log10

    def place(names, coordinates, d, radius, kind, method, info, value=0):
        a,b=map(radians,coordinates)
        rows.append(dict(names=names, xyz=[d*cos(a)*cos(b),d*sin(a)*cos(b),d*sin(b)],
                         radius=radius,kind=kind,method=method,info=info,value=value))

    d=comoving(.0287)
    place(['ESO 480-G11','ESO480-011','ESO480-G011'],(43.607789,-22.503410),d,
          angular(d,51/60,.0287),SPIRAL,ANGLE,
          'Hubble · Gaia + TNS · ca 51″ i bilden · z=0.0287 · @SN 2023ono',120)
    place(['SN 2023ono','ATLAS23qgw'],(43.607667,-22.502619),d,.02*LY,SUPERNOVA,MODEL,
          'TNS · typ Ia · 2023-08-04 · z=0.0287 · samma antagna djup som ESO 480-G11')
    pc=1000/1.48327117723017
    temp=7000/(.73+.52*1.913519)
    radius=SOL*10**(.2*(4.67-17.429743-5+5*log10(pc)))*(5772/temp)**2
    place(['Gaia DR3 5079043679312509312','Förgrund ESO 480-G11'],(43.607705,-22.501036),
          pc*PC,radius,STAR,PHOTOMETRY,'Gaia DR3 · G=17.43 · 1/π · framför ESO 480-G11',round(temp))
    place(['NGC2736','Pencil Nebula','Pennnebulosan','RCW 37','Pencil'],
          coords('09:00:12.02','-45:57:00.24'),800,.375*LY,SNR,RADIUS,
          'ESO 1236a · stötfront i Velaresten · modell')
    place(['Mystic Mountain','HH 901 och HH 902'],coords('10:44:02.38','-59:30:29.55'),
          7500,angular(7500,1.39),EMISSION,ANGLE,'Carina · ESA heic1007a · bildfält 1.39′ · modell')
    # One shared distance. Redshift differences in a colliding pair include
    # their relative velocity and cannot resolve the radial separation.
    a=coords('00:01:38.322','+23:29:01.19')
    b=coords('00:01:41.937','+23:29:45.20')
    d=180e6
    place(['UGC12914','Z 477-40'],a,d,angular(d,2.26896),SPIRAL,ANGLE,
          'SIMBAD · optiskt · Taffy · gemensamt avstånd Gemini',659)
    place(['UGC12915','Z 477-41'],b,d,angular(d,.903),SPIRAL,ANGLE,
          'SIMBAD · nära IR · Taffy · gemensamt avstånd Gemini',380)
    centre=tuple((u+v)/2 for u,v in zip(a,b))
    span=60*sqrt(((a[0]-b[0])*cos(radians(centre[1])))**2+(b[1]-a[1])**2)
    place(['Taffy','Taffy Galaxies','Gasbron'],centre,d,angular(d,span),EMISSION,MODEL,
          'Gemini · modellerad gasbro mellan @UGC12914 och @UGC12915')


def final_layer(layers,path):
    from PIL import Image, ImageFilter
    import numpy as np
    with Image.open(path) as im:
        light=im.crop((13,16,912,809)).convert('RGB').filter(ImageFilter.MedianFilter(5))
        # Foreground point source and the transient get separate 3D entries.
        y,x=np.ogrid[16:809,13:912]
        rgb=np.asarray(light,dtype=float)
        blur=np.asarray(light.filter(ImageFilter.GaussianBlur(14)))
        for cx,cy,r in [(515,499,22),(477,431,10)]:
            w=np.clip(2-np.hypot(x-cx,y-cy)/r,0,1)[:,:,None]
            rgb=rgb*(1-w)+blur*w
        layers[55,:,:,:3]=np.asarray(Image.fromarray(rgb.astype('uint8')).resize((384,320)))
        layers[55,:,:,3]=255


def more_filters(layers, files):
    from PIL import Image, ImageFilter
    import numpy as np
    for i,box in enumerate([(126,25,937,835),(4,103,1166,756)]):
        with Image.open(files[i]) as im:
            light=im.crop(box).convert('RGB').filter(ImageFilter.MedianFilter(5))
            layers[53+i,:,:,:3]=np.asarray(light.resize((384,320)))
            layers[53+i,:,:,3]=255


def pack_profiles(tiles, plate):
    """Keep texture sizes within 4096 px on both axes."""
    from PIL import Image, ImageFilter
    import numpy as np
    layers=np.zeros((56,320,384,4),dtype='uint8')
    layers[:52]=np.frombuffer(tiles,dtype='uint8').reshape(13,320,4,384,4).transpose(0,2,1,3,4).reshape(52,320,384,4)
    with Image.open(plate/'52.png') as im:
        light=im.crop((69,108,640,823)).convert('RGB').filter(ImageFilter.MedianFilter(5))
        layers[52,:,:,:3]=np.asarray(light.resize((384,320)))
        layers[52,:,:,3]=255
    more_filters(layers,[plate/'53.png',plate/'54.png'])
    final_layer(layers,plate/'55.png')
    return layers.reshape(7,8,320,384,4).transpose(0,2,1,3,4).tobytes()


def supplement(rows):
    """Use local distance estimates over the Hubble flow for nearby galaxies.
    Rescale angular radii together with the field, not physical measurements.
    """
    by_name = {r['names'][0]:r for r in rows}
    for name, distance, z in [('NGC5134',65e6,.005845), ('NGC7722',187e6,.01335),
                              ('NGC4501',63e6,0), ('NGC6543',4400,0)]:
        row=by_name[name]
        scale=distance/sqrt(sum(v*v for v in row['xyz']))
        row['xyz']=[v*scale for v in row['xyz']]
        row['radius']*=scale*(1+z)
        row['info']+=' · avstånd ESA ann2601'
    # Gaia positions are matched against the prior HYG records. Apply
    # distances only to clean parallaxes, and preserve the original aliases.
    row=by_name['HIP 17588']
    scale=(1000*PC/7.42312737)/sqrt(sum(v*v for v in row['xyz']))
    row.update(xyz=[v*scale for v in row['xyz']], radius=row['radius']*scale,
               info='Sterope II · Gaia DR3 · 1/π · HYG',names=row['names']+['Sterope II','22 Tau'])
    row=by_name['IRS 3 Field']
    a,b=map(radians,coords('17:45:40.05','-29:00:28.05'))
    d=26670
    row.update(xyz=[d*cos(a)*cos(b),d*sin(a)*cos(b),d*sin(b)],
               radius=angular(d,2.48),method=ANGLE,info='Webb · bildfält 2.48′ · ESA weic2617a')
    # Both catalogues include the same open cluster.
    if 'Melotte22' in by_name:
        duplicate=by_name['Melotte22']
        by_name['Mel022']['names'].extend(duplicate['names'])
        rows.remove(duplicate)


def additional_profiles(frames):
    """Numeric brightness probes of the supplied fields, in tile order."""
    from PIL import Image, ImageFilter
    import numpy as np
    layers=[]
    for i,box in enumerate([(32,234,808,800),(17,245,311,622),(306,159,529,370),(406,63,853,442)]):
        with Image.open(frames[i]) as im:
            light = im.crop(box).convert('RGB').filter(ImageFilter.MedianFilter(9 if i==0 else 3))
            field = np.asarray(light.resize((384,320)),dtype=float)
        rgb = np.clip((field-[10,11,13])*255/240,0,255).astype('uint8')
        layers.append(np.dstack((rgb,np.full(rgb.shape[:2],255,dtype='uint8'))))
    return np.concatenate(layers,axis=1).tobytes()


def register_fields(rows):
    by_name = {r['names'][0]: r for r in rows}
    # Reference field centres and major spans in arcmin, not diameters of
    # the luminous matter. North angles and thumbnail crops are in Cosmos.
    for parent, target, ra, dec, span, ref, synonyms in [
        ('NGC1068','M77 centrum','02:42:40.57','-00:00:44.55',2.13,'potm2604b',['M77 core']),
        ('NGC3372','Carinas hjärta','10:43:45.38','-59:40:58.48',17.81,'potm2611a',['Carina core']),
        ('Treasure Chest',None,'10:45:53.06','-59:57:45.88',5.83,'potm2607a',[]),
        ("Cat's Head",None,'10:46:00.06','-60:06:38.37',5.80,'weic2622c',[]),
        ('Pillars of Creation',None,'18:18:52.72','-13:50:21.97',4.72,'heic1501a',[]),
        ('NGC3132','Södra ringens halo','10:07:01.69','-40:26:11.16',2.42,'weic2207b',['Southern Ring halo']),
        ('NGC2392','Lejonets halo','07:29:10.80','+20:54:44.40',1.77,'weic2616b',['Lion halo']),
    ]:
        row=by_name[parent]
        if target:
            row=dict(row,names=[target]+synonyms,info=parent,kind=EMISSION)
            rows.append(row)
        a,b=map(radians,coords(ra,dec))
        d=sqrt(sum(v*v for v in row['xyz']))
        row.update(xyz=[d*cos(a)*cos(b),d*sin(a)*cos(b),d*sin(b)],
                   radius=angular(d,span),method=ANGLE)
        row['info']+=f' · bildfält {span:g}′ · ESA {ref}'


# Published coordinates and LGGS names differ by fractions of a second.
# Keep both at their published precision, including A/B suffixes.
LGGS_URL = ('https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?-source=J/AJ/152/62/catalog'
            '&-out=Gal,LGGS,RAJ2000,DEJ2000,Vmag,B-V,Mm&-out.max=unlimited')


def lggs_columns(lines):
    import numpy as np
    def ticks(text, scale):
        return (int(text[:2])*3600+int(text[2:4])*60)*scale + round(float(text[4:])*scale)

    rows = {'M31': [], 'M33': []}
    for line in lines:
        if not line.startswith(('M31\t', 'M33\t')):
            continue
        galaxy, name, ra, dec, v, bv, member = map(str.strip, line.split('\t'))
        if member == '0':
            continue
        assert re.fullmatch(r'J\d{6}\.\d\d\+\d{6}\.\d[A-Z]?', name), name
        a, b = ticks(name[1:10],100), ticks(name[11:19],10)
        suffix = ord(name[19])-64 if len(name)>19 else 0
        rows[galaxy].append((a,b,suffix*4+int(member or 0),
                             ticks(ra.replace(' ',''),100)-a,ticks(dec[1:].replace(' ',''),10)-b,
                             round(float(v)*1000),round(float(bv)*1000)))
    counts = [len(group) for group in rows.values()]
    if counts != [368765,145704]:
        raise ValueError(f'Incomplete LGGS 2016 tables 5 and 6: {counts}')
    data = bytearray(struct.pack('<II',*counts))
    for group in rows.values():
        group.sort()
        # A few sources share even the published designation. Keep every
        # measurement in deterministic order for disambiguation on lookup.
        values = np.asarray(group, dtype=np.int32)
        for column,kind in [(0,'<u4'),(1,'<u4'),(3,'<i2'),(4,'<i2'),(5,'<i2'),(6,'<i2'),(2,'u1')]:
            source = values[:,column]
            packed = source.astype(kind)
            assert np.array_equal(source,packed), (column,source.min(),source.max())
            data.extend(packed.tobytes())
    return data


def pack_catalogue(base, lines):
    # GGS4: lossless vertical byte differences on the existing RGBA
    # profiles, then two column stores after the original text pool.
    import numpy as np
    magic,n,length = struct.unpack_from('<4sII',base)
    assert magic == b'GGS3'
    data = bytearray(base)
    data[:4] = b'GGS4'
    pixels = np.frombuffer(data,dtype='u1',count=3072*2560*4,offset=12+28*n+length).reshape(2560,-1)
    pixels[1:] = pixels[1:] - pixels[:-1]
    del pixels
    data.extend(lggs_columns(lines))
    data.extend(struct.pack('<I',len(base)))
    return gzip.compress(data,compresslevel=7,mtime=0)


def write_atlas(output, rows, legacy, systems, profiles, bands, lggs):
    # Implicit median kd-tree. Each subtree stores its maximum physical
    # radius in ly for the on-screen angular bound, even outside the cell.
    records = bytearray(len(rows)*28)
    names = bytearray()
    def tree(group, start, axis):
        if not group:
            return 0
        group.sort(key=lambda r:r['xyz'][axis])
        mid = len(group)//2
        row = group[mid]
        radius = row['radius']
        extent = max(radius/LY,tree(group[:mid],start,(axis+1)%3),
                     tree(group[mid+1:],start+mid+1,(axis+1)%3))
        struct.pack_into('<5fBBHI',records,(start+mid)*28,*row['xyz'],radius,extent,
                         row['kind'],row['method'],min(65535,row['value']),len(names))
        line = '|'.join(row['names'])+'\t'+row['info']
        assert line.count('\t')==1 and '\n' not in line
        names.extend((line+'\n').encode())
        return extent
    tree(rows,0,0)
    # The UTF8 byte offsets sort in postorder. Add a row ID to search
    # results by emitting text in the same order as the tree instead.
    ordered = bytearray()
    for i in range(len(rows)):
        offset, = struct.unpack_from('<I',records,i*28+24)
        struct.pack_into('<I',records,i*28+24,len(ordered))
        ordered.extend(names[offset:names.index(b'\n',offset)+1])
    old = json.dumps([legacy,systems],separators=(',',':'),ensure_ascii=False).encode()
    assert len(profiles)==3072*2560*4 and len(bands)==512*256*2
    data = struct.pack('<4sII',b'GGS3',len(rows),len(old))+records+old+profiles+bands+ordered
    with lggs.open(encoding='utf8') as lines:
        output.write_bytes(pack_catalogue(data,lines))
    print('Objects',len(rows),Counter(r['kind'] for r in rows),'packed bytes',output.stat().st_size)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('plate',type=Path)
    args = parser.parse_args()
    compile_atlas(args.inputs,args.output,args.plate)
