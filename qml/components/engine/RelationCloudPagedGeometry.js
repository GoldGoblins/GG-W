/* Addressed RAM inside the same nine-sphere machine. Legacy pages own Float32
 * XYZ; single-sphere pages own exact packed geometric cell coordinates.
 * Neither format retains decoded words outside the current call.
 * Absent pages are architectural zero memory; their canonical coordinates
 * are generated and observed when read. A page is not a second model.
 *
 * Handles require exclusive ownership of memory and a fixed shared pose.
 * Stores independently observe a proposed Float32 position before publishing
 * it. Bulk loads stage touched pages and publish one table after all checks.
 */
export const MEMORY_SCHEMA='gg.cloud-paged-geometry.memory.v1';
export const SINGLE_CLOUD_MEMORY_SCHEMA='gg.cloud-paged-geometry.single-cloud-memory.v1';
export const MAX_SINGLE_CLOUD_BYTES=512*1024*1024;
export const MAX_BYTES=16*1024*1024,PAGE_BYTES=4096,WORDS_PER_PAGE=1024,PAGE_COORDINATES=3072;
const EPS=Number.EPSILON,U32=2**-24;
// Outward binary64 rounding is used only while compiling a pose proof. The
// scratch word contains no model state or decoded memory observation.
const proofWord=new DataView(new ArrayBuffer(8));
function nextUp(value){
    if(value===Infinity)return value;if(value===0)return Number.MIN_VALUE;
    proofWord.setFloat64(0,value,false);let high=proofWord.getUint32(0,false),low=proofWord.getUint32(4,false);
    if(value>0){low=(low+1)>>>0;if(!low)high=(high+1)>>>0;}
    else if(!low){low=0xffffffff;high=(high-1)>>>0;}else low=(low-1)>>>0;
    proofWord.setUint32(0,high,false);proofWord.setUint32(4,low,false);return proofWord.getFloat64(0,false);
}
const nextDown=value=>-nextUp(-value),upAdd=(a,b)=>nextUp(a+b),upMul=(a,b)=>nextUp(a*b),
    U64=EPS/2,GAMMA6=nextUp((6*U64)/nextDown(1-6*U64));
const now=()=>performance.now();
const widths=[2048,2048,1024],masks=[2047,2047,1023],shifts=[0,11,22];
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const integer=(n,lo,hi,code)=>{need(Number.isInteger(n)&&n>=lo&&n<=hi,code);return n;};
const keys=(value,names,code)=>need(value&&typeof value==='object'&&!Array.isArray(value)
    &&Object.keys(value).sort().join('|')===names.slice().sort().join('|'),code);
function typed(value,length,code){
    need(value instanceof Float32Array&&value.length===length&&value.buffer instanceof ArrayBuffer
        &&value.byteOffset===0&&value.buffer.byteLength===length*4,code);
}
function salt(word,axis){
    let x=(word+Math.imul(axis+1,0x9e3779b1))>>>0;
    x^=x>>>16;x=Math.imul(x,0x7feb352d)>>>0;x^=x>>>15;x=Math.imul(x,0x846ca68b)>>>0;x^=x>>>16;
    return x&masks[axis];
}
function encode(value,word){
    const position=new Float32Array(3);
    for(let axis=0;axis<3;axis++){
        const q=(((value>>>shifts[axis])&masks[axis])+salt(word,axis))&masks[axis];
        position[axis]=(q+.5)/widths[axis]-.5;
    }
    return position;
}
function encodePacked(value,word){
    const x=((value&2047)+salt(word,0))&2047,
        y=(((value>>>11)&2047)+salt(word,1))&2047,
        z=((value>>>22)+salt(word,2))&1023;
    return (x|(y<<11)|(z<<22))>>>0;
}
const singleCloud=memory=>memory.schema===SINGLE_CLOUD_MEMORY_SCHEMA;
function pageValues(memory,page){return singleCloud(memory)?page.cells:page.positions;}
function checkPage(memory,page){
    if(singleCloud(memory))need(page.cells instanceof Uint32Array&&page.cells.length===WORDS_PER_PAGE
        &&page.cells.buffer instanceof ArrayBuffer&&page.cells.byteOffset===0
        &&page.cells.buffer.byteLength===PAGE_BYTES,'PAGED_PAGE_CELLS_INVALID');
    else typed(page.positions,PAGE_COORDINATES,'PAGED_PAGE_POSITIONS_INVALID');
}
function packedPosition(cell){
    // These are the salted geometric cell indices, not decoded RAM words.
    // Canonical cell centers are exactly representable in Float32. Literal
    // world observations and the all-cell pose proof describe these positions.
    return new Float32Array([((cell&2047)+.5)/2048-.5,(((cell>>>11)&2047)+.5)/2048-.5,
        ((cell>>>22)+.5)/1024-.5]);
}
function positionAt(memory,page,offset){return singleCloud(memory)?packedPosition(page.cells[offset]):page.positions.subarray(offset*3,offset*3+3);}
function setPosition(memory,page,offset,position){
    if(singleCloud(memory)){
        const x=Math.floor((position[0]+.5)*2048),y=Math.floor((position[1]+.5)*2048),z=Math.floor((position[2]+.5)*1024);
        page.cells[offset]=(x|(y<<11)|(z<<22))>>>0;
    }else page.positions.set(position,offset*3);
}
function copyPage(memory,page){return singleCloud(memory)?{index:page.index,cells:page.cells.slice()}:
    {index:page.index,positions:page.positions.slice()};}
