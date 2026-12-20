// Small numerical expert for the same @x: examples as the byte decoder.
// Only TRAIN supplies labels during fitting. Parsers discard catalogue IDs
// and separate units. They never calculate the expected output.
function parse(input){
    if(typeof input!=='string'||input.length>64||!input.startsWith('@x:')||!input.endsWith('='))return null;
    const s=input.slice(3,-1);
    let m;
    const task=(key,x,y=0,categorical=false)=>Number.isFinite(+x)&&Number.isFinite(+y)
        &&Math.abs(x)<=1e10&&Math.abs(y)<=1e10?{key,x:+x,y:+y,categorical}:null;
    if((m=/^(\d+) (innan|efter) (\d+)$/.exec(s)))return task(m[2],m[1],m[3],true);
    if((m=/^t(\d+)([&|^])(\d+)$/.exec(s)))return task(m[2],m[1],m[3]);
    if((m=/^k[a-z0-9]+,(-?\d+),(-?\d+)$/.exec(s)))return task('k',m[1],m[2],true);
    if((m=/^(\d+)([+\-*/])(\d+)$/.exec(s)))return m[2]==='/'&&!+m[3]?null:task(m[2],m[1],m[3]);
    if((m=/^(a|dc)\d+:(\d+)\/(\d+)%$/.exec(s)))return +m[3]?task('%',m[2],m[3]):null;
    if((m=/^dz\d+:100nm@z([-.+\de]+)$/.exec(s)))return task('z',m[1]);
    // Express the input in the requested output scale. The reciprocal
    // distance and the light-time law still have to be learned from TRAIN.
    if((m=/^(?:dp|g)\d+:([.+\de-]+)mas>(10|100)?pc$/.exec(s)))return +m[1]>0?task('mas',m[1]*(m[2]||1)):null;
    if((m=/^p\d+\.\d+:([.+\de-]+)AU\/c>(s|min|h|d)$/.exec(s)))return task('AU',m[1]/({s:1,min:60,h:3600,d:86400})[m[2]]);
    if((m=/^s(\d+)$/.exec(s)))return +m[1]?task('s',m[1]):null;
    if((m=/^([wn])(-?\d+),(-?\d+)$/.exec(s)))return task(m[1],m[2],m[3],m[1]==='w');
    if((m=/^h([.\d]+),([.\d]+),([.\d]+)$/.exec(s)))return {key:'h',x:+m[1],y:+m[2],salt:+m[3]};
    if((m=/^([bjJr])\d+,-?\d+,(-?\d+),(-?\d+)$/.exec(s)))return task(m[1],m[2],m[3],true);
    return null;
}

// Same candidate coordinates for every task. Choose the simplest fit
// minimising TRAIN errors. No operator -> function dispatch at inference.
const features=[(x,y)=>x,(x,y)=>y,(x,y)=>x+y,(x,y)=>x-y,(x,y)=>x*y,
    (x,y)=>x/y,(x,y)=>y/x,(x,y)=>1/x,(x,y)=>1/y,(x,y)=>Math.abs(x)-Math.abs(y),(x,y)=>x&y,(x,y)=>x|y,(x,y)=>x^y];
function predict(model,z){
    if(!Number.isFinite(z))return null;
    if(!model.cuts)return String(Math.round(model.offset+model.slope*z));
    let i=0;
    while(i<model.cuts.length&&z>model.cuts[i])i++;
    return model.labels[i];
}
function fitColumn(samples,column,categorical){
    const feature=features[column],n=samples.length;
    let mx=0,my=0,xx=0,xy=0,i=0;
    const ranges=new Map();
    for(const {x,y,target} of samples){
        const z=feature(x,y);
        if(!Number.isFinite(z))return null;
        if(categorical){
            const r=ranges.get(target)??{lo:z,hi:z,label:target};
            r.lo=Math.min(r.lo,z);r.hi=Math.max(r.hi,z);ranges.set(target,r);
        }else{
            const delta=z-mx;
            mx+=delta/(++i);my+=(Number(target)-my)/i;
            xx+=delta*(z-mx);xy+=delta*(Number(target)-my);
        }
    }
    let model;
    if(categorical){
        if(ranges.size<2)return null;
        const sorted=[...ranges.values()].sort((a,b)=>(a.lo+a.hi)-(b.lo+b.hi));
        const cuts=sorted.slice(1).map((b,j)=>(sorted[j].hi+b.lo)/2);
        if(cuts.some((v,j)=>j&&v<=cuts[j-1]))return null;
        model={column,cuts,labels:sorted.map(r=>r.label)};
    }else{
        if(!(xx>0))return null;
        const slope=xy/xx;
        model={column,slope,offset:my-slope*mx};
    }
    let misses=0;
    for(const {x,y,target} of samples)if(predict(model,feature(x,y))!==target)misses++;
    return {model,misses,n};
}

