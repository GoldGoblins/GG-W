// One 12,000,000 x 12,500,000 operator. Every output mixes three spheres.
// One synthetic supervised signSGD step. No user checkpoint or disk backing.
import assert from 'node:assert/strict';
import {Worker,isMainThread,workerData,parentPort} from 'node:worker_threads';
import * as F from '../qml/components/engine/RelationCloudFactorizedGeometry.js';
import * as P from '../qml/components/engine/RelationCloudPagedGeometry.js';

const rows=4_000_000, widths=[4_166_667,4_166_667,4_166_666], offsets=[0,4_166_667,8_333_334];
const entries=150_000_000_000_000, factors=147_000_000;
const trainingSeed=10_000_000, heldSeed=50_000_000;
const clock=()=>Math.round(performance.now());
function mix(x) {
    x=Math.imul(x^(x>>>16),0x7feb352d);
    x=Math.imul(x^(x>>>15),0x846ca68b);
    return (x^(x>>>16))>>>0;
}
const signed=x=>(x&8191)-4096 || 1;
const inputSign=(seed,i)=>(mix(seed+i)&1)?1:-1;
const pack=(a,b)=>((a&65535)|(b<<16))>>>0;
const low=x=>x<<16>>16, high=x=>x>>16;
const init=(index,cloud)=>{
    const h=mix(index+cloud*10_000_000+123456789);
    return pack(signed(h),signed(h>>>16));
};
function pose(angle) {
    const centers=new Float32Array(27),frames=new Float32Array(81);
    for(let i=0;i<9;i++) {
        const a=angle*(i+1),c=Math.cos(a),s=Math.sin(a);
        centers.set([Math.cos(i),Math.sin(i),i/4],3*i);
        frames.set([c,s,0,-s,c,0,0,0,1],9*i);
    }
    return {centers,frames};
}

function runSphere({id,input,outputs,error}) {
    const group=Math.floor(id/3), lane=id%3, columns=widths[lane];
    const x=new Int16Array(input,offsets[lane]*2,columns);
    const e=new Float64Array(error,group*rows*8,rows);
    const out=new Float64Array(outputs,id*rows*8,rows);
    const m=F.createMatrix({rows,columns,rank:2,cloud:id});
    const original=pose(.13), rotated=pose(.51), next=pose(.89);
    const chunk=new Uint32Array(4096);
    const corners=[{row:0,column:0,rows:4,columns:4},
        {row:rows-4,column:columns-4,rows:4,columns:4}];
    function scan(frame,first,end,fn,write=false,blank=false) {
        const h=P.prepareMemory(m.memory,frame);
        try {
            for(let at=first;at<end;at+=chunk.length) {
                const n=Math.min(chunk.length,end-at);
                const words=blank ? chunk.subarray(0,n) : P.read32Range(h,at*4,n);
                for(let j=0;j<n;j++) {
                    const value=fn(at+j,words[j]);
                    if(write) words[j]=value;
                }
                if(write) P.write32Range(h,at*4,words);
            }
        } finally { P.releaseMemory(h); }
    }
    let u0,u1,v0,v1,trained=false;
    function expected(i) {
        const raw=init(i,id);
        if(!trained) return raw;
        // The verification oracle must keep using the training direction
        // even after the shared input has switched to the held-out vector.
        const left=i<rows, direction=left ? -Math.sign(e[i])
            : -inputSign(trainingSeed,offsets[lane]+i-rows);
        return pack(low(raw)+direction*(left?u0:v0),high(raw)+direction*(left?u1:v1));
    }
    function forward(frame) {
        let a=0,b=0;
        scan(frame,rows,rows+columns,(i,w)=>{
            assert.equal(w,expected(i));
            a+=low(w)*x[i-rows]; b+=high(w)*x[i-rows];
        });
        if(!trained) {
            assert(a!==0 && b!==0);
            u0=Math.sign(a); u1=Math.sign(b);
        }
        scan(frame,0,rows,(i,w)=>{
            assert.equal(w,expected(i));
            out[i]=low(w)*a+high(w)*b;
            assert(Number.isSafeInteger(out[i]));
        });
        for(const tile of corners) {
            const actual=F.readTile(m,frame,tile);
            for(let i=0;i<tile.rows;i++) for(let j=0;j<tile.columns;j++) {
                const l=expected(tile.row+i),r=expected(rows+tile.column+j);
                assert.equal(actual[i*tile.columns+j],low(l)*low(r)+high(l)*high(r));
            }
        }
    }
    function fill() {
        scan(original,0,rows+columns,i=>init(i,id),true,true);
        const stats=F.stats(m);
        assert.equal(stats.cloud,id);
        assert.equal(stats.allocatedPages,stats.maxPages);
        assert.equal(stats.coordinateBytes,m.memory.pages.reduce((s,p)=>s+p.cells.buffer.byteLength,0));
        return {id,count:stats.independentFactorWeights,entries:stats.logicalWeights,
            bytes:stats.coordinateBytes,pages:stats.allocatedPages};
    }
    function train() {
        // dL = e (R^T x)^T and dR = x (L^T e)^T, up to positive scale.
        // Capture gradient directions before writing either factor.
        let a=0,b=0;
        scan(rotated,0,rows,(i,w)=>{a+=low(w)*e[i]; b+=high(w)*e[i];});
        assert(Number.isFinite(a) && Number.isFinite(b) && a!==0 && b!==0);
        v0=Math.sign(a); v1=Math.sign(b);
        const A=new Uint32Array(32769), B=new Uint32Array(32769), mid=16384;
        let changed=0;
        scan(rotated,0,rows+columns,(i,w)=>{
            const left=i<rows, s=left ? -Math.sign(e[i]) : -x[i-rows];
            assert(Math.abs(s)===1);
            const p=low(w),q=high(w);
            if(left) A[mid+s*(p*v0+q*v1)]++;
            else B[mid+s*(p*u0+q*u1)]++;
            const update=pack(p+s*(left?u0:v0),q+s*(left?u1:v1));
            changed+=Number(low(update)!==p)+Number(high(update)!==q);
            return update;
        },true);
        // Count cancellations exactly without expanding W. With dL=s*u,
        // dR=t*v, s,t in {-1,1}, s*t*dW = s*L.v + t*R.u + u.v.
        let unchanged=0;
        const c=u0*v0+u1*v1;
        for(let i=0;i<A.length;i++) if(A[i]) unchanged+=A[i]*B[2*mid-i-c];
        assert(Number.isSafeInteger(unchanged) && unchanged>=0 && unchanged<=rows*columns);
        trained=true;
        forward(next);
        return {id,changed,unchanged};
    }
    async function verify() {
        // The shipping API uses a private snapshot and exact BigInt outputs.
        // Keep only two such snapshots active at once on a laptop.
        const r=await F.multiplyAsync(m,x.slice(),{pose:pose(1.11),budgetMs:180000});
        assert.equal(r.status,'PASS');
        assert.equal(r.visitedFactorWeights,(rows+columns)*2);
        for(let i=0;i<rows;i++) assert.equal(r.exactNumerators[i],BigInt(out[i]));
        return {id,checked:rows,visited:r.visitedFactorWeights};
    }
    parentPort.on('message',async action=>{
        let result;
        if(action==='fill') result=fill();
        else if(action==='evaluate') { forward(rotated); result={id}; }
        else if(action==='train') result=train();
        else if(action==='verify') result=await verify();
        else throw Error('unrecognized action');
        parentPort.postMessage(result);
    });
}

