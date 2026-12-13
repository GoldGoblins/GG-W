/* Research-only exact rigid-group algebra. No neural model/renderer or dense
 * N squared matrix is instantiated. Every measured path writes all N outputs.
 * Shared motion/moments are ordinary numerical structure, available equally to
 * conventional software. They do not accelerate arbitrary learned weights. */
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';

const PRIVATE=new WeakMap(),CACHES=new WeakMap(),MAX_COUNT=1048576,MAX_TYPED=128*1024**2,MAX_RSS=1024**3;
const need=(ok,code)=>{if(!ok)throw new Error(code);};
const clock=()=>performance.now();
function state(problem){const s=PRIVATE.get(problem);need(s,'RIGID_PROBLEM_INVALID');return s;}
function integer(n,a,b,code){need(Number.isInteger(n)&&n>=a&&n<=b,code);return n;}
function rng(seed){let value=seed>>>0;return ()=>{value=(value+0x6d2b79f5)>>>0;let x=Math.imul(value^(value>>>15),1|value);x^=x+Math.imul(x^(x>>>7),61|x);return ((x^(x>>>14))>>>0)/4294967296;};}
function boundaries(count,clouds){return Int32Array.from({length:clouds+1},(_,g)=>Math.floor(g*count/clouds));}
function finite(array,length,code){need(array instanceof Float64Array&&array.length===length,code);for(const x of array)need(Number.isFinite(x)&&Math.abs(x)<=4096,code);}

export function createProblem({count=1024,clouds=9,seed=20261204}={}){
    integer(count,4,MAX_COUNT,'RIGID_COUNT_INVALID');integer(clouds,1,count,'RIGID_CLOUDS_INVALID');integer(seed,0,0xffffffff,'RIGID_SEED_INVALID');
    const random=rng(seed),local=new Float64Array(count*3),input=new Float64Array(count);
    for(let i=0;i<count;i++){
        const z=2*random()-1,a=2*Math.PI*random(),radius=Math.cbrt(random()),q=radius*Math.sqrt(1-z*z);
        local[i*3]=q*Math.cos(a);local[i*3+1]=q*Math.sin(a);local[i*3+2]=radius*z;input[i]=2*random()-1;
    }
    const s={count,clouds,seed,local,input,bounds:boundaries(count,clouds),inputVersion:0,localVersion:0,groupVersion:0};
    const p=Object.freeze({get count(){return s.count;},get clouds(){return s.clouds;},get inputVersion(){return s.inputVersion;},get localVersion(){return s.localVersion;},get groupVersion(){return s.groupVersion;}});
    PRIVATE.set(p,s);return p;
}
export function snapshotProblem(p){const s=state(p);return {count:s.count,clouds:s.clouds,local:s.local.slice(),input:s.input.slice(),bounds:s.bounds.slice(),inputVersion:s.inputVersion,localVersion:s.localVersion,groupVersion:s.groupVersion};}
export function replaceInput(p,input){const s=state(p);finite(input,s.count,'RIGID_INPUT_INVALID');s.input.set(input);s.inputVersion++;return s.inputVersion;}
export function inputFromSeed(p,seed){const s=state(p);integer(seed,0,0xffffffff,'RIGID_SEED_INVALID');const random=rng(seed);for(let i=0;i<s.count;i++)s.input[i]=2*random()-1;s.inputVersion++;return s.inputVersion;}
export function replaceLocals(p,local){const s=state(p);finite(local,s.count*3,'RIGID_LOCAL_INVALID');s.local.set(local);s.localVersion++;return s.localVersion;}
export function regroup(p,clouds){const s=state(p);integer(clouds,1,s.count,'RIGID_CLOUDS_INVALID');s.clouds=clouds;s.bounds=boundaries(s.count,clouds);s.groupVersion++;return s.groupVersion;}

