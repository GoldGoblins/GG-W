// Invoke via probe_geometric_70b.py. A laboratory binary decoder with GQA
// dimensions from https://huggingface.co/NousResearch/Meta-Llama-3.1-70B-Instruct/blob/main/config.json
// No pretrained tensors. Each bit read from the geometric store gives one sign.
import assert from 'node:assert/strict';
import {openSync, fstatSync, readSync, closeSync} from 'node:fs';
import * as P from '../qml/components/engine/RelationCloudPagedGeometry.js';

const d=8192, ffn=28672, head=128, kv=1024, layers=80, vocab=128256;
const tokens=[128000,42], tableBytes=d*vocab/8;
const expectedBytes=2*tableBytes+layers*d*(2*d+2*kv+3*ffn)/8;
const start=performance.now(), file=openSync(process.argv[2],'r');
assert.equal(fstatSync(file).size,expectedBytes);
const pose={centers:new Float32Array(27),frames:new Float32Array(81)};
for(let i=0;i<9;i++) pose.frames.set([0,1,0, -1,0,0, 0,0,1],i*9);
// A sliding tile of independently backed 11/11/10 cells in sphere seven.
// The mapping from a uniform cell to a word is an address-dependent bijection.
const slab=Buffer.alloc(4*1024**2), decoded=new Uint8Array(slab.length);
const pages=Array.from({length:slab.length/P.PAGE_BYTES},(_,index)=>({
    index,cells:new Uint32Array(P.WORDS_PER_PAGE)
}));
let readBytes=0, cursor=tableBytes, checkedRows=0;
function readTile(offset,length) {
    assert(length<=slab.length && length%P.PAGE_BYTES===0);
    for(let n=0;n<length;) {
        const got=readSync(file,slab,n,length-n,offset+n);
        assert(got>0);
        n+=got;
    }
    const memory=P.createMemory({byteLength:length,fixedCloud:7});
    memory.pages=pages.slice(0,length/P.PAGE_BYTES);
    const source=new Uint32Array(slab.buffer,slab.byteOffset,length/4);
    for (const {index,cells} of memory.pages)
        cells.set(source.subarray(index*P.WORDS_PER_PAGE,(index+1)*P.WORDS_PER_PAGE));
    const h=P.prepareMemory(memory,pose);
    try {
        for(let i=0;i<length;i+=16384) {
            const block=P.read32Range(h,i,Math.min(4096,(length-i)/4));
            decoded.set(new Uint8Array(block.buffer),i);
        }
    } finally { P.releaseMemory(h); }
    readBytes+=length;
}
function sign(index) {
    return ((decoded[index>>>3]>>>(index&7))&1) ? 1 : -1;
}
function embed(id) {
    const offset=id*d/8, page=Math.floor(offset/P.PAGE_BYTES)*P.PAGE_BYTES;
    readTile(page,P.PAGE_BYTES);
    return Float64Array.from({length:d},(_,i)=>sign((offset-page)*8+i));
}
// One table entry is a signed sum of eight real activations. Reuse across
// rows, but read every weight byte of every projection for both positions.
const sums=new Float64Array(ffn/8*256*2);
function signedSums(a,b) {
    for(let base=0;base<a.length;base+=8) {
        const at=base*64;
        sums[at]=0; sums[at+1]=0;
        for(let j=0;j<8;j++) {
            const half=2<<j, x=a[base+j], y=b[base+j];
            for(let k=at;k<at+half;k+=2) {
                sums[k+half]=sums[k]+x; sums[k+half+1]=sums[k+1]+y;
                sums[k]-=x; sums[k+1]-=y;
            }
        }
    }
}
function project([a,b],rows) {
    const cols=a.length, stride=cols/8, scale=1/Math.sqrt(cols);
    assert.equal(b.length,cols);
    const u=new Float64Array(rows), v=new Float64Array(rows);
    signedSums(a,b);
    const tile=cols===d ? 4096 : 1024;
    for(let startRow=0;startRow<rows;startRow+=tile) {
        const count=Math.min(tile,rows-startRow);
        readTile(cursor,stride*count);
        cursor+=stride*count;
        for(let row=0;row<count;row++) {
            let x=0,y=0;
            for(let j=0;j<stride;j++) {
                const at=j*512+2*decoded[row*stride+j];
                x+=sums[at]; y+=sums[at+1];
            }
            if(row===0 || row===count-1) {
                let p=0,q=0;
                for(let j=0;j<cols;j++) {
                    const w=sign(row*cols+j);
                    p+=w*a[j]; q+=w*b[j];
                }
                assert(Math.abs(p-x)*scale < 1e-9 && Math.abs(q-y)*scale < 1e-9);
                checkedRows+=2;
            }
            u[startRow+row]=x*scale;
            v[startRow+row]=y*scale;
        }
    }
    return [u,v];
}
const gains=Array.from({length:layers*2+1},()=>new Float32Array(d).fill(1));
const rms=(pair,gain)=>pair.map(x=>{
    const scale=1/Math.sqrt(x.reduce((s,v)=>s+v*v,0)/d+1e-5);
    return x.map((v,i)=>v*scale*gain[i]);
});
const plus=(pair,delta)=>pair.map((x,t)=>x.map((v,j)=>v+delta[t][j]));
function rotate(x) {
    for(let i=0;i<x.length;i+=2) {
        const freq=500000**(-(i%head)/head), length=2*Math.PI/freq;
        const mix=Math.min(1,Math.max(0,(8192/length-1)/3));
        const angle=(1-mix)*freq/8+mix*freq;
        const co=Math.cos(angle), si=Math.sin(angle), a=x[i], b=x[i+1];
        x[i]=a*co-b*si; x[i+1]=a*si+b*co;
    }
}
// Two causal positions. The first can see only itself. Eight query heads
// per K/V head at the second position attend to both tokens.
function attend(q,k,v) {
    rotate(q[1]); rotate(k[1]);
    const out=[new Float64Array(d),new Float64Array(d)];
    for(let j=0;j<d;j+=head) {
        const offset=Math.floor(j/(head*8))*head;
        let a=0,b=0;
        for(let i=0;i<head;i++) {
            a+=q[1][j+i]*k[0][offset+i]; b+=q[1][j+i]*k[1][offset+i];
        }
        const p=1/(1+Math.exp((b-a)/Math.sqrt(head)));
        for(let i=0;i<head;i++) {
            out[0][j+i]=v[0][offset+i];
            out[1][j+i]=p*v[0][offset+i]+(1-p)*v[1][offset+i];
        }
    }
    return out;
}

