/* Three-dimensional finite precision coordinate memory. Each logical point
 * owns three independent 12-bit cube cells, bijectively mapped into the unit
 * ball. A logical 16-bit word stream crosses those 36-bit points. All decoded
 * buffers are ephemeral; no expected word, parameter or cached coordinate is
 * consulted by read(). The global Lipschitz bound of the inverse radial map
 * handles cube-face ties and arbitrarily small nonzero radii without division
 * of uncertainty intervals by a near-zero estimated radius.
 */
import {prepareOwnedObservation,observePreparedPoints,releaseOwnedObservation} from './RelationCloudGeometry.js';

export const LAYOUT_SCHEMA='gg.cloud-volume.layout.v1';
export const AXIS_BITS=12,GRID=4096,BITS_PER_POINT=36,NOISE_SIGMAS=6;
const EPS=Number.EPSILON,U32=2**-24,MAX_POINTS=8192,LIPSCHITZ=3*Math.sqrt(3);
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const typedArrayPrototype=Object.getPrototypeOf(Uint32Array.prototype),
    typedBuffer=Object.getOwnPropertyDescriptor(typedArrayPrototype,'buffer').get,
    typedLength=Object.getOwnPropertyDescriptor(typedArrayPrototype,'length').get,
    typedBrand=Object.getOwnPropertyDescriptor(typedArrayPrototype,Symbol.toStringTag).get,
    clearWords=Uint32Array.prototype.fill;
// Node24.20.0's V8 13.6.233.17-node.53 and Chromium140.0.7339.225
// (V8 b7ed978e41b4bac7802b206404d0e2f3d09f31ac), math.tq FastMathHypot:
// preserve its scaled, compensated three-argument expression exactly. Runtime
// selection is not an admission certificate; all coordinate checks stay below.
// The installed Qt6.11.2 profile metadata independently reports that pinned
// Chromium build while emitting the reduced Chrome/140.0.0.0 UA. Admit only
// that exact Qt/version tuple; generic reduced/unknown UAs keep Math.hypot.
const hasExactFiniteNorm3=globalThis.process?.versions?.v8==='13.6.233.17-node.53'
    ||/(?:^|[\s;(])(?:Chrome|Chromium)\/140\.0\.7339\.225(?=[\s;)]|$)/.test(globalThis.navigator?.userAgent??'')
    ||/(?:^|[\s;(])QtWebEngine\/6\.11\.2(?=[\s;)]|$)/.test(globalThis.navigator?.userAgent??'')
        &&/(?:^|[\s;(])Chrome\/140\.0\.0\.0(?=[\s;)]|$)/.test(globalThis.navigator?.userAgent??'');