function rotation(axis,angle,out,at){
    let [x,y,z]=axis;const length=Math.hypot(x,y,z);x/=length;y/=length;z/=length;
    const c=Math.cos(angle),s=Math.sin(angle),d=1-c;
    out.set([c+x*x*d,x*y*d-z*s,x*z*d+y*s,y*x*d+z*s,c+y*y*d,y*z*d-x*s,z*x*d-y*s,z*y*d+x*s,c+z*z*d],at);
}
export function posesAt(p,time){
    const s=state(p);need(Number.isFinite(time)&&Math.abs(time)<=1e6,'RIGID_TIME_INVALID');
    const rotations=new Float64Array(s.clouds*9),centers=new Float64Array(s.clouds*3);
    for(let g=0;g<s.clouds;g++){
        rotation([.7+(g%5)*.11,.3+(g%7)*.09,.5+(g%3)*.13],time*(.17+.013*(g%11))+.19*g,rotations,g*9);
        const a=g*2.399963229728653;centers[g*3]=1.7*Math.cos(a+time*.037);centers[g*3+1]=1.7*Math.sin(a+time*.037);centers[g*3+2]=.12*(g%7-3)+.19*Math.sin(time*.023+g);
    }
    return {clouds:s.clouds,rotations,centers,time};
}
function checkPose(s,pose){
    need(pose&&pose.clouds===s.clouds,'RIGID_POSE_SHAPE_INVALID');finite(pose.rotations,s.clouds*9,'RIGID_ROTATION_INVALID');finite(pose.centers,s.clouds*3,'RIGID_CENTER_INVALID');
    for(let g=0;g<s.clouds;g++){
        const r=g*9,a=pose.rotations;
        for(let i=0;i<3;i++)for(let j=i;j<3;j++){
            let dot=0;for(let k=0;k<3;k++)dot+=a[r+i*3+k]*a[r+j*3+k];
            need(Math.abs(dot-(i===j?1:0))<=1e-10,'RIGID_NONORTHOGONAL_POSE');
        }
    }
}
function outputBuffer(s,out,pose){if(out===undefined)return new Float64Array(s.count);need(out instanceof Float64Array&&out.length===s.count,'RIGID_OUTPUT_INVALID');need(out.buffer!==s.input.buffer&&out.buffer!==s.local.buffer&&out.buffer!==pose.rotations.buffer&&out.buffer!==pose.centers.buffer,'RIGID_ALIAS_INVALID');return out;}