// Active queries on the TRAIN grid. Resolution is one kelvin. The table
// stores inferred class boundaries, never observations at a held pressure.
async function fitPhase(sample,yieldTurn){
    const points=new Uint16Array(182*11);
    let used=0;
    for(let i=0;i<182;i++){
        if(i%4===0)await yieldTurn();
        for(let j=0;j<=4;j++){
            const start=i*11;
            for(let edge=0;edge<2;edge++){
                let lo=150,hi=470;
                while(hi-lo>1){
                    const t=(lo+hi)>>1,{input,target}=sample(i,j*10,t);
                    used++;
                    points[start]=Number(input.split(',')[1]);
                    if(edge===0?target==='i':target!=='v')lo=t;else hi=t;
                }
                points[start+1+2*j+edge]=hi;
            }
        }
    }
    return {points,used};
}
function phase(points,T,p,S){
    if(!(T>=150&&T<=470&&p>=5&&p<=200&&S>=0&&S<=40))return null;
    let a=0,b=points.length/11-1;
    while(b-a>1){
        const m=(a+b)>>1;
        if(points[m*11]>p)b=m;else a=m;
    }
    const j=Math.min(3,Math.floor(S/10)),f=S/10-j,
        g=Math.min(1,(p-points[a*11])/(points[b*11]-points[a*11]));
    for(let edge=0;edge<2;edge++){
        const l=a*11+1+j*2+edge,r=b*11+1+j*2+edge;
        const boundary=(1-g)*((1-f)*points[l]+f*points[l+2])+g*((1-f)*points[r]+f*points[r+2])-.5;
        if(T<boundary)return edge===0?'i':'l';
    }
    return 'v';
}

