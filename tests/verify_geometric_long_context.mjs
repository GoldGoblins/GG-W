// Experimental last-query evaluation for one dense GG block. No prompt
// truncation and no T x T matrix. It does not extend generateAsync.
import assert from 'node:assert/strict';
import * as C from '../qml/components/engine/RelationCloudCausalLanguage.js';
import * as P from '../qml/components/engine/RelationCloudPagedGeometry.js';

const config=C.config({width:12,layers:1,heads:1,ffn:24,context:256});
const map=C.layout(config), block=map.blocks[0], d=config.width;
const pose={centers:new Float32Array(27),frames:new Float32Array(81)};
for(let i=0;i<9;i++) pose.frames.set([0,1,0, -1,0,0, 0,0,1],9*i);
const make=(length,fn)=>Float64Array.from({length},(_,i)=>fn(i));
const add=(a,b)=>a.map((v,i)=>v+b[i]);
const sigmoid=x=>x>=0 ? 1/(1+Math.exp(-x)) : Math.exp(x)/(1+Math.exp(x));
const winner=row=>row.indexOf(Math.max(...row));

// Each first-block K and V depends on just one byte and its position.
// Precompute the unrotated projections for the byte alphabet. Compute the
// softmax maximum, sum and weighted values in the reference arithmetic order.
function evaluator(weights) {
    const w=Float64Array.from(weights,v=>v/C.SCALE), scale=1/Math.sqrt(d);
    function norm(x,part) {
        const inverse=1/Math.sqrt(x.reduce((s,v)=>s+v*v,0)/d+1e-5);
        return x.map((v,i)=>v*inverse*w[part.offset+i]);
    }
    function mul(x,part) {
        return make(part.rows,r=>{
            let sum=0;
            for(let i=0;i<part.columns;i++) sum+=x[i]*w[part.offset+r*part.columns+i];
            return sum;
        });
    }
    const embed=id=>w.subarray(map.embedding.offset+id*d,map.embedding.offset+(id+1)*d);
    const keys=new Float64Array(256*d), values=new Float64Array(256*d);
    for(let id=0;id<256;id++) {
        const h=norm(embed(id),block.attentionNorm);
        keys.set(mul(h,block.k),id*d);
        values.set(mul(h,block.v),id*d);
    }
    const frequencies=make(d/2,i=>10000**(-2*i/d));
    function rotate(source,offset,position,out) {
        for(let i=0;i<d;i+=2) {
            const a=source[offset+i],b=source[offset+i+1],angle=position*frequencies[i/2];
            const c=Math.cos(angle),s=Math.sin(angle);
            out[i]=a*c-b*s; out[i+1]=a*s+b*c;
        }
    }
    return (memory,length)=>{
        const last=embed(P.read8(memory,length-1));
        const q=mul(norm(last,block.attentionNorm),block.q);
        rotate(q,0,length-1,q);
        const k=new Float64Array(d), y=new Float64Array(d);
        let max=-Infinity,total=0;
        for(let pass=0;pass<3;pass++) {
            let position=0;
            while(position<length) {
                const words=P.read32Range(memory,position,Math.min(4096,Math.ceil((length-position)/4)));
                for(let j=0;j<words.length;j++) {
                    for(let shift=0;shift<32 && position<length;shift+=8,position++) {
                        const offset=((words[j]>>>shift)&255)*d;
                        rotate(keys,offset,position,k);
                        let dot=0;
                        for(let i=0;i<d;i++) dot+=q[i]*k[i];
                        const score=dot*scale;
                        if(pass===0) max=Math.max(max,score);
                        else if(pass===1) total+=Math.exp(score-max);
                        else {
                            const p=Math.exp(score-max)/total;
                            for(let i=0;i<d;i++) y[i]+=p*values[offset+i];
                        }
                    }
                }
            }
            assert.equal(position,length);
        }
        const h1=add(last,mul(y,block.o)), h=norm(h1,block.ffnNorm);
        const gate=mul(h,block.gate), up=mul(h,block.up);
        const x=add(h1,mul(gate.map((v,i)=>v*sigmoid(v)*up[i]),block.down));
        const logits=mul(norm(x,map.finalNorm),map.embedding);
        assert(logits.every(Number.isFinite));
        return logits;
    };
}