export function generic(p,pose,{out,world}={}){
    const s=state(p);checkPose(s,pose);out=outputBuffer(s,out,pose);world=world??new Float64Array(s.count*3);
    need(world instanceof Float64Array&&world.length===s.count*3,'RIGID_WORLD_INVALID');
    need(world.buffer!==out.buffer&&world.buffer!==s.input.buffer&&world.buffer!==s.local.buffer&&world.buffer!==pose.rotations.buffer&&world.buffer!==pose.centers.buffer,'RIGID_ALIAS_INVALID');
    const a=s.local,x=s.input,R=pose.rotations,c=pose.centers;let mx=0,my=0,mz=0;
    // Fuse world generation and accumulation. This avoids charging the generic
    // baseline for an avoidable extra pass over its factor matrix.
    for(let g=0;g<s.clouds;g++){
        const r=g*9,b=g*3;
        for(let i=s.bounds[g];i<s.bounds[g+1];i++){
            const j=i*3,ax=a[j],ay=a[j+1],az=a[j+2],fx=R[r]*ax+R[r+1]*ay+R[r+2]*az+c[b],fy=R[r+3]*ax+R[r+4]*ay+R[r+5]*az+c[b+1],fz=R[r+6]*ax+R[r+7]*ay+R[r+8]*az+c[b+2],v=x[i];
            world[j]=fx;world[j+1]=fy;world[j+2]=fz;mx+=fx*v;my+=fy*v;mz+=fz*v;
        }
    }
    for(let i=0;i<s.count;i++){const j=i*3;out[i]=world[j]*mx+world[j+1]*my+world[j+2]*mz;}
    return {out,world,moment:Float64Array.of(mx,my,mz)};
}
export function createMomentCache(p){
    const s=state(p),moments=new Float64Array(s.clouds*4),a=s.local,x=s.input;
    for(let g=0;g<s.clouds;g++){
        let ax=0,ay=0,az=0,mass=0;
        for(let i=s.bounds[g];i<s.bounds[g+1];i++){const j=i*3,v=x[i];ax+=a[j]*v;ay+=a[j+1]*v;az+=a[j+2]*v;mass+=v;}
        moments.set([ax,ay,az,mass],g*4);
    }
    // The only retained identity/version handles refer to privately owned
    // arrays, not mutable caller buffers that could silently stale the cache.
    const handle=Object.freeze({clouds:s.clouds,bytes:moments.byteLength});
    CACHES.set(handle,{problem:p,moments,inputVersion:s.inputVersion,localVersion:s.localVersion,groupVersion:s.groupVersion,clouds:s.clouds});return handle;
}
function checkCache(p,s,handle){const cache=CACHES.get(handle);need(cache&&cache.problem===p&&cache.inputVersion===s.inputVersion&&cache.localVersion===s.localVersion&&cache.groupVersion===s.groupVersion&&cache.clouds===s.clouds,'RIGID_CACHE_STALE');return cache;}
export function geometric(p,pose,cache,{out}={}){
    const s=state(p);checkPose(s,pose);cache=checkCache(p,s,cache);need(cache.moments,'RIGID_CACHE_KIND_INVALID');out=outputBuffer(s,out,pose);
    const R=pose.rotations,c=pose.centers,m=cache.moments,a=s.local;let mx=0,my=0,mz=0;
    for(let g=0;g<s.clouds;g++){
        const r=g*9,b=g*3,j=g*4,u=m[j],v=m[j+1],w=m[j+2],mass=m[j+3];
        mx+=R[r]*u+R[r+1]*v+R[r+2]*w+c[b]*mass;
        my+=R[r+3]*u+R[r+4]*v+R[r+5]*w+c[b+1]*mass;
        mz+=R[r+6]*u+R[r+7]*v+R[r+8]*w+c[b+2]*mass;
    }
    for(let g=0;g<s.clouds;g++){
        const r=g*9,b=g*3,lx=R[r]*mx+R[r+3]*my+R[r+6]*mz,ly=R[r+1]*mx+R[r+4]*my+R[r+7]*mz,lz=R[r+2]*mx+R[r+5]*my+R[r+8]*mz,shift=c[b]*mx+c[b+1]*my+c[b+2]*mz;
        for(let i=s.bounds[g];i<s.bounds[g+1];i++){const j=i*3;out[i]=a[j]*lx+a[j+1]*ly+a[j+2]*lz+shift;}
    }
    return {out,moment:Float64Array.of(mx,my,mz)};
}
export function conventionalCache(p){
    const s=state(p),sums=new Float64Array(s.clouds*4),a=s.local,x=s.input;
    // Homogeneous affine factors [1, ax, ay, az]. Use the same scalar
    // accumulation and specialized output work as the geometric path: giving
    // ordinary software a slower generic matrix loop would be a weak control.
    for(let group=0;group<s.clouds;group++){
        let mass=0,ax=0,ay=0,az=0;
        for(let i=s.bounds[group];i<s.bounds[group+1];i++){
            const v=x[i],j=i*3;mass+=v;ax+=a[j]*v;ay+=a[j+1]*v;az+=a[j+2]*v;
        }
        sums.set([mass,ax,ay,az],group*4);
    }
    const handle=Object.freeze({clouds:s.clouds,bytes:sums.byteLength});
    CACHES.set(handle,{problem:p,sums,inputVersion:s.inputVersion,localVersion:s.localVersion,groupVersion:s.groupVersion,clouds:s.clouds});return handle;
}
export function conventionalGrouped(p,pose,cache,{out}={}){
    const s=state(p);checkPose(s,pose);
    cache=checkCache(p,s,cache);need(cache.sums,'RIGID_CACHE_KIND_INVALID');out=outputBuffer(s,out,pose);
    const R=pose.rotations,c=pose.centers,h=cache.sums,a=s.local;let mx=0,my=0,mz=0;
    for(let group=0;group<s.clouds;group++){
        const r=group*9,b=group*3,k=group*4,mass=h[k],ax=h[k+1],ay=h[k+2],az=h[k+3];
        mx+=R[r]*ax+R[r+1]*ay+R[r+2]*az+c[b]*mass;
        my+=R[r+3]*ax+R[r+4]*ay+R[r+5]*az+c[b+1]*mass;
        mz+=R[r+6]*ax+R[r+7]*ay+R[r+8]*az+c[b+2]*mass;
    }
    for(let group=0;group<s.clouds;group++){
        const r=group*9,b=group*3,qx=R[r]*mx+R[r+3]*my+R[r+6]*mz,qy=R[r+1]*mx+R[r+4]*my+R[r+7]*mz,qz=R[r+2]*mx+R[r+5]*my+R[r+8]*mz,qw=c[b]*mx+c[b+1]*my+c[b+2]*mz;
        for(let i=s.bounds[group];i<s.bounds[group+1];i++){const j=i*3;out[i]=a[j]*qx+a[j+1]*qy+a[j+2]*qz+qw;}
    }
    return {out,moment:Float64Array.of(mx,my,mz)};
}
export function literalDense(p,pose){
    const s=state(p);need(s.count<=128,'RIGID_LITERAL_LIMIT');checkPose(s,pose);
    const snap=snapshotProblem(p),f=Array.from({length:s.count},()=>[0,0,0]);
    for(let g=0;g<s.clouds;g++)for(let i=s.bounds[g];i<s.bounds[g+1];i++)for(let row=0;row<3;row++){
        f[i][row]=pose.centers[g*3+row];for(let col=0;col<3;col++)f[i][row]+=pose.rotations[g*9+row*3+col]*snap.local[i*3+col];
    }
    return Float64Array.from({length:s.count},(_,i)=>f.reduce((sum,v,j)=>sum+(f[i][0]*v[0]+f[i][1]*v[1]+f[i][2]*v[2])*snap.input[j],0));
}
export function compare(actual,expected,{count=actual.length}={}){
    need(actual.length===expected.length,'RIGID_COMPARE_SHAPE');let maxAbsolute=0,maxScaled=0,maxRelative=0,maxReference=0,allowedMax=0;
    const absTolerance=1e-9+count*1e-13,relTolerance=2e-11;
    for(let i=0;i<actual.length;i++){
        const a=actual[i],b=expected[i],error=Math.abs(a-b),allowed=absTolerance+relTolerance*Math.abs(b);
        need(Number.isFinite(a)&&Number.isFinite(b),'RIGID_NONFINITE_RESULT');
        if(error>allowed)throw new Error(`RIGID_RESULT_MISMATCH:${i}:${error}:${allowed}`);
        maxAbsolute=Math.max(maxAbsolute,error);maxScaled=Math.max(maxScaled,error/(1+Math.abs(b)));if(Math.abs(b)>1e-10)maxRelative=Math.max(maxRelative,error/Math.abs(b));
        maxReference=Math.max(maxReference,Math.abs(b));allowedMax=Math.max(allowedMax,allowed);
    }
    return {maxAbsolute,maxScaled,maxRelativeForReferenceAbove1eMinus10:maxRelative,maxReference,absTolerance,relTolerance,maximumAllowed:allowedMax,comparedOutputs:actual.length};
}
function median(values){const a=[...values].sort((x,y)=>x-y);return a[Math.floor(a.length/2)];}
function times(values){return {samples:values.length,medianMs:median(values),minMs:Math.min(...values),maxMs:Math.max(...values)};}
function memory(){const m=process.memoryUsage();need(m.rss<MAX_RSS,'RIGID_PROCESS_RAM_LIMIT');need(m.arrayBuffers<=MAX_TYPED,'RIGID_PROCESS_TYPED_ARRAY_LIMIT');return {rss:m.rss,heapUsed:m.heapUsed,arrayBuffers:m.arrayBuffers};}
export function typedBytes(p,{world,outputs=[],caches=[],extra=[]}={}){
    const s=state(p),buffers=new Set(),add=a=>{if(a)buffers.add(a.buffer);};add(s.local);add(s.input);add(s.bounds);add(world);for(const a of [...outputs,...extra])add(a);for(const handle of caches){const c=CACHES.get(handle);add(c?.moments);add(c?.sums);}
    const bytes=[...buffers].reduce((n,b)=>n+b.byteLength,0);need(bytes<=MAX_TYPED,'RIGID_TYPED_ARRAY_LIMIT');return bytes;
}
export function runSmallCorrectness(){
    let outputs=0,maxAbsolute=0;
    for(const count of [32,64,128]){
        const p=createProblem({count,clouds:4}),cache=createMomentCache(p),control=conventionalCache(p);
        for(let step=0;step<64;step++){
            const pose=posesAt(p,step*.173+.012),oracle=literalDense(p,pose);
            for(const answer of [generic(p,pose).out,geometric(p,pose,cache).out,conventionalGrouped(p,pose,control).out]){
                const e=compare(answer,oracle);outputs+=e.comparedOutputs;maxAbsolute=Math.max(maxAbsolute,e.maxAbsolute);
            }
        }
    }
    return {status:'PASS',literalMatricesOnlyUpTo128:true,posesPerShape:64,comparedOutputs:outputs,maxAbsolute};
}
export function runBenchmark({counts=[1024,8192,65536,262144,1048576],repeats=13,clouds=9}={}){
    integer(repeats,5,21,'RIGID_REPEATS_INVALID');const rows=[],reuseRows=[];
    for(const count of counts){
        const p=createProblem({count,clouds}),world=new Float64Array(count*3),outs=[new Float64Array(count),new Float64Array(count),new Float64Array(count)];
        const precompute={geometry:[],conventional:[]};let cache,control;
        // Interleave equally warmed cache builds too: one cold JIT call is not
        // a fair estimate of the precomputation needed after an input change.
        for(let step=-3;step<repeats;step++)for(let slot=0;slot<2;slot++){
            const kind=((step+3)+slot)%2,start=clock();
            if(kind===0){cache=createMomentCache(p);if(step>=0)precompute.geometry.push(clock()-start);}
            else{control=conventionalCache(p);if(step>=0)precompute.conventional.push(clock()-start);}
        }
        const retainedBytes=typedBytes(p,{world,outputs:outs,caches:[cache,control]}),processBefore=memory();
        const heldMemory={retainedModelWorldAllThreeOutputsAndTwoCachesBytes:retainedBytes,maximumArrayPayloadBytes:MAX_TYPED,baseLocalAndInputBytes:count*4*8,genericWorldBytes:world.byteLength,fullOutputBytesPerPath:count*8,cacheBytesPerPath:clouds*4*8,poseBytes:clouds*12*8,maximumReturnedMomentBytesForThreePaths:72};
        for(const workload of ['fixed-input-moving-poses','fresh-input-moving-poses']){
            let cc=cache,bc=control;const measurements={generic:[],geometry:[],conventionalGrouped:[],geometryBuild:[],conventionalBuild:[],poseGeneration:[],inputPreparation:[]};let maxAbsolute=0,maxScaled=0,maxRelative=0,maxMagnitude=0,comparedOutputs=0,maximumEnumeratedBytes=retainedBytes;
            for(let step=-3;step<repeats;step++){
                const poseStart=clock(),pose=posesAt(p,(step+4)*.173+.037),poseEnd=clock();
                if(workload.startsWith('fresh'))inputFromSeed(p,(20261204+(step+4)*101)>>>0);
                const inputEnd=clock();if(step>=0){measurements.poseGeneration.push(poseEnd-poseStart);measurements.inputPreparation.push(inputEnd-poseEnd);}
                for(let slot=0;slot<3;slot++){
                    const kind=((step+3)+slot)%3,started=clock();
                    if(kind===0){generic(p,pose,{out:outs[0],world});if(step>=0)measurements.generic.push(clock()-started);}
                    else if(kind===1){const buildStart=clock();if(workload.startsWith('fresh'))cc=createMomentCache(p);const built=clock();geometric(p,pose,cc,{out:outs[1]});if(step>=0){measurements.geometry.push(clock()-started);measurements.geometryBuild.push(built-buildStart);}}
                    else {const buildStart=clock();if(workload.startsWith('fresh'))bc=conventionalCache(p);const built=clock();conventionalGrouped(p,pose,bc,{out:outs[2]});if(step>=0){measurements.conventionalGrouped.push(clock()-started);measurements.conventionalBuild.push(built-buildStart);}}
                }
                for(const result of [outs[1],outs[2]]){const e=compare(result,outs[0]);maxAbsolute=Math.max(maxAbsolute,e.maxAbsolute);maxScaled=Math.max(maxScaled,e.maxScaled);maxRelative=Math.max(maxRelative,e.maxRelativeForReferenceAbove1eMinus10);maxMagnitude=Math.max(maxMagnitude,e.maxReference);comparedOutputs+=count;}
                maximumEnumeratedBytes=Math.max(maximumEnumeratedBytes,typedBytes(p,{world,outputs:outs,caches:[cache,control,cc,bc],extra:[pose.rotations,pose.centers]})+72);need(maximumEnumeratedBytes<=MAX_TYPED,'RIGID_TYPED_ARRAY_LIMIT');memory();
            }
            const genericMedian=median(measurements.generic),geometryMedian=median(measurements.geometry),saved=genericMedian-geometryMedian;
            rows.push({count,clouds,workload,repeats,warmups:3,uniqueMovingPoses:repeats+3,fullOutputsPerCall:count,generic:times(measurements.generic),geometry:times(measurements.geometry),conventionalGrouped:times(measurements.conventionalGrouped),geometryBuildWithinCall:times(measurements.geometryBuild),conventionalBuildWithinCall:times(measurements.conventionalBuild),fixedInputGeometryPrecompute:times(precompute.geometry),fixedInputConventionalPrecompute:times(precompute.conventional),commonPoseGeneration:times(measurements.poseGeneration),commonInputPreparation:times(measurements.inputPreparation),geometrySpeedupVsGeneric:genericMedian/geometryMedian,geometrySpeedupVsGrouped:median(measurements.conventionalGrouped)/geometryMedian,breakEvenPoseCallsFixedInput:workload.startsWith('fixed')?(saved>0?Math.ceil(median(precompute.geometry)/saved):null):null,error:{maxAbsolute,maxScaled,maxRelativeForReferenceAbove1eMinus10:maxRelative,maxReferenceMagnitude:maxMagnitude,absTolerance:1e-9+count*1e-13,relTolerance:2e-11,comparedOutputs},memory:{...heldMemory,maximumEnumeratedBytesIncludingCurrentPoseAndReturnedMoments:maximumEnumeratedBytes},processBefore,processAfter:memory()});
        }
        globalThis.gc?.();
    }
    // Reuse is not universal: shared group count approaches point count here.
    for(const groups of [1,9,64,1024]){
        const result=runReusePoint({count:1024,clouds:groups,repeats});reuseRows.push(result);
    }
    return {status:'PASS',schema:'gg.rigid-group.operator-scaling.v1',runtime:{node:process.version,v8:process.versions.v8,platform:process.platform,architecture:process.arch},counts,rows,reuseRows,smallOracle:runSmallCorrectness(),limits:{maximumCount:MAX_COUNT,maximumTypedArrayBytes:MAX_TYPED,maximumProcessRssBytes:MAX_RSS},scope:['CPU Node/V8 research prototype, not a loaded neural/LLM model or current application size limit.','W is a rank-three Gram operator over rigidly grouped XYZ vectors. Arbitrary learned weights and independent per-point rotations are outside this operator.','All methods write every one of N outputs for each unique moving pose. Output work remains Omega(N).','Generic baseline reuses buffers and fuses transformed-factor generation with moment accumulation.','Geometric and conventional grouped controls receive identical shared-motion information, scalar optimized kernels and valid cached local moments.','Input, local-coordinate or group changes invalidate caches; private arrays prevent invisible caller mutations.','Applying distinct moving poses is included. Common pose generation and fresh-input generation are measured separately and excluded equally from the three operator timings. Fixed identical-pose output caches are not benchmarked.','Float64 arithmetic is reassociated, not bit-identical; preselected absolute/relative tolerances and observed errors are retained.','All comparisons check every produced scalar, with no dense large-N matrix or expected-output lookup.','Process RSS and all process ArrayBuffer bytes are sampled and budget checked, not peak-attribution claims. Enumerated payload includes simultaneously retained original and fresh caches, current pose and returned moment arrays; unreachable allocator garbage is visible only in process totals.','Correctness comparison, memory checks, input and pose generation, JIT warmup and initial problem generation are outside operator timings. Large arrays remain in RAM and are not retained on disk.']};
}
function runReusePoint({count,clouds,repeats}){
    const p=createProblem({count,clouds}),world=new Float64Array(count*3),a=new Float64Array(count),b=new Float64Array(count),d=new Float64Array(count),c=createMomentCache(p),bc=conventionalCache(p);
    const values={generic:[],geometry:[],conventionalGrouped:[]};let maxAbsolute=0,maximumEnumeratedBytes=0;
    for(let step=-3;step<repeats;step++){
        const pose=posesAt(p,(step+4)*.173);
        for(let slot=0;slot<3;slot++){
            const kind=((step+3)+slot)%3,start=clock();
            if(kind===0){generic(p,pose,{out:a,world});if(step>=0)values.generic.push(clock()-start);}
            else if(kind===1){geometric(p,pose,c,{out:b});if(step>=0)values.geometry.push(clock()-start);}
            else{conventionalGrouped(p,pose,bc,{out:d});if(step>=0)values.conventionalGrouped.push(clock()-start);}
        }
        maxAbsolute=Math.max(maxAbsolute,compare(b,a).maxAbsolute,compare(d,a).maxAbsolute);
        maximumEnumeratedBytes=Math.max(maximumEnumeratedBytes,typedBytes(p,{world,outputs:[a,b,d],caches:[c,bc],extra:[pose.rotations,pose.centers]})+72);
    }
    return {count,clouds,pointsPerCloud:count/clouds,generic:times(values.generic),geometry:times(values.geometry),conventionalGrouped:times(values.conventionalGrouped),maxAbsolute,maximumEnumeratedBytesIncludingCurrentPoseAndReturnedMoments:maximumEnumeratedBytes};
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
    const mode=process.argv[2]||'--correctness';
    if(mode==='--correctness')console.log(JSON.stringify(runSmallCorrectness()));
    else if(mode==='--benchmark')console.log(JSON.stringify(runBenchmark()));
    else throw new Error('RIGID_MODE_INVALID');
}