function finiteNorm3(x,y,z){
    if(!hasExactFiniteNorm3)return Math.hypot(x,y,z);
    // Both private callers have admitted finite primitive Numbers already.
    const a=Math.abs(x),b=Math.abs(y),c=Math.abs(z),maximum=Math.max(a,b,c);
    if(maximum===0)return 0;
    const powerA=(a/maximum)*(a/maximum),powerB=(b/maximum)*(b/maximum),
        compensation=(powerA+powerB)-powerA-powerB,powerC=(c/maximum)*(c/maximum)-compensation;
    return Math.sqrt(powerA+powerB+powerC)*maximum;
}
function integer(n,lo,hi,code){need(Number.isInteger(n)&&n>=lo&&n<=hi,code);return n;}
function array(a,Type,length,code){need(a instanceof Type&&a.length===length&&a.buffer instanceof ArrayBuffer,code);}
export function addressOffset(point,axis){
    integer(point,0,MAX_POINTS-1,'VOLUME_ADDRESS_INVALID');integer(axis,0,2,'VOLUME_ADDRESS_INVALID');
    return offsetAt(point,axis);
}
// Internal callers have already admitted the shape or compiled scope. Keep
// public address validation while avoiding the same integer checks per axis.
function offsetAt(point,axis){
    const address=point*3+axis;let x=Math.imul(address+1,0x9e3779b1)>>>0;x^=x>>>16;
    x=Math.imul(x,0x7feb352d)>>>0;x^=x>>>15;x=Math.imul(x,0x846ca68b)>>>0;x^=x>>>16;return x&4095;
}
export function pointsForWords(count){integer(count,0,18432,'VOLUME_WORD_COUNT_INVALID');return Math.ceil(count*16/BITS_PER_POINT);}
function shape(value){
    const clouds=integer(value?.clouds,1,16,'VOLUME_CLOUDS_INVALID'),pointsPerCloud=integer(value?.pointsPerCloud,1,2048,'VOLUME_POINTS_INVALID'),count=clouds*pointsPerCloud;
    need(count<=MAX_POINTS&&(value.count===undefined||value.count===count),'VOLUME_COUNT_INVALID');return {clouds,pointsPerCloud,count};
}
const physicalId=(point,s)=>(point%s.clouds)*s.pointsPerCloud+Math.floor(point/s.clouds);
export function cubeToBall(cube){
    need(cube?.length===3&&Array.from(cube).every(x=>Number.isFinite(x)&&Math.abs(x)<=1),'VOLUME_CUBE_INVALID');
    const radius=Math.hypot(...cube),maximum=Math.max(...Array.from(cube,Math.abs));return Float64Array.from(cube,x=>radius?x*maximum/radius:0);
}
export function ballToCube(ball){
    need(ball?.length===3&&Array.from(ball).every(Number.isFinite),'VOLUME_BALL_INVALID');
    const radius=Math.hypot(...ball),maximum=Math.max(...Array.from(ball,Math.abs));return Float64Array.from(ball,x=>maximum?x*radius/maximum:0);
}
function fromGrid(q){return cubeToBall(Array.from(q,x=>(2*x+1)/GRID-1));}
export function snapPosition(position){
    need(position?.length===3&&Array.from(position).every(Number.isFinite),'VOLUME_TARGET_INVALID');
    const radius=Math.hypot(...position);need(radius<=1+1e-6,'VOLUME_TARGET_OUTSIDE_BALL');
    const ball=Array.from(position,x=>radius>1?x/radius:x),cube=ballToCube(ball);
    const physicalGrid=Uint16Array.from(cube,x=>Math.max(0,Math.min(GRID-1,Math.floor((x+1)*GRID/2))));
    return {position:Float32Array.from(fromGrid(physicalGrid)),physicalGrid};
}
export function createLocalPositions(value){
    const s=shape(value),positions=new Float32Array(s.count*3);
    for(let point=0;point<s.count;point++){const q=[0,1,2].map(axis=>offsetAt(point,axis)),id=physicalId(point,s);positions.set(fromGrid(q),id*3);}
    return positions;
}
function inversePose(pose,s){
    array(pose?.centers,Float32Array,s.clouds*3,'VOLUME_CENTERS_INVALID');array(pose?.frames,Float32Array,s.clouds*9,'VOLUME_FRAMES_INVALID');
    need(pose.centers.buffer!==pose.frames.buffer,'VOLUME_ALIAS');const F=pose.frames,inverse=new Float64Array(s.clouds*9);
    for(const c of pose.centers)need(Number.isFinite(c)&&Math.abs(c)<=8,'VOLUME_CENTERS_INVALID');
    for(let cloud=0;cloud<s.clouds;cloud++){
        const f=cloud*9;for(let i=0;i<9;i++)need(Number.isFinite(F[f+i])&&Math.abs(F[f+i])<=1.00001,'VOLUME_FRAMES_INVALID');
        for(let a=0;a<3;a++)for(let b=a;b<3;b++){let dot=0;for(let i=0;i<3;i++)dot+=F[f+a*3+i]*F[f+b*3+i];need(Math.abs(dot-(a===b?1:0))<2e-5,'VOLUME_FRAMES_INVALID');}
        const a=F[f],b=F[f+3],c=F[f+6],d=F[f+1],e=F[f+4],g=F[f+7],h=F[f+2],i=F[f+5],j=F[f+8];
        const co=[e*j-g*i,c*i-b*j,b*g-c*e,g*h-d*j,a*j-c*h,c*d-a*g,d*i-e*h,b*h-a*i,a*e-b*d],det=a*co[0]+b*co[3]+c*co[6];
        need(Math.abs(det-1)<3e-5,'VOLUME_FRAMES_INVALID');for(let k=0;k<9;k++)inverse[f+k]=co[k]/det;
    }
    return inverse;
}
function poseConstants(pose,inverse,clouds){
    // These are derived only from this operation's freshly admitted pose.
    // Address templates never retain them or any observed coordinate values.
    const absoluteInverse=Float64Array.from(inverse,Math.abs),centerMaximum=new Float64Array(clouds);
    for(let cloud=0;cloud<clouds;cloud++){const p=cloud*3;
        centerMaximum[cloud]=Math.max(Math.abs(pose.centers[p]),Math.abs(pose.centers[p+1]),Math.abs(pose.centers[p+2]));}
    return {absoluteInverse,centerMaximum};
}
function randomNormal(seed){
    let value=seed>>>0;const random=()=>{value=(value+0x6d2b79f5)>>>0;let x=Math.imul(value^(value>>>15),1|value);x^=x+Math.imul(x^(x>>>7),61|x);return ((x^(x>>>14))>>>0)/4294967296;};
    return ()=>Math.sqrt(-2*Math.log(Math.max(Number.EPSILON,random())))*Math.cos(2*Math.PI*random());
}
function readSnapshot(snapshot,{wordCount,noise=0,seed=20261204,injectNoise=false,minMargin=4,activeOnly=false,checkedPoints,details=true}={},subset=null,wordTarget=null){
    const s=shape(snapshot);integer(wordCount,0,Math.floor(s.count*36/16),'VOLUME_WORD_COUNT_INVALID');
    need(Number.isFinite(noise)&&noise>=0&&noise<=1,'VOLUME_NOISE_INVALID');integer(seed,0,0xffffffff,'VOLUME_SEED_INVALID');
    need(typeof injectNoise==='boolean'&&typeof activeOnly==='boolean'&&typeof details==='boolean'&&Number.isFinite(minMargin)&&minMargin>=0,'VOLUME_OPTIONS_INVALID');
    const observedPoints=checkedPoints===undefined?(activeOnly?pointsForWords(wordCount):s.count):integer(checkedPoints,pointsForWords(wordCount),s.count,'VOLUME_COVERAGE_INVALID');
    const full=!subset&&observedPoints===s.count;
    array(snapshot.positions,Float32Array,subset&&snapshot.packed?subset.points.length*3:s.count*3,'VOLUME_POSITIONS_INVALID');
    if(!subset)for(const x of snapshot.positions)need(Number.isFinite(x)&&Math.abs(x)<=10,'VOLUME_POSITIONS_INVALID');
    const pose=snapshot.pose,I=subset?subset.inverse:inversePose(pose,s);need(snapshot.positions.buffer!==pose.centers.buffer&&snapshot.positions.buffer!==pose.frames.buffer,'VOLUME_ALIAS');
    const constants=subset??poseConstants(pose,I,s.clouds),A=constants.absoluteInverse,centers=constants.centerMaximum,
        noiseEnvelope=NOISE_SIGMAS*noise;
    // Admission still decodes/checks every covered point. Callers that only
    // consume words and margins need no second diagnostic position/layout copy.
    const normal=injectNoise&&noise?randomNormal(seed):null,axisWords=new Uint16Array((subset?subset.points.length:observedPoints)*3),physicalGrid=subset?null:details?new Uint16Array(observedPoints*3):null,
        localPositions=full&&details?new Float64Array(s.count*3):null,cubePositions=full&&details?new Float64Array(s.count*3):null;
    let margin=Infinity,maxCubeError=0,minRadius=Infinity,maxRadius=0;
    for(let n=0;n<(subset?subset.points.length:observedPoints);n++){
        const point=subset?subset.points[n]:n;
        const cloud=subset?.pointClouds?subset.pointClouds[n]:point%s.clouds,p=cloud*3,f=cloud*9,
            at=subset&&snapshot.packed?0:physicalId(point,s)*3;
        const readAt=subset&&snapshot.packed?n*3:at;
        let wx=snapshot.positions[readAt],wy=snapshot.positions[readAt+1],wz=snapshot.positions[readAt+2];
        if(injectNoise&&noise){wx+=noise*normal();wy+=noise*normal();wz+=noise*normal();}
        const cx=pose.centers[p],cy=pose.centers[p+1],cz=pose.centers[p+2],dx=wx-cx,dy=wy-cy,dz=wz-cz;
        // Keep the original accumulation order (including the initial zero)
        // while avoiding per-point Array.from/map/subarray/Float64 temporaries.
        let lx=0,ly=0,lz=0;
        lx+=I[f]*dx;lx+=I[f+1]*dy;lx+=I[f+2]*dz;
        ly+=I[f+3]*dx;ly+=I[f+4]*dy;ly+=I[f+5]*dz;
        lz+=I[f+6]*dx;lz+=I[f+7]*dy;lz+=I[f+8]*dz;
        need(Number.isFinite(lx)&&Number.isFinite(ly)&&Number.isFinite(lz),'VOLUME_BALL_INVALID');
        const radialRadius=finiteNorm3(lx,ly,lz),maximum=Math.max(Math.abs(lx),Math.abs(ly),Math.abs(lz));
        const ux=maximum?lx*radialRadius/maximum:0,uy=maximum?ly*radialRadius/maximum:0,uz=maximum?lz*radialRadius/maximum:0;
        const awx=Math.abs(wx),awy=Math.abs(wy),awz=Math.abs(wz),maxWorld=Math.max(awx,awy,awz),maxCenter=centers[cloud],maxLocal=maximum,
            worldRounding=128*EPS*(1+Math.max(maxWorld,maxCenter)),localRounding=256*EPS*(1+maxWorld+maxCenter+maxLocal);
        const ex=U32*awx+2**-150+worldRounding+noiseEnvelope,
            ey=U32*awy+2**-150+worldRounding+noiseEnvelope,
            ez=U32*awz+2**-150+worldRounding+noiseEnvelope;
        let errorX=0,errorY=0,errorZ=0;
        errorX+=A[f]*ex;errorX+=A[f+1]*ey;errorX+=A[f+2]*ez;errorX+=localRounding;
        errorY+=A[f+3]*ex;errorY+=A[f+4]*ey;errorY+=A[f+5]*ez;errorY+=localRounding;
        errorZ+=A[f+6]*ex;errorZ+=A[f+7]*ey;errorZ+=A[f+8]*ez;errorZ+=localRounding;
        // H(p)=p*||p||2/||p||inf is globally 3*sqrt(3)-Lipschitz
        // in sup norm. Thus this interval is valid even at max-face ties,
        // across the origin, or when a local uncertainty box includes zero.
        const error=LIPSCHITZ*Math.max(errorX,errorY,errorZ)+128*EPS*(1+Math.max(Math.abs(ux),Math.abs(uy),Math.abs(uz)));
        maxCubeError=Math.max(maxCubeError,error);const radius=radialRadius;minRadius=Math.min(minRadius,radius);maxRadius=Math.max(maxRadius,radius);
        if(localPositions){localPositions[at]=lx;localPositions[at+1]=ly;localPositions[at+2]=lz;cubePositions[at]=ux;cubePositions[at+1]=uy;cubePositions[at+2]=uz;}
        for(let axis=0;axis<3;axis++){
            const u=axis===0?ux:axis===1?uy:uz,q=Math.floor((u+1)*GRID/2);need(q>=0&&q<GRID,'VOLUME_CELL_OUTSIDE_BALL');
            const lower=2*q/GRID-1,upper=2*(q+1)/GRID-1,distance=Math.min(u-lower,upper-u);
            margin=Math.min(margin,distance/error);if(physicalGrid)physicalGrid[point*3+axis]=q;
            axisWords[(subset?n:point)*3+axis]=(q-(subset?.pointOffsets?subset.pointOffsets[n*3+axis]:offsetAt(point,axis)))&4095;
        }
    }
    need(margin>=minMargin,'VOLUME_READ_MARGIN_UNSAFE');
    const words=wordTarget??new Uint32Array(subset?.verifyOnly?0:wordCount);
    if(wordTarget)clearWords.call(words,0);
    for(let n=0;n<(subset?subset.wordIndices.length:wordCount);n++){
        const index=subset?subset.wordIndices[n]:n;
        if(subset){
            // Only address metadata is compiled. Every axis below was just
            // independently observed in this read's compact point buffer.
            const shift=subset.wordShifts[n],take=12-shift,lowMask=subset.wordLowMasks[n],highMask=subset.wordHighMasks[n];
            words[index]=((axisWords[subset.wordAxes[n*2]]>>>shift)&lowMask)
                |((axisWords[subset.wordAxes[n*2+1]]&highMask)<<take);continue;
        }
        let bit=index*16,written=0;while(written<16){const at=Math.floor(bit/12),shift=bit%12,take=Math.min(16-written,12-shift),mask=(1<<take)-1;
            words[index]|=((axisWords[at]>>>shift)&mask)<<written;written+=take;bit+=take;}
    }
    return {words,axisWords,physicalGrid,localPositions,cubePositions,
        layout:subset?null:details?{schema:LAYOUT_SCHEMA,...s,observedPoints,axisWords:axisWords.slice()}:null,
        diagnostics:{...s,observedPoints:subset?subset.points.length:observedPoints,fullAdmission:full,axisBits:AXIS_BITS,encodedBitsPerPoint:BITS_PER_POINT,minMargin:margin,maxCubeError,minRadius,maxRadius,
            noiseSigma:noise,noiseEnvelopeSigmas:NOISE_SIGMAS,syntheticNoise:injectNoise,
            noiseScope:'Six sigma per world axis is a declared noise envelope, not an absolute Gaussian guarantee.'}};
}
export function read(snapshot,options={}){return readSnapshot(snapshot,options);}
export const capture=read;

