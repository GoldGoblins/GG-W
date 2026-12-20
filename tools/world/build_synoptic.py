"""NOAA GHCNh by-year parquet -> local minute-indexed weather atlas.

Each report keeps its actual UTC minute. This is a derived, filtered subset
of elements, not the unmodified NOAA product. Field meanings and QC tables:
https://registry.opendata.aws/noaa-ghcnh/  (v1.1.0, sections IV–VI and IX).
A separate index lets the simulation load a handful of compressed station
series. Download only when explicitly rebuilding the shipped data.
"""
import argparse
import concurrent.futures
import csv
import datetime as dt
import gzip
import http.client
import io
import json
import math
from pathlib import Path
import re
import struct
import sys
import tempfile
import threading
import time
from urllib.parse import urlencode

import duckdb
import numpy as np

from build_history import ENGINE, download

sys.path.insert(0,str(ENGINE.parents[2]))
from backend.test_artifact_budget import ArtifactBudget
import xml.etree.ElementTree as ET

GHCN='https://noaa-ghcnh-pds.s3.us-east-1.amazonaws.com/'


def objects(year):
    params={'list-type':2,'prefix':f'hourly/access/by-year/{year}/parquet/'}
    files=[]
    while True:
        doc=ET.fromstring(download(GHCN+'?'+urlencode(params)))
        files.extend((a.findtext('{*}Key'),int(a.findtext('{*}Size')),a.findtext('{*}LastModified')[:10])
                     for a in doc.findall('{*}Contents') if a.findtext('{*}Key').endswith('.parquet'))
        key=doc.findtext('{*}NextContinuationToken')
        if not key:
            return files
        params['continuation-token']=key


# Units are 0.1 C, 0.1 hPa, degrees, 0.1 m/s, %, metres, oktas and
# hundredths of a millimetre. Visibility (metres) uses two lanes.
# Base of lowest cloud is different from the ceiling (BKN or worse).
fields = [
    ('temperature',10,-95,65),
    ('dew_point_temperature',10,-110,60),
    ('station_level_pressure',10,280,1120),
    ('sea_level_pressure',10,835,1115),
    ('wind_direction',1,0,360),
    ('wind_speed',10,0,155),
    ('wind_gust',10,0,155),
    ('relative_humidity',1,0,100),
    ('visibility',1000,0,640),
    ('ceiling_height',1,0,21999),
    ('sky_condition',1,0,8),
    ('sky_condition_baseht',1,0,21999),
    ('precipitation',100,0,600),
    ('precipitation_5_minute',100,0,200),
    ('precipitation_15_minute',100,0,350),
]
# 0xFFFF is null. A positive offset avoids collisions for negative T.
columns = [
    "date_diff('minute',make_date(try_cast(year as integer),1,1),try_cast(date as timestamp)) as minute_utc",
    'STATION','LATITUDE','LONGITUDE','ELEVATION','Station_name']
quality = []
for k,(name,scale,a,b) in enumerate(fields):
    value = name
    flag = f"coalesce({name}_Quality_Code,'')"
    if name=='sky_condition':
        value = f"split_part({name},';',1)"
        flag = f"split_part({flag},';',1)"
    # 5 means 'removed' on source 22x. Preserve the distinction
    # between stringent checks and gross-limits/derived/no QC.
    legacy = f"({name}_Source_Code in ('313','314','315','322','335','343','344','346'))"
    accept = f"({flag} in ('','0','1','4','9') or ({legacy} and {flag} in ('5','A','U','P','M','R')))"
    strong = f"({flag}='1' or ({legacy} and {flag}='5'))"
    if name=='wind_direction':
        accept += " and coalesce(wind_direction_Measurement_Code,'')<>'V'"
    if name.startswith('precipitation'):
        accept += f" and coalesce({name}_Measurement_Code,'') not in ('1','a','.')"
    columns.append(f"if({accept},try_cast({value} as double),null) as f{k}")
    quality.append(f"if({strong},{1<<k},0)")
