/* Finite ternary associative memory encoded as relative angle codewords.
 * Learned factors implement W=A^T A-diag(A^T A); they are part of the model,
 * not an expected-answer lookup. Recall updates neurons asynchronously using
 * exact integer overlaps. N squared derived connections are not independent
 * stored weights, and the diagonal correction need not preserve low rank. */
export const NEURAL_SCHEMA='gg.cloud-gpu.ai-request.v2';
export const MODEL_SCHEMA='gg.cloud-neural.model.v1';
export const MAX_NEURONS=2048,MAX_FACTORS=32,MAX_SWEEPS=16,MAX_WORK=1048576;
const FIELDS=['factorCount','factors','input','neurons','operation','patterns','schema','states','sweeps','threshold'];
const MODEL_FIELDS=['factorCount','factors','neurons','schema','states'];
const now=()=>globalThis.performance?.now?.()??Date.now();
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
function integer(value,lo,hi,code){need(Number.isInteger(value)&&value>=lo&&value<=hi,code);return value;}
function angle(value){need(value===0||value===90||value===180,'NEURAL_ANGLE_INVALID');return value;}
function value(code){return code/90-1;}
function angles(array,length,code='NEURAL_ANGLES_INVALID'){
    need((Array.isArray(array)||array instanceof Uint8Array)&&array.length===length,code);
    for(let i=0;i<length;i++)angle(array[i]);return array;
}
function keys(object,fields,code){need(object&&typeof object==='object'&&!Array.isArray(object)&&Object.keys(object).sort().join('|')===fields.join('|'),code);}

