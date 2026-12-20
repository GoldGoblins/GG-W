"""Rebuild the Logiklabb weather reference fields and their station checks.

Only the requested forecast records are read. No archive or keys required.
Run from the GG root. Data attribution and units are in SURVEY-CREDITS.md.
"""
import argparse
import csv
import io
import concurrent.futures
import datetime as dt
import gzip
import http.client
import threading
import time
import json
import math
import struct
import subprocess
from pathlib import Path
from urllib.parse import urlencode

import numpy as np

from build_history import download, emit, ENGINE, SMHI

# GFS regular lat/lon products. Restrict the reader to the subset of WMO
# GRIB2 used here and fail before writing anything on a product change.
ROWS, COLS = 721, 1440
SIZE = ROWS*COLS
S3 = 'https://noaa-gfs-bdp-pds.s3.amazonaws.com'
def num(b):
    return int.from_bytes(b, 'big')


def signed(b):
    n = num(b)
    sign = 1 << (8*len(b)-1)
    return -(n-sign) if n >= sign else n


def sections(raw,shape):
    height,width=shape
    if (raw[:4] != b'GRIB' or raw[7] != 2 or raw[-4:] != b'7777'
            or num(raw[8:16]) != len(raw)):
        raise ValueError('GRIB2 message framing')
    item, p = {}, 16
    while p < len(raw)-4:
        length, code = num(raw[p:p+4]), raw[p+4]
        if length < 5 or code in item:
            raise ValueError('Expected exactly one field per GRIB2 message')
        item[code] = raw[p:p+length]
        p += length
    grid = item[3]
    if (p != len(raw)-4 or num(grid[6:10]) != height*width or num(grid[12:14]) != 0
            or (num(grid[30:34]), num(grid[34:38])) != (width, height)
            or (signed(grid[46:50]), num(grid[50:54])) != (90_000_000, 0)
            or (signed(grid[55:59]), num(grid[59:63])) != (-90_000_000,360_000_000-360_000_000//width)
            or grid[71] != 0):
        raise ValueError('Expected a regular lat/lon north-first grid')
    return item


def unpack(raw,shape=(ROWS,COLS)):
    """GRIB2 tables 5.3 and 7.3, sign magnitude, big endian, little scratch."""
    size_grid = shape[0]*shape[1]
    s = sections(raw,shape)
    d, payload = s[5], s[7][5:]
    count, template, ref = struct.unpack_from('>IHf', d, 5)
    if template != 3 or d[21] != 1 or d[22] != 0 or count > size_grid:
        raise ValueError('Expected general group splitting without internal missing values')
    order, size = d[47:49]
    if order not in (1, 2) or not 1 <= size <= 4:
        raise ValueError('Unexpected spatial differences')
    initial = [num(payload[k*size:(k+1)*size]) for k in range(order)]
    floor = signed(payload[order*size:(order+1)*size])
    off = (order+1)*size
    groups = num(d[31:35])
    if not 0 < groups <= count:
        raise ValueError('Bad group count')

    def bits(width):
        nonlocal off
        if not width:
            return np.zeros(groups, dtype=np.int64)
        n = (groups*width+7)//8
        data = np.frombuffer(payload, dtype=np.uint8, offset=off, count=n)
        off += n
        return np.unpackbits(data, count=groups*width).reshape(-1, width) @ (1 << np.arange(width-1, -1, -1))

    starts = bits(d[19])
    widths = bits(d[36])+d[35]
    lengths = bits(d[46])*d[41]+num(d[37:41])
    lengths[-1] = num(d[42:46])
    if lengths.sum() != count or widths.max() > 25:
        raise ValueError('Unsupported GRIB2 packing')
    # A packed value can straddle octets. Decode aligned 32-bit windows,
    # including zero-width groups, using a gather per sample.
    nbits = np.repeat(widths, lengths)
    ends = np.cumsum(nbits)
    if (int(ends[-1])+7)//8 != len(payload)-off:
        raise ValueError('Incorrect packed length')
    start = ends-nbits
    data = np.frombuffer(payload[off:]+bytes(4), np.uint8)
    words = np.lib.stride_tricks.sliding_window_view(data, 4).view('>u4')[:, 0]
    values = (words[start >> 3].astype(np.int64) >> (32-(start & 7)-nbits)) & ((1 << nbits)-1)
    delta = values + np.repeat(starts, lengths) + floor
    delta[0] = initial[0]
    if order == 2:
        delta[1] = initial[1]-initial[0]
        np.cumsum(delta[1:], out=delta[1:])
    np.cumsum(delta, out=delta)
    if delta.min() < 0:
        raise ValueError('Negative packed scale')
    result = (ref+np.ldexp(delta.astype(np.float64), signed(d[15:17]))) * 10.**(-signed(d[17:19]))
    if s[6][5] == 0:
        mask = np.unpackbits(np.frombuffer(s[6], np.uint8, offset=6), count=size_grid).astype(bool)
        if mask.sum() != count:
            raise ValueError('Bitmap count')
        full = np.full(size_grid, np.nan)
        full[mask] = result
        result = full
    elif s[6][5] != 255 or count != size_grid:
        raise ValueError('Invalid data count')
    return result.astype(np.float32).reshape(shape)


def fetch(url, i, j):
    if not 0 <= i < j <= i+8_000_000:
        raise ValueError('Forecast record outside scratch bounds')
    r = subprocess.run(['curl', '--disable', '--proto', '=https', '--max-time', '80',
                        '--fail', '--retry', '2', '--silent', '--max-filesize', str(j-i),
                        '--range', f'{i}-{j-1}', '--output', '-', url],
                       capture_output=True, timeout=250)
    if r.returncode or len(r.stdout) != j-i:
        raise ValueError('Incomplete GFS range')
    return r.stdout

# All fields are instantaneous at verification time. The averaged cloud
# bottom/top pressures in the same catalogue have different time windows.
valid_times = [
    ('20250706', '06', 2), ('20250706', '06', 5),
    ('20261220', '00', 12), ('20261220', '00', 18),
]
directions = ('UGRD', 'VGRD')
selection = [
    ('LCDC', 'low cloud layer'), ('MCDC', 'middle cloud layer'),
    ('HCDC', 'high cloud layer'), ('TCDC', 'entire atmosphere'),
    ('CWAT', 'entire atmosphere (considered as a single layer)'),
    ('VIS', 'surface'), ('HGT', 'cloud ceiling'), ('TMP', '2 m above ground'),
    *((k, level) for level in ('10 m above ground', '850 mb', '500 mb', '300 mb') for k in directions),
]


# Read public GFS analysis fields by byte range. One connection per
# importer thread. No full GRIB or decompressed year is staged on disk.
_connection=threading.local()
def get_gfs(url,start=0,end=None):
    if not url.startswith(S3+'/gfs.') or end is not None and not 0<=start<end<=start+8_000_000:
        raise ValueError('Analysis range')
    headers={'Range':f'bytes={start}-{end-1}'} if end else {}
    for attempt in range(5):
        try:
            if not getattr(_connection,'http',None):
                _connection.http=http.client.HTTPSConnection(S3[8:],timeout=55)
            conn=_connection.http
            conn.request('GET',url[len(S3):],headers=headers)
            response=conn.getresponse()
            if response.status!=(206 if end else 200):
                raise OSError('NOAA status '+str(response.status))
            if end and not response.getheader('Content-Range','').startswith(f'bytes {start}-{end-1}/'):
                raise OSError('Incorrect byte range')
            data=response.read(8_000_001)
            if end and len(data)!=end-start or len(data)>8_000_000:
                raise OSError('Incomplete GFS layer')
            return data
        except (OSError,http.client.HTTPException):
            conn=getattr(_connection,'http',None)
            if conn:
                conn.close()
                _connection.http=None
            if attempt==4:
                raise
            time.sleep(2**attempt)


def read_global(time,broad=False,analysis=False):
    grid='1p00' if broad else '0p25'
    date, cycle, lead = time
    url = f'{S3}/gfs.{date}/{cycle}/atmos/gfs.t{cycle}z.pgrb2.{grid}.f{lead:03d}'
    catalog = [s.split(':') for s in (get_gfs if analysis else download)(url+'.idx').decode().splitlines()]
    fields = {(k[3], k[4]):(int(k[1]), int(n[1])) for k, n in zip(catalog, catalog[1:])
              if k[2] == 'd='+date+cycle and k[5] == (f'{lead} hour fcst' if lead else 'anl')}
    queries=selection+([('PRMSL','mean sea level'),('RH','2 m above ground'),
                        ('GUST','surface'),('PRATE','surface')] if broad else [])
    if analysis and lead!=0:
        raise ValueError('Expected an analysis')
    if analysis and broad:
        queries.extend([('TMP','surface'),('ICEC','surface'),('DPT','2 m above ground'),('VVEL','850 mb')])
    shape = (181,360) if broad else (ROWS,COLS)
    groups=[]
    for lo,hi,idx in sorted((*fields[k],i) for i,k in enumerate(queries)):
        if groups and lo-groups[-1][-1][1] <= (62000 if analysis else 215000 if broad else 0) and hi-groups[-1][0][0]<7200000:
            groups[-1].append((lo,hi,idx))
        else:
            groups.append([(lo,hi,idx)])
    maps=[None]*len(queries)

    def decode(records):
        start=records[0][0]
        bundle=(get_gfs if analysis else fetch)(url,start,records[-1][1])
        for a,b,i in records:
            x=unpack(bundle[a-start:b-start],shape)
            if i!=21 and not np.all(np.isfinite(x)):
                raise ValueError(f'Unexpected missing observations in {queries[i]}')
            maps[i]=x

    if analysis:
        for records in groups:
            decode(records)
    else:
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            list(pool.map(decode,groups))
    if min(x.min() for x in maps[:4]) < -.2 or max(x.max() for x in maps[:4]) > 100.2:
        raise ValueError('Cloud fraction')
    water, vis, ceiling, temp = maps[4:8]
    if (water.min() < -.001 or vis.min() < 0 or temp.min() < 150 or temp.max() > 350
            or max(np.max(abs(m)) for m in maps[8:16]) > 160):
        raise ValueError('Unexpected GFS units')
    # Preserve the three overlapping cloud fractions AND total cover.
    # Do not sum layer coverage. Log visibility and square-root water path
    # retain detail at the low end. Winds are signed east/north, in m/s.
    data = np.empty((6 if analysis and broad else 5 if broad else 4, *shape, 4), dtype=np.uint8)
    def byte(a):
        return np.clip(np.rint(a), 0, 255).astype('u1')
    for n in range(4):
        data[0,:,:,n] = byte(2.55*maps[n])
    data[1,:,:,0] = byte(100*np.sqrt(np.maximum(0, water)))
    data[1,:,:,1] = byte(31*np.log2(1+vis/100))
    data[1,:,:,2] = byte(1.8*np.sqrt(np.maximum(0, ceiling)))
    data[1,:,:,3] = byte((temp-199)*1.8)
    for k in range(8):
        data[2+k//4,:,:,k%4] = byte(128+maps[8+k]*(3, 3, 2, 2, 1.25, 1.25, 1., 1.)[k])
    if broad:
        pressure,humidity,gust,rate=maps[16:20]
        if np.min(pressure)<60_000 or np.max(pressure)>125_000 or rate.min()<-.00002:
            raise ValueError('Surface units')
        data[4,:,:,0] = byte((pressure-85500)/80)
        data[4,:,:,1] = byte(humidity*2.55)
        data[4,:,:,2] = byte(gust*3)
        data[4,:,:,3] = byte(21*np.sqrt(np.maximum(0,rate)*3600))
    if analysis and not broad:
        data[1,:,:,3]=byte((temp-168)*1.4)
    if analysis and broad:
        skin,ice,dew,omega=maps[20:]
        if (skin.min()<145 or skin.max()>390 or np.nanmin(ice)<-.001 or np.nanmax(ice)>1.01
                or np.min(dew)<130 or np.max(dew)>350 or abs(omega).max()>120):
            raise ValueError('Unexpected skin, ice, dew or omega range')
        # Analyses cover colder winters and greater pressures than the
        # three archived forecast runs. Keep 255 as an ice mask on land.
        data[1,:,:,3]=byte((temp-168)*1.4)
        data[4,:,:,0]=byte((pressure-83500)/105)
        data[5,:,:,0]=byte((skin-159)*1.25)
        data[5,:,:,1]=byte(np.where(np.isfinite(ice),254*ice,255))
        data[5,:,:,2]=byte((dew-150)*1.4)
        data[5,:,:,3]=byte(128+28*np.sign(omega)*np.sqrt(abs(omega)))
    return data


def global_weather():
    blocks, index = [], []
    for t in valid_times:
        data = read_global(t)
        raw = gzip.compress(data.tobytes(), compresslevel=5, mtime=0)
        ref = dt.datetime.strptime(t[0]+t[1], '%Y%m%d%H').replace(tzinfo=dt.timezone.utc)
        index.append([int(ref.timestamp()//3600), t[2], sum(map(len, blocks)), len(raw)])
        blocks.append(raw)
        print(*t, len(raw), 'bytes', 'cover %', np.round(data[0].mean(axis=(0, 1))/2.55, 2), flush=True)
    (ENGINE/'RelationCloudWeatherMaps.bin').write_bytes(b''.join(blocks))
    emit('WeatherIndex', 'NOAA GFS 0.25 degrees. UTC run hour, lead hours, offset, gzip length.',
         forecasts=index)

# Hourly ten-metre winds are from-directions. Keep the 0/360 seam out of
# averaging by storing both vector components. Keep the gust separately.
sites = {'Visby': 78400, 'Landsort': 87440, 'Ölands norra udde': 77210,
         'Svenska Högarna': 99280, 'Ölands södra udde': 66110, 'Norrköping': 86340}
parameters = [1, 6, 9, 3, 4, 21, 12, 16, 36]
variables = ['temperature_2m', 'relative_humidity_2m', 'pressure_msl', 'wind_direction_10m',
             'wind_speed_10m', 'wind_gusts_10m', 'visibility', 'cloud_cover', 'cloud_cover_low',
             'cloud_cover_mid', 'cloud_cover_high']
season = ('2026-09-11', '2026-11-15', '2026-12-20')


def hours(s):
    return int(dt.datetime.fromisoformat(s[:16]).replace(tzinfo=dt.timezone.utc).timestamp()/3600)


def latest_data(site,p):
    url=SMHI.format('met')+f'{p}/station/{site}/period/latest-months/data.json'
    times=json.loads(download(url))
    return {int(a['date']//3600000):(float(a['value']),a['quality'])
            for a in times['value'] if a['quality'] in ('G','Y') and a['value']}


def smhi_report(series,t):
    v=[s.get(t,(None,None)) for s in series]
    if not any(x is not None for x,_ in v):
        return None
    data=[x for x,_ in v]
    mask=sum(1<<i for i,(_,quality) in enumerate(v) if quality=='Y')
    if data[7] is not None and not 0<=data[7]<=100:
        # Keep obscuration as a code. It isn't a cloud fraction of 113%.
        if data[7]==113:
            mask |= 512
        data[7]=None
    return compact(data,True)+[None,mask]


def update_observations():
    """Refresh observations only. Never replace a forecast during verification."""
    s=(ENGINE/'RelationCloudWeatherStations.js').read_text(encoding='utf-8')
    data=json.loads(s.split('export const stations=')[1].split(';')[0])
    windows=json.loads(s.split('export const periods=')[1].split(';')[0])
    for station in data:
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            series=list(pool.map(lambda p:latest_data(station['site'],p),parameters))
        match=0
        for (start,n),run in zip(windows,station['runs']):
            for i,row in enumerate(run):
                now=smhi_report(series,start+i)
                if now:
                    row[0]=now
                if row[3] and row[0]:
                    match+=1
        print(station['name'],max(series[0]),match,'SNOW pairs',station['snow'],flush=True)
    emit('WeatherStations','SMHI MetObs G/Y (quality mask), SMHI SNOW, ECMWF IFS and DWD ICON via Open-Meteo. UTC hours.',
         periods=windows,stations=data)


def forecast(lon, lat, model, date):
    row = dict(latitude=lat, longitude=lon, models=model, run=date+'T00:00',
               hourly=','.join(variables), wind_speed_unit='ms', timezone='UTC')
    url = 'https://single-runs-api.open-meteo.com/v1/forecast?'+urlencode(row, safe=':,')
    raw = json.loads(download(url))
    data = raw['hourly']
    if raw['hourly_units']['wind_speed_10m'] != 'm/s' or hours(data['time'][0]) != hours(date):
        raise ValueError('Forecast units or reference hour')
    return {hours(t):[data[k][i] for k in variables] for i,t in enumerate(data['time'])}


def snow(lon, lat):
    url = f'https://opendata-download-metfcst.smhi.se/api/category/snow1g/version/1/geotype/point/lon/{lon}/lat/{lat}/data.json'
    doc = json.loads(download(url))
    vals = {}
    for step in doc['timeSeries']:
        d = step['data']
        def read(k):
            v = d[k]
            return None if v in (9999, -99) else v
        v = [read(k) for k in ('air_temperature','relative_humidity','air_pressure_at_mean_sea_level',
                              'wind_from_direction','wind_speed','wind_speed_of_gust')]
        vis = read('visibility_in_air')
        v.append(round(vis*1000) if vis is not None and vis >= 0 else None)
        for k in ('', 'low_type_', 'medium_type_', 'high_type_'):
            x = read(k+'cloud_area_fraction')
            v.append(x*12.5 if x is not None and 0 <= x <= 8 else None)
        for k in ('cloud_base_altitude','cloud_top_altitude'):
            x = read(k)
            v.append(x if x is not None and x >= 0 else None)
        vals[hours(step['time'])] = v
    return doc['referenceTime'], vals


def compact(v, obs=False):
    air, rh, pressure, direction, speed, gust, vis, total, *rest = v
    u = n = None
    if speed == 0:
        u = n = 0
    elif direction is not None and speed is not None and 0 < direction <= 360 and speed >= 0:
        a = math.radians(direction)
        u = round(-math.sin(a)*speed, 3)
        n = round(-math.cos(a)*speed, 3)
    return [air,rh,pressure,u,n,gust,vis,total]+([None,None,None]+rest if obs else rest)


def stations():
    catalogue = json.loads(download(SMHI.format('met')+'16.json'))['station']
    windows = [[hours(date), 168 if i < 2 else 60] for i,date in enumerate(season)]
    output = []
    for name, site in sites.items():
        p = next(a for a in catalogue if a['id']==site)
        lon, lat = round(p['longitude'], 4), round(p['latitude'], 4)
        sampled, runs = [], []
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            series = list(pool.map(lambda k: latest_data(site, k), parameters))
        last = max(series[0])
        ref, now = snow(lon, lat)
        for date,(start, size) in zip(season, windows):
            models = [forecast(lon, lat, key, date) for key in ('ecmwf_ifs','icon_global')]
            rows = []
            for t in range(start, start+size):
                o = smhi_report(series,t)
                scores = [compact(a[t]) if t in a else None for a in [*models,now]]
                rows.append([o]+scores)
            sampled.extend(rows)
            runs.append(rows)
        counts = [sum(bool(row[j]) for row in sampled) for j in range(4)]
        print(name, lon, lat, ref, last, counts, flush=True)
        if min(counts[:3]) < 300 or not counts[3]:
            raise ValueError('The moving SMHI endpoints no longer cover the study. Use the retained extract.')
        output.append(dict(name=name,site=site,lon=lon,lat=lat,snow=ref,runs=runs))
    emit('WeatherStations','SMHI MetObs G/Y (quality mask), SMHI SNOW, ECMWF IFS and DWD ICON via Open-Meteo. UTC hours.',
         periods=windows, stations=output)


# METAR is a report at the printed minute, not a whole hour average.
# The IEM endpoint supports one day of all stations. Read serially and
# keep only projected numeric fields in memory. Never contact it in-game.
def iem(date):
    end = date+dt.timedelta(days=1)
    query = dict(year1=date.year, month1=date.month, day1=date.day, year2=end.year,
                 month2=end.month, day2=end.day,tz='Etc/UTC',format='onlycomma',
                 latlon='yes', elev='yes', missing='M', trace='T', direct='no', report_type=3)
    url = 'https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?data=all&'+urlencode(query)
    data=download(url,96_000_000)
    # A restarted pipe can contain a partial prefix. Only the complete
    # last response (including its header and final newline) is a CSV.
    start=data.rfind(b'station,valid,lon,lat,elevation,')
    if start<0 or not data.endswith(b'\n'):
        raise ValueError('IEM incomplete response')
    return data[start:]

missing = 65535
minute_row = struct.Struct('<IHBBHHBBHHBB')
codes = {'SKC': 1, 'FEW': 2, 'SCT': 3, 'BKN': 4, 'OVC': 5}


def metar_rows(raw, day, until, rows):
    count = discard = 0
    file = csv.DictReader(io.TextIOWrapper(io.BytesIO(raw), 'utf8'))
    if not file.fieldnames or 'metar' not in file.fieldnames:
        raise ValueError('IEM format')
    def number(key, low, high, factor=1, shift=0, null=missing):
        if line[key] in ('M', '', 'T', None):
            return null
        try:
            x = float(line[key])
        except ValueError:
            return null
        return round(x*factor+shift) if low <= x <= high else null
    for line in file:
        if None in line or None in line.values():
            discard+=1
            continue
        code = line['station']
        if not code or not code.isalnum() or len(code)>10 or not line['valid'].startswith(day):
            discard += 1
            continue
        minute = hours(day)*60+int(line['valid'][11:13])*60+int(line['valid'][14:16])
        if minute >= until:
            continue
        body = ' '+(line['metar'] or '').split(' RMK')[0]+' '
        if ' NIL ' in body or line['lon'] in ('M', '') or line['lat'] in ('M', ''):
            discard += 1
            continue
        try:
            x,y = float(line['lon']),float(line['lat'])
        except ValueError:
            discard+=1
            continue
        if not (-180 <= x <= 180 and -90 <= y <= 90) or x == y == 0:
            discard += 1
            continue
        z = number('elevation', -490, 6000, null=None)
        # 0.1 °C offset by 100. No QNH substitution for sea level pressure.
        t = number('tmpf', -132, 145, 50/9, 1000-32*50/9)
        rh = number('relh', 0, 100, null=255)
        pressure = number('mslp', 840, 1110, 10)
        dr = number('drct', 1, 360)
        knots = number('sknt', 0, 235, null=255)
        gust = number('gust', 0, 250, null=255)
        if ' VRB' in body or abs(y)>89 or 'WNDS GRID' in line['metar']:
            dr = missing  # do not confuse grid north with geographic north
        if knots == 0:
            dr = 0
        if knots==255:
            dr = missing
        # IEM visibility in statute miles. Code 9999, CAVOK and common
        # instrument ceilings are lower bounds, never exact optical ranges.
        vis = number('vsby', 0, 40, 1609.344)
        lower = ' 9999 ' in body or ' CAVOK ' in body
        if lower:
            vis = 10000
        elif vis in (16093, 9656, 9994):
            lower = True
        c,base = 0, missing
        for k in ('1','2','3','4'):
            cover = codes.get(line['skyc'+k], 0)
            if cover:
                h = number('skyl'+k, 0, 90000, .3048)
                c = max(c, cover)
                if cover >= 4:
                    base = min(base, h)
        # CLR, NSC, NCD and CAVOK do not establish total sky cover.
        if t==pressure==dr==vis==missing and not c and knots==255:
            discard += 1
            continue
        weather = line['wxcodes'] or ''
        flags = int(lower) | (2 if any(p in weather for p in ('RA','DZ')) else 0)
        flags |= (4 if 'SN' in weather else 0) | (8 if 'TS' in weather else 0)
        data = minute_row.pack(minute,t,rh,c,pressure,dr,knots,gust,vis,base,flags,0)
        rows.setdefault((code,x,y,z),[]).append(data)
        count += 1
    print(day,count,'METAR',discard,'discarded',len(rows),'sites so far',flush=True)
    if count<2000:
        raise ValueError('Short daily report')


def pack_stations(name, meta, payload):
    header = json.dumps(meta,allow_nan=False,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    data = gzip.compress(struct.pack('<I', len(header))+header+payload,compresslevel=5,mtime=0)
    (ENGINE/f'RelationCloud{name}.bin').write_bytes(data)
    print(name,len(meta['sites']),'sites',len(payload),'raw bytes',len(data),'on disk',flush=True)


def metars():
    import time
    rows = {}
    until = hours('2026-12-20T13')*60
    spans = [('2025-07-06',1),*( (d,7) for d in season[:2]),(season[2],1)]
    for start,length in spans:
        for i in range(length):
            date = dt.date.fromisoformat(start)+dt.timedelta(days=i)
            for attempt in range(3):
                try:
                    time.sleep(2+30*attempt)
                    raw=iem(date)
                    new={}
                    metar_rows(raw,date.isoformat(),until,new)
                    for key,batch in new.items():
                        rows.setdefault(key,[]).extend(batch)
                    break
                except ValueError:
                    if attempt==2:
                        raise
            del raw,new
    payload, points = bytearray(), []
    for key in sorted(rows,key=lambda r:(r[0],r[1],r[2],r[3] or 0)):
        records = {record[:4]:record for record in rows.pop(key)}
        points.append([*key,len(payload),len(records)])
        payload.extend(b''.join(sorted(records.values(),key=lambda d:int.from_bytes(d[:4],'little'))))
    pack_stations('Metar',dict(sites=points,size=minute_row.size,until=until),payload)



def monthly():
    """GHCNm v4 adjusted monthly mean surface temperature, not hourly weather."""
    import tarfile
    url = 'https://www.ncei.noaa.gov/pub/data/ghcn/v4/ghcnm.tavg.latest.qcf.tar.gz'
    raw = download(url,96_000_000)
    stations, rows, payload, points = {}, {}, bytearray(), []
    keep = discard = 0
    release = None
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as archive:
        for record in archive:
            if not record.isfile() or not record.name.endswith(('.qcf.inv','.qcf.dat')):
                continue
            if record.size>250_000_000:
                raise ValueError('Unexpected station archive')
            version = Path(record.name).stem[:-4]
            if release and release!=version:
                raise ValueError('Inconsistent release')
            release = version
            for line in archive.extractfile(record):
                id = line[:11].decode('ascii')
                if record.name.endswith('.inv'):
                    x,y,z = float(line[21:30]), float(line[12:20]), float(line[31:37])
                    label = line[38:68].decode('latin-1').strip()
                    if -180<=x<=180 and -90<=y<=90:
                        stations[id]=(label,x,y,None if z==-999 else z)
                    continue
                year = int(line[11:15])
                if line[15:19]!=b'TAVG' or not 1600<=year<=2100:
                    raise ValueError('Inconsistent GHCN-M record')
                values=[]
                for column in range(19,115,8):
                    t = int(line[column:column+5])
                    if line[column+6]!=32 or t==-9999:
                        discard += int(t!=-9999)
                        t=-9999
                    else:
                        if not -9500<=t<=6500:
                            raise ValueError('Station range')
                        keep+=1
                    values.append(t)
                if max(values)>-9999:
                    rows.setdefault(id,[]).append(struct.pack('<H12h',year,*values))
    for code,series in sorted(rows.items()):
        if code not in stations:
            raise ValueError('No coordinates '+code)
        years=[int.from_bytes(q[:2],'little') for q in series]
        if years!=sorted(set(years)):
            raise ValueError('GHCN-M year ordering')
        points.append([*stations[code],len(payload),len(series),code,years[0],years[-1]])
        payload.extend(b''.join(series))
    if keep<10000000 or len(points)<20000:
        raise ValueError('Station archive incomplete')
    print(release,'months',keep,'omitted flagged',discard,'years',min(p[-2] for p in points),max(p[-1] for p in points))
    pack_stations('MonthlyAir',dict(sites=points,size=26,release=release),payload)



def synoptic():
    """Three independent forecast runs. No future measurements as inputs."""
    blocks,index=[],[]
    offset=0
    for date in season:
        end=60 if date==season[-1] else 168
        for lead in range(0,end+1,3):
            data=read_global((date.replace('-',''),'00',lead),True)
            raw=gzip.compress(data.tobytes(),compresslevel=3,mtime=0)
            index.append([hours(date),lead,offset,len(raw)])
            blocks.append(raw)
            offset+=len(raw)
            if lead%12==0:
                print(date,lead,offset,flush=True)
    (ENGINE/'RelationCloudWeatherRuns.bin').write_bytes(b''.join(blocks))
    emit('WeatherRunIndex','Derived GFS 1 degree, initial UTC hour, lead hours, offset, gzip length.',
         runs=index)


def analysed(t,fine=False):
    try:
        m=read_global((t.strftime('%Y%m%d'),t.strftime('%H'),0),not fine,True)
        raw=m.transpose(0,3,1,2).copy()
        raw[:,:,:,1:]-=raw[:,:,:,:-1]
        buf=gzip.compress(raw.tobytes(),compresslevel=2,mtime=0)
        decoded=np.frombuffer(gzip.decompress(buf),'u1').reshape(raw.shape)
        decode=np.cumsum(decoded,axis=3,dtype='u1').transpose(0,2,3,1)
        if not np.array_equal(m,decode):
            raise ValueError('Analysis byte round trip')
        return buf
    except (OSError,ValueError,KeyError,http.client.HTTPException) as exc:
        print('No analysis',t.isoformat(),type(exc).__name__,str(exc)[:65],flush=True)
        return b''


def analyses():
    """Global six-hourly verification fields for the station years.

    One independently seekable gzip member per date. Each monthly layer
    stores its own byte lengths so partial source outages are repairable.
    """
    import shutil
    start=dt.datetime(2024,1,1,tzinfo=dt.timezone.utc)
    last=dt.datetime(2026,12,20,6,tzinfo=dt.timezone.utc)
    clock=time.monotonic()
    month={}
    t=start
    while t<=last:
        month.setdefault(t.strftime('%Y%m'),[]).append(t)
        t+=dt.timedelta(hours=6)
    count=0
    size=0
    gaps=0
    sizes={}
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        for key,ts in month.items():
            dest=ENGINE/f'RelationCloudAnalysis{key}.bin'
            n=len(ts)
            directory=struct.Struct('<'+str(n)+'I')
            prior=[0]*n
            data=[b'']*n
            if dest.exists():
                with dest.open('rb') as f:
                    stamp,length=struct.unpack('<II',f.read(8))
                    if stamp!=int(key) or n!=length:
                        raise ValueError('Analysis inventory version')
                    prior=directory.unpack(f.read(directory.size))
                    if sum(prior)+8+directory.size!=dest.stat().st_size:
                        raise ValueError('Analysis block size')
                    data=[f.read(k) for k in prior]
            if not all(prior):
                todo=[i for i in range(n) if prior[i]==0]
                for i,buf in zip(todo,pool.map(analysed,[ts[i] for i in todo])):
                    data[i]=buf
                if shutil.disk_usage(ENGINE).free<11*1024**3:
                    raise OSError('Disk reserve')
                lengths=list(map(len,data))
                with dest.open('wb') as f:
                    f.write(struct.pack('<II',int(key),n))
                    f.write(directory.pack(*lengths))
                    for layer in data:
                        f.write(layer)
            else:
                lengths=list(prior)
            sizes[key]=lengths
            count+=sum(x>0 for x in lengths)
            size+=dest.stat().st_size
            gaps+=lengths.count(0)
            print(key,count,'analyses',size,'bytes',gaps,'missing',round(time.monotonic()-clock),'s',flush=True)
            del data
    emit('AnalysisIndex','GFS analyses at 00, 06, 12, 18 UTC, monthly gzip member lengths. Zero = missing source.',
         analysisLayers=sizes)

# NCEI GridSat-B1 v02r01. Only irwin_cdr has CDR quality. This is
# brightness temperature, not air temperature or a cloud fraction.
SAT='https://noaa-cdr-gridsat-b1-pds.s3.amazonaws.com/data/'
SKY_WIDTH, SKY_HEIGHT=2560, 1000


def infrared(t):
    import h5py
    hour=int(t.timestamp()//3600)
    key=t.strftime('%Y/GRIDSAT-B1.%Y.%m.%d.%H.v02r01.nc')
    buf=download(SAT+key,96_000_000)
    with h5py.File(io.BytesIO(buf),'r') as h:
        a=h['irwin_cdr']
        if (a.shape!=(1,2000,5143) or h['time'][0]!=hour or
            h['time'].attrs['units']!=b'hours since 1970-01-01 00:00:00' or
            a.attrs['units']!=b'Kelvin' or
            not np.allclose(a.attrs['scale_factor'],.01) or not np.allclose(a.attrs['add_offset'],200)
            or not np.allclose(h['lat'][:],np.arange(2000)*.07-70,atol=.00005)
            or not np.allclose(h['lon'][:],np.arange(5143)*.07-180,atol=.00005)):
            raise ValueError(f'GridSat field changed {t}')
        raw=a[0]
        lo,hi=a.attrs['valid_range']
        mask=(raw!=a.attrs['_FillValue'][0])&(raw>=(lo-200)*100)&(raw<=(hi-200)*100)
    # Average the observed IR temperatures in each footprint. Row zero
    # centres at 69.895° N. Only the valid pixels enter the denominator.
    # Binning by longitude absorbs the extra 0.01° of the source grid.
    count=int(mask.sum())
    cuts=np.ceil(np.arange(SKY_WIDTH)*360/(SKY_WIDTH*.07)-1.e-9).astype('i4')
    def aggregate(x):
        return np.add.reduceat(x[::2]+x[1::2],cuts,axis=1,dtype='i4')[::-1]
    n=aggregate(mask.astype('u1'))
    a=aggregate(np.where(mask,raw,0).astype('i4'))
    # Bin 0 reserved for missing, 1..236 store 140..375 K.
    ir=np.where(n>0,np.rint(61+.01*a/np.maximum(1,n)),0).astype('u1')
    if n.sum()!=count or (ir[n>0]==0).any() or ir.max()>236:
        raise ValueError(f'GridSat aggregation {t}')
    delta=ir.copy()
    delta[:,1:]-=ir[:,:-1]
    packed=gzip.compress(delta.tobytes(),compresslevel=3,mtime=0)
    decoded=np.frombuffer(gzip.decompress(packed),'u1').reshape(ir.shape)
    if not np.array_equal(np.cumsum(decoded,axis=1,dtype='u1'),ir):
        raise ValueError(f'GridSat verification {t}')
    return packed,count,int((ir>0).sum()),len(buf)


def detailed():
    """Quarter-degree column analyses only during the IR validation windows.

    Supplement the 3-year 1-degree series. Download the first 16 cloud,
    visibility, temperature and wind bands, retaining both guard times.
    """
    import shutil
    from functools import partial
    windows=[('2025-07-06',1),('2026-09-11',7),('2026-11-15',7)]
    windows.extend((f'{year}-{month:02d}-11',1) for year in (2024,2025,2026) for month in (1,4,7,10))
    idx=[]
    start=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for day,n in windows:
            centre=dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc)
            ts=[centre+dt.timedelta(hours=6*i) for i in range(-1,n*4+2)]
            d=day.replace('-','')
            dest=ENGINE/f'RelationCloudSynoptic{d}.bin'
            n=len(ts)
            directory=struct.Struct('<'+str(n)+'I')
            prior=[0]*n
            data=[b'']*n
            if dest.exists():
                with dest.open('rb') as f:
                    stamp,length=struct.unpack('<II',f.read(8))
                    if stamp!=int(d) or n!=length:
                        raise ValueError('Analysis inventory version')
                    prior=directory.unpack(f.read(directory.size))
                    if sum(prior)+8+directory.size!=dest.stat().st_size:
                        raise ValueError('Analysis block size')
                    data=[f.read(k) for k in prior]
            if not all(prior):
                todo=[i for i in range(n) if prior[i]==0]
                for i,buf in zip(todo,pool.map(partial(analysed,fine=True),[ts[i] for i in todo])):
                    data[i]=buf
                if shutil.disk_usage(ENGINE).free<11*1024**3:
                    raise OSError('Disk reserve')
                with dest.open('wb') as f:
                    f.write(struct.pack('<II',int(d),n))
                    f.write(directory.pack(*map(len,data)))
                    for layer in data:f.write(layer)
            offset=8+directory.size
            for t,blob in zip(ts,data):
                if blob:idx.append([int(t.timestamp()/3600),d,offset,len(blob)])
                offset+=len(blob)
            print(day,len(idx),'analyses',sum(r[3] for r in idx),'bytes',data.count(b''),'missing',
                  round(time.monotonic()-start),'s',flush=True)
            del data
    emit('SynopticIndex','GFS analyses at 0.25 degrees. UTC, block, offset, length.',fineLayers=sorted(idx))


def brightness():
    """Satellite overlap with the station and forecast tests. h5py 3.15.1."""
    import shutil
    windows=[('2025-07-06',1),('2026-09-11',7),('2026-11-15',7)]
    windows.extend((f'{year}-{month:02d}-11',1) for year in (2024,2025,2026) for month in (1,4,7,10))
    index=[]
    total=0
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for day,n in windows:
            start=dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc)
            dates=[start+dt.timedelta(hours=3*j) for j in range(-1,8*n+1)]
            for i in range(0,len(dates),10):
                period=dates[i:i+10]
                name=day.replace('-','')+str(i//10)
                dest=ENGINE/f'RelationCloudSatellite{name}.bin'
                # Embedded time, length and source counts permit resuming a
                # multi-day run. Do not mix different dates or populations.
                entry=struct.Struct('<5I')
                if dest.exists():
                    with dest.open('rb') as f:
                        if f.read(8)!=b'GGSAT001':
                            raise ValueError('GridSat version')
                        rows=[entry.unpack(f.read(entry.size)) for _ in period]
                        if dest.stat().st_size!=f.tell()+sum(row[1] for row in rows):
                            raise ValueError('GridSat length')
                else:
                    if shutil.disk_usage(ENGINE).free<11*1024**3:
                        raise OSError('Disk reserve')
                    result=list(pool.map(infrared,period))
                    rows=[(int(t.timestamp()/3600),len(data),used,valid,size)
                          for t,(data,used,valid,size) in zip(period,result)]
                    with dest.open('wb') as f:
                        f.write(b'GGSAT001')
                        for row in rows:
                            f.write(entry.pack(*row))
                        for data,*_ in result:
                            f.write(data)
                    del result
                offset=8+len(rows)*entry.size
                for t,(hour,size,used,valid,source) in zip(period,rows):
                    if int(t.timestamp()//3600)!=hour:raise ValueError('GridSat UTC')
                    index.append((hour,name,offset,size,used,valid))
                    total+=source
                    offset+=size
                print(day,len(index),'frames',sum(r[3] for r in index),'bytes',
                      'valid',sum(r[4] for r in index),'source bytes',total,flush=True)
    emit('SatelliteIndex','GridSat-B1 irwin_cdr. UTC, block, offset, length, valid source and reduced samples.',
         satellite=sorted(index))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    actions = {'global': global_weather, 'stations': stations, 'metar': metars, 'monthly': monthly, 'synoptic':synoptic, 'refresh':update_observations, 'analyses':analyses, 'brightness':brightness, 'detailed':detailed}
    parser.add_argument('action', choices=actions)
    actions[parser.parse_args().action]()
