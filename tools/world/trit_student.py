"""Distil projected directional responses from trained GGXYZ212 teachers."""
from __future__ import annotations

import argparse
from pathlib import Path
import numpy as np

from tools.world.trit_network import HEADER, MAGIC, PAGE, SHAPES, unpack_tiles
from tools.world.build_lab_teachers import xyz


def channels(x, a, b):
    return np.clip(x @ a, -16, 16) @ b


def pack(models):
    # One physical page, no side metadata. Each half holds two weight matrices.
    buf=bytearray(512)
    for side,(a,b) in enumerate(models):
        if a.shape!=(16,32) or b.shape!=(32,16):
            raise ValueError('Network shape')
        for i,v in enumerate(np.r_[a.ravel(),b.ravel()]):
            if v not in (-1,0,1):
                raise ValueError('Invalid trit')
            at=xyz(i+side*1024,0)
            buf[at//4]|=(int(v)+1)<<(2*(at%4))
    return bytes(buf)


def unpack(buf):
    if len(buf)!=512:
        raise ValueError('Expected 512 bytes')
    vals=np.empty(2048,dtype=np.int32)
    for i in range(len(vals)):
        at=xyz(i,0)
        vals[i]=((buf[at//4]>>(2*(at%4)))&3)-1
    if np.max(vals)>1:
        raise ValueError('Reserved lane value')
    return [(v[:512].reshape(16,32),v[512:].reshape(32,16)) for v in vals.reshape(2,-1)]


def project(stream, inputs, outputs):
    # Decode on demand. A temporary slab of 128 rows replaces a full matrix.
    n,w=inputs.shape
    result=np.empty((n,outputs),np.float32)
    for r in range(0,outputs,128):
        length=128*w//2048*PAGE
        data=stream.read(length)
        if len(data)!=length:
            raise ValueError('Incomplete network')
        slab=unpack_tiles(data).reshape(8,w//128,16,128).transpose(0,2,1,3).reshape(128,w)
        result[:,r:r+128]=inputs@slab.T
    return result


def responses(path, probes, model):
    """Odd finite differences projected onto 16 fixed readout directions."""
    w,hidden,count,k=SHAPES[model]
    rng=np.random.default_rng(1408)
    basis=rng.choice([-1.,1.],size=(33,w)).astype('f4')
    delta=probes.astype('f4')@basis[:16]*(0.12/8)
    x=basis[16]+np.vstack([delta,-delta])
    with path.open('rb') as f:
        header=HEADER.unpack(f.read(HEADER.size))
        if (header[:5]!=(MAGIC,w,hidden,count,k) or header[13]!=PAGE or
                path.stat().st_size!=HEADER.size+(2*w*count if count>1 else 0)+count*hidden*w*3//2048*PAGE):
            raise ValueError('Wrong teacher network')
        if count>1:
            raw=np.frombuffer(f.read(count*w*2),'<u2')
            logits=x@(raw.astype('<u4')<<16).view('<f4').reshape(count,w).T
        else:
            logits=np.zeros((len(x),1),np.float32)
        order=np.argsort(-logits,axis=1,kind='stable')[:,:k]
        q=np.take_along_axis(logits,order,axis=1)
        prob=np.exp(q-q[:,:1])
        selection=np.zeros_like(logits)
        np.put_along_axis(selection,order,prob/prob.sum(axis=1,keepdims=True),axis=1)
        out=np.zeros_like(x)
        used=0
        for e in range(count):
            ix=np.flatnonzero(selection[:,e])
            if not len(ix):
                f.seek(3*w*hidden//2048*PAGE,1)
                continue
            used+=1
            g=project(f,x[ix],hidden)
            u=project(f,x[ix],hidden)
            y=project(f,g/(1+np.exp(-np.clip(g,-80,80)))*u,w)
            out[ix]+=y*selection[ix,e,None]
        if f.tell()!=path.stat().st_size or not np.isfinite(out).all():
            raise ValueError('Projection failed')
    print(model,'experts used by probes',used,'of',count,flush=True)
    plus,minus=np.split(out,2)
    return (plus-minus)@basis[17:].T*header[7]


def fit(x,y):
    # Coordinate descent over real ternary choices, including the hidden layer.
    # No held-out signals participate in these updates.
    x=x.astype('f8')
    y=y.astype('f8')
    rms=np.sqrt(np.mean(y**2))
    if not np.isfinite(rms) or rms<=0:
        raise ValueError('Missing response')
    target=y*(24/rms)
    rand=np.random.default_rng(6512)
    a=rand.integers(-1,2,(16,32)).astype('f8')
    b=np.zeros((32,16))
    hidden=x@a
    h=hidden.clip(-16,16)
    residual=-target.copy()
    initial=float(np.mean(residual**2))
    for _ in range(24):
        changes=0
        for j in rand.permutation(32):
            d=h[:,j]
            trials=np.arange(-1,2)[:,None]-b[j]
            loss=(2*(d@residual)+np.dot(d,d)*trials)*trials
            diff=trials[loss.argmin(0),np.arange(16)]
            diff[loss.min(0)>=-1e-8]=0
            residual+=d[:,None]*diff
            b[j]+=diff
            changes+=np.count_nonzero(diff)
        for j in rand.permutation(32):
            depth=np.dot(b[j],b[j])
            if not depth:
                continue
            e=residual@b[j]
            for i in rand.permutation(16):
                inc=np.arange(-1,2)-a[i,j]
                z=hidden[:,j,None]+x[:,i,None]*inc
                delta=np.clip(z,-16,16)-h[:,j,None]
                loss=2*(e@delta)+depth*(delta*delta).sum(0)
                c=loss.argmin()
                if loss[c]<-1e-8:
                    hidden[:,j]=z[:,c]
                    h[:,j]+=delta[:,c]
                    residual+=delta[:,c,None]*b[j]
                    e+=delta[:,c]*depth
                    a[i,j]+=inc[c]
                    changes+=1
        if not changes:
            break
    if np.mean(residual**2)>=initial:
        raise ValueError('Training failed')
    return a.astype('i4'),b.astype('i4')


def cosine(actual,target):
    return float(np.vdot(actual.astype(float),target)/(np.linalg.norm(actual)*np.linalg.norm(target)))


def train(teachers,output):
    if output.exists():
        raise FileExistsError('Refusing to overwrite an existing student')
    probes=np.random.default_rng(1212).integers(-3,4,(640,16),dtype=np.int32)
    targets=[]
    models=[]
    for model,file in zip(SHAPES,teachers,strict=True):
        target=responses(file,probes,model)
        targets.append(target)
        models.append(fit(probes[:512],target[:512]))
    buf=pack(models)
    stats=[]
    for model,ref,(a,b),original in zip(SHAPES,targets,unpack(buf),models,strict=True):
        if not (np.array_equal(a,original[0]) and np.array_equal(b,original[1])):
            raise ValueError('XYZ mismatch')
        pred=channels(probes,a,b)
        gain=float(np.vdot(pred[:512].astype('f8'),ref[:512])/np.vdot(pred[:512],pred[:512]))
        err=float(np.linalg.norm(pred[512:]*gain-ref[512:])/np.linalg.norm(ref[512:]))
        score=cosine(pred[512:],ref[512:])
        if not np.isfinite(err) or err>=1 or score<=0:
            raise ValueError('Student did not beat the zero response')
        stats.append((score,err))
        print(model,'fit cosine',cosine(pred[:512],ref[:512]),'held-out cosine',score,
              'relative error after train gain',err,'nonzero weights',np.count_nonzero(a)+np.count_nonzero(b),flush=True)
    with output.open('xb') as f:
        f.write(buf)
    if output.read_bytes()!=buf:
        raise ValueError('Student write failed')
    return stats


def rebuild(output,qwen_layer=0,deepseek_layer=0):
    """Bounded two-stage run. The verified compact student is the only output."""
    import tempfile
    from backend.test_artifact_budget import ArtifactBudget
    from tools.world import trit_network as net
    if output.exists() or output.suffix!='.ggbrain':
        raise ValueError('Choose a new .ggbrain file')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve(),byte_cap=net.MAX_SCRATCH) as scratch:
        sources=[]
        for name,layer in [('qwen',qwen_layer),('deepseek',deepseek_layer)]:
            file=scratch.path/(name+'.ggnet')
            net.train(name,layer,file)
            scratch.check_budget()
            sources.append(file)
        path=scratch.path/'student.ggbrain'
        stats=train(sources,path)
        scratch.check_budget()
        data=path.read_bytes()
        if pack(unpack(data))!=data:
            raise ValueError('Failing student replay')
        with output.open('xb') as f:
            f.write(data)
        if output.read_bytes()!=data:
            raise ValueError('Final student write failed')
    return stats


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--teachers',nargs=2,type=Path,metavar=('QWEN','DEEPSEEK'))
    parser.add_argument('--qwen-layer',type=int,choices=range(94),default=0)
    parser.add_argument('--deepseek-layer',type=int,choices=range(3),default=0)
    args=parser.parse_args()
    if args.teachers:
        if args.qwen_layer or args.deepseek_layer:
            parser.error('Use layers only when rebuilding from public weights')
        train(args.teachers,args.out)
    else:
        rebuild(args.out,args.qwen_layer,args.deepseek_layer)