export function encodeAngles(array){
    need(Array.isArray(array)||array instanceof Uint8Array,'NEURAL_ANGLES_INVALID');
    integer(array.length,0,MAX_NEURONS*MAX_FACTORS,'NEURAL_ENCODING_COUNT_INVALID');
    angles(array,array.length);let binary='';
    for(let i=0;i<array.length;i+=16384)binary+=String.fromCharCode(...array.slice(i,i+16384));
    return btoa(binary);
}
export function decodeAngles(text,count){
    integer(count,0,MAX_NEURONS*MAX_FACTORS,'NEURAL_ENCODING_COUNT_INVALID');
    need(typeof text==='string'&&text.length===4*Math.ceil(count/3)
        &&/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(text),'NEURAL_ENCODING_INVALID');
    let binary;try{binary=atob(text);}catch{throw new RangeError('NEURAL_ENCODING_INVALID');}
    need(binary.length===count&&btoa(binary)===text,'NEURAL_ENCODING_INVALID');
    const out=new Uint8Array(count);for(let i=0;i<count;i++)out[i]=angle(binary.charCodeAt(i));return out;
}
export function createModel(neurons=2048){
    integer(neurons,1,MAX_NEURONS,'NEURAL_NEURON_COUNT_INVALID');
    const states=new Uint8Array(neurons);states.fill(90);
    return {schema:MODEL_SCHEMA,neurons,factorCount:0,factors:new Uint8Array(0),states};
}
export function validateModel(model){
    keys(model,MODEL_FIELDS,'NEURAL_MODEL_FIELDS_INVALID');need(model.schema===MODEL_SCHEMA,'NEURAL_MODEL_SCHEMA_INVALID');
    const n=integer(model.neurons,1,MAX_NEURONS,'NEURAL_NEURON_COUNT_INVALID');
    const p=integer(model.factorCount,0,MAX_FACTORS,'NEURAL_FACTOR_COUNT_INVALID');
    need(model.factors instanceof Uint8Array&&model.states instanceof Uint8Array,'NEURAL_MODEL_ARRAY_INVALID');
    angles(model.factors,n*p);angles(model.states,n);
    need(model.factors.buffer!==model.states.buffer,'NEURAL_MODEL_ALIAS_INVALID');return model;
}
export function parsePattern(text,neurons){
    integer(neurons,1,MAX_NEURONS,'NEURAL_NEURON_COUNT_INVALID');need(typeof text==='string'&&text.length<=MAX_NEURONS*4,'NEURAL_PATTERN_INVALID');
    const compact=text.replace(/\s+/g,'');need(compact.length===neurons&&/^[-0+]+$/.test(compact),'NEURAL_PATTERN_INVALID');
    return Uint8Array.from(compact,c=>c==='-'?0:c==='0'?90:180);
}
export function parsePatterns(text,neurons){
    integer(neurons,1,MAX_NEURONS,'NEURAL_NEURON_COUNT_INVALID');need(typeof text==='string'&&text.length<=(MAX_NEURONS*4+2)*MAX_FACTORS,'NEURAL_PATTERNS_INVALID');
    const rows=text.trim().split(/[\r\n;]+/).filter(row=>row.trim());
    need(rows.length>=1&&rows.length<=MAX_FACTORS,'NEURAL_PATTERNS_INVALID');return rows.map(row=>parsePattern(row,neurons));
}
export function formatPattern(array){angles(array,array.length);return Array.from(array,v=>v===0?'-':v===90?'0':'+').join('');}
export function defaultPatterns(neurons=2048){
    integer(neurons,16,MAX_NEURONS,'NEURAL_PRESET_SHAPE_INVALID');need((neurons&(neurons-1))===0,'NEURAL_PRESET_SHAPE_INVALID');
    const bits=Math.log2(neurons);
    return Array.from({length:3},(_,pattern)=>Uint8Array.from({length:neurons},(_,i)=>i%4===0?90:((i>>(bits-1-pattern))&1)?180:0));
}
export function makeNoisyInput(pattern,fraction=.1,seed=20261204){
    need((Array.isArray(pattern)||pattern instanceof Uint8Array)&&pattern.length>=1&&pattern.length<=MAX_NEURONS,'NEURAL_PATTERN_INVALID');
    angles(pattern,pattern.length);need(typeof fraction==='number'&&Number.isFinite(fraction)&&fraction>=0&&fraction<=1,'NEURAL_NOISE_INVALID');
    integer(seed,0,0xffffffff,'NEURAL_SEED_INVALID');let state=seed>>>0;
    const random=()=>{state=(state+0x6d2b79f5)>>>0;let t=Math.imul(state^(state>>>15),1|state);t^=t+Math.imul(t^(t>>>7),61|t);return ((t^(t>>>14))>>>0)/4294967296;};
    const out=Uint8Array.from(pattern),indices=Uint16Array.from({length:out.length},(_,i)=>i),amount=Math.floor(out.length*fraction);
    for(let i=0;i<amount;i++){
        const j=i+Math.floor(random()*(out.length-i)),chosen=indices[j];indices[j]=indices[i];indices[i]=chosen;
        out[chosen]=out[chosen]===90?(random()<.5?0:180):180-out[chosen];
    }
    return out;
}

