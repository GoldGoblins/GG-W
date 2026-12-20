"""Fetch only required columns of the DR1 zall-pix HATS mirror, offline build only."""
import argparse
from pathlib import Path
import concurrent.futures as cf
import json
import re
import shutil
import time
import tempfile
from urllib.request import urlopen, Request

import duckdb

ROOT = 'https://huggingface.co/'
REPO = 'LSDB/desi-dr1-zcat'
WANT = [('TARGETID','ZWARN'),('SPECTYPE','TARGET_DEC'),('OBJTYPE','OBJTYPE'),
        ('GAIA_PHOT_G_MEAN_MAG','PARALLAX'),('ZCAT_PRIMARY','ZCAT_PRIMARY')]


def read(url, limit, interval=None):
    headers = {'User-Agent':'GG-Atlas/184 Python-urllib'}
    if interval:
        start, stop, total = interval
        headers['Range'] = f'bytes={start}-{stop-1}'
    for attempt in range(5):
        try:
            with urlopen(Request(url, headers=headers),timeout=65) as r:
                if interval and (r.status != 206 or r.getheader('Content-Range') != f'bytes {start}-{stop-1}/{total}'):
                    raise ValueError('Incorrect range')
                buf = r.read(limit+1)
                if len(buf)>limit or (interval and len(buf)!=limit):
                    raise ValueError('Invalid response length')
                return buf
        except Exception as exc:
            if attempt==4:
                raise RuntimeError(f'DESI download failed ({type(exc).__name__})') from None
            time.sleep(2**attempt)


def fetch(root, revision):
    if not re.fullmatch('[a-f0-9]{40}',revision):
        raise ValueError('Pin a published LSDB dataset revision')
    items = json.loads(read(ROOT+'api/datasets/'+REPO+'/tree/'+revision+'?recursive=true', 1000000))
    files = sorted((x['path'],x['size']) for x in items if re.fullmatch(
        r'dataset/Norder=\d+/Dir=\d+/Npix=\d+\.parquet',x['path']))
    if len(files)!=75:
        raise ValueError('Incomplete DESI mirror')
    def part(i,a,b):
        path,total = files[i]
        url = ROOT+'datasets/'+REPO+'/resolve/'+revision+'/'+path
        return read(url,b-a,(a,b,total))
    t = time.monotonic()
    root.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=root,prefix='desi-') as scratch, duckdb.connect(config={'threads':2,'memory_limit':'400MB','max_temp_directory_size':'0B'}) as db, cf.ThreadPoolExecutor(5) as pool:
        def ranges(i):
            total = files[i][1]
            return pool.submit(part,i,max(total-98304,0),total)
        tails = {i:ranges(i) for i in range(3)}
        total_in = used = 0
        for i,(_,size) in enumerate(files):
            if shutil.disk_usage(root).free<10*1024**3:
                raise OSError('Low scratch space')
            tail = tails.pop(i).result()
            path = root/f'pixel{i}.parquet'
            work = Path(scratch)/'columns.parquet'
            try:
                with work.open('wb') as out:
                    out.write(b'PAR1')
                    out.seek(size-len(tail))
                    out.write(tail)
                rows = db.execute("""SELECT path_in_schema, coalesce(dictionary_page_offset,data_page_offset),
                       total_compressed_size, row_group_num_rows FROM parquet_metadata(?)""",[str(work)]).fetchall()
                info = {name:(start,start+width) for name,start,width,n in rows}
                if len(rows)!=137 or len(info)!=137:
                    raise ValueError('Unexpected row groups')
                total_in += rows[0][3]
                if not path.exists():
                    futures = []
                    for first,last in WANT:
                        a,b = info[first][0],info[last][1]
                        if b<=a or b>size: raise ValueError('Parquet metadata')
                        if a<size-len(tail):
                            futures.append((a,pool.submit(part,i,a,b)))
                    if i+3<len(files): tails[i+3]=ranges(i+3)
                    with work.open('r+b') as out:
                        for a,future in futures:
                            out.seek(a)
                            out.write(future.result())
                    temp = Path(scratch)/'packing.parquet'
                    db.execute("""COPY (SELECT TARGETID AS id, TARGET_RA AS ra, TARGET_DEC AS dec,
                        Z AS val, ZERR AS err, PARALLAX AS plx, GAIA_PHOT_G_MEAN_MAG AS mag,
                        (GAIA_PHOT_BP_MEAN_MAG-GAIA_PHOT_RP_MEAN_MAG)::FLOAT AS colour,
                        (CASE SPECTYPE WHEN 'GALAXY' THEN 6 WHEN 'QSO' THEN 9 WHEN 'STAR' THEN 1 ELSE 0 END)::UTINYINT AS kind,
                        SURVEY, DELTACHI2::FLOAT AS quality FROM read_parquet($1)
                        WHERE ZCAT_PRIMARY AND OBJTYPE='TGT' AND ZWARN=0)
                        TO $2 (FORMAT PARQUET, COMPRESSION ZSTD)""",[str(work),str(temp)])
                    temp.replace(path)
                elif i+3<len(files): tails[i+3]=ranges(i+3)
                used+=db.execute('SELECT count(*) FROM read_parquet(?)',[str(path)]).fetchone()[0]
            finally:
                work.unlink(missing_ok=True)
            print(i+1,total_in,used,round(time.monotonic()-t,1),flush=True)
    if (total_in,used)!=(28425963,20415123): raise ValueError('Unexpected DR1 counts')


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('inputs',type=Path)
    cli.add_argument('--revision',default='1d66a33f05c62824bf88cc174e923d8b5607726d')
    args=cli.parse_args()
    fetch(args.inputs,args.revision)