// These handles describe one exclusively owned operation. Prepared state is
// pose/address metadata only. An explicit caller-owned word target is cleared
// and filled from fresh geometry on each read; its old contents are never an
// operand. Default observations remain independently owned. Writable targets
// cannot be reused until their independent projection witness is consumed.
const ownedOperations=new WeakMap(),preparedSources=new WeakMap(),preparedScopes=new WeakMap(),retainedScopeAddresses=new WeakMap(),wordTargetLeases=new WeakMap();
export function prepareOwnedOperation(geometry,time,{wordCount,recyclePositions=false}={}){
    const observation=prepareOwnedObservation(geometry,time);
    try{
        const snapshot=observePreparedPoints(observation),s=shape(snapshot);
        read(snapshot,{wordCount,details:false});
        const handle=Object.freeze({});
        const inverse=inversePose(snapshot.pose,s),constants=poseConstants(snapshot.pose,inverse,s.clouds);
        ownedOperations.set(handle,{geometry,observation,s,wordCount,inverse,...constants,closed:false,
            recyclePositions:recyclePositions===true,revision:0,back:null});
        ownedOperations.get(handle).wordTargets=new Set();
        return handle;
    }catch(error){releaseOwnedObservation(observation);throw error;}
}
function ownedOperation(handle){const plan=ownedOperations.get(handle);need(plan,'VOLUME_PREPARED_INVALID');return plan;}
function wordSet(plan,indices){
    const compiled=preparedScopes.get(indices);
    if(compiled){need(compiled.plan===plan,'VOLUME_PREPARED_SCOPE_INVALID');return compiled.set;}
    need(Array.isArray(indices)||indices instanceof Uint16Array||indices instanceof Uint32Array,'VOLUME_PREPARED_WORDS_INVALID');
    const wordIndices=[],seen=new Map(),points=new Set();
    for(const index of indices){integer(index,0,plan.wordCount-1,'VOLUME_PREPARED_WORDS_INVALID');
        if(seen.has(index))continue;seen.set(index,wordIndices.length);wordIndices.push(index);
        points.add(Math.floor(index*16/36));points.add(Math.floor((index*16+15)/36));}
    const pointIndices=Array.from(points).sort((a,b)=>a-b),pointSlots=new Uint16Array(pointsForWords(plan.wordCount)),wordSlots=new Uint16Array(plan.wordCount),
        wordAxes=new Uint16Array(wordIndices.length*2),wordShifts=new Uint8Array(wordIndices.length),
        wordLowMasks=new Uint16Array(wordIndices.length),wordHighMasks=new Uint16Array(wordIndices.length),
        pointOffsets=new Uint16Array(pointIndices.length*3),pointClouds=new Uint8Array(pointIndices.length);
    wordSlots.fill(65535);pointSlots.fill(65535);for(let n=0;n<pointIndices.length;n++){
        const point=pointIndices[n];pointSlots[point]=n;pointClouds[n]=point%plan.s.clouds;
        for(let axis=0;axis<3;axis++)pointOffsets[n*3+axis]=offsetAt(point,axis);
    }
    for(let n=0;n<wordIndices.length;n++){
        const bit=wordIndices[n]*16,at=Math.floor(bit/12),shift=bit%12,take=12-shift;wordShifts[n]=shift;wordSlots[wordIndices[n]]=n;
        wordLowMasks[n]=(1<<take)-1;wordHighMasks[n]=(1<<(16-take))-1;
        wordAxes[n*2]=pointSlots[Math.floor(at/3)]*3+at%3;
        wordAxes[n*2+1]=pointSlots[Math.floor((at+1)/3)]*3+(at+1)%3;
    }
    return {wordIndices,wordSlots,points:pointIndices,pointSlots,wordAxes,wordShifts,wordLowMasks,wordHighMasks,pointOffsets,pointClouds,
        physicalPoints:pointIndices.map(point=>physicalId(point,plan.s)),inverse:plan.inverse,
        absoluteInverse:plan.absoluteInverse,centerMaximum:plan.centerMaximum};
}
export function prepareWordScope(handle,indices){
    const plan=ownedOperation(handle),retained=retainedScopeAddresses.get(indices),scope=Object.freeze({});
    if(retained){
        need(retained.wordCount===plan.wordCount&&retained.clouds===plan.s.clouds&&retained.count===plan.s.count
            &&retained.pointsPerCloud===plan.s.pointsPerCloud,'VOLUME_PREPARED_ADDRESS_SHAPE_INVALID');
        // The template owns only immutable addresses. Geometry, observation
        // and inverse pose always belong to this freshly admitted operation.
        const set={...retained.addresses,inverse:plan.inverse,absoluteInverse:plan.absoluteInverse,centerMaximum:plan.centerMaximum};
        preparedScopes.set(scope,{plan,set,template:indices});return scope;
    }
    const set=wordSet(plan,indices);preparedScopes.set(scope,{plan,set,template:null});return scope;
}
export function retainWordScopeAddresses(scope){
    const compiled=preparedScopes.get(scope);need(compiled&&!compiled.plan.closed,'VOLUME_PREPARED_SCOPE_INVALID');
    if(compiled.template)return compiled.template;
    const {plan,set}=compiled,template=Object.freeze({}),
        // Enumerate every retained field. Do not retain set itself: it also
        // contains the old inverse. These private maps/arrays are never
        // mutated after compilation and expose no buffers through the token.
        addresses=Object.freeze({wordIndices:Object.freeze(set.wordIndices),wordSlots:set.wordSlots,points:Object.freeze(set.points),
            pointSlots:set.pointSlots,wordAxes:set.wordAxes,wordShifts:set.wordShifts,wordLowMasks:set.wordLowMasks,wordHighMasks:set.wordHighMasks,
            pointOffsets:set.pointOffsets,pointClouds:set.pointClouds,physicalPoints:Object.freeze(set.physicalPoints)});
    retainedScopeAddresses.set(template,{wordCount:plan.wordCount,clouds:plan.s.clouds,count:plan.s.count,
        pointsPerCloud:plan.s.pointsPerCloud,addresses});compiled.template=template;return template;
}
export function wordScopeAddressBytes(template){
    const retained=retainedScopeAddresses.get(template);need(retained,'VOLUME_PREPARED_ADDRESS_INVALID');
    // Explicit typed address buffers only; not a heap/RSS measurement and not
    // an estimate of JavaScript number-array/Map storage.
    const buffers=new Set(['wordSlots','pointSlots','wordAxes','wordShifts','wordLowMasks','wordHighMasks','pointOffsets','pointClouds'].map(name=>retained.addresses[name].buffer));
    let bytes=0;for(const buffer of buffers)bytes+=buffer.byteLength;return bytes;
}
function checkedWordTarget(target,plan,set,snapshot){
    if(target===null)return null;
    need(ArrayBuffer.isView(target)&&target instanceof Uint32Array&&typedBrand.call(target)==='Uint32Array','VOLUME_WORD_TARGET_INVALID');
    const buffer=typedBuffer.call(target);
    need(typedLength.call(target)===plan.wordCount&&buffer instanceof ArrayBuffer,'VOLUME_WORD_TARGET_INVALID');
    for(const value of [...Object.values(plan.geometry),plan.inverse,plan.absoluteInverse,plan.centerMaximum,
        ...Object.values(set),snapshot.positions,snapshot.pose.centers,snapshot.pose.frames])
        need(!ArrayBuffer.isView(value)||typedBuffer.call(value)!==buffer,'VOLUME_ALIAS');
    need(!wordTargetLeases.has(buffer),'VOLUME_WORD_TARGET_BUSY');return buffer;
}
export function readPrepared(handle,indices,{readOnly=false,wordTarget=null}={}){
    need(typeof readOnly==='boolean','VOLUME_OPTIONS_INVALID');
    const plan=ownedOperation(handle),set=wordSet(plan,indices),positions=plan.geometry.localPositions,
        snapshot=observePreparedPoints(plan.observation,set.physicalPoints,null,true),
        targetBuffer=checkedWordTarget(wordTarget,plan,set,snapshot),
        observed=readSnapshot(snapshot,{wordCount:plan.wordCount,activeOnly:true},set,wordTarget),
        source={words:observed.words,diagnostics:observed.diagnostics};
    // A read-only phase cannot project, so it needs no rollback/write-scope
    // snapshot. Writable public reads keep their independent original words.
    if(!readOnly){
        const compactOriginal=set.wordIndices.length<plan.wordCount/2,
            originalWords=compactOriginal?Uint32Array.from(set.wordIndices,index=>observed.words[index])
                :wordTarget?new Uint32Array(observed.words):observed.words.slice();
        preparedSources.set(source,{handle,positions,set,revision:plan.revision,axisWords:observed.axisWords,originalWords,compactOriginal});
        if(targetBuffer){preparedSources.get(source).wordTarget=targetBuffer;
            wordTargetLeases.set(targetBuffer,{plan,source});plan.wordTargets.add(targetBuffer);}
    }
    return source;
}
export function projectPrepared(handle,source,indices){
    const plan=ownedOperation(handle),previous=preparedSources.get(source);
    need(previous&&previous.handle===handle&&previous.positions===plan.geometry.localPositions
        &&previous.revision===plan.revision,'VOLUME_PREPARED_STALE');
    array(source.words,Uint32Array,plan.wordCount,'VOLUME_WORDS_INVALID');
    const writes=wordSet(plan,indices),axes=previous.axisWords.slice();
    for(const index of writes.wordIndices)need(previous.set.wordSlots[index]!==65535,'VOLUME_PREPARED_COVERAGE_INVALID');
    for(let n=0;n<previous.set.wordIndices.length;n++){
        const index=previous.set.wordIndices[n];
        need(writes.wordSlots[index]!==65535||source.words[index]===previous.originalWords[previous.compactOriginal?n:index],'VOLUME_PREPARED_WRITE_SCOPE');
    }
    for(const index of writes.wordIndices){
        const value=source.words[index];need(value<=65535,'VOLUME_WORDS_INVALID');
        const n=previous.set.wordSlots[index],shift=previous.set.wordShifts[n],take=12-shift,
            lowMask=previous.set.wordLowMasks[n],highMask=previous.set.wordHighMasks[n],first=previous.set.wordAxes[n*2],second=previous.set.wordAxes[n*2+1],mask=lowMask<<shift;
        axes[first]=(axes[first]&~mask)|((value&lowMask)<<shift);
        axes[second]=(axes[second]&~highMask)|((value>>>take)&highMask);
    }
    // Only an exclusive score operation can opt in. Never recycle its input,
    // an outstanding observation, or the currently published coordinates.
    const reuse=plan.back;
    const positions=reuse??previous.positions.slice(),dirty=[];
    if(reuse){
        need(reuse.buffer!==previous.positions.buffer&&reuse.length===previous.positions.length,'VOLUME_ALIAS');
        reuse.set(previous.positions);
    }
    for(const point of writes.points){
        const at=previous.set.pointSlots[point]*3;
        if(axes[at]===previous.axisWords[at]&&axes[at+1]===previous.axisWords[at+1]&&axes[at+2]===previous.axisWords[at+2])continue;
        const x=(2*((axes[at]+previous.set.pointOffsets[at])&4095)+1)/GRID-1,
            y=(2*((axes[at+1]+previous.set.pointOffsets[at+1])&4095)+1)/GRID-1,
            z=(2*((axes[at+2]+previous.set.pointOffsets[at+2])&4095)+1)/GRID-1,
            radius=finiteNorm3(x,y,z),maximum=Math.max(Math.abs(x),Math.abs(y),Math.abs(z)),id=physicalId(point,plan.s)*3;
        positions[id]=radius?x*maximum/radius:0;positions[id+1]=radius?y*maximum/radius:0;positions[id+2]=radius?z*maximum/radius:0;
        dirty.push(point);
    }
    if(dirty.length){
        const snapshot=observePreparedPoints(plan.observation,dirty.map(point=>physicalId(point,plan.s)),positions,true),
            verified=readSnapshot(snapshot,{wordCount:plan.wordCount,activeOnly:true},{points:dirty,wordIndices:[],inverse:plan.inverse,
                absoluteInverse:plan.absoluteInverse,centerMaximum:plan.centerMaximum,verifyOnly:true});
        // Verify all 36 bits of every rewritten point, including unrelated
        // neighboring words and the final point's padding.
        for(let n=0;n<dirty.length;n++)for(let axis=0;axis<3;axis++)
            need(verified.axisWords[n*3+axis]===axes[previous.set.pointSlots[dirty[n]]*3+axis],'VOLUME_PREPARED_WRITE_MISMATCH');
    }
    if(plan.recyclePositions){
        plan.back=plan.revision&&previous.positions===plan.front?previous.positions:null;
        plan.front=positions;plan.revision++;
    }
    if(previous.wordTarget){wordTargetLeases.delete(previous.wordTarget);plan.wordTargets.delete(previous.wordTarget);}
    preparedSources.delete(source);return positions;
}
export function releasePreparedOperation(handle){
    const plan=ownedOperations.get(handle);if(plan){plan.closed=true;releaseOwnedObservation(plan.observation);
        for(const buffer of plan.wordTargets)if(wordTargetLeases.get(buffer)?.plan===plan)wordTargetLeases.delete(buffer);
        plan.wordTargets.clear();}ownedOperations.delete(handle);
}
export function projectLocal(words,layout,basePositions,{preserveUnchanged=false}={}){
    const s=shape(layout);need(layout.schema===LAYOUT_SCHEMA,'VOLUME_LAYOUT_INVALID');
    need(typeof preserveUnchanged==='boolean','VOLUME_OPTIONS_INVALID');
    const observedPoints=integer(layout.observedPoints??s.count,0,s.count,'VOLUME_COVERAGE_INVALID');
    array(layout.axisWords,Uint16Array,observedPoints*3,'VOLUME_LAYOUT_INVALID');array(basePositions,Float32Array,s.count*3,'VOLUME_BASE_INVALID');
    need(words instanceof Uint32Array&&words.buffer instanceof ArrayBuffer&&pointsForWords(words.length)<=s.count,'VOLUME_WORDS_INVALID');
    need(pointsForWords(words.length)<=observedPoints,'VOLUME_COVERAGE_INVALID');
    need(words.buffer!==layout.axisWords.buffer&&words.buffer!==basePositions.buffer,'VOLUME_ALIAS');
    for(const x of words)need(x<=65535,'VOLUME_WORDS_INVALID');for(const q of layout.axisWords)need(q<GRID,'VOLUME_LAYOUT_INVALID');
    for(const x of basePositions)need(Number.isFinite(x)&&Math.abs(x)<=1,'VOLUME_BASE_INVALID');
    const axes=layout.axisWords.slice(),positions=basePositions.slice();
    for(let index=0;index<words.length;index++){
        let bit=index*16,written=0;while(written<16){const at=Math.floor(bit/12),shift=bit%12,take=Math.min(16-written,12-shift),mask=((1<<take)-1)<<shift;
            axes[at]=(axes[at]&~mask)|(((words[index]>>>written)&((1<<take)-1))<<shift);written+=take;bit+=take;}
    }
    // Only touched points are rewritten. The current final-point padding bits
    // and every unused physical point retain their actual existing contents.
    for(let point=0;point<pointsForWords(words.length);point++){
        // The coordinate machine opts in only with its own fresh observation
        // of basePositions. Keep exact existing coordinates when all three
        // decoded fields are unchanged; still verify the complete word stream
        // after publication. The default remains a full projection for public
        // callers whose layout and base buffer may be unrelated.
        const at=point*3;
        if(preserveUnchanged&&axes[at]===layout.axisWords[at]&&axes[at+1]===layout.axisWords[at+1]
            &&axes[at+2]===layout.axisWords[at+2])continue;
        const x=(2*((axes[at]+offsetAt(point,0))&4095)+1)/GRID-1,
            y=(2*((axes[at+1]+offsetAt(point,1))&4095)+1)/GRID-1,
            z=(2*((axes[at+2]+offsetAt(point,2))&4095)+1)/GRID-1,
            radius=Math.hypot(x,y,z),maximum=Math.max(Math.abs(x),Math.abs(y),Math.abs(z)),id=physicalId(point,s)*3;
        positions[id]=radius?x*maximum/radius:0;positions[id+1]=radius?y*maximum/radius:0;positions[id+2]=radius?z*maximum/radius:0;
    }
    return positions;
}