// A learned boundary on integer coordinate differences. Comparing both
// directions preserves equality even if the learned cut isn't exactly zero.
export function spatialOrder(cut,a,b){
    return Number(a-b>cut)-Number(b-a>cut);
}
function boundary(models){
    const m=models.get('k');
    return m?.column===3&&m.labels?.join('')==='01'&&Math.abs(m.cuts[0])<1?m.cuts[0]:null;
}
export async function fitNumbers(book,{cancel=()=>false,perSource=2048,transfer=true}={}){
    if(!Number.isInteger(perSource)||perSource<1||perSource>4096)throw RangeError('LAB_SAMPLES');
    const groups=new Map(),models=new Map();
    let seen=0,start=performance.now();
    const yieldTurn=async()=>{
        if(performance.now()-start>8){await new Promise(r=>setTimeout(r,0));start=performance.now();}
        if(cancel())throw Error('LAB_CANCELLED');
    };
    const {points,used}=await fitPhase(book.waterSample,yieldTurn);
    seen+=used;
    for(const pool of book.train){
        if(pool===book.train[2])continue;
        for(let i=0;i<Math.min(perSource,pool.length);i++){
            if(!(i%128))await yieldTurn();
            const row=pool.at(i),p=parse(row.input);
            if(!p)throw Error('LAB_FORMAT');
            if(!groups.has(p.key))groups.set(p.key,[]);
            groups.get(p.key).push({...p,target:row.target});seen++;
        }
    }
    // Generate boundary exercises from TRAIN only. Order words previously
    // saw unequal operands only. Extra ties use values outside both decks.
    // For ions, reuse a training threshold with the photon on the boundary.
    for(const key of ['innan','efter','j','J']){
        const samples=groups.get(key);
        if(!samples?.length)continue;
        const word=key.length>1,x=word?65536:samples[0].x;
        samples.push({key,x,y:x,target:word?'n':'1',categorical:true});seen++;
    }
    for(const [key,samples] of groups){
        if(samples.length<4)continue;
        let best=null;
        for(let i=0;i<features.length;i++){
            await yieldTurn();
            const fit=fitColumn(samples,i,samples[0].categorical);
            if(fit&&(!best||fit.misses<best.misses))best=fit;
            if(best?.misses===0)break;
        }
        if(best)models.set(key,best.model);
    }
    // Replace separate cut tables only on exact agreement with every
    // training label. Learn a small output vocabulary per domain. Wind
    // compares component magnitudes, the other tasks use signed positions.
    const cut=boundary(models);
    if(transfer&&cut!==null)for(const [key,model] of models){
        if(key==='k'||!model.cuts)continue;
        const rank=[null,null,null],absolute=key==='w';
        const consistent=groups.get(key).every(({x,y,target})=>{
            const i=1+spatialOrder(cut,absolute?Math.abs(x):x,absolute?Math.abs(y):y);
            return (rank[i]??=target)===target;
        });
        if(consistent&&rank[0]!=null&&rank[2]!=null){
            rank[1]??=predict(model,features[model.column](0,0));
            models.set(key,{rank});
        }
    }
    // The exported predictor closes over learned coefficients alone.
    return predictor(models,seen,points);
}
function predictor(models,seen,points){
    const order=boundary(models);
    function evaluate(p){
        const m=p&&models.get(p.key);
        if(p?.key==='h')return phase(points,p.x,p.y,p.salt);
        if(!m)return null;
        if(m.rank){
            const {x,y}=p,abs=p.key==='w';
            return m.rank[1+spatialOrder(order,abs?Math.abs(x):x,abs?Math.abs(y):y)];
        }
        return predict(m,features[m.column](p.x,p.y));
    }
    const exportState=(weights,policy)=>{
        const json=new TextEncoder().encode(JSON.stringify({coefficients:[...models],seen,weights,policy}));
        const data=new Uint8Array(points.byteLength+json.length);
        data.set(new Uint8Array(points.buffer));data.set(json,points.byteLength);
        return data;
    };
    return {answer:input=>evaluate(parse(input)),evaluate,seen,models:models.size+1,order,
        shared:[...models].filter(([,m])=>m.rank).map(([key])=>key),exportState};
}

// Private, same-runtime record in an owned 3D bank. No external files.
export function readNumbers(bytes){
    const n=182*11;
    const points=new Uint16Array(bytes.slice(0,n*2).buffer);
    const {coefficients,seen,weights,policy}=JSON.parse(new TextDecoder().decode(bytes.subarray(n*2)));
    return {...predictor(new Map(coefficients),seen,points),weights,policy};
}