columns.append('+'.join(quality)+" as quality")
columns.append("""(case when precipitation_Measurement_Code='T' then 1 else 0 end
    + case when relative_humidity_Measurement_Code='D' then 2 else 0 end
    + case when wind_direction_Measurement_Code='V' then 4 else 0 end
    + case when visibility_Measurement_Code='M' then 8 else 0 end
    + case when wind_speed_Measurement_Code='H' then 16 else 0 end
    + case when wind_speed_Measurement_Code='R' then 32 else 0 end
    + case when wind_speed_Measurement_Code='T' then 64 else 0 end
    + case when precipitation_5_minute_Measurement_Code='T' then 128 else 0 end
    + case when precipitation_15_minute_Measurement_Code='T' then 256 else 0 end) as marks""")
query = 'select '+','.join(columns)+' from read_parquet(?)'


def compress_file(path, db, code, year, entry):
    rows = db.execute(query,[str(path)]).fetchnumpy()
    minute = rows['minute_utc']
    # A truncated trailing row in some source files has no timestamp.
    # Retain every dated row, report the count we could not place on a
    # timeline and keep the station / year checks on all surviving rows.
    unplaced=int(np.ma.count_masked(minute))
    if unplaced:
        keep=~np.ma.getmaskarray(minute)
        rows={k:col[keep] for k,col in rows.items()}
        minute=np.asarray(rows['minute_utc'])
    n = len(minute)
    if n==0:
        return None
    if (np.ma.is_masked(minute) or minute.min()<0 or minute.max()>=
            (dt.date(year+1,1,1)-dt.date(year,1,1)).days*1440 or
            np.any(rows['STATION']!=code)):
        raise ValueError('Station or time range')
    if (minute[1:]<minute[:-1]).any():
        order=np.argsort(minute,kind='stable')
        rows={k:col[order] for k,col in rows.items()}
        minute=rows['minute_utc']
    x,y,z = [entry.get(k) or rows[k][0] for k in ('LONGITUDE','LATITUDE','ELEVATION')]
    x,y = round(float(x),5),round(float(y),5)
    z = None if z is None or float(z)<-500 or float(z)>9000 else round(float(z),1)
    if not -180<=x<=180 or not -90<=y<=90:
        raise ValueError('Station coordinates')
    label = entry.get('NAME') or str(rows['Station_name'][0])
    station = [code,label,x,y,z,entry.get('ICAO',''),entry.get('ISO_CODE','')]
    # Two unsigned words for minute of year and visibility. Zigzag is
    # unnecessary, modular column differences followed by octet splitting
    # encode both missing runs and steady sampling intervals efficiently.
    tracks = [minute,minute>>16]
    present = np.zeros(n,np.uint16)
    for k,(_,scale,lo,hi) in enumerate(fields):
        x=np.ma.filled(rows[f'f{k}'],np.nan)
        v=np.where((x>=lo)&(x<=hi),np.rint(x*scale)+(1200 if k<=1 else 0),-1).astype(np.int32)
        present |= (v>=0).astype(np.uint16)<<k
        tracks.append(v)
        if k==8:
            tracks.append(v>>16)
    tracks.extend((rows['quality']&present,rows['marks']))
    packed=np.asarray(tracks,dtype='<u2')
    stride=packed.shape[0]
    if stride!=20:
        raise ValueError('Station packing')
    packed[:,1:] -= packed[:,:-1]
    raw=packed.view('u1').reshape(stride,n,2).transpose(0,2,1).tobytes()
    data=gzip.compress(raw,compresslevel=3,mtime=0)
    # The differences are reversible, including the 0xffff sentinels.
    check=np.frombuffer(gzip.decompress(data),'u1').reshape(stride,2,n).transpose(0,2,1).copy().view('<u2')[:,:,0]
    np.cumsum(check,axis=1,dtype='<u2',out=check)
    if not np.array_equal(check,np.asarray(tracks,dtype='<u2')):
        raise ValueError('Minute round trip')
    stats=[int(minute[0]),int(minute[-1]),n,int(np.count_nonzero(minute%60)),
           int(np.count_nonzero(present)),int(np.count_nonzero((present&57)==57)),
           int(np.count_nonzero((present&185)==185))]
    if unplaced:
        stats.append(unplaced)
    return station,stats,data