function withPrefix(length,byteAt,check) {
    const memory=P.createMemory({fixedCloud:7,byteLength:Math.ceil(length/4)*4});
    const handle=P.prepareMemory(memory,pose);
    try {
        for(let start=0;start<length;start+=16384) {
            const block=new Uint32Array(Math.min(4096,Math.ceil((length-start)/4)));
            for(let i=0;i<block.length*4 && start+i<length;i++)
                block[i>>>2]|=byteAt(start+i)<<((i%4)*8);
            P.write32Range(handle,start,block);
        }
        check(handle,memory.pages.reduce((s,p)=>s+p.cells.buffer.byteLength,0));
    } finally { P.releaseMemory(handle); }
}
function compare(weights,sequence) {
    const oracle=C.forward(config,weights,sequence).logits.slice(-C.VOCABULARY);
    withPrefix(sequence.length,i=>sequence[i],h=>{
        assert.deepEqual(evaluator(weights)(h,sequence.length),oracle);
    });
}
const original=C.initialize(config,20261214);
const trained=C.trainStep(config,original,C.encode('A sphere stores relative coordinates.')).weights;
assert.notDeepEqual(original,trained);
for(const length of [1,3,32,127,255,256])
    compare(trained,Uint16Array.from({length},(_,i)=>(i*31+57)%256));

// A deliberately constrained marker-classification task, not natural language.
// Give the four markers and answer digits distinct basis vectors. Distractors
// have other basis vectors. Freeze Q and K at their random initialization.
// Train only 16 readout coefficients via GG gradients on short examples.
// Neither the evaluator nor its memory reader knows the marker positions.
const markers=[65,66,67,68], labels=[50,48,51,49], query=63;
const weights=original.slice(), zero=part=>weights.fill(0,part.offset,part.offset+part.length);
for(const part of [map.embedding,block.v,block.o,block.down]) zero(part);
for(let id=0;id<256;id++) {
    let axis=8+id%3;
    if(markers.includes(id)) axis=4+markers.indexOf(id);
    if(labels.includes(id)) axis=id-48;
    if(id===query) axis=11;
    weights[map.embedding.offset+id*d+axis]=C.SCALE;
}
for(let i=4;i<8;i++) weights[block.v.offset+i*d+i]=C.SCALE;
weights[map.finalNorm.offset+11]=0;
const untrained=weights.slice();
for(let trial=0;trial<64;trial++) {
    const which=trial%4, example=Uint16Array.from({length:25},(_,i)=>97+(i+trial)%26);
    example[(trial*7)%23]=markers[which];
    example[23]=query;
    example[24]=labels[which];
    const step=C.trainStep(config,weights,example,{targetStart:23,targetCount:1,learningRate:.25});
    assert.equal(step.status,'PASS');
    for(let row=0;row<4;row++) for(let col=4;col<8;col++) {
        const at=block.o.offset+row*d+col;
        weights[at]=step.weights[at];
    }
}
assert.notDeepEqual(untrained,weights);
for(let i=0;i<4;i++) {
    const ids=Uint16Array.from({length:256},(_,j)=>97+j%26);
    ids[3+i*53]=markers[i]; ids[255]=query;
    compare(weights,ids);
    assert.equal(winner(C.forward(config,weights,ids).logits.slice(-C.VOCABULARY)),labels[i]);
}
console.log('Reference checks passed',10*C.VOCABULARY,'scores');

const length=4_000_000, run=evaluator(weights);
let state=20261214;
function filler(i) {
    state=(Math.imul(state,1664525)+1013904223)>>>0;
    return i===length-1 ? query : 97+(state>>>16)%26;
}
withPrefix(length,filler,(h,bytes)=>{
    assert.equal(bytes,Math.ceil(length/P.PAGE_BYTES)*P.PAGE_BYTES);
    const started=performance.now();
    const noMarker=run(h,length);
    assert(noMarker.every(x=>x===0));
    let correct=0, minGap=Infinity;
    for(const position of [0,Math.floor(length/2),length-2]) {
        const saved=P.read8(h,position);
        for(let i=0;i<markers.length;i++) {
            P.write8(h,position,markers[i]);
            const logits=run(h,length), answer=winner(logits);
            assert.equal(answer,labels[i]);
            correct++;
            const next=Math.max(...logits.filter((_,k)=>k!==answer));
            assert(logits[answer]>next);
            minGap=Math.min(minGap,logits[answer]-next);
        }
        P.write8(h,position,saved);
        console.log('Position checked',position,'correct',correct);
    }
    assert.equal(correct,12);
    // A trained, unrestricted random-initialized block also sees the first
    // byte. Check against an otherwise identical prefix with only byte 0 changed.
    const general=evaluator(trained), first=P.read8(h,0), a=general(h,length);
    P.write8(h,0,first^1);
    const b=general(h,length);
    const delta=Math.max(...b.map((v,i)=>Math.abs(v-a[i])));
    assert(delta>0);
    console.log(JSON.stringify({status:'PASS',length,bytes,parameters:weights.length,
        correct,minGap,firstByteMaxLogitChange:delta,peakKiB:process.resourceUsage().maxRSS,
        seconds:(performance.now()-started)/1000}));
});
