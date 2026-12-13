/* Exact phase words observed through the canonical cloud coordinates. No
 * retained phase array is consulted by read(). Pose and local radius/height
 * are physical operands, rather than a second independently positioned scene.
 * Noise is a declared world-axis sigma; synthetic Gaussian noise is opt-in.
 */
export const LAYOUT_SCHEMA='gg.cloud-rotor.layout.v1';
export const MIN_RADIUS=1e-7;
export const CANDIDATE_BITS=Object.freeze([4,6,8,10,12,14,16]);
export const NOISE_SIGMAS=6;
const TAU=2*Math.PI,U32=2**-24,U64=Number.EPSILON,MAX_POINTS=8192;
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const clock=()=>globalThis.performance?.now?.()??Date.now();
function integer(x,lo,hi,code){need(Number.isInteger(x)&&x>=lo&&x<=hi,code);return x;}
function precision(bits){integer(bits,4,16,'ROTOR_GEOMETRY_BITS_INVALID');return 2**bits;}
function array(a,Type,length,code){need(a instanceof Type&&a.length===length&&a.buffer instanceof ArrayBuffer,code);}
function shape(snapshot){
    need(snapshot&&typeof snapshot==='object','ROTOR_GEOMETRY_SNAPSHOT_INVALID');
    const clouds=integer(snapshot.clouds,1,16,'ROTOR_GEOMETRY_CLOUDS_INVALID');
    const pointsPerCloud=integer(snapshot.pointsPerCloud,1,2048,'ROTOR_GEOMETRY_POINTS_INVALID'),count=clouds*pointsPerCloud;
    need(count<=MAX_POINTS,'ROTOR_GEOMETRY_COUNT_INVALID');
    array(snapshot.positions,Float32Array,count*3,'ROTOR_GEOMETRY_POSITIONS_INVALID');
    for(const v of snapshot.positions)need(Number.isFinite(v)&&Math.abs(v)<=10,'ROTOR_GEOMETRY_POSITION_BOUNDS');
    if(snapshot.count!==undefined)need(snapshot.count===count,'ROTOR_GEOMETRY_COUNT_INVALID');
    return {clouds,pointsPerCloud,count};
}
function checkedPose(pose,clouds){
    need(pose&&typeof pose==='object','ROTOR_GEOMETRY_POSE_INVALID');
    array(pose.centers,Float32Array,clouds*3,'ROTOR_GEOMETRY_CENTERS_INVALID');
    array(pose.frames,Float32Array,clouds*9,'ROTOR_GEOMETRY_FRAMES_INVALID');
    need(pose.centers.buffer!==pose.frames.buffer,'ROTOR_GEOMETRY_ALIAS');
    for(const v of pose.centers)need(Number.isFinite(v)&&Math.abs(v)<=8,'ROTOR_GEOMETRY_CENTER_BOUNDS');
    const inverse=new Float64Array(clouds*9),F=pose.frames;
    for(let cloud=0;cloud<clouds;cloud++){
        const f=cloud*9;
        for(let i=0;i<9;i++)need(Number.isFinite(F[f+i])&&Math.abs(F[f+i])<=1.00001,'ROTOR_GEOMETRY_FRAME_INVALID');
        for(let a=0;a<3;a++)for(let b=a;b<3;b++){
            let dot=0;for(let axis=0;axis<3;axis++)dot+=F[f+a*3+axis]*F[f+b*3+axis];
            need(Math.abs(dot-(a===b?1:0))<2e-5,'ROTOR_GEOMETRY_FRAME_INVALID');
        }
        const a=F[f],b=F[f+3],c=F[f+6],d=F[f+1],e=F[f+4],g=F[f+7],h=F[f+2],i=F[f+5],j=F[f+8];
        const co=[e*j-g*i,c*i-b*j,b*g-c*e,g*h-d*j,a*j-c*h,c*d-a*g,d*i-e*h,b*h-a*i,a*e-b*d];
        const det=a*co[0]+b*co[3]+c*co[6];need(Math.abs(det-1)<3e-5,'ROTOR_GEOMETRY_FRAME_INVALID');
        for(let k=0;k<9;k++)inverse[f+k]=co[k]/det;
    }
    return inverse;
}
function options({bits=8,noise=0,seed=20261204,injectNoise=false}={}){
    const modulus=precision(bits);need(typeof noise==='number'&&Number.isFinite(noise)&&noise>=0&&noise<=1,'ROTOR_GEOMETRY_NOISE_INVALID');
    integer(seed,0,0xffffffff,'ROTOR_GEOMETRY_SEED_INVALID');need(typeof injectNoise==='boolean','ROTOR_GEOMETRY_NOISE_MODE_INVALID');
    return {bits,modulus,noise,seed,injectNoise};
}
function gaussian(seed){
    let state=seed>>>0;
    const random=()=>{state=(state+0x6d2b79f5)>>>0;let x=Math.imul(state^(state>>>15),1|state);x^=x+Math.imul(x^(x>>>7),61|x);return ((x^(x>>>14))>>>0)/4294967296;};
    return ()=>Math.sqrt(-2*Math.log(Math.max(Number.EPSILON,random())))*Math.cos(TAU*random());
}
const wrapped=a=>((a%TAU)+TAU)%TAU;
function observed(snapshot,settings,wantLayout){
    const sizes=shape(snapshot),{count,clouds,pointsPerCloud}=sizes,pose=snapshot.pose,I=checkedPose(pose,clouds);
    need(snapshot.positions.buffer!==pose.centers.buffer&&snapshot.positions.buffer!==pose.frames.buffer,'ROTOR_GEOMETRY_ALIAS');
    const {bits,modulus,noise,injectNoise,seed}=settings,normal=gaussian(seed),words=new Uint32Array(count);
    const radii=wantLayout?new Float64Array(count):null,heights=wantLayout?new Float64Array(count):null;
    let minMargin=Infinity,minRadius=Infinity,maxRadius=0,maxAngularError=0,minBoundaryDistance=Infinity,maxQuantizationAngle=0;
    for(let id=0;id<count;id++){
        const at=id*3,cloud=Math.floor(id/pointsPerCloud),p=cloud*3,f=cloud*9,world=[snapshot.positions[at],snapshot.positions[at+1],snapshot.positions[at+2]];
        if(injectNoise&&noise)for(let axis=0;axis<3;axis++)world[axis]+=noise*normal();
        const delta=world.map((v,axis)=>v-pose.centers[p+axis]),local=[0,0,0];
        for(let row=0;row<3;row++)for(let axis=0;axis<3;axis++)local[row]+=I[f+row*3+axis]*delta[axis];
        const radius=Math.hypot(local[0],local[1]);need(Number.isFinite(radius)&&radius>MIN_RADIUS,'ROTOR_GEOMETRY_DEGENERATE_RADIUS');
        if(wantLayout){need(Math.hypot(...local)<=1+1e-5,'ROTOR_GEOMETRY_LOCAL_VOLUME_INVALID');radii[id]=radius;heights[id]=local[2];}
        const angle=wrapped(Math.atan2(local[1],local[0])),word=Math.floor(angle/TAU*modulus+.5)%modulus;
        words[id]=word;
        const centre=word*TAU/modulus,difference=Math.abs(Math.atan2(Math.sin(angle-centre),Math.cos(angle-centre)));
        const boundary=Math.max(0,Math.PI/modulus-difference);
        // A world Float32 rounding box, propagated through the actual inverse.
        // Include double-precision inverse/subtraction work and a six-sigma
        // box per world axis. Gaussian noise has no finite absolute bound.
        const scale=1+Math.max(...world.map(Math.abs),...Array.from(pose.centers.subarray(p,p+3),Math.abs));
        const error=world.map(v=>U32*Math.abs(v)+2**-150+128*U64*scale+NOISE_SIGMAS*noise);
        let ex=0,ey=0;for(let axis=0;axis<3;axis++){ex+=Math.abs(I[f+axis])*error[axis];ey+=Math.abs(I[f+3+axis])*error[axis];}
        const radialError=Math.hypot(ex,ey),angularError=radialError<radius?Math.asin(radialError/radius)+64*U64:Math.PI;
        minMargin=Math.min(minMargin,boundary/angularError);minRadius=Math.min(minRadius,radius);maxRadius=Math.max(maxRadius,radius);
        maxAngularError=Math.max(maxAngularError,angularError);minBoundaryDistance=Math.min(minBoundaryDistance,boundary);maxQuantizationAngle=Math.max(maxQuantizationAngle,difference);
    }
    const diagnostics={...sizes,bits,modulus,minMargin,minRadius,maxRadius,maxAngularError,minBoundaryDistance,maxQuantizationAngle,
        noiseSigma:noise,noiseEnvelopeSigmas:NOISE_SIGMAS,syntheticNoise:injectNoise,
        noiseScope:'Six sigma per world axis is a declared noise envelope, not an absolute Gaussian guarantee.'};
    const result={words,diagnostics};
    if(wantLayout)result.layout={schema:LAYOUT_SCHEMA,...sizes,bits,pointIds:Uint32Array.from({length:count},(_,i)=>i),radii,heights,
        pose:{centers:pose.centers.slice(),frames:pose.frames.slice()}};
    return result;
}
export function capture(snapshot,settings={}){return observed(snapshot,options(settings),true);}
export function read(snapshot,settings={}){return observed(snapshot,options(settings),false);}
function checkedLayout(layout,bits){
    precision(bits);need(layout&&layout.schema===LAYOUT_SCHEMA,'ROTOR_GEOMETRY_LAYOUT_INVALID');
    const clouds=integer(layout.clouds,1,16,'ROTOR_GEOMETRY_CLOUDS_INVALID'),pointsPerCloud=integer(layout.pointsPerCloud,1,2048,'ROTOR_GEOMETRY_POINTS_INVALID');
    const count=clouds*pointsPerCloud;need(count<=MAX_POINTS&&layout.count===count,'ROTOR_GEOMETRY_COUNT_INVALID');
    array(layout.radii,Float64Array,count,'ROTOR_GEOMETRY_RADII_INVALID');array(layout.heights,Float64Array,count,'ROTOR_GEOMETRY_HEIGHTS_INVALID');
    array(layout.pointIds,Uint32Array,count,'ROTOR_GEOMETRY_IDS_INVALID');
    const buffers=new Set();for(const a of [layout.radii,layout.heights,layout.pointIds]){need(!buffers.has(a.buffer),'ROTOR_GEOMETRY_ALIAS');buffers.add(a.buffer);}
    for(let i=0;i<count;i++){
        need(layout.pointIds[i]===i,'ROTOR_GEOMETRY_IDS_INVALID');
        need(Number.isFinite(layout.radii[i])&&layout.radii[i]>MIN_RADIUS&&Number.isFinite(layout.heights[i])
            &&Math.hypot(layout.radii[i],layout.heights[i])<=1+1e-5,'ROTOR_GEOMETRY_LOCAL_VOLUME_INVALID');
    }
    return {count,clouds,pointsPerCloud};
}
function checkedWords(words,layout,bits){
    const sizes=checkedLayout(layout,bits),modulus=precision(bits);array(words,Uint32Array,sizes.count,'ROTOR_GEOMETRY_WORDS_INVALID');
    for(const a of [layout.radii,layout.heights,layout.pointIds])need(words.buffer!==a.buffer,'ROTOR_GEOMETRY_ALIAS');
    for(const word of words)need(word<modulus,'ROTOR_GEOMETRY_WORD_INVALID');return {...sizes,modulus};
}
export function projectLocal(words,layout,bits=layout?.bits){
    const {count,modulus}=checkedWords(words,layout,bits),positions=new Float32Array(count*3);
    for(let id=0;id<count;id++){const angle=words[id]*TAU/modulus,r=layout.radii[id];positions[id*3]=r*Math.cos(angle);positions[id*3+1]=r*Math.sin(angle);positions[id*3+2]=layout.heights[id];}
    return positions;
}
export function project(words,layout,pose=layout?.pose,bits=layout?.bits){
    const {count,clouds,pointsPerCloud}=checkedWords(words,layout,bits);checkedPose(pose,clouds);
    need(words.buffer!==pose.centers.buffer&&words.buffer!==pose.frames.buffer,'ROTOR_GEOMETRY_ALIAS');
    const positions=new Float32Array(count*3),R=pose.frames,C=pose.centers,modulus=precision(bits);
    for(let id=0;id<count;id++){
        const cloud=Math.floor(id/pointsPerCloud),f=cloud*9,c=cloud*3,at=id*3,angle=words[id]*TAU/modulus;
        const x=layout.radii[id]*Math.cos(angle),y=layout.radii[id]*Math.sin(angle),z=layout.heights[id];
        for(let axis=0;axis<3;axis++)positions[at+axis]=C[c+axis]+R[f+axis]*x+R[f+3+axis]*y+R[f+6+axis]*z;
    }
    return positions;
}
export function roundTrip(words,layout,pose=layout?.pose,bits=layout?.bits,settings={}){
    const began=clock(),positions=project(words,layout,pose,bits),projected=clock();
    const decoded=read({positions,pose,clouds:layout.clouds,pointsPerCloud:layout.pointsPerCloud},{...settings,bits}),ended=clock();
    return {...decoded,positions,timings:{projectionMs:projected-began,readMs:ended-projected,codecMs:ended-began}};
}
export function chooseBits(snapshot,{candidates=CANDIDATE_BITS,minMargin=4,...settings}={}){
    need(Array.isArray(candidates)&&candidates.length>=1&&candidates.length<=13,'ROTOR_GEOMETRY_CANDIDATES_INVALID');
    need(Number.isFinite(minMargin)&&minMargin>=4,'ROTOR_GEOMETRY_MARGIN_INVALID');
    const ordered=[...new Set(candidates)].sort((a,b)=>a-b);for(const bits of ordered)precision(bits);
    const trials=[];let selected=null;
    for(const bits of ordered){
        const encoded=capture(snapshot,{...settings,bits}),decoded=roundTrip(encoded.words,encoded.layout,snapshot.pose,bits,settings);
        let exact=true;for(let i=0;i<encoded.words.length;i++)if(encoded.words[i]!==decoded.words[i]){exact=false;break;}
        const passed=exact&&decoded.diagnostics.minMargin>=minMargin;
        trials.push({bits,exact,minMargin:decoded.diagnostics.minMargin,passed});
        if(passed)selected={...encoded,bits,diagnostics:{...decoded.diagnostics,sourceMinMargin:encoded.diagnostics.minMargin,roundtripExact:exact,requiredMargin:minMargin}};
    }
    need(selected,'ROTOR_GEOMETRY_NO_SAFE_BITS');selected.diagnostics.trials=trials;return selected;
}