local = threading.local()


def retrieve(item, year):
    key,estimate,modified = item
    pattern = rf'hourly/access/by-year/{year}/parquet/GHCNh_([A-Za-z0-9_-]+)_{year}\.parquet'
    m = re.fullmatch(pattern,key)
    if not m or not 1<=estimate<=12_000_000:
        raise ValueError('Unexpected public object')
    code=m[1]
    for attempt in range(5):
        try:
            if not getattr(local,'http',None):
                local.http=http.client.HTTPSConnection('noaa-ghcnh-pds.s3.us-east-1.amazonaws.com',timeout=50)
            local.http.request('GET','/'+key)
            res=local.http.getresponse()
            raw=res.read(12_000_001)
            if res.status!=200 or len(raw)>12_000_000 or raw[:4]!=b'PAR1' or raw[-4:]!=b'PAR1':
                raise OSError('Incomplete NOAA data')
            break
        except (OSError,http.client.HTTPException):
            if getattr(local,'http',None):
                local.http.close()
                local.http=None
            if attempt==4:
                raise
            time.sleep(2**attempt)
    return key,raw,modified,code


def process(downloaded, year, table, directory):
    key,raw,modified,code=downloaded.result()
    if not hasattr(local,'db'):
        local.db=duckdb.connect(':memory:',config={'threads':1,'memory_limit':'320MB',
                                                  'temp_directory':'','allow_unsigned_extensions':False})
        local.db.execute("pragma disable_optimizer")
    p=directory/f'{threading.get_ident()}.parquet'
    p.write_bytes(raw)
    result=compress_file(p,local.db,code,year,table.get(code,{}))
    return key,len(raw),modified,result

# Small independent, restartable groups. Do not copy the station archive
# into the app's initial JS heap or retain the parquet tree as scratch.
block = 768
version = 1


def open_block(path):
    if not path.exists():
        return None
    with path.open('rb') as f:
        f.seek(-4,2)
        n=struct.unpack('<I',f.read(4))[0]
        if n>2_000_000:
            raise ValueError('Weather catalogue trailer')
        f.seek(-4-n,2)
        end=f.tell()
        head=json.loads(gzip.decompress(f.read(n)))
    if head['v']!=version or head['length']!=end:
        raise ValueError('Weather catalogue version or size')
    return head