// One bounded streaming epoch. Update the linear fits with all TRAIN
// values, and collect a bounded, well-spread sample of missed questions
// per source for the causal head. Quiz rows never enter these accumulators.
export async function trainNumbers(book,expert,{cancel=()=>false,progress=()=>{},sliceMs=8}={}){
    const bytes=expert.exportState(expert.weights),offset=182*11*2;
    const models=new Map(JSON.parse(new TextDecoder().decode(bytes.subarray(offset))).coefficients);
    const stats=new Map(),rows=[],review=[];
    let seen=0,right=0,start=performance.now();
    const total=book.train.reduce((n,p)=>n+p.length,0);
    for(const [k,pool] of book.train.entries()){
        const hard=[];
        let correct=0,misses=0;
        for(let i=0;i<pool.length;i++){
            if(!(i%512)){
                if(cancel())throw Error('LAB_CANCELLED');
                if(performance.now()-start>sliceMs){
                    progress(seen,total,book.names[k]);
                    await new Promise(r=>setTimeout(r,0));start=performance.now();
                    if(cancel())throw Error('LAB_CANCELLED');
                }
            }
            const {input,target}=pool.ordered(i),p=parse(input);
            if(!p)throw Error('LAB_FORMAT');
            const m=models.get(p.key);
            if(m&&!m.cuts&&!m.rank){
                const z=features[m.column](p.x,p.y);
                if(Number.isFinite(z)){
                    const a=stats.get(p.key)??{x:0,y:0,xx:0,xy:0,n:0,pools:new Set()},delta=z-a.x;
                    a.pools.add(k);
                    a.x+=delta/++a.n;a.y+=(Number(target)-a.y)/a.n;
                    a.xx+=delta*(z-a.x);a.xy+=delta*(Number(target)-a.y);stats.set(p.key,a);
                }
            }
            if(expert.evaluate(p)===target)correct++;
            else{
                misses++;
                if(hard.length<64)hard.push(i);
                else{
                    // Deterministic reservoir. No randomness on replay.
                    let h=Math.imul(misses^(misses>>>16),0x7feb352d);
                    h=Math.imul(h^(h>>>15),0x846ca68b);
                    const slot=((h^(h>>>16))>>>0)%misses;
                    if(slot<64)hard[slot]=i;
                }
            }
            seen++;
        }
        right+=correct;review.push(Uint32Array.from(hard));
        rows.push({name:book.names[k],correct,n:pool.length});
    }
    if(cancel())throw Error('LAB_CANCELLED');
    // Targets are rounded. A more precise least-squares coefficient need
    // not reproduce more labels. Try shorter rules and replay only the
    // affected TRAIN sources. Require non-regression on each source, even
    // when several catalogues share a learned scale or reciprocal.
    const proposals=new Map(),replay=new Set();
    for(const [key,a] of stats)if(a.xx>0){
        const m=models.get(key),slope=a.xy/a.xx,offset=a.y-a.x*slope;
        const variants=new Map();
        function offer(slope,offset){
            if(!Number.isFinite(slope)||!Number.isFinite(offset))return;
            const model={column:m.column,slope,offset},tag=JSON.stringify(model);
            if(!variants.has(tag))variants.set(tag,{model,size:tag.length,miss:new Uint32Array(rows.length),total:0});
        }
        offer(m.slope,m.offset);offer(slope,offset);
        for(let digits=1;digits<=7;digits++)offer(Number(slope.toPrecision(digits)),Math.round(offset));
        if(variants.size>1){
            proposals.set(key,[...variants.values()]);
            for(const k of a.pools)replay.add(k);
        }
    }
    for(const k of replay){
        const pool=book.train[k];
        for(let i=0;i<pool.length;i++){
            if(!(i%512)&&performance.now()-start>sliceMs){
                progress(seen,total,'Prövar kortare regler · '+book.names[k]);
                await new Promise(r=>setTimeout(r,0));start=performance.now();
                if(cancel())throw Error('LAB_CANCELLED');
            }
            const {input,target}=pool.ordered(i),p=parse(input),variants=proposals.get(p.key);
            if(!variants)continue;
            const z=features[variants[0].model.column](p.x,p.y);
            for(const v of variants)if(predict(v.model,z)!==target){v.miss[k]++;v.total++;}
        }
    }
    if(cancel())throw Error('LAB_CANCELLED');
    let changes=0,gain=0;
    for(const [key,[current,...rest]] of proposals){
        let best=current;
        for(const v of rest){
            if(v.miss.some((n,k)=>n>current.miss[k]))continue;
            if(v.total<best.total||v.total===best.total&&v.size<best.size)best=v;
        }
        if(best!==current){models.set(key,best.model);changes++;gain+=current.total-best.total;}
    }
    return {trained:predictor(models,seen,new Uint16Array(bytes.slice(0,offset).buffer)),seen,right,review,rows,changes,gain};
}

// Probe disjoint source rows only after freezing the expert. Failures to
// answer are counted as misses. No test label is passed to the predictor.
export function numberProbe(book,expert,limit=128){
    const rows=book.quiz.map((pool,k)=>{
        const n=Math.min(pool.length,limit);
        let correct=0,missing=0;
        for(let i=0;i<n;i++){
            const row=pool.at(i),value=expert.answer(row.input);
            if(value===row.target)correct++;
            if(value===null)missing++;
        }
        return {name:book.names[k],n,correct,missing};
    });
    const sum=key=>rows.reduce((n,r)=>n+r[key],0);
    return {n:sum('n'),correct:sum('correct'),missing:sum('missing'),rows};
}