try {
    let x=tokens.map(embed);
    const full=[], shared=[];
    for(let layer=0;layer<layers;layer++) {
        const norm=rms(x,gains[2*layer]);
        const q=project(norm,d), k=project(norm,kv), v=project(norm,kv);
        const y=attend(q,k,v);
        full.push(...k,...v);
        if(layer) shared.push(...norm);
        x=plus(x,project(y,d));
        const h=rms(x,gains[2*layer+1]), gate=project(h,ffn), up=project(h,ffn);
        const act=gate.map((g,t)=>g.map((z,i)=>z/(1+Math.exp(-z))*up[t][i]));
        x=plus(x,project(act,d));
        for(const row of x) assert(row.every(Number.isFinite));
        if((layer+1)%10===0 || !layer) console.log('blocks',layer+1,'seconds',Math.round((performance.now()-start)/1000));
    }
    const logits=project(rms(x,gains.at(-1)),vocab);
    assert.equal(cursor,expectedBytes);
    assert.equal(readBytes,expectedBytes-tableBytes+2*P.PAGE_BYTES);
    for(const row of logits) assert(row.every(Number.isFinite));
    assert(logits[0].some((v,i)=>v!==logits[1][i]));
    const payload=arrays=>arrays.reduce((n,a)=>n+a.byteLength,0);
    const parameters=expectedBytes*8+gains.length*d;
    assert.equal(parameters,70553706496);
    console.log(JSON.stringify({status:'PASS',layers,parameters,binaryFileBytes:expectedBytes,
        normBytes:payload(gains),readBytes,checkedRows,positions:2,logits:2*vocab,
        fullKV:payload(full),sharedInput:payload(shared),seconds:(performance.now()-start)/1000,
        peakKiB:process.resourceUsage().maxRSS}));
} finally { closeSync(file); }