def assemble(path,items,year,table,pool,db,work):
    head=open_block(path)
    keys=[key for key,_,_ in items]
    if head and head['keys']!=keys:
        raise ValueError('Source inventory changed. Rebuild a new release separately.')
    if head and not head['gaps']:
        return head
    jobs={}
    keep={} if not head else {i:s for i,s in enumerate(head['records']) if s is not None}
    def start(i):
        if i<len(items) and i not in keep:
            jobs[i]=db.submit(process,pool.submit(retrieve,items[i],year),year,table,work.path)
    for i in range(18):
        start(i)
    payload=bytearray()
    records=[]
    gaps=[]
    status={}
    with (path.open('rb') if head else io.BytesIO()) as old:
        for i,k in enumerate(keys):
            if i%50==0:
                work.check_budget()
            if i in keep:
                site,stats,offset,n,size,stamp=keep[i]
                old.seek(offset)
                data=old.read(n)
                if len(data)!=n:
                    raise ValueError('Incomplete series')
            else:
                try:
                    key,size,stamp,result=jobs.pop(i).result()
                    if key!=k:
                        raise ValueError('Wrong station')
                    if not result:
                        raise ValueError('No rows')
                    site,stats,data=result
                except (KeyError,ValueError,TypeError,OverflowError,OSError,http.client.HTTPException,duckdb.Error) as exc:
                    category=type(exc).__name__
                    if category not in status:
                        print('check',k.split('/')[-1],category,str(exc).splitlines()[0][:95],flush=True)
                    status[category]=status.get(category,0)+1
                    gaps.append(i)
                    records.append(None)
                    start(i+18)
                    continue
            start(i+18)
            records.append([site,stats,len(payload),len(data),size,stamp])
            payload.extend(data)
    if len(gaps)>len(items)*.4 and len(gaps)>5:
        raise ValueError('Unexpected proportion missing. Check data availability and schema.')
    work.check_budget()
    head=dict(v=version,keys=keys,length=len(payload),gaps=gaps,records=records)
    index=gzip.compress(json.dumps(head,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode(),mtime=0)
    # Write a block only after the station streams pass the decoder check.
    with path.open('wb') as f:
        f.write(payload)
        f.write(index)
        f.write(struct.pack('<I',len(index)))
    return head


def station_build(years):
    start=time.monotonic()
    raw=download(GHCN+'hourly/doc/ghcnh-station-list.csv')
    table={row['GHCN_ID']:row for row in csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))}
    with ArtifactBudget(Path(tempfile.gettempdir())) as w, \
         concurrent.futures.ThreadPoolExecutor(8) as pool, \
         concurrent.futures.ThreadPoolExecutor(2) as db:
        for yr in years:
            files=sorted(objects(yr))
            print(yr,len(files),'station files',flush=True)
            if len(files)<10000:
                raise ValueError('Incomplete yearly inventory')
            count=total=miss=0
            for i in range(0,len(files),block):
                path=ENGINE/f'RelationCloudWeather{yr}_{i//block:02d}.bin'
                meta=assemble(path,files[i:i+block],yr,table,pool,db,w)
                miss+=len(meta['gaps'])
                count+=sum(r[1][2] for r in meta['records'] if r)
                total+=sum(r[4] for r in meta['records'] if r)
                print(yr,i//block,count,'reports',miss,'missing',total,'source bytes',
                      path.stat().st_size,'packed bytes',round(time.monotonic()-start),'s',flush=True)
    station_index(years)


def station_index(years):
    catalogue={}
    total_bytes=0
    for yr in years:
        records=[]
        lost=[]
        summary=np.zeros(7,np.int64)
        unplaced=0
        for group,path in enumerate(sorted(ENGINE.glob(f'RelationCloudWeather{yr}_??.bin'))):
            if not path.name.endswith(f'_{group:02d}.bin'):
                raise ValueError('Missing station block')
            head=open_block(path)
            total_bytes+=path.stat().st_size
            for key,rec in zip(head['keys'],head['records']):
                if not rec:
                    lost.append(key.split('/')[-1])
                    continue
                site,stats,offset,n,_,_=rec
                summary+=stats[:7]
                unplaced+=stats[7] if len(stats)>7 else 0
                records.append([*site,group,offset,n,*stats])
        if not records:
            raise ValueError('No station series')
        print(yr,len(records),'station years',summary[2:].tolist(),len(lost),'gaps',lost[:6],unplaced,'undated rows',flush=True)
        catalogue[str(yr)]={'sites':records,'gaps':lost,'unplaced':unplaced}
    index=gzip.compress(json.dumps(dict(v=version,years=catalogue),ensure_ascii=False,allow_nan=False,
                                   separators=(',',':')).encode('utf-8'),mtime=0)
    (ENGINE/'RelationCloudStationIndex.bin').write_bytes(index)
    print(total_bytes,'data bytes',len(index),'index bytes')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--index',action='store_true')
    ap.add_argument('--years',type=int,nargs='+',default=[2024,2025,2026])
    opt=ap.parse_args()
    (station_index if opt.index else station_build)(opt.years)
