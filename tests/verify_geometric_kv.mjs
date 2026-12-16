// Standalone experiment, not a change to generateAsync. Node 24, no checkpoint.
// Compare the shipping decoder's logits with three incremental representations
// using its weights and its single-sphere page store. Neither evicts any prefix.
import assert from 'node:assert/strict';
import * as C from '../qml/components/engine/RelationCloudCausalLanguage.js';
import * as P from '../qml/components/engine/RelationCloudPagedGeometry.js';

const vec = (n, f) => Float64Array.from({length:n}, (_, i) => f(i));
const add = (a,b) => a.map((v,i) => v+b[i]);
const sigmoid = x => x >= 0 ? 1/(1+Math.exp(-x)) : Math.exp(x)/(1+Math.exp(x));
const pose = {centers:new Float32Array(27), frames:new Float32Array(81)};
for (let i=0; i<9; i++) pose.frames.set([0,1,0, -1,0,0, 0,0,1], i*9);

function incremental(c, weights, tokens, reference, mode, omitKeyRotation=false) {
    const map = C.layout(c), w = Float64Array.from(weights, v => v/C.SCALE);
    const {width,heads,layers,factorRank:rank} = c, head = width/heads, scale = 1/Math.sqrt(head);
    const shared = mode==='input', compact = mode==='latent';
    const size = compact ? rank : width, stride = (shared ? 1 : 2)*size*8;
    const memory = P.createMemory({fixedCloud:7, byteLength:tokens.length*(layers-Number(shared))*stride});
    const handle = P.prepareMemory(memory, pose);
    function reduce(x, part) {
        return vec(part.rank, k => {
            let sum=0;
            for (let i=0; i<x.length; i++) sum += x[i]*w[part.rightOffset+i*part.rank+k];
            return sum;
        });
    }
    function expand(z, part) {
        return vec(part.rows, row => {
            let sum=0;
            for (let k=0; k<part.rank; k++) sum += z[k]*w[part.leftOffset+row*part.rank+k];
            return sum;
        });
    }
    const project = (x, part) => expand(reduce(x,part), part);
    function norm(x, part) {
        const inverse = 1/Math.sqrt(x.reduce((s,v) => s+v*v,0)/width+1e-5);
        return x.map((v,i) => v*inverse*w[part.offset+i]);
    }
    function rope(x, position) {
        for (let i=0; i<width; i+=2) {
            const angle=position*10000**(-(i%head)/head), cs=Math.cos(angle), sn=Math.sin(angle);
            const a=x[i], b=x[i+1];
            x[i]=a*cs-b*sn;
            x[i+1]=a*sn+b*cs;
        }
        return x;
    }
    const embedding = token => vec(width,i=>w[map.embedding.offset+token*width+i]);
    // Both K and V are functions of one normalized input. For layer zero
    // that input can be derived directly from a prefix token and fixed weights.
    // Other layers need one vector. Reconstruct keys before applying RoPE.
    function attend(x, part, layer, t) {
        const q=rope(project(x,part.q),t), base=(layer-Number(shared))*tokens.length*stride;
        if (shared) {
            if (layer>0) P.write32Range(handle,base+t*stride,new Uint32Array(x.buffer));
        } else {
            const pair=new Float64Array(2*size);
            pair.set(compact ? reduce(x,part.k) : rope(project(x,part.k),t));
            pair.set(compact ? reduce(x,part.v) : project(x,part.v),size);
            P.write32Range(handle,base+t*stride,new Uint32Array(pair.buffer));
        }
        const read = address => new Float64Array(P.read32Range(handle,address,2*size).buffer);
        function restore(s, projection) {
            if (shared) {
                const h=layer===0 ? norm(embedding(tokens[s]),part.attentionNorm) : read(base+s*stride);
                return project(h,projection);
            }
            const saved=read(base+s*stride+(projection===part.v ? stride/2 : 0));
            return compact ? expand(saved,projection) : saved;
        }
        const scores = new Float64Array(heads*(t+1)), y = new Float64Array(width);
        for (let s=0; s<=t; s++) {
            const k=restore(s,part.k);
            if (shared || compact) rope(k,omitKeyRotation ? 0 : s);
            for (let h=0; h<heads; h++) {
                let dot=0;
                for (let i=h*head; i<(h+1)*head; i++) dot+=q[i]*k[i];
                scores[h*(t+1)+s]=dot*scale;
            }
        }
        for (let h=0; h<heads; h++) {
            const p=scores.subarray(h*(t+1),(h+1)*(t+1)), top=Math.max(...p);
            let sum=0;
            for (let s=0; s<=t; s++) sum+=(p[s]=Math.exp(p[s]-top));
            for (let s=0; s<=t; s++) p[s]/=sum;
        }
        for (let s=0; s<=t; s++) {
            const v=restore(s,part.v);
            for (let i=0; i<width; i++) y[i]+=scores[Math.floor(i/head)*(t+1)+s]*v[i];
        }
        return y;
    }
    let mismatches=0;
    try {
        for (let t=0; t<tokens.length; t++) {
            let x=embedding(tokens[t]);
            for (const [layer,part] of map.blocks.entries()) {
                const y=attend(norm(x,part.attentionNorm),part,layer,t);
                x=add(x,project(y,part.o));
                const h=norm(x,part.ffnNorm), gate=project(h,part.gate), up=project(h,part.up);
                x=add(x,project(gate.map((g,i)=>g*sigmoid(g)*up[i]),part.down));
            }
            const out=norm(x,map.finalNorm);
            for (let symbol=0; symbol<C.VOCABULARY; symbol++) {
                let value=0;
                for (let i=0; i<width; i++) value+=out[i]*w[map.embedding.offset+symbol*width+i];
                assert(Number.isFinite(value));
                if (!Object.is(value,reference[t*C.VOCABULARY+symbol])) mismatches++;
            }
        }
    } finally { P.releaseMemory(handle); }
    const bytes=memory.pages.reduce((sum,page)=>sum+page.cells.buffer.byteLength,0);
    assert.equal(bytes,memory.byteLength);
    return {bytes,mismatches};
}

for (const [factorRank,context] of [[16,32],[16,256],[2,256]]) {
    const c=C.config({width:16,heads:2,layers:4,ffn:190,context,factorRank});
    const training=C.encode('The blue sphere moves. Where is the blue sphere?').slice(0,33);
    const initial=C.initialize(c,20261214);
    const {weights,status}=C.trainStep(c,initial,training);
    assert.equal(status,'PASS');
    assert.notDeepEqual(weights,initial);
    if (factorRank===16) assert.equal(weights.length,52016);
    const tokens=Uint16Array.from({length:c.context},(_,i)=>(i*113+7)%256);
    const {logits}=C.forward(c,weights,tokens);
    assert.equal(logits.length,c.context*C.VOCABULARY);
    const full=incremental(c,weights,tokens,logits,'full');
    const reduced=incremental(c,weights,tokens,logits,'latent');
    const shared=incremental(c,weights,tokens,logits,'input');
    const control=incremental(c,weights,tokens,logits,'input',true);
    assert.equal(full.mismatches,0);
    assert.equal(reduced.mismatches,0);
    assert.equal(shared.mismatches,0);
    assert.equal(shared.bytes*8,full.bytes*3);
    assert(control.mismatches>0);
    console.log(JSON.stringify({factorRank,parameters:weights.length,positions:tokens.length,
        tokenBytes:tokens.byteLength,logits:logits.length,full,reduced,shared,
        wrongPositionMismatches:control.mismatches}));
}