function requestData(request){
    keys(request,FIELDS,'NEURAL_REQUEST_FIELDS_INVALID');need(request.schema===NEURAL_SCHEMA,'NEURAL_REQUEST_SCHEMA_INVALID');
    need(request.operation==='train'||request.operation==='recall','NEURAL_OPERATION_INVALID');
    const n=integer(request.neurons,1,MAX_NEURONS,'NEURAL_NEURON_COUNT_INVALID');
    const p=integer(request.factorCount,0,MAX_FACTORS,'NEURAL_FACTOR_COUNT_INVALID');
    integer(request.sweeps,1,MAX_SWEEPS,'NEURAL_SWEEPS_INVALID');integer(request.threshold,0,64,'NEURAL_THRESHOLD_INVALID');
    need(n*Math.max(p,1)*request.sweeps<=MAX_WORK,'NEURAL_WORK_BUDGET_EXCEEDED');
    need(Array.isArray(request.patterns)&&request.patterns.length<=MAX_FACTORS,'NEURAL_PATTERNS_INVALID');
    if(request.operation==='train')need(request.sweeps===1&&request.input===''&&request.patterns.length>=1&&p+request.patterns.length<=MAX_FACTORS,'NEURAL_TRAINING_BUDGET_INVALID');
    else need(request.patterns.length===0,'NEURAL_RECALL_PATTERNS_FORBIDDEN');
    const factors=decodeAngles(request.factors,n*p),states=decodeAngles(request.states,n);
    return {n,p,factors,states,patterns:request.patterns.map(text=>decodeAngles(text,n)),
        input:request.operation==='recall'?decodeAngles(request.input,n):null,
        sweeps:request.sweeps,threshold:request.threshold,operation:request.operation};
}
export function validateRequest(request){requestData(request);return request;}
export function createRequest(model,{operation,patterns=[],input=null,sweeps=4,threshold=0}={}){
    validateModel(model);need(Array.isArray(patterns),'NEURAL_PATTERNS_INVALID');
    const n=model.neurons;
    const request={schema:NEURAL_SCHEMA,operation,neurons:n,factorCount:model.factorCount,
        factors:encodeAngles(model.factors),states:encodeAngles(model.states),
        patterns:patterns.map(pattern=>encodeAngles(typeof pattern==='string'?parsePattern(pattern,n):angles(pattern,n))),
        input:operation==='recall'?encodeAngles(typeof input==='string'?parsePattern(input,n):angles(input,n)): '',
        sweeps:operation==='train'?1:sweeps,threshold};
    return validateRequest(request);
}
function energy(factors,p,states,n,threshold){
    let result=0;
    for(let mu=0;mu<p;mu++){
        let overlap=0,diagonal=0;
        for(let i=0;i<n;i++){const a=value(factors[mu*n+i]),s=value(states[i]);overlap+=a*s;diagonal+=a*a*s*s;}
        result-=overlap*overlap;result+=diagonal;
    }
    for(let i=0;i<n;i++)result+=2*threshold*value(states[i])**2;
    return result===0?0:result;
}
export function energyTwice(model,states=model.states,threshold=0){validateModel(model);angles(states,model.neurons);integer(threshold,0,64,'NEURAL_THRESHOLD_INVALID');return energy(model.factors,model.factorCount,states,model.neurons,threshold);}
function* execute(d){
    const {n,threshold}=d;let p=d.p,factors=d.factors,states=d.states,changes=0,neuronUpdates=0,factorWrites=0;
    let energyBefore,energyAfter;
    if(d.operation==='train'){
        energyBefore=energy(factors,p,states,n,threshold);
        const next=new Uint8Array((p+d.patterns.length)*n);next.set(factors);
        for(let mu=0;mu<d.patterns.length;mu++){next.set(d.patterns[mu],(p+mu)*n);factorWrites+=n;yield;}
        factors=next;p+=d.patterns.length;energyAfter=energy(factors,p,states,n,threshold);
    }else{
        states.set(d.input);const overlaps=new Int32Array(p),diagonal=new Uint8Array(n);
        for(let mu=0;mu<p;mu++)for(let i=0;i<n;i++){
            const a=value(factors[mu*n+i]);overlaps[mu]+=a*value(states[i]);diagonal[i]+=a*a;
            if((i&255)===255)yield;
        }
        const overlapEnergy=()=>{
            let e=0;for(let mu=0;mu<p;mu++)e-=overlaps[mu]**2;
            for(let i=0;i<n;i++)e+=(diagonal[i]+2*threshold)*value(states[i])**2;
            return e===0?0:e;
        };
        energyBefore=overlapEnergy();
        for(let sweep=0;sweep<d.sweeps;sweep++)for(let i=0;i<n;i++){
            const old=value(states[i]);let field=-diagonal[i]*old;
            for(let mu=0;mu<p;mu++)field+=value(factors[mu*n+i])*overlaps[mu];
            const next=field>threshold?1:field<-threshold?-1:0,delta=next-old;
            if(delta){states[i]=(next+1)*90;changes++;for(let mu=0;mu<p;mu++)overlaps[mu]+=value(factors[mu*n+i])*delta;}
            neuronUpdates++;if((i&63)===63)yield;
        }
        energyAfter=overlapEnergy();need(energyAfter<=energyBefore,'NEURAL_ENERGY_INCREASED');
    }
    return {factors,states,factorCount:p,neurons:n,neuronUpdates,factorWrites,changes,energyBefore,energyAfter};
}
export function referenceNeural(request){
    const start=now(),iterator=execute(requestData(request));let step;
    do{step=iterator.next();}while(!step.done);
    return {...step.value,cpuMs:now()-start};
}
export async function referenceNeuralAsync(request,{sliceMs=4,yieldControl=()=>new Promise(resolve=>setTimeout(resolve,0)),now:readNow=now,isCancelled=()=>false}={}){
    need(typeof sliceMs==='number'&&Number.isFinite(sliceMs)&&sliceMs>=.25&&sliceMs<=16
        &&typeof yieldControl==='function'&&typeof readNow==='function'&&typeof isCancelled==='function','NEURAL_ASYNC_OPTIONS_INVALID');
    const cancelled=()=>need(!isCancelled(),'NEURAL_CANCELLED');cancelled();
    let start=readNow(),cpuMs=0,yields=0;const iterator=execute(requestData(request));
    while(true){
        cancelled();const step=iterator.next();
        if(step.done)return {...step.value,cpuMs:cpuMs+Math.max(0,readNow()-start),yields};
        if(readNow()-start>=sliceMs){cpuMs+=Math.max(0,readNow()-start);yields++;await yieldControl();start=readNow();}
    }
}
export function projectAngles(states){
    need((Array.isArray(states)||states instanceof Uint8Array)&&states.length>=1&&states.length<=MAX_NEURONS,'NEURAL_STATE_INVALID');
    angles(states,states.length);const out=new Float32Array(states.length*3);
    for(let i=0;i<states.length;i++){out[i*3]=states[i]===0?1:states[i]===180?-1:0;out[i*3+1]=states[i]===90?1:0;}
    return out;
}
export function readDirections(positions){
    need(positions instanceof Float32Array&&positions.length>=3&&positions.length%3===0&&positions.length<=MAX_NEURONS*3,'NEURAL_GEOMETRY_INVALID');
    const states=new Uint8Array(positions.length/3);
    for(let i=0;i<states.length;i++){
        const x=positions[i*3],y=positions[i*3+1],z=positions[i*3+2],radial=Math.hypot(x,y);
        need(Number.isFinite(radial)&&Number.isFinite(z)&&radial>1e-8&&Math.abs(z)<=radial*.001,'NEURAL_GEOMETRY_INVALID');
        const degrees=(Math.atan2(y,x)*180/Math.PI+360)%360;let nearest=0,gap=Infinity;
        for(const candidate of [0,90,180]){const error=Math.abs(((degrees-candidate+540)%360)-180);if(error<gap){nearest=candidate;gap=error;}}
        need(gap<=5,'NEURAL_GEOMETRY_UNSETTLED');states[i]=nearest;
    }
    return states;
}
export function weightAt(model,row,column){
    validateModel(model);integer(row,0,model.neurons-1,'NEURAL_NEURON_INDEX_INVALID');integer(column,0,model.neurons-1,'NEURAL_NEURON_INDEX_INVALID');
    if(row===column)return 0;let result=0;for(let mu=0;mu<model.factorCount;mu++)result+=value(model.factors[mu*model.neurons+row])*value(model.factors[mu*model.neurons+column]);return result===0?0:result;
}
export function describe(model){
    validateModel(model);const n=model.neurons,p=model.factorCount;
    return {neurons:n,factorCount:p,learnedFactorSlots:p*n,neuronSlots:n,modelBytes:model.factors.byteLength+model.states.byteLength,
        factorBytes:model.factors.byteLength,stateBytes:model.states.byteLength,derivedEntries:n*n,derivedConnections:n*(n-1),
        unorderedPairs:n*(n-1)/2,denseInt8Bytes:n*n,activationLevels:3,neuronConfigurationBits:n*Math.log2(3),
        factorPartRankUpperBound:Math.min(n,p),diagonalCorrection:true};
}
