"""Bounded public safetensors reader for Logiklabb. No model code or disk cache."""
from __future__ import annotations

import argparse
import base64
import collections
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import struct
import time
import urllib.error
import urllib.parse
import urllib.request

from tools.world.build_lab_teachers import page_bytes, ternary, xyz

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'qml/components/engine/RelationCloudWeightPages.js'
REPOS = {'qwen': 'Qwen/Qwen3-235B-A22B', 'deepseek': 'deepseek-ai/DeepSeek-R1'}
WIDTH = {'BF16': 2, 'F8_E4M3': 1, 'F32': 4}
LIMIT = 2**20


def allowed(url):
    u = urllib.parse.urlsplit(url)
    return (u.scheme == 'https' and u.username is None and u.port in (None, 443) and
            (u.hostname == 'huggingface.co' or (u.hostname or '').endswith(('.hf.co', '.huggingface.co'))))


class PublicFiles(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise ValueError('Unexpected public model host')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, size, offset=None, total=None, *, large_weights=False):
    limit = 16 * LIMIT if large_weights and offset is not None else LIMIT
    if not allowed(url) or not 0 < size <= limit:
        raise ValueError('Invalid source or request size')
    headers = {'Accept-Encoding': 'identity', 'User-Agent': 'Logiklabb/211'}
    if offset is not None:
        if offset < 0 or offset+size > total:
            raise ValueError('Range outside shard')
        span = f'{offset}-{offset+size-1}'
        headers['Range'] = 'bytes=' + span
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.build_opener(PublicFiles()).open(request, timeout=60 if large_weights else 18) as reply:
                if offset is not None and (reply.status != 206 or
                        reply.headers.get('Content-Range') != f'bytes {span}/{total}'):
                    raise ValueError('Unverified byte range')
                buf = reply.read(size+1)
                if len(buf) > size or (offset is not None and len(buf) != size):
                    raise ValueError('Wrong payload size')
                return buf
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError(f'Model download HTTP {error.code}') from None
        except (OSError, urllib.error.URLError):
            if attempt == 2:
                raise RuntimeError('Model source unavailable') from None
        time.sleep(2**(attempt+1))


def file_name(alias, index, count):
    width = 5 if alias == 'qwen' else 6
    return f'model-{index:05d}-of-{count:0{width}d}.safetensors'


def url_for(alias, revision, index, count):
    if not re.fullmatch('[a-f0-9]{40}', revision) or not 1 <= index <= count:
        raise ValueError('Invalid file reference')
    return f'https://huggingface.co/{REPOS[alias]}/resolve/{revision}/'+file_name(alias,index,count)


def encode_exact(block, page):
    if not 0 < len(block) <= 400:
        raise ValueError('Expected 1–400 bytes')
    return page_bytes(ternary(len(block),6) + ternary(int.from_bytes(block,'little'),2026),page)