function shape(memory,full){
    const single=memory?.schema===SINGLE_CLOUD_MEMORY_SCHEMA;
    keys(memory,['schema','byteLength','pages',...(single?['fixedCloud']:[])],'PAGED_MEMORY_FIELDS_INVALID');
    need(memory.schema===MEMORY_SCHEMA||single,'PAGED_MEMORY_SCHEMA_INVALID');
    integer(memory.byteLength,4,single?MAX_SINGLE_CLOUD_BYTES:MAX_BYTES,'PAGED_MEMORY_SIZE_INVALID');need(memory.byteLength%4===0,'PAGED_MEMORY_SIZE_INVALID');
    if(single)integer(memory.fixedCloud,0,8,'PAGED_CLOUD_INVALID');
    need(Array.isArray(memory.pages)&&memory.pages.length<=Math.ceil(memory.byteLength/PAGE_BYTES)
        &&memory.pages.length<=(single?MAX_SINGLE_CLOUD_BYTES:MAX_BYTES)/PAGE_BYTES,'PAGED_MEMORY_PAGES_INVALID');
    const buffers=new Set();let previous=-1;
    for(const page of memory.pages){
        keys(page,['index',single?'cells':'positions'],'PAGED_PAGE_FIELDS_INVALID');
        integer(page.index,0,Math.ceil(memory.byteLength/PAGE_BYTES)-1,'PAGED_PAGE_INDEX_INVALID');
        need(page.index>previous,'PAGED_PAGE_ORDER_INVALID');previous=page.index;
        checkPage(memory,page);const values=pageValues(memory,page);
        need(!buffers.has(values.buffer),'PAGED_PAGE_ALIAS');buffers.add(values.buffer);
        if(full&&!single)for(let i=0;i<page.positions.length;i++)need(Number.isFinite(page.positions[i])
            &&page.positions[i]>-.5&&page.positions[i]<.5,'PAGED_PAGE_POSITION_INVALID');
    }
    return memory;
}
function preparePose(pose,proofOptions=null){
    need(pose&&typeof pose==='object','PAGED_POSE_INVALID');typed(pose.centers,27,'PAGED_POSE_INVALID');typed(pose.frames,81,'PAGED_POSE_INVALID');
    need(pose.centers.buffer!==pose.frames.buffer,'PAGED_POSE_ALIAS');
    const centers=pose.centers.slice(),frames=pose.frames.slice(),inverse=new Float64Array(81),maxCenters=new Float64Array(9);
    for(const value of centers)need(Number.isFinite(value)&&Math.abs(value)<=8,'PAGED_POSE_INVALID');
    for(let cloud=0;cloud<9;cloud++){
        const p=cloud*3;maxCenters[cloud]=Math.max(Math.abs(centers[p]),Math.abs(centers[p+1]),Math.abs(centers[p+2]));
        const f=cloud*9;for(let i=0;i<9;i++)need(Number.isFinite(frames[f+i])&&Math.abs(frames[f+i])<=1.00001,'PAGED_POSE_INVALID');
        for(let a=0;a<3;a++)for(let b=a;b<3;b++){
            let dot=0;for(let d=0;d<3;d++)dot+=frames[f+a*3+d]*frames[f+b*3+d];
            need(Math.abs(dot-(a===b?1:0))<2e-5,'PAGED_POSE_INVALID');
        }
        const a=frames[f],b=frames[f+3],c=frames[f+6],d=frames[f+1],e=frames[f+4],g=frames[f+7],h=frames[f+2],i=frames[f+5],j=frames[f+8],
            co=[e*j-g*i,c*i-b*j,b*g-c*e,g*h-d*j,a*j-c*h,c*d-a*g,d*i-e*h,b*h-a*i,a*e-b*d],det=a*co[0]+b*co[3]+c*co[6];
        need(Math.abs(det-1)<3e-5,'PAGED_POSE_INVALID');for(let k=0;k<9;k++)inverse[f+k]=co[k]/det;
    }
    const observed={source:pose,sourceCenters:pose.centers,sourceFrames:pose.frames,centers,frames,inverse,maxCenters};
    if(proofOptions)observed.packedProof=compilePackedProof(observed,proofOptions);
    return observed;
}
function compilePackedProof(pose,{fixedCloud,noise=0,minMargin=4}){
    const p=fixedCloud*3,f=fixedCloud*9,worldMax=new Float64Array(3),worldDeviation=new Float64Array(3),
        subtractionError=new Float64Array(3),differenceMax=new Float64Array(3),
        deviation=new Float64Array(3),errorUpper=new Float64Array(3),distanceLower=new Float64Array(3),
        maxCenter=pose.maxCenters[fixedCloud],underflow=8*Number.MIN_VALUE;
    // Six rounded binary64 operations cover the three products and sums in
    // each world component. Float32 rounding adds u32*|unrounded|+2^-150.
    // All bounds use outward arithmetic, including their own construction.
    for(let d=0;d<3;d++){
        let magnitude=Math.abs(pose.centers[p+d]);
        for(let axis=0;axis<3;axis++)magnitude=upAdd(magnitude,upMul(.5,Math.abs(pose.frames[f+axis*3+d])));
        const arithmetic=upAdd(upMul(GAMMA6,magnitude),underflow),unroundedMax=upAdd(magnitude,arithmetic),
            float32Error=upAdd(upMul(U32,unroundedMax),2**-150);
        worldDeviation[d]=upAdd(arithmetic,float32Error);worldMax[d]=upAdd(unroundedMax,float32Error);
        subtractionError[d]=upAdd(upMul(U64,upAdd(worldMax[d],Math.abs(pose.centers[p+d]))),underflow);
        differenceMax[d]=upAdd(upAdd(worldMax[d],Math.abs(pose.centers[p+d])),subtractionError[d]);
    }
    const maxWorld=Math.max(...worldMax),common=upAdd(upAdd(1,maxWorld),maxCenter),
        roundError=upMul(128*EPS,common),componentErrors=Float64Array.from(worldMax,value=>
            upAdd(upAdd(upAdd(upMul(U32,value),2**-150),upMul(6,noise)),roundError));
    let safe=true;
    for(let axis=0;axis<3;axis++){
        let residual=0,worldError=0,subtractError=0,dotMagnitude=0,uncertainty=0;
        // Keep the relationship between input and inverse projection:
        // H*(F*x)-x=(H*F-I)*x. Plain independent cube intervals would lose it.
        for(let input=0;input<3;input++){
            let low=0,high=0;
            for(let d=0;d<3;d++){
                const product=pose.inverse[f+axis*3+d]*pose.frames[f+input*3+d];
                low=nextDown(low+nextDown(product));high=nextUp(high+nextUp(product));
            }
            const identity=axis===input?1:0;low=nextDown(low-identity);high=nextUp(high-identity);
            residual=upAdd(residual,upMul(.5,Math.max(Math.abs(low),Math.abs(high))));
        }
        for(let d=0;d<3;d++){
            const coefficient=Math.abs(pose.inverse[f+axis*3+d]);
            worldError=upAdd(worldError,upMul(coefficient,worldDeviation[d]));
            subtractError=upAdd(subtractError,upMul(coefficient,subtractionError[d]));
            dotMagnitude=upAdd(dotMagnitude,upMul(coefficient,differenceMax[d]));
            uncertainty=upAdd(uncertainty,upMul(coefficient,componentErrors[d]));
        }
        deviation[axis]=upAdd(upAdd(upAdd(residual,worldError),subtractError),upAdd(upMul(GAMMA6,dotMagnitude),underflow));
        const localMax=upAdd(.5,deviation[axis]),
            error=upAdd(uncertainty,upMul(256*EPS,upAdd(common,localMax))),
            // Addition before floor(), and subtraction of exact cell edges,
            // each need this extra binary64 rounding allowance.
            edgeRounding=upAdd(upMul(U64,upAdd(localMax,.5)),underflow),
            halfCell=1/(2*widths[axis]);
        errorUpper[axis]=error;distanceLower[axis]=nextDown(halfCell-upAdd(deviation[axis],edgeRounding));
        if(!(Number.isFinite(error)&&Number.isFinite(deviation[axis])&&distanceLower[axis]>0
            &&distanceLower[axis]>=upMul(minMargin,error)))safe=false;
    }
    return {fixedCloud,noise,minMargin,safe,deviation,errorUpper,distanceLower};
}
// Reuse the same all-cell mathematical proof for a bounded compiled kernel.
// This result is not model admission, memory ownership or a freshness token:
// the caller must separately own and pin the exact pose during execution.
export function certifyPackedPose(pose,fixedCloud){
    integer(fixedCloud,0,8,'PAGED_CLOUD_INVALID');
    return preparePose(pose,{fixedCloud,noise:0,minMargin:4}).packedProof.safe;
}
function identityPose(){
    const frames=new Float32Array(81);for(let cloud=0;cloud<9;cloud++)for(let axis=0;axis<3;axis++)frames[cloud*9+axis*4]=1;
    return {centers:new Float32Array(27),frames};
}
function worldPosition(position,word,pose,fixedCloud){
    const cloud=fixedCloud??word%9,p=cloud*3,f=cloud*9,out=new Float32Array(3);
    for(let axis=0;axis<3;axis++)out[axis]=pose.centers[p+axis]+pose.frames[f+axis]*position[0]
        +pose.frames[f+3+axis]*position[1]+pose.frames[f+6+axis]*position[2];
    return out;
}
function decode(position,word,pose,noise,minMargin,fixedCloud){
    const cloud=fixedCloud??word%9,p=cloud*3,f=cloud*9,world=worldPosition(position,word,pose,fixedCloud),local=new Float64Array(3),error=new Float64Array(3),
        maxWorld=Math.max(...Array.from(world,Math.abs)),maxCenter=Math.max(...Array.from(pose.centers.subarray(p,p+3),Math.abs));
    for(let axis=0;axis<3;axis++){
        let value=0,uncertainty=0;
        for(let d=0;d<3;d++){
            const coefficient=pose.inverse[f+axis*3+d];value+=coefficient*(world[d]-pose.centers[p+d]);
            uncertainty+=Math.abs(coefficient)*(U32*Math.abs(world[d])+2**-150+6*noise+128*EPS*(1+maxWorld+maxCenter));
        }
        local[axis]=value;error[axis]=uncertainty+256*EPS*(1+maxWorld+maxCenter+Math.abs(value));
    }
    let result=0,margin=Infinity;
    for(let axis=0;axis<3;axis++){
        const q=Math.floor((local[axis]+.5)*widths[axis]);need(q>=0&&q<widths[axis],'PAGED_CELL_OUTSIDE_CUBE');
        const lower=q/widths[axis]-.5,upper=(q+1)/widths[axis]-.5,
            distance=Math.min(local[axis]-lower,upper-local[axis]);
        margin=Math.min(margin,distance/error[axis]);
        const bits=(q-salt(word,axis))&masks[axis];result=(result|(bits<<shifts[axis]))>>>0;
    }
    need(margin>=minMargin,'PAGED_READ_MARGIN_UNSAFE');return {value:result,margin,world};
}
function observeCertifiedPacked(cell,word){
    return ((((cell&2047)-salt(word,0))&2047)
        |(((((cell>>>11)&2047)-salt(word,1))&2047)<<11)
        |((((cell>>>22)-salt(word,2))&1023)<<22))>>>0;
}
// Float32 legacy pages may hold the exact same canonical 11/11/10 cell
// centres as packed pages. Each used cloud gets a private pose-only proof;
// no decoded value or caller coordinate survives a read. Noncanonical local
// positions still require the complete world/inverse/margin observation.
const legacyPoseProofs=new WeakMap();
function proofForCloud(pose,cloud,noise,minMargin){
    const packed=pose.packedProof;
    if(packed&&packed.fixedCloud===cloud&&packed.noise===noise&&packed.minMargin===minMargin)return packed;
    let proofs=legacyPoseProofs.get(pose);
    if(!proofs){proofs=new Array(9);legacyPoseProofs.set(pose,proofs);}
    let proof=proofs[cloud];
    if(!proof||proof.noise!==noise||proof.minMargin!==minMargin)
        proofs[cloud]=proof=compilePackedProof(pose,{fixedCloud:cloud,noise,minMargin});
    return proof;
}
function certifiedLegacyPosition(position,word,pose,noise,minMargin,fixedCloud){
    const x=(position[0]+.5)*2048-.5,y=(position[1]+.5)*2048-.5,z=(position[2]+.5)*1024-.5;
    if(!Number.isInteger(x)||x<0||x>=2048||!Number.isInteger(y)||y<0||y>=2048
        ||!Number.isInteger(z)||z<0||z>=1024)return null;
    const cloud=fixedCloud??word%9,proof=proofForCloud(pose,cloud,noise,minMargin);
    if(!proof.safe)return null;
    return observeCertifiedPacked((x|(y<<11)|(z<<22))>>>0,word);
}
function observeLegacyValue(position,word,pose,noise,minMargin,fixedCloud){
    const observed=certifiedLegacyPosition(position,word,pose,noise,minMargin,fixedCloud);
    return observed===null?decode(position,word,pose,noise,minMargin,fixedCloud).value:observed;
}
function observePackedValue(cell,word,pose,noise,minMargin,fixedCloud){
    const proof=proofForCloud(pose,fixedCloud,noise,minMargin);
    if(proof.safe){
        // The immutable pose proof covers every canonical cell, not a prior
        // value at this address. Always read and unsalt the CURRENT cell.
        return observeCertifiedPacked(cell,word);
    }
    // Canonical11/11/10 cell centers are exact binary fractions. Reconstruct
    // scalars directly, then round each world component exactly as the old
    // Float32Array store did. The literal vector decoder remains independent
    // for legacy coordinates and reference checks.
    const x=((cell&2047)+.5)/2048-.5,y=(((cell>>>11)&2047)+.5)/2048-.5,z=((cell>>>22)+.5)/1024-.5,
        cloud=fixedCloud,p=cloud*3,f=cloud*9,c0=pose.centers[p],c1=pose.centers[p+1],c2=pose.centers[p+2],
        w0=Math.fround(c0+pose.frames[f]*x+pose.frames[f+3]*y+pose.frames[f+6]*z),
        w1=Math.fround(c1+pose.frames[f+1]*x+pose.frames[f+4]*y+pose.frames[f+7]*z),
        w2=Math.fround(c2+pose.frames[f+2]*x+pose.frames[f+5]*y+pose.frames[f+8]*z),
        a0=Math.abs(w0),a1=Math.abs(w1),a2=Math.abs(w2),maxWorld=Math.max(a0,a1,a2),maxCenter=pose.maxCenters[cloud],
        roundError=128*EPS*(1+maxWorld+maxCenter),
        e0=U32*a0+2**-150+6*noise+roundError,e1=U32*a1+2**-150+6*noise+roundError,e2=U32*a2+2**-150+6*noise+roundError,
        d0=w0-c0,d1=w1-c1,d2=w2-c2;
    let result=0,margin=Infinity;
    for(let axis=0;axis<3;axis++){
        const at=f+axis*3,k0=pose.inverse[at],k1=pose.inverse[at+1],k2=pose.inverse[at+2];
        let value=0,uncertainty=0;
        // Keep the literal decoder's separate multiply/add order: no fused
        // dot product, reassociation or estimated geometry replaces it.
        value+=k0*d0;value+=k1*d1;value+=k2*d2;
        uncertainty+=Math.abs(k0)*e0;uncertainty+=Math.abs(k1)*e1;uncertainty+=Math.abs(k2)*e2;
        const error=uncertainty+256*EPS*(1+maxWorld+maxCenter+Math.abs(value)),width=widths[axis],
            q=Math.floor((value+.5)*width);need(q>=0&&q<width,'PAGED_CELL_OUTSIDE_CUBE');
        const lower=q/width-.5,upper=(q+1)/width-.5,distance=Math.min(value-lower,upper-value);
        margin=Math.min(margin,distance/error);
        const bits=(q-salt(word,axis))&masks[axis];result=(result|(bits<<shifts[axis]))>>>0;
    }
    need(margin>=minMargin,'PAGED_READ_MARGIN_UNSAFE');return result;
}
function certifiedPacked(state){
    const proof=state.pose.packedProof;
    return !!(proof?.safe&&proof.fixedCloud===state.fixedCloud&&proof.noise===state.noise&&proof.minMargin===state.minMargin);
}
function certifiedPackedCloud(state,cloud){
    return cloud===state.fixedCloud?certifiedPacked(state):proofForCloud(state.pose,cloud,state.noise,state.minMargin).safe;
}
function certifiedProposal(value,word){
    // The all-cell proof already covers the world round trip and margins.
    // Address salts are immutable arithmetic, not memory observations. Share
    // them between projection and the explicit inverse of this new proposal.
    const sx=salt(word,0),sy=salt(word,1),sz=salt(word,2),
        cell=((((value&2047)+sx)&2047)|(((((value>>>11)&2047)+sy)&2047)<<11)|((((value>>>22)+sz)&1023)<<22))>>>0,
        observed=((((cell&2047)-sx)&2047)|(((((cell>>>11)&2047)-sy)&2047)<<11)|((((cell>>>22)-sz)&1023)<<22))>>>0;
    need(observed===value,'PAGED_WRITE_MISMATCH');return cell;
}
export function createMemory({byteLength,fixedCloud}={}){return shape(fixedCloud===undefined?{schema:MEMORY_SCHEMA,byteLength,pages:[]}:
    {schema:SINGLE_CLOUD_MEMORY_SCHEMA,byteLength,fixedCloud,pages:[]},false);}