async function experiment() {
    const begin=clock();
    const input=new SharedArrayBuffer(12_500_000*2);
    const outputs=new SharedArrayBuffer(9*rows*8);
    const error=new SharedArrayBuffer(3*rows*8);
    const x=new Int16Array(input), e=new Float64Array(error), y=new Float64Array(outputs);
    const workers=[];
    function send(worker,action) {
        return new Promise((resolve,reject)=>{
            const done=value=>{worker.off('error',reject); resolve(value);};
            worker.once('error',reject); worker.once('message',done); worker.postMessage(action);
        });
    }
    const all=action=>Promise.all(workers.map(w=>send(w,action)));
    const sum=(records,key)=>records.reduce((n,r)=>n+r[key],0);
    function setInput(seed) {
        for(let i=0;i<x.length;i++) x[i]=inputSign(seed,i);
    }
    function loss(record) {
        let total=0;
        for(let i=0;i<e.length;i++) {
            const j=i+2*rows*Math.floor(i/rows);
            const prediction=y[j]+y[j+rows]+y[j+2*rows];
            assert(Number.isSafeInteger(prediction));
            // A fixed synthetic linear teacher reads 16 evenly spaced input
            // signs per output, with half-unit offset to avoid tied gradients.
            let target=0;
            for(let k=0;k<16;k++) target+=x[(i+k*781251)%x.length];
            const residual=prediction-(target*2**31+.5);
            if(record) e[i]=residual;
            total+=(residual/2**30)**2;
        }
        return total/e.length;
    }
    try {
        for(let id=0;id<9;id++) workers.push(new Worker(new URL(import.meta.url),{
            workerData:{id,input,outputs,error},resourceLimits:{maxOldGenerationSizeMb:256}}));
        const info=await all('fill');
        assert.equal(sum(info,'count'),factors);
        assert.equal(sum(info,'entries'),entries);
        assert.equal(new Set(info.map(r=>r.id)).size,9);
        console.log('all spheres resident',JSON.stringify(info),'ms',clock()-begin);
        setInput(heldSeed);
        await all('evaluate');
        const heldBefore=loss(false);
        setInput(trainingSeed);
        const t=clock();
        await all('evaluate');
        const evalMs=clock()-t, before=loss(true);
        const t2=clock();
        const learned=await all('train');
        const trainAndCheckMs=clock()-t2, after=loss(false);
        assert.equal(sum(learned,'changed'),factors);
        console.log('train MSE',before,after,'changed factors',sum(learned,'changed'));
        const checked=[];
        for(let i=0;i<9;i+=2) {
            checked.push(...await Promise.all(workers.slice(i,i+2).map(w=>send(w,'verify'))));
            console.log('verified with engine',checked.length);
        }
        assert.equal(sum(checked,'visited'),factors);
        assert.equal(sum(checked,'checked'),9*rows);
        setInput(heldSeed);
        await all('evaluate');
        const heldAfter=loss(false);
        console.log(JSON.stringify({status:'PASS',entries,factors,bytes:sum(info,'bytes'),
            pages:sum(info,'pages'),updated:sum(learned,'changed'),
            changedEntries:entries-sum(learned,'unchanged'),before,after,heldBefore,heldAfter,
            evalMs,trainAndCheckMs,totalMs:clock()-begin,peakKiB:process.resourceUsage().maxRSS}));
    } finally { await Promise.all(workers.map(w=>w.terminate())); }
}
if(isMainThread) await experiment();
else runSphere(workerData);