def decode_exact(encoded, page):
    buf = base64.b64decode(encoded, validate=True)
    if len(buf) != 512:
        raise ValueError('Invalid XYZ length')
    def digit(i):
        loc = xyz(i,page)
        return buf[loc//4] >> (2*(loc%4)) & 3
    size = sum(3**i * digit(i) for i in range(6))
    if not 0 < size <= 400:
        raise ValueError('Invalid XYZ length')
    n = 0
    for i in range(2031,5,-1):
        n = n*3+digit(i)
    block = n.to_bytes(size,'little')
    if encode_exact(block,page) != encoded:
        raise ValueError('Damaged XYZ page')
    return block


def capture(job):
    import numpy as np
    alias,rev,index,count,total = job
    url = url_for(alias,rev,index,count)
    try:
        # One bounded read generally covers the header and the first block.
        buf = fetch(url,min(131072,total),0,total)
        begin = 8+int.from_bytes(buf[:8],'little')
        if not 9 < begin <= LIMIT-8192:
            raise ValueError('Invalid safetensors header')
        if len(buf) < begin+8192:
            buf = fetch(url,begin+8192,0,total)
        header = json.loads(buf[8:begin])
        tensors = sorted((row['data_offsets'],name,row['dtype']) for name,row in header.items() if name!='__metadata__')
        sizes = collections.Counter()
        cursor = 0
        for (start,end),name,dtype in tensors:
            if start != cursor or end<=start or (end-start)%WIDTH[dtype]:
                raise ValueError('Non-contiguous tensor storage')
            cursor = end
            sizes[dtype] += (end-start)//WIDTH[dtype]
        if cursor+begin != total:
            raise ValueError('Invalid tensor extent')
        (start,end),name,dtype = next(t for t in tensors if t[0][1]-t[0][0]>=2032*WIDTH[t[2]] and t[2] in ('BF16','F8_E4M3'))
        size = 2032*WIDTH[dtype]
        raw = buf[begin+start:begin+start+size]
        if len(raw)!=size:
            raw = fetch(url,size,begin+start,total)
        # One real lossless block, plus a separate fitted ternary codebook.
        lossless = encode_exact(raw[:400],index)
        if decode_exact(lossless,index)!=raw[:400]:
            raise ValueError('Reversible read failed')
        # F8 observations use stored units. Matrix export applies inverse scales.
        w = decode_values(raw,dtype).astype('float64')
        fitted, gains = fit_rows(w[None,:])
        codes, gain = fitted[0], float(gains[0,0])
        error = float(np.linalg.norm(w-codes*gain)/max(1e-30,np.linalg.norm(w)))
        packed = page_bytes((codes.astype(int)+1).tolist(),index)
        return [total,begin,start,name,dtype,lossless,packed,round(gain,10),round(error,6),dict(sizes)]
    except Exception as exc:
        print(alias,index,'failed',type(exc).__name__,str(exc)[:65] if isinstance(exc,(ValueError,RuntimeError)) else '',flush=True)
        return None


def build():
    result = {}
    for alias,repo in REPOS.items():
        meta = json.loads(fetch(f'https://huggingface.co/api/models/{repo}?blobs=true',LIMIT))
        rev = meta['sha']
        files = {f['rfilename']:f['size'] for f in meta['siblings'] if f['rfilename'].endswith('.safetensors')}
        n=len(files)
        jobs=[(alias,rev,i,n,files[file_name(alias,i,n)]) for i in range(1,n+1)]
        rows=[]
        with ThreadPoolExecutor(max_workers=2) as pool:
            for i,row in enumerate(pool.map(capture,jobs),1):
                rows.append(row)
                if i%20==0:print(alias,i,'/',n,flush=True)
        if not all(rows):
            raise RuntimeError('Incomplete model directory')
        result[alias]={'revision':rev,'rows':rows}
        print(alias,n,'shards, raw payload',sum(r[0]-r[1] for r in rows),
              'values',sum(sum(r[9].values()) for r in rows),flush=True)
    text = json.dumps(result,separators=(',',':'))
    OUT.write_text('// Public model directory and per-shard samples. See tools/world/weight_pages.py.\nexport const weights='+text+';\n',encoding='utf-8',newline='\n')


def read_block(alias,shard,page):
    item=json.loads(OUT.read_text('utf-8').split('export const weights=')[1].strip()[:-1])[alias]
    url=url_for(alias,item['revision'],shard,len(item['rows']))
    total,begin=item['rows'][shard-1][:2]
    offset=begin+400*page
    if page<0 or offset>=total:
        raise ValueError('Block outside tensor data')
    raw=fetch(url,min(total-offset,400),offset,total)
    encoded=encode_exact(raw,page)
    if decode_exact(encoded,page)!=raw:
        raise ValueError('Bad round trip')
    return encoded


def decode_values(raw, dtype):
    import numpy as np
    if dtype == 'BF16':
        values = (np.frombuffer(raw, '<u2').astype('<u4') << 16).view('<f4')
    elif dtype == 'F32':
        values = np.frombuffer(raw, '<f4')
    elif dtype == 'F8_E4M3':
        u = np.frombuffer(raw, 'u1')
        exp, frac = (u >> 3) & 15, u & 7
        if np.any((u & 127) == 127):
            raise ValueError('Invalid FP8 value')
        values = np.ldexp((exp != 0) + frac/8, np.maximum(exp,1).astype(int)-7)*np.where(u>>7,-1.,1.)
    else:
        raise ValueError('Unexpected dtype')
    if not np.all(np.isfinite(values)):
        raise ValueError('Non-finite weights')
    return values


def fit_rows(block):
    import numpy as np
    gain = np.mean(np.abs(block), axis=1, keepdims=True)
    for _ in range(16):
        sel = np.abs(block) > gain/2
        gain = (np.abs(block)*sel).sum(axis=1, keepdims=True)/np.maximum(sel.sum(axis=1, keepdims=True),1)
    if not np.all(np.isfinite(gain)):
        raise ValueError('Invalid gain')
    return np.where(np.abs(block)>gain/2,np.sign(block),0).astype(np.int8), gain


def matrix_chunks(alias, shard, name, first=0, count=None):
    """Fit bounded sets of consecutive rows, retaining no earlier rows."""
    import numpy as np
    item=json.loads(OUT.read_text('utf-8').split('export const weights=')[1].strip()[:-1])[alias]
    rows=item['rows']
    url=url_for(alias,item['revision'],shard,len(rows))
    total,begin=rows[shard-1][:2]
    hdr=json.loads(fetch(url,begin-8,8,total))
    if not re.fullmatch(r'[A-Za-z0-9_.]{1,192}', name) or name not in hdr or name=='__metadata__':
        raise ValueError('Unknown tensor in this shard')
    tensor=hdr[name]
    shape=tensor['shape']
    if len(shape) not in (1,2):
        raise ValueError('Expected a vector or matrix')
    height,width=([1]+shape)[-2:]
    dtype=tensor['dtype']
    step=WIDTH[dtype]*width
    start,end=tensor['data_offsets']
    if not (1<=width<=32768 and 0<=start<end<=total-begin and end-start==height*step):
        raise ValueError('Invalid tensor dimensions')
    if count is None:
        count=height-first
    if first<0 or count<1 or first+count>height:
        raise ValueError('Requested rows outside tensor')
    # DeepSeek-R1 FP8 uses one inverse scale per 128x128 block. Missing
    # scale data must stop conversion rather than silently change units.
    if dtype=='F8_E4M3':
        scale=hdr.get(name+'_scale_inv',{})
        h,w=(height+127)//128,(width+127)//128
        if scale.get('dtype')!='F32' or scale.get('shape')!=[h,w]:
            raise ValueError('Missing FP8 inverse scales in this shard')
        a,b=scale['data_offsets']
        if not (0<=a<b<=total-begin and b-a==4*w*h and b-a<=LIMIT):
            raise ValueError('Invalid FP8 scale extent')
        inv=decode_values(fetch(url,b-a,begin+a,total),'F32').reshape(h,w)
        if np.any(inv<=0):
            raise ValueError('Nonpositive FP8 scale')
    yield dict(format='gg.xyz.rows.1',model=alias,shard=shard,name=name,
               first=first,height=count,width=width,dtype=dtype,revision=item['revision'])
    capacity=min(1024,262144//width)
    for r in range(first,first+count,capacity):
        k=min(capacity,first+count-r)
        block=decode_values(fetch(url,step*k,begin+start+step*r,total),dtype).reshape(k,width)
        if dtype=='F8_E4M3':
            block*=inv[np.arange(r,r+k)[:,None]//128,np.arange(width)//128]
        codes,gain=fit_rows(block)
        residual=block-codes*gain
        packed=(codes.ravel()+1).tolist()
        pages=[page_bytes(packed[i:i+2032],i//2032) for i in range(0,len(packed),2032)]
        chunk=dict(first=r,width=width,height=k,scales=gain.ravel().tolist(),pages=pages,
                   energy=float(np.sum(block**2,dtype=np.float64)),
                   error=float(np.sum(residual**2,dtype=np.float64)))
        del block,codes,residual,packed,gain
        yield chunk


def export_matrix(chunks, path):
    """Only publish a complete file. Never replace an existing user file."""
    import shutil
    header=next(chunks)
    h,w=header['height'],header['width']
    cap=min(1024,262144//w)
    estimate=1024+((h*w+2031)//2032+(h+cap-1)//cap)*690+40*h+256*((h+cap-1)//cap)
    if path.suffix!='.ggxyz' or estimate+10*1024**3>shutil.disk_usage(path.parent).free:
        raise ValueError('Expected a new .ggxyz file with enough space plus 10 GiB reserve')
    def put(stream,obj):
        stream.write(json.dumps(obj,allow_nan=False,separators=(',',':'))+'\n')
    stream=path.open('x',encoding='utf-8',newline='\n')
    try:
        with stream:
            put(stream,header)
            row=header['first']
            for chunk in chunks:
                if chunk['first']!=row or chunk['width']!=w:
                    raise ValueError('Discontinuous row stream')
                put(stream,chunk)
                row+=chunk['height']
            if row!=header['first']+h:
                raise ValueError('Incomplete tensor')
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    print(header['model'],h,'x',w,'packed bytes',path.stat().st_size)


def train_routers():
    """Stream two complete expert-routing matrices. No shard is written to disk."""
    import numpy as np
    book=json.loads(OUT.read_text('utf-8').split('export const weights=')[1].strip()[:-1])
    output={}
    for alias,shard,layer,shape in [('qwen',1,0,(128,4096)),('deepseek',4,4,(256,7168))]:
        item=book[alias]
        rows=item['rows']
        url=url_for(alias,item['revision'],shard,len(rows))
        total,begin=rows[shard-1][:2]
        hdr=json.loads(fetch(url,begin-8,8,total))
        name=f'model.layers.{layer}.mlp.gate.weight'
        tensor=hdr[name]
        start,end=tensor['data_offsets']
        height,width=shape
        if tensor['dtype']!='BF16' or tensor['shape']!=list(shape) or end-start!=2*height*width:
            raise ValueError('Unexpected gate dimensions')
        def bf16(buf):
            return (np.frombuffer(buf,'<u2').astype('<u4')<<16).view('<f4')
        # Vectors from the public embedding table never tune the codebook.
        # Used only as numerical test inputs, not full model activations.
        n=32
        t0,b0=rows[0][:2]
        inp=bf16(fetch(url_for(alias,item['revision'],1,len(rows)),2*width*n,b0,t0)).reshape(n,width)
        scores=np.empty((height,n),np.float64)
        approx=np.empty_like(scores)
        scales=[]
        records=[]
        pending=[]
        error=energy=0.
        for r in range(0,height,32):
            # One request at a time, at most 448 KiB of original gate values.
            block=bf16(fetch(url,64*width,begin+start+2*r*width,total)).reshape(32,width)
            if not np.all(np.isfinite(block)):
                raise ValueError('Non-finite BF16 values')
            codes,gain=fit_rows(block)
            scales.extend(gain.ravel().tolist())
            error+=float(((block-codes*gain)**2).sum())
            energy+=float((block**2).sum())
            scores[r:r+32]=np.einsum('rc,nc->rn',block,inp)
            approx[r:r+32]=np.einsum('rc,nc->rn',codes*gain,inp)
            pending.extend((codes.ravel()+1).tolist())
            until=len(pending)//2032*2032
            for i in range(0,until,2032):
                records.append(page_bytes(pending[i:i+2032],len(records)))
            pending=pending[until:]
            del block,codes
        if pending:
            records.append(page_bytes(pending,len(records)))
        stats={'weightError':(error/energy)**.5,
               'projectionError':float(np.linalg.norm(scores-approx)/np.linalg.norm(scores)),
               'top':int((scores.argmax(axis=0)==approx.argmax(axis=0)).sum()),'count':n}
        print(alias,shape,len(records),stats,flush=True)
        output[alias]=dict(name=name,shard=shard,width=width,height=height,
                           scales=scales,pages=records,stats=stats)
    OUT.with_name('RelationCloudGateData.js').write_text(
        '// Generated with tools.world.weight_pages routers. Ternary projections, not original weights.\n'
        'export const gates='+json.dumps(output,separators=(',',':'))+';\n',encoding='utf-8',newline='\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('model',choices=['build','routers',*REPOS])
    parser.add_argument('shard',nargs='?',type=int,default=1)
    parser.add_argument('page',nargs='?',type=int,default=0)
    parser.add_argument('--tensor',help='Tensor name in the selected shard')
    parser.add_argument('--first',type=int,default=0,help='First row, zero based')
    parser.add_argument('--rows',type=int,help='Row count, defaults to remaining rows')
    parser.add_argument('--out',type=Path,help='New .ggxyz file for /matris fil')
    args=parser.parse_args()
    if args.tensor or args.out or args.rows is not None or args.first:
        if not args.tensor or not args.out or args.model not in REPOS or args.page:
            parser.error('Choose qwen or deepseek, shard, --tensor and --out')
        export_matrix(matrix_chunks(args.model,args.shard,args.tensor,args.first,args.rows),args.out)
        raise SystemExit(0)
    if args.model=='build':
        build()
    elif args.model=='routers':
        train_routers()
    else:
        record=read_block(args.model,args.shard,args.page)
        print('XYZ verified:',len(decode_exact(record,args.page)),'bytes, 2048 trits, no local source file')