export function validateMemory(memory,{pose,full=true}={}){
    need(typeof full==='boolean','PAGED_OPTIONS_INVALID');shape(memory,full);
    if(full){const observed=preparePose(pose??identityPose(),singleCloud(memory)?{fixedCloud:memory.fixedCloud}:null);
        for(const page of memory.pages)for(let at=0;at<WORDS_PER_PAGE;at++){
            const word=page.index*WORDS_PER_PAGE+at,value=singleCloud(memory)
                ?observePackedValue(page.cells[at],word,observed,0,4,memory.fixedCloud)
                :observeLegacyValue(positionAt(memory,page,at),word,observed,0,4,memory.fixedCloud);
            if(word*4>=memory.byteLength)need(value===0,'PAGED_PADDING_INVALID');
        }
    }
    return memory;
}
export function cloneMemory(memory,{admitted=false}={}){
    need(typeof admitted==='boolean','PAGED_OPTIONS_INVALID');validateMemory(memory,{full:!admitted});return {schema:memory.schema,byteLength:memory.byteLength,
        ...(memory.schema===SINGLE_CLOUD_MEMORY_SCHEMA?{fixedCloud:memory.fixedCloud}:{}),
        pages:memory.pages.map(page=>copyPage(memory,page))};
}
export function createCooperativeTask(){
    // A real task boundary lets input and painting run without the nested
    // setTimeout minimum delay (commonly 4 ms after a few browser turns).
    // One owned channel has at most one outstanding continuation and is
    // always closed when this execution ends, including cancellation.
    // The dedicated causal worker has no DOM/input queue to service. Its
    // real message turns receive geometry credit; Main can terminate the
    // worker independently. Prefer channel turns and periodically give a
    // different task source a turn without waiting on a clamped display timer.
    // Main and every other worker role keep their original fairness escape.
    const causalChannel=typeof globalThis.DedicatedWorkerGlobalScope==='function'
        &&globalThis instanceof globalThis.DedicatedWorkerGlobalScope&&typeof globalThis.document==='undefined'
        &&globalThis.name==='gg-geometric-causal'&&typeof globalThis.postMessage==='function'
        &&typeof globalThis.MessageChannel==='function'
        &&(typeof globalThis.scheduler?.postTask==='function'||typeof globalThis.scheduler?.yield==='function');
    if(!causalChannel&&typeof globalThis.scheduler?.yield==='function'){
        let lastTimer=now();
        return {yield:()=>{
            // Prioritized scheduler continuations can outrun Qt's injected
            // JavaScript/input tasks as well. Keep the same fairness escape
            // as the channel path, even when native yield() is available.
            if(now()-lastTimer>=1000/60)return new Promise(resolve=>setTimeout(()=>{lastTimer=now();resolve();},0));
            return globalThis.scheduler.yield();
        },close:()=>{}};
    }
    if(typeof globalThis.MessageChannel==='function'){
        const channel=new MessageChannel();let pending=null,lastTimer=now();
        channel.port1.onmessage=()=>{const resolve=pending;pending=null;resolve?.();};
        return {yield:()=>{
            // A chain of channel continuations can outrun incoming geometry
            // ACKs. In the causal worker, native scheduler turns provide a
            // second task source without the timer clamp. Without that native
            // capability keep the original timer fairness escape unchanged.
            if(now()-lastTimer>=1000/60){
                if(causalChannel){
                    if(typeof globalThis.scheduler.postTask==='function')return globalThis.scheduler.postTask(()=>{lastTimer=now();},{priority:'background'});
                    return Promise.resolve(globalThis.scheduler.yield()).then(()=>{lastTimer=now();});
                }
                return new Promise(resolve=>setTimeout(()=>{lastTimer=now();resolve();},0));
            }
            return new Promise(resolve=>{pending=resolve;channel.port2.postMessage(0);});
        },
            close:()=>{channel.port1.close();channel.port2.close();}};
    }
    return {yield:()=>new Promise(resolve=>setTimeout(resolve,0)),close:()=>{}};
}
export async function cloneMemoryAsync(memory,options={}){
    return (await cloneMemoryAndPoseAsync(memory,options)).memory;
}
// Matrix padding needs the same admitted pose after an async clone. Return
// its owned arrays rather than re-reading mutable/possibly aliased inputs.
export async function cloneMemoryAndPoseAsync(memory,{pose,shouldCancel}={}){
    need(shouldCancel===undefined||typeof shouldCancel==='function','PAGED_OPTIONS_INVALID');
    const check=()=>{if(shouldCancel?.())throw new Error('GEOMETRIC_CANCELLED');};check();
    // Own every page and the pose before the first yield. An asynchronously
    // checked snapshot is returned, never a certificate for mutable input.
    const snapshot=cloneMemory(memory,{admitted:true});
    let poseSnapshot=null,poseCaptureFailed=false,poseCaptureError;
    try{
        const source=pose??identityPose(),copyable=(value,length)=>value instanceof Float32Array&&value.length===length
            &&value.buffer instanceof ArrayBuffer&&value.byteOffset===0&&value.buffer.byteLength===length*4;
        if(source&&typeof source==='object'){
            const centers=source.centers;
            if(copyable(centers,27)){
                const frames=source.frames;
                if(copyable(frames,81)&&centers.buffer!==frames.buffer)poseSnapshot={centers:centers.slice(),frames:frames.slice()};
            }
        }
    }catch(error){poseCaptureFailed=true;poseCaptureError=error;}
    const task=createCooperativeTask();
    let lastYield=now();
    try{
        // Match the synchronous observer's error order: complete finite/cube
        // checks precede any inverse projection or padding admission.
        for(const page of snapshot.pages){
            if(singleCloud(snapshot)){check();continue;}
            check();const positions=page.positions;
            for(let at=0;at<positions.length;at++){
                need(Number.isFinite(positions[at])&&positions[at]>-.5&&positions[at]<.5,'PAGED_PAGE_POSITION_INVALID');
                if((at&255)===255&&now()-lastYield>=4){await task.yield();lastYield=now();check();}
            }
        }
        // Pose ownership was captured before yielding, but pose rejection
        // follows the full finite/cube pass, as in validateMemory().
        if(poseCaptureFailed)throw poseCaptureError;
        const observed=preparePose(poseSnapshot,singleCloud(snapshot)?{fixedCloud:snapshot.fixedCloud}:null);
        for(const page of snapshot.pages){
            check();
            for(let at=0;at<WORDS_PER_PAGE;at++){
                const word=page.index*WORDS_PER_PAGE+at,value=singleCloud(snapshot)
                    ?observePackedValue(page.cells[at],word,observed,0,4,snapshot.fixedCloud)
                    :observeLegacyValue(positionAt(snapshot,page,at),word,observed,0,4,snapshot.fixedCloud);
                if(word*4>=snapshot.byteLength)need(value===0,'PAGED_PADDING_INVALID');
                if((at&63)===63&&now()-lastYield>=4){await task.yield();lastYield=now();check();}
            }
        }
        check();return {memory:snapshot,pose:{centers:observed.centers,frames:observed.frames}};
    }finally{task.close();}
}
const handles=new WeakMap(),owners=new WeakMap();
export function prepareMemory(memory,pose,{noise=0,minMargin=4,admitted=false,scratch=null}={}){
    need(Number.isFinite(noise)&&noise>=0&&noise<=1&&Number.isFinite(minMargin)&&minMargin>=4,'PAGED_OPTIONS_INVALID');
    need(typeof admitted==='boolean','PAGED_OPTIONS_INVALID');
    // Internal callers may reuse admission of their exclusively owned clone.
    // Address/pose ownership and every actual read/write still check afresh.
    let scratchBounds=null;
    if(scratch!==null){
        need(singleCloud(memory),'PAGED_SCRATCH_INVALID');keys(scratch,['weightOffset','weightCount'],'PAGED_SCRATCH_INVALID');
        const weightOffset=integer(scratch.weightOffset,0,MAX_SINGLE_CLOUD_BYTES/2,'PAGED_SCRATCH_INVALID'),
            weightCount=integer(scratch.weightCount,1,MAX_SINGLE_CLOUD_BYTES/2,'PAGED_SCRATCH_INVALID');
        need(2*(weightOffset+weightCount)<=memory.byteLength,'PAGED_SCRATCH_INVALID');
        scratchBounds={firstWeightPage:Math.floor(2*weightOffset/PAGE_BYTES),lastWeightPage:Math.floor((2*(weightOffset+weightCount)-1)/PAGE_BYTES)};
    }
    need(!owners.has(memory),'PAGED_OWNER_BUSY');validateMemory(memory,{pose,full:!admitted});
    const handle=Object.freeze({}),state={memory,pose:preparePose(pose,singleCloud(memory)?{fixedCloud:memory.fixedCloud,noise,minMargin}:null),noise,minMargin,pages:memory.pages,pageCount:memory.pages.length,
        pageRefs:new Map(memory.pages.map(page=>[page.index,page])),byteLength:memory.byteLength,schema:memory.schema,fixedCloud:memory.fixedCloud,batchBusy:false,
        scratch:scratchBounds?{...scratchBounds,initialPages:new Set(memory.pages.map(page=>page.index))}:null};
    handles.set(handle,state);owners.set(memory,handle);return handle;
}
function owned(handle){
    const state=handles.get(handle);need(state&&owners.get(state.memory)===handle,'PAGED_HANDLE_INVALID');
    const {memory,pose}=state;
    need(memory.schema===state.schema&&memory.fixedCloud===state.fixedCloud&&memory.byteLength===state.byteLength&&memory.pages===state.pages
        &&memory.pages.length===state.pageCount,'PAGED_MEMORY_STALE');
    need(pose.source.centers===pose.sourceCenters&&pose.source.frames===pose.sourceFrames,'PAGED_POSE_STALE');
    for(let i=0;i<27;i++)need(pose.sourceCenters[i]===pose.centers[i],'PAGED_POSE_STALE');
    for(let i=0;i<81;i++)need(pose.sourceFrames[i]===pose.frames[i],'PAGED_POSE_STALE');return state;
}
export function releaseMemory(handle){const state=handles.get(handle);if(state&&owners.get(state.memory)===handle)owners.delete(state.memory);handles.delete(handle);}
const writable=state=>need(!state.batchBusy,'PAGED_TRANSACTION_BUSY');
function range(state,address,length){
    integer(address,0,state.byteLength,'PAGED_ADDRESS_INVALID');integer(length,0,state.byteLength,'PAGED_LENGTH_INVALID');
    need(address+length<=state.byteLength,'PAGED_ADDRESS_INVALID');
}
function find(state,index){
    const pages=state.memory.pages;let lo=0,hi=pages.length;
    while(lo<hi){const middle=(lo+hi)>>>1;if(pages[middle].index<index)lo=middle+1;else hi=middle;}
    const page=lo<pages.length&&pages[lo].index===index?pages[lo]:null;
    need(page===state.pageRefs.get(index)||!page&&!state.pageRefs.has(index),'PAGED_MEMORY_STALE');
    if(page)checkPage(state.memory,page);return page;
}
function valueAt(state,word,pages=null){
    const index=Math.floor(word/WORDS_PER_PAGE),page=pages?.get(index)??find(state,index),at=word%WORDS_PER_PAGE;
    if(singleCloud(state.memory)){
        const cell=page?page.cells[at]:(salt(word,0)|(salt(word,1)<<11)|(salt(word,2)<<22))>>>0;
        return observePackedValue(cell,word,state.pose,state.noise,state.minMargin,cloudAt(state,word));
    }
    return observeLegacyValue(page?positionAt(state.memory,page,at):encode(0,word),word,state.pose,state.noise,state.minMargin,state.fixedCloud);
}
function cloudAt(state,word){
    const route=state.scratch,index=Math.floor(word/WORDS_PER_PAGE);
    if(route&&!route.initialPages.has(index)&&(index<route.firstWeightPage||index>route.lastWeightPage))return index%9;
    return state.fixedCloud??word%9;
}
function blankPage(index,memory,proposalOffset=0,proposalCount=0){
    const page=singleCloud(memory)?{index,cells:new Uint32Array(WORDS_PER_PAGE)}:{index,positions:new Float32Array(PAGE_COORDINATES)};
    // A private bulk page is published only after the already verified
    // proposal span is installed. Project architectural zero into every
    // untouched cell without projecting then discarding that same span.
    if(singleCloud(memory)){
        for(let i=0;i<proposalOffset;i++)page.cells[i]=encodePacked(0,index*WORDS_PER_PAGE+i);
        for(let i=proposalOffset+proposalCount;i<WORDS_PER_PAGE;i++)page.cells[i]=encodePacked(0,index*WORDS_PER_PAGE+i);
    }else{
        for(let i=0;i<proposalOffset;i++)setPosition(memory,page,i,encode(0,index*WORDS_PER_PAGE+i));
        for(let i=proposalOffset+proposalCount;i<WORDS_PER_PAGE;i++)setPosition(memory,page,i,encode(0,index*WORDS_PER_PAGE+i));
    }
    return page;
}
function candidate(state,word,value){
    if(singleCloud(state.memory)){
        // A packed proposal names the same exact Float32 cell center as
        // encode(). The world round trip and every margin are either observed
        // numerically or proved for every cell of this immutable owned pose.
        const cell=encodePacked(value,word),observed=observePackedValue(cell,word,state.pose,state.noise,state.minMargin,cloudAt(state,word));
        need(observed===value,'PAGED_WRITE_MISMATCH');return cell;
    }
    const position=encode(value,word),observed=observeLegacyValue(position,word,state.pose,state.noise,state.minMargin,state.fixedCloud);
    need(observed===value,'PAGED_WRITE_MISMATCH');return position;
}
function storeCandidate(memory,page,offset,proposal){
    if(singleCloud(memory))page.cells[offset]=proposal;
    else page.positions.set(proposal,offset*3);
}
function publishPages(state,staged){
    if(!staged.size)return;
    const previous=state.memory.pages,updates=[...staged.values()].sort((a,b)=>a.index-b.index);
    let pages;
    if(!previous.length||updates[0].index>previous[previous.length-1].index)pages=previous.concat(updates);
    else{
        // Both admitted tables are ordered. Merge only the staged additions
        // or replacements, preserving every unrelated page's exact identity.
        pages=[];let oldAt=0,newAt=0;
        while(oldAt<previous.length&&newAt<updates.length){
            const old=previous[oldAt],next=updates[newAt];
            if(old.index<next.index){pages.push(old);oldAt++;}
            else{pages.push(next);newAt++;if(old.index===next.index)oldAt++;}
        }
        while(oldAt<previous.length)pages.push(previous[oldAt++]);
        while(newAt<updates.length)pages.push(updates[newAt++]);
    }
    need(pages.length<=Math.ceil(state.byteLength/PAGE_BYTES),'PAGED_MEMORY_PAGES_INVALID');
    // The private identity registry already owns all untouched entries. Do
    // not reconstruct it from the caller's mutable page table on publication.
    for(const page of updates)state.pageRefs.set(page.index,page);
    state.memory.pages=pages;state.pages=pages;state.pageCount=pages.length;
}
export function read32(handle,address){
    const state=owned(handle);range(state,address,4);need(address%4===0,'PAGED_ALIGNMENT_INVALID');return valueAt(state,address/4);
}
// One bounded contiguous observation reuses only immutable pose/address
// invariants. Each result comes from its current coordinate cell, using the
// world observer or its proved all-cell equivalent. No value is cached here.
export function read32Range(handle,address,wordCount){
    const state=owned(handle);integer(wordCount,0,4096,'PAGED_RANGE_INVALID');
    range(state,address,wordCount*4);need(address%4===0,'PAGED_ALIGNMENT_INVALID');
    const result=new Uint32Array(wordCount),packed=singleCloud(state.memory),firstWord=address/4;
    let first=0;
    while(first<wordCount){
        const word=firstWord+first,index=Math.floor(word/WORDS_PER_PAGE),offset=word%WORDS_PER_PAGE,
            count=Math.min(wordCount-first,WORDS_PER_PAGE-offset),page=find(state,index);
        if(packed){const cells=page?.cells,cloud=cloudAt(state,word),certified=certifiedPackedCloud(state,cloud);
            if(certified)for(let at=0;at<count;at++)result[first+at]=observeCertifiedPacked(cells?cells[offset+at]:encodePacked(0,word+at),word+at);
            else for(let at=0;at<count;at++)result[first+at]=observePackedValue(cells?cells[offset+at]:encodePacked(0,word+at),
                word+at,state.pose,state.noise,state.minMargin,cloud);
        }else for(let at=0;at<count;at++)result[first+at]=observeLegacyValue(page?positionAt(state.memory,page,offset+at):encode(0,word+at),
            word+at,state.pose,state.noise,state.minMargin,state.fixedCloud);
        first+=count;
    }
    return result;
}
export function read8(handle,address){
    const state=owned(handle);range(state,address,1);return (valueAt(state,Math.floor(address/4))>>>((address%4)*8))&255;
}
export function read16(handle,address){
    const state=owned(handle);range(state,address,2);need(address%2===0,'PAGED_ALIGNMENT_INVALID');
    return (valueAt(state,Math.floor(address/4))>>>((address%4)*8))&65535;
}
// One synchronous operand observation owns the pose/address check once.
// Adjacent halfwords share a freshly observed coordinate word only within
// this call; neither decoded values nor a read certificate survive it.
export function read16Batch(handle,addresses){
    const state=owned(handle);
    need(addresses instanceof Uint32Array&&addresses.buffer instanceof ArrayBuffer
        &&addresses.length<=65536,'PAGED_BATCH_INVALID');
    let ordered=singleCloud(state.memory);
    for(let i=0;i<addresses.length;i++){
        const address=addresses[i];
        range(state,address,2);need(address%2===0,'PAGED_ALIGNMENT_INVALID');
        if(i&&address<addresses[i-1])ordered=false;
    }
    const result=new Uint16Array(addresses.length);
    if(ordered){
        // A sorted run visits a page only once. The pose certificate spans
        // the page, but each packed cell still comes from this observation.
        let lastPage=-1,lastWord=-1,cells,certified,cloud,value;
        for(let i=0;i<addresses.length;i++){
            const address=addresses[i],word=address>>>2,index=Math.floor(word/WORDS_PER_PAGE);
            if(index!==lastPage){
                cells=find(state,index)?.cells;
                cloud=cloudAt(state,word);certified=certifiedPackedCloud(state,cloud);
                lastPage=index;
            }
            if(word!==lastWord){
                const cell=cells?cells[word%WORDS_PER_PAGE]:encodePacked(0,word);
                value=certified?observeCertifiedPacked(cell,word)
                    :observePackedValue(cell,word,state.pose,state.noise,state.minMargin,cloud);
                lastWord=word;
            }
            result[i]=(value>>>((address&2)*8))&65535;
        }
        return result;
    }
    const words=new Map();
    for(let i=0;i<addresses.length;i++){
        const address=addresses[i],word=Math.floor(address/4);let value=words.get(word);
        if(value===undefined){value=valueAt(state,word);words.set(word,value);}
        result[i]=(value>>>((address%4)*8))&65535;
    }
    return result;
}
export function write32(handle,address,value){
    const state=owned(handle);writable(state);range(state,address,4);need(address%4===0,'PAGED_ALIGNMENT_INVALID');integer(value,0,0xffffffff,'PAGED_WORD_INVALID');
    const word=address/4,position=candidate(state,word,value),index=Math.floor(word/WORDS_PER_PAGE),old=find(state,index);
    if(!old&&!value)return value;
    if(old)storeCandidate(state.memory,old,word%WORDS_PER_PAGE,position);
    else{const page=blankPage(index,state.memory);storeCandidate(state.memory,page,word%WORDS_PER_PAGE,position);publishPages(state,new Map([[index,page]]));}
    return value;
}
// Capture operands before user callbacks, verify every proposal, then commit
// without a callback or yield. Successful updates preserve existing page and
// cell-buffer identity; failed/cancelled proposals publish no partial store.
export function write32Range(handle,address,values,{shouldCancel}={}){
    const state=owned(handle);writable(state);
    need(values instanceof Uint32Array&&values.buffer instanceof ArrayBuffer&&values.length<=4096,'PAGED_RANGE_INVALID');
    need(shouldCancel===undefined||typeof shouldCancel==='function','PAGED_OPTIONS_INVALID');
    range(state,address,values.length*4);need(address%4===0,'PAGED_ALIGNMENT_INVALID');
    const input=values.slice(),packed=singleCloud(state.memory),
        proposals=packed?new Uint32Array(input.length):new Float32Array(input.length*3),
        touched=[],added=new Map(),check=()=>{if(shouldCancel?.())throw new Error('GEOMETRIC_CANCELLED');owned(handle);};
    state.batchBusy=true;
    try{
        check();
        const firstWord=address/4;let first=0;
        while(first<input.length){
            const word=firstWord+first,index=Math.floor(word/WORDS_PER_PAGE),offset=word%WORDS_PER_PAGE,
                count=Math.min(input.length-first,WORDS_PER_PAGE-offset),entry={index,first,offset,count,page:null,nonzero:false},
                certified=packed&&certifiedPackedCloud(state,cloudAt(state,word));
            for(let at=0;at<count;at++){
                const i=first+at;if((i&127)===0)check();
                const value=input[i],proposal=certified?certifiedProposal(value,word+at):candidate(state,word+at,value);
                if(packed)proposals[i]=proposal;else proposals.set(proposal,i*3);
                // Retain original timing: the first proposal's cancellation
                // fence precedes the initial touched-page identity snapshot.
                if(at===0)entry.page=find(state,index);
                if(value!==0)entry.nonzero=true;
            }
            touched.push(entry);first+=count;
        }
        check();
        // Recheck touched page identities after the last callback, before any
        // existing coordinates change. New pages remain private until commit.
        for(const entry of touched){const {index}=entry;
            need(find(state,index)===entry.page,'PAGED_MEMORY_STALE');
            if(!entry.page&&entry.nonzero)added.set(index,blankPage(index,state.memory,entry.offset,entry.count));
        }
        for(const {index,first,offset,count,page:original} of touched){
            const page=original??added.get(index);
            if(!page)continue;
            if(packed)page.cells.set(proposals.subarray(first,first+count),offset);
            else page.positions.set(proposals.subarray(first*3,(first+count)*3),offset*3);
        }
        publishPages(state,added);
        return {words:input.length,pagesAllocated:added.size,pagesTouched:touched.length};
    }finally{state.batchBusy=false;}
}
export function write8(handle,address,value){
    integer(value,0,255,'PAGED_BYTE_INVALID');const state=owned(handle);writable(state);range(state,address,1);
    const base=address-address%4,shift=(address%4)*8,current=valueAt(state,base/4),next=((current&~(255<<shift))|(value<<shift))>>>0;
    write32(handle,base,next);return value;
}
export function write16(handle,address,value){
    integer(value,0,65535,'PAGED_HALFWORD_INVALID');const state=owned(handle);writable(state);range(state,address,2);need(address%2===0,'PAGED_ALIGNMENT_INVALID');
    const base=address-address%4,shift=(address%4)*8,current=valueAt(state,base/4),next=((current&~(65535<<shift))|(value<<shift))>>>0;
    write32(handle,base,next);return value;
}
// Exclusive handles may commit bounded sparse halfword batches without
// cloning every page. All touched pages are private until one publication;
// failed observation or cancellation leaves even old pages byte-identical.
export function write16Batch(handle,addresses,values,{shouldCancel}={}){
    const state=owned(handle);writable(state);
    need(addresses instanceof Uint32Array&&addresses.buffer instanceof ArrayBuffer
        &&values instanceof Uint16Array&&values.buffer instanceof ArrayBuffer
        &&addresses.length===values.length&&addresses.length<=65536,'PAGED_BATCH_INVALID');
    need(shouldCancel===undefined||typeof shouldCancel==='function','PAGED_OPTIONS_INVALID');
    const inputAddresses=addresses.slice(),inputValues=values.slice(),check=()=>{
        if(shouldCancel?.())throw new Error('GEOMETRIC_CANCELLED');owned(handle);
    };
    state.batchBusy=true;
    try{
    check();for(const address of inputAddresses){range(state,address,2);need(address%2===0,'PAGED_ALIGNMENT_INVALID');}
    const staged=new Map();let changed=0;
    for(let i=0;i<inputAddresses.length;i++){
        if((i&255)===0)check();
        const address=inputAddresses[i],word=Math.floor(address/4),shift=(address%4)*8,
            previous=valueAt(state,word,staged),next=((previous&~(65535<<shift))|(inputValues[i]<<shift))>>>0;
        if(next===previous)continue;
        const position=candidate(state,word,next),index=Math.floor(word/WORDS_PER_PAGE);
        let page=staged.get(index);if(!page){const old=find(state,index);
            page=old?copyPage(state.memory,old):blankPage(index,state.memory);staged.set(index,page);}
        storeCandidate(state.memory,page,word%WORDS_PER_PAGE,position);changed++;
    }
    check();const before=state.pageCount;publishPages(state,staged);
    return {halfwords:inputAddresses.length,changed,pagesAllocated:state.pageCount-before,pagesTouched:staged.size};
    }finally{state.batchBusy=false;}
}
export function loadBytes(handle,address,bytes){
    const state=owned(handle);writable(state);need(bytes instanceof Uint8Array&&bytes.buffer instanceof ArrayBuffer,'PAGED_BYTES_INVALID');range(state,address,bytes.length);
    if(!bytes.length)return {bytes:0,words:0,pagesAllocated:0};
    const input=bytes.slice(),staged=new Map(),end=address+input.length;let words=0;
    for(let word=Math.floor(address/4);word<Math.ceil(end/4);word++){
        let value=valueAt(state,word,staged);const first=Math.max(address,word*4),last=Math.min(end,word*4+4);
        for(let at=first;at<last;at++){const shift=(at%4)*8;value=((value&~(255<<shift))|(input[at-address]<<shift))>>>0;}
        const position=candidate(state,word,value),index=Math.floor(word/WORDS_PER_PAGE);
        let page=staged.get(index);if(!page){const previous=find(state,index);if(!previous&&!value)continue;
            page=previous?copyPage(state.memory,previous):blankPage(index,state.memory);staged.set(index,page);}
        storeCandidate(state.memory,page,word%WORDS_PER_PAGE,position);words++;
    }
    const before=state.pageCount;publishPages(state,staged);return {bytes:input.length,words,pagesAllocated:state.pageCount-before};
}
export function readBytes(handle,address,length){
    const state=owned(handle);range(state,address,length);const bytes=new Uint8Array(length),end=address+length;
    if(!length)return bytes;
    for(let word=Math.floor(address/4);word<Math.ceil(end/4);word++){
        const value=valueAt(state,word);for(let at=Math.max(address,word*4);at<Math.min(end,word*4+4);at++)bytes[at-address]=(value>>>((at%4)*8))&255;
    }
    return bytes;
}
export function stats(memory){
    shape(memory,false);return {byteLength:memory.byteLength,pageBytes:PAGE_BYTES,allocatedPages:memory.pages.length,
        maxPages:Math.ceil(memory.byteLength/PAGE_BYTES),coordinatePoints:memory.pages.length*WORDS_PER_PAGE,
        coordinateBytes:memory.pages.length*(singleCloud(memory)?PAGE_BYTES:PAGE_COORDINATES*4),
        allocatedPayloadBytes:memory.pages.reduce((sum,page)=>sum+Math.min(PAGE_BYTES,memory.byteLength-page.index*PAGE_BYTES),0)};
}
export function sample(memory,{limit=128,pose}={}){
    shape(memory,false);integer(limit,0,2048,'PAGED_SAMPLE_LIMIT_INVALID');const observation=preparePose(pose??identityPose()),
        lengths=memory.pages.map(page=>Math.min(WORDS_PER_PAGE,(memory.byteLength-page.index*PAGE_BYTES)/4)),
        total=lengths.reduce((sum,n)=>sum+n,0),count=Math.min(limit,total),positions=new Float32Array(count*3),addresses=new Uint32Array(count),clouds=new Uint8Array(count);
    let pageAt=0,pageStart=0;
    for(let i=0;i<count;i++){
        const at=Math.floor(i*total/count);while(at>=pageStart+lengths[pageAt]){pageStart+=lengths[pageAt];pageAt++;}
        const page=memory.pages[pageAt],offset=at-pageStart,word=page.index*WORDS_PER_PAGE+offset;
        positions.set(worldPosition(positionAt(memory,page,offset),word,observation,memory.fixedCloud),i*3);addresses[i]=word*4;clouds[i]=memory.fixedCloud??word%9;
    }
    return {positions,addresses,clouds,totalPoints:total,storedPoints:memory.pages.length*WORDS_PER_PAGE};
}
// Operation-local samples use the same owned pose and routing as actual loads.
// No public memory/header change is needed for transient scratch coordinates.
// The caller names the exact present pages; no extra scene or value cache is
// allowed to supply a displayed position, address or cloud identifier.
export function sampleHandle(handle,{limit=128,pageIndices}={}){
    let state=owned(handle);integer(limit,0,2048,'PAGED_SAMPLE_LIMIT_INVALID');
    need(Array.isArray(pageIndices)||pageIndices instanceof Uint32Array&&pageIndices.buffer instanceof ArrayBuffer,'PAGED_SAMPLE_PAGE_INVALID');
    need(pageIndices.length<=state.pageCount,'PAGED_SAMPLE_PAGE_INVALID');const indices=[];
    for(let i=0;i<pageIndices.length;i++){
        const index=integer(pageIndices[i],0,Math.ceil(state.byteLength/PAGE_BYTES)-1,'PAGED_SAMPLE_PAGE_INVALID');
        need(i===0||index>indices[i-1],'PAGED_SAMPLE_PAGE_INVALID');indices.push(index);
    }
    // Caller-controlled index getters, if any, have finished. Recheck all
    // mutable ownership/pose inputs before the callback-free sampling span.
    state=owned(handle);
    const pages=indices.map(index=>{const page=find(state,index);need(page,'PAGED_SAMPLE_PAGE_INVALID');return page;}),
        lengths=pages.map(page=>Math.min(WORDS_PER_PAGE,(state.byteLength-page.index*PAGE_BYTES)/4)),
        total=lengths.reduce((sum,n)=>sum+n,0),count=Math.min(limit,total),positions=new Float32Array(count*3),addresses=new Uint32Array(count),clouds=new Uint8Array(count);
    let pageAt=0,pageStart=0;
    for(let i=0;i<count;i++){
        const at=Math.floor(i*total/count);while(at>=pageStart+lengths[pageAt]){pageStart+=lengths[pageAt];pageAt++;}
        const page=pages[pageAt],offset=at-pageStart,word=page.index*WORDS_PER_PAGE+offset,cloud=cloudAt(state,word);
        valueAt(state,word); // Observe the current coordinate and its margin.
        positions.set(worldPosition(positionAt(state.memory,page,offset),word,state.pose,cloud),i*3);addresses[i]=word*4;clouds[i]=cloud;
    }
    return {positions,addresses,clouds,totalPoints:total,storedPoints:pages.length*WORDS_PER_PAGE};
}
