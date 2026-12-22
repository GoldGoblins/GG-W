"""Train compact, random-access Logiklabb XYZ projections from public MLP weights."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile
import time

import numpy as np

from backend.test_artifact_budget import ArtifactBudget
from tools.world import weight_pages as P

# A tile is 16 output neurons by 128 input columns (8 planes of 16).
# Each tile is independently reconstructible. 16 half scales, 410 radix-243
# bytes and a 16-bit sum to detect accidental damage.
MAGIC = b'GGXYZ212'
PAGE = 444
HEADER = struct.Struct('<8s6I4f4I')
SHAPES = {'qwen':(4096,1536,128,8), 'deepseek':(7168,18432,1,1)}
MAX_SCRATCH = 216 * 1024**3
CHUNK = 16 * 1024**2
N = 32


def unpack_tiles(data):
    pages=np.frombuffer(data,'u1').reshape(-1,PAGE)
    if not np.array_equal(pages[:,:442].sum(axis=1).astype('<u2'),pages[:,442:].copy().view('<u2').ravel()):
        raise ValueError('Tile checksum mismatch')
    values=pages[:,32:442]
    if (values>242).any() or (values[:,-1]>26).any():
        raise ValueError('Noncanonical trit')
    codes=(values[:,:,None]//np.array([1,3,9,27,81],np.uint8))%3
    scales=pages[:,:32].copy().view('<f2').astype('f4')
    return (codes.reshape(len(pages),-1)[:,:2048].reshape(-1,16,128).astype('i1')-1)*scales[:,:,None]


def fit_tiles(matrix):
    h,w=matrix.shape
    tiles=matrix.reshape(h//16,16,w//128,128).transpose(0,2,1,3).reshape(-1,16,128)
    flat=tiles.reshape(-1,128)
    # Fit the nonzero magnitude per row and plane group by alternating
    # nearest-level assignment with a least-squares scale update.
    ab=np.abs(flat)
    gain=ab.mean(axis=1,keepdims=True)
    for _ in range(7):
        used=ab>gain*.5
        new=(ab*used).sum(axis=1,keepdims=True)/np.maximum(used.sum(axis=1,keepdims=True,dtype=np.float32),1)
        if np.array_equal(new,gain):
            break
        gain=new
    gain=gain.astype('<f2')
    if not np.isfinite(gain).all():
        raise ValueError('Out of range scale')
    code=np.where(ab>gain.astype('f4')*.5,np.sign(flat),0).astype('i1')
    pages=np.empty((len(tiles),PAGE),np.uint8)
    pages[:,:32]=gain.reshape(-1,16).view('u1')
    groups=np.zeros((len(tiles),2050),np.uint8)
    groups[:,:2048]=code.reshape(-1,2048)+1
    pages[:,32:442]=groups.reshape(-1,410,5)@np.array([1,3,9,27,81],np.uint8)
    pages[:,442:]=pages[:,:442].sum(axis=1).astype('<u2').reshape(-1,1).view('u1')
    restored=unpack_tiles(pages)
    if not np.array_equal(restored.reshape(-1,128),code*gain.astype('f4')):
        raise ValueError('Trit roundtrip failed')
    return pages.tobytes(),restored.reshape(h//16,w//128,16,128).transpose(0,2,1,3).reshape(h,w)


def source_book(model,layer):
    item=json.loads(P.OUT.read_text('utf-8').split('export const weights=')[1].strip()[:-1])[model]
    rows=item['rows']
    found={}
    prefix=f'model.layers.{layer}.mlp.'
    for idx,row in enumerate(rows,1):
        total,begin=row[:2]
        url=P.url_for(model,item['revision'],idx,len(rows))
        header=json.loads(P.fetch(url,begin-8,8,total))
        for name,info in header.items():
            if name.startswith(prefix) or name=='model.embed_tokens.weight':
                key=name.removeprefix(prefix)
                a,b=info['data_offsets']
                if key in found or not 0<=a<b<=total-begin or b-a!=np.prod(info['shape'])*P.WIDTH[info['dtype']]:
                    raise ValueError('Wrong tensor extent')
                found[key]=(url,total,begin+a,b-a,info['dtype'],info['shape'])
        if (model=='qwen' and len(found)==386) or (model=='deepseek' and len(found)==7):
            break
    return found


def read_part(src,offset=0,length=None):
    url,total,base,size,_,_=src
    if length is None:
        length=size-offset
    if not 0<=offset<offset+length<=size:
        raise ValueError('Range outside tensor')
    return P.fetch(url,length,base+offset,total,large_weights=True)


def train(model,layer,dest):
    began=time.monotonic()
    width,hidden,count,k=SHAPES[model]
    if not (0<=layer<(94 if model=='qwen' else 3)):
        raise ValueError('Select a Qwen MoE or a DeepSeek dense layer')
    expected=HEADER.size+(2*width*count if count>1 else 0)+3*width*hidden*count//2048*PAGE
    if dest.exists() or dest.suffix!='.ggnet':
        raise ValueError('Select a new .ggnet file')
    if shutil.disk_usage(dest.parent).free<expected+10*1024**3+128*1024**2:
        raise ValueError('Insufficient free space')
    book=source_book(model,layer)
    # These are deterministic numerical probes, not hidden states from attention.
    emb=book['model.embed_tokens.weight']
    if emb[4]!='BF16' or emb[5][1]!=width:
        raise ValueError('Unexpected embedding table')
    x=P.decode_values(read_part(emb,0,2*width*N),'BF16').reshape(N,width)
    x=x/np.sqrt(np.mean(x*x,axis=1,keepdims=True)+1e-6)
    if count>1:
        src=book['gate.weight']
        if src[4:]!=('BF16',[count,width]):
            raise ValueError('Unexpected router')
        router=read_part(src)
        scores=x@P.decode_values(router,'BF16').reshape(count,width).T
    else:
        router=b''
        scores=np.zeros((N,1),np.float32)
    order=np.argsort(-scores,axis=1,kind='stable')[:,:k]
    active=np.zeros_like(scores)
    logits=np.take_along_axis(scores,order,axis=1)
    prob=np.exp(logits-logits[:,:1])
    np.put_along_axis(active,order,prob/prob.sum(axis=1,keepdims=True),axis=1)
    reference=np.zeros_like(x)
    approx=np.zeros_like(x)
    rss=energy=0.
    total_raw=len(router)
    print(model,'start',count,'experts',expected,'output bytes',flush=True)
    # The temporary model is the only staged file. Bounded range reads are
    # fitted in RAM and released. Rename on the same volume after verification.
    with ArtifactBudget(dest.parent.resolve(),byte_cap=MAX_SCRATCH) as budget:
        tmp=budget.path/'train.ggnet'
        with tmp.open('xb') as f, ThreadPoolExecutor(max_workers=2) as pool:
            f.write(bytes(HEADER.size))
            f.write(router)
            def jobs():
                for expert in range(count):
                    prefix=f'experts.{expert}.' if count>1 else ''
                    for mode in ('gate','up','down'):
                        name=prefix+mode+'_proj.weight'
                        src=book[name]
                        h,w=(width,hidden) if mode=='down' else (hidden,width)
                        if src[4:]!=('BF16' if count>1 else 'F8_E4M3',[h,w]):
                            raise ValueError('Wrong geometry')
                        part=max(128,CHUNK//(P.WIDTH[src[4]]*w*128)*128)
                        for start in range(0,h,part):
                            yield expert,mode,name,h,w,start,min(h-start,part)
            def pull(job):
                expert,mode,name,h,w,start,n=job
                src=book[name]
                step=w*P.WIDTH[src[4]]
                return job,read_part(src,start*step,n*step)
            def prefetch():
                seq=iter(jobs())
                waiting=[pool.submit(pull,next(seq)) for _ in range(2)]
                while waiting:
                    work=waiting.pop(0)
                    yield work.result()
                    job=next(seq,None)
                    if job is not None:
                        waiting.append(pool.submit(pull,job))
            for (expert,mode,name,h,w,start,n),raw in prefetch():
                budget.check_budget()
                total_raw+=len(raw)
                if start==0:
                    if mode=='gate':
                        ix=np.flatnonzero(active[:,expert])
                        before,after=x[ix],x[ix]
                    out=np.empty((len(ix),h),np.float32)
                    fitted=np.empty_like(out)
                    if count==1:
                        scale=book[name+'_scale_inv']
                        if scale[4:]!=('F32',[h//128,w//128]):
                            raise ValueError('Missing FP8 tile scales')
                        inv=P.decode_values(read_part(scale),'F32').reshape(h//128,w//128)
                        total_raw+=scale[3]
                        if np.any(inv<=0):
                            raise ValueError('Invalid FP8 scale')
                rows=np.frombuffer(raw,'<u2' if count>1 else 'u1').reshape(n,w)
                for offset in range(0,n,128):
                    r=start+offset
                    if count==1:
                        a=P.decode_values(rows[offset:offset+128],'F8_E4M3').astype('f4').reshape(128,w)
                        a.reshape(128,-1,128)[:]*=inv[r//128,:,None]
                    else:
                        a=(rows[offset:offset+128].astype('<u4')<<16).view('<f4')
                    if not np.isfinite(a).all():
                        raise ValueError('Invalid tensor value')
                    data,b=fit_tiles(a)
                    f.write(data)
                    rss+=float(np.sum((a-b)**2,dtype='f8'))
                    energy+=float(np.sum(a*a,dtype='f8'))
                    if len(ix):
                        out[:,r:r+128]=before@a.T
                        fitted[:,r:r+128]=after@b.T
                del rows,raw
                if start+n==h:
                    if mode=='gate':
                        gate=out/(1+np.exp(-np.clip(out,-80,80)))
                        tern_gate=fitted/(1+np.exp(-np.clip(fitted,-80,80)))
                    elif mode=='up':
                        before,after=out*gate,fitted*tern_gate
                    else:
                        reference[ix]+=out*active[ix,expert,None]
                        approx[ix]+=fitted*active[ix,expert,None]
                        if (expert+1)%8==0 or expert+1==count:
                            print(model,expert+1,'/',count,'time',round(time.monotonic()-began,1),flush=True)
            if f.tell()!=expected:
                raise ValueError('Incomplete network')
            # Fit one output gain on 16 inputs. Report only independent inputs.
            cut=N//2
            factor=float(np.vdot(approx[:cut],reference[:cut])/max(1e-30,np.vdot(approx[:cut],approx[:cut])))
            ref=reference[cut:]
            pred=approx[cut:]*factor
            rel=float(np.linalg.norm(pred-ref)/np.linalg.norm(ref))
            cos=float(np.vdot(pred,ref)/(np.linalg.norm(ref)*np.linalg.norm(pred)))
            err=(rss/energy)**.5
            if not np.isfinite([factor,rel,cos,err]).all():
                raise ValueError('Invalid calibration')
            f.seek(0)
            f.write(HEADER.pack(MAGIC,width,hidden,count,k,layer,1 if count>1 else 2,
                                factor,rel,cos,err,cut,N-cut,PAGE,0))
        budget.check_budget()
        if tmp.stat().st_size!=expected:
            raise ValueError('Network length mismatch')
        tmp.rename(dest)
    print(model,'mlp source bytes',total_raw,'bytes stored',expected,'gain',factor,
          'held-out rel',rel,'cosine',cos,'weight error',err,'scratch cleaned',not tmp.parent.exists(),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('model',choices=SHAPES)
    parser.add_argument('out',type=Path)
    parser.add_argument('--layer',type=int,default=0)
    args=parser.parse_args()
    train(args.model,args.layer,args.out)
