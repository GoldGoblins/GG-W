/* Sparse, explicit volume-cell calibration. A codeword is an integer triple
 * q/R whose center lies inside the unit ball. Existing phase payload is not
 * recoded. Only actual sample points are stored, never the potential lattice.
 * stepIndex is a public logical address. Closed-form access to a later index
 * does not establish that any intervening transitions were executed.
 */
import {transformSnapshot} from './RelationCloudMath.js';

const MAX_POINTS=8192, INVALID_ADDRESS=0xffffffff, MARKER=1.3;
function integer(value,low,high,name) {
    if(!Number.isInteger(value)||value<low||value>high)throw new RangeError(name+' outside supported bounds');
    return value;
}
function finite(value,low,high,name) {
    if(!Number.isFinite(value)||value<low||value>high)throw new RangeError(name+' outside supported bounds');
    return value;
}
function resolution(value) {return integer(value,1,720,'steps per radius');}
function dimensions(value) {
    integer(value.clouds,1,16,'clouds');integer(value.pointsPerCloud,8,2048,'points per cloud');
    return integer(value.clouds*value.pointsPerCloud,1,MAX_POINTS,'total point count');
}
function stepRule(stepIndex,angleStepDegrees) {
    integer(stepIndex,0,1e9,'logical step index');
    integer(angleStepDegrees,-359,359,'angle step degrees');
    return ((stepIndex%360)*angleStepDegrees%360)*Math.PI/180;
}
function randomSource(seed) {
    let state=seed>>>0;
    return ()=>{
        state=(state+0x6d2b79f5)>>>0;let t=state;
        t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);
        return ((t^(t>>>14))>>>0)/4294967296;
    };
}
function inside(x,y,z,r) {return x*x+y*y+z*z<=r*r;}
function address(r,x,y,z) {const width=2*r+1;return ((z+r)*width+(y+r))*width+(x+r);}

export function cellCountEstimate(stepsPerRadius) {
    const r=resolution(stepsPerRadius),cubeAddressCount=(2*r+1)**3;
    return {stepsPerRadius:r,cellSide:1/r,diameterSteps:2*r,centerAxisLevels:2*r+1,
        estimatedSphereCells:4*Math.PI*r**3/3,estimate:true,cubeAddressCount,
        addressBits:Math.ceil(Math.log2(cubeAddressCount)),
        scope:'Sphere volume estimate; exact lattice-center count has boundary effects. Cube IDs are not compact sphere ranks.'};
}
export function cellAddress(stepsPerRadius,x,y,z) {
    const r=resolution(stepsPerRadius);
    for(const value of [x,y,z])integer(value,-r,r,'cell coordinate');
    if(!inside(x,y,z,r))throw new RangeError('cell center outside unit sphere');
    return address(r,x,y,z);
}

export function createCellSample({clouds=9,pointsPerCloud=256,stepsPerRadius=360,seed=20261203}={}) {
    const r=resolution(stepsPerRadius),count=dimensions({clouds,pointsPerCloud});
    integer(seed,0,0xffffffff,'seed');
    const coordinates=new Int16Array(count*3),random=randomSource(seed),width=2*r+1;
    // Uniform integer cube draws conditioned on the center-inside criterion.
    // A finite per-point limit fails explicitly rather than adding biased cells.
    for(let i=0;i<count;i++) {
        let accepted=false;
        for(let attempt=0;attempt<256;attempt++) {
            const x=Math.floor(random()*width)-r,y=Math.floor(random()*width)-r,z=Math.floor(random()*width)-r;
            if(!inside(x,y,z,r))continue;
            coordinates.set([x,y,z],i*3);accepted=true;break;
        }
        if(!accepted)throw new Error('CELL_REJECTION_BUDGET_EXCEEDED');
    }
    return {schema:'gg.relation-cells.sample.v1',stepsPerRadius:r,clouds,pointsPerCloud,count,seed,coordinates};
}
function sampleShape(sample) {
    const count=dimensions(sample),r=resolution(sample.stepsPerRadius);
    if(sample.count!==count||!(sample.coordinates instanceof Int16Array)||sample.coordinates.length!==count*3)
        throw new RangeError('cell sample shape invalid');
    for(let i=0;i<count;i++) {
        const k=i*3,x=sample.coordinates[k],y=sample.coordinates[k+1],z=sample.coordinates[k+2];
        if(!inside(x,y,z,r))throw new RangeError('sample cell center outside sphere');
    }
    return {count,r};
}
function dot(a,b) {return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
function cross(a,b) {return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];}
function normalize(v) {
    const length=Math.hypot(...v);
    return Number.isFinite(length)&&length>1e-8?v.map(x=>x/length):null;
}
function poseShape(pose,clouds) {
    if(!pose||!(pose.centers instanceof Float32Array)||pose.centers.length!==clouds*3
            ||!(pose.frames instanceof Float32Array)||pose.frames.length!==clouds*9)
        throw new RangeError('cell pose shape invalid');
    for(const value of pose.centers)finite(value,-10000,10000,'pose center');
    for(const value of pose.frames)finite(value,-1.00001,1.00001,'pose frame');
    for(let c=0;c<clouds;c++) {
        const f=c*9,u=pose.frames.subarray(f,f+3),v=pose.frames.subarray(f+3,f+6),n=pose.frames.subarray(f+6,f+9);
        if([u,v,n].some(a=>Math.abs(dot(a,a)-1)>2e-6)
                ||Math.abs(dot(u,v))>2e-6||Math.abs(dot(u,n))>2e-6||Math.abs(dot(v,n))>2e-6
                ||dot(cross(u,v),n)<.999998)throw new RangeError('cell pose must be proper orthonormal');
    }
}
function world(pose,c,x,y,z,out,k) {
    const f=c*9,o=c*3;
    for(let a=0;a<3;a++)out[k+a]=pose.centers[o+a]+pose.frames[f+a]*x+pose.frames[f+3+a]*y+pose.frames[f+6+a]*z;
}

export function buildCellObservation(sample,pose,stepIndex=0,{angleStepDegrees=1}={}) {
    const {count,r}=sampleShape(sample),angle=stepRule(stepIndex,angleStepDegrees);
    poseShape(pose,sample.clouds);
    const positions=new Float32Array(count*3),references=new Float32Array(sample.clouds*9);
    const co=Math.cos(angle),si=Math.sin(angle);
    for(let c=0;c<sample.clouds;c++) {
        world(pose,c,0,0,0,references,c*9);
        world(pose,c,MARKER,0,0,references,c*9+3);
        world(pose,c,0,0,MARKER,references,c*9+6);
        for(let j=0;j<sample.pointsPerCloud;j++) {
            const i=c*sample.pointsPerCloud+j,k=i*3,sign=i%2?-1:1;
            const x=sample.coordinates[k]/r,y=sample.coordinates[k+1]/r,z=sample.coordinates[k+2]/r;
            world(pose,c,co*x-sign*si*y,sign*si*x+co*y,z,positions,k);
        }
    }
    return {schema:'gg.relation-cells.observation.v1',positions,references,clouds:sample.clouds,
        pointsPerCloud:sample.pointsPerCloud,stepIndex,time:0};
}
function observedFrames(snapshot) {
    const frames=[],r=snapshot.references;
    for(let c=0;c<snapshot.clouds;c++) {
        const k=c*9,origin=Array.from(r.subarray(k,k+3));
        const n=normalize([r[k+6]-r[k],r[k+7]-r[k+1],r[k+8]-r[k+2]]);
        const raw=[r[k+3]-r[k],r[k+4]-r[k+1],r[k+5]-r[k+2]];
        const projection=n&&dot(raw,n),x=n&&normalize(raw.map((v,a)=>v-n[a]*projection));
        frames.push(x&&n?{origin,x,y:cross(n,x),n}:null);
    }
    return frames;
}

// Only noisy observed positions/references and public step/codebook enter here.
// Near-face margins are geometric distances, not probability guarantees.
export function decodeCellObservation(snapshot,{stepsPerRadius,angleStepDegrees=1}={}) {
    const count=dimensions(snapshot),r=resolution(stepsPerRadius);
    const angle=stepRule(snapshot.stepIndex,angleStepDegrees);
    if(!(snapshot.positions instanceof Float32Array)||snapshot.positions.length!==count*3
            ||!(snapshot.references instanceof Float32Array)||snapshot.references.length!==snapshot.clouds*9)
        throw new RangeError('cell observation shape invalid');
    const coordinates=new Int16Array(count*3),addresses=new Uint32Array(count),valid=new Uint8Array(count);
    const faceMargins=new Float32Array(count),ambiguous=new Uint8Array(count);
    addresses.fill(INVALID_ADDRESS);faceMargins.fill(NaN);
    const frames=observedFrames(snapshot),co=Math.cos(angle),si=Math.sin(angle);
    for(let i=0;i<count;i++) {
        const frame=frames[Math.floor(i/snapshot.pointsPerCloud)];if(!frame)continue;
        const k=i*3,p=[snapshot.positions[k]-frame.origin[0],snapshot.positions[k+1]-frame.origin[1],snapshot.positions[k+2]-frame.origin[2]];
        if(!p.every(Number.isFinite))continue;
        const sign=i%2?-1:1,x=dot(p,frame.x),y=dot(p,frame.y);
        const local=[co*x+sign*si*y,-sign*si*x+co*y,dot(p,frame.n)];
        const q=local.map(v=>Math.round(v*r));
        if(!q.every(v=>Number.isSafeInteger(v)&&v>=-r&&v<=r)||!inside(...q,r))continue;
        const margin=Math.max(0,Math.min(...local.map((v,a)=>.5/r-Math.abs(v-q[a]/r))));
        coordinates.set(q,k);faceMargins[i]=margin;
        // A numerically exact face has no unique nearest-center interpretation.
        if(margin<=1e-8/r){ambiguous[i]=1;continue;}
        addresses[i]=address(r,...q);valid[i]=1;
    }
    return {count,stepsPerRadius:r,stepIndex:snapshot.stepIndex,coordinates,addresses,valid,faceMargins,ambiguous,
        typedArrayBytes:coordinates.byteLength+addresses.byteLength+valid.byteLength+faceMargins.byteLength+ambiguous.byteLength};
}
function popcount(value) {let n=0;while(value){n+=value&1;value>>>=1;}return n;}
function compare(sample,decoded) {
    const r=sample.stepsPerRadius,bits=cellCountEstimate(r).addressBits;
    let wrongCells=0,invalidCells=0,bitErrors=0,ambiguousCells=0;
    for(let i=0;i<sample.count;i++) {
        if(!decoded.valid[i]) {invalidCells++;wrongCells++;bitErrors+=bits;ambiguousCells+=decoded.ambiguous[i];continue;}
        const k=i*3,expected=address(r,sample.coordinates[k],sample.coordinates[k+1],sample.coordinates[k+2]);
        if(decoded.addresses[i]!==expected){wrongCells++;bitErrors+=popcount(decoded.addresses[i]^expected);}
    }
    return {wrongCells,invalidCells,ambiguousCells,bitErrors,addressBitsChecked:sample.count*bits};
}

export function measureCellReadout(sample,pose,{stepIndex=0,angleStepDegrees=1,noise=0,seed=819}={}) {
    finite(noise,0,.25,'noise');integer(seed,0,0xffffffff,'noise seed');
    const clean=buildCellObservation(sample,pose,stepIndex,{angleStepDegrees});
    const baseline=decodeCellObservation(clean,{stepsPerRadius:sample.stepsPerRadius,angleStepDegrees});
    const noisy=transformSnapshot(clean,{noise,seed});
    const decoded=decodeCellObservation(noisy,{stepsPerRadius:sample.stepsPerRadius,angleStepDegrees});
    const errors=compare(sample,decoded),baselineErrors=compare(sample,baseline).wrongCells;
    const margins=Array.from(decoded.faceMargins).filter(Number.isFinite);
    return {status:errors.wrongCells||baselineErrors?'ERROR':'PASS',stepsPerRadius:sample.stepsPerRadius,
        stepIndex,angleStepDegrees,noise,seed,pointsChecked:sample.count,...errors,
        correctCells:sample.count-errors.wrongCells,cellErrorRate:errors.wrongCells/sample.count,baselineErrors,
        bitErrorRate:errors.bitErrors/errors.addressBitsChecked,bytes:{sampleCoordinates:sample.coordinates.byteLength,
            snapshot:clean.positions.byteLength+clean.references.byteLength,decoder:decoded.typedArrayBytes},
        minFaceMargin:margins.length?Math.min(...margins):null,
        interpretation:'One finite synthetic IID Gaussian Float32 coordinate-noise trial on explicit lattice-center probe states, with known point identities, logical step and angular rule. Existing phase payload is unchanged. No probability guarantee, physical capacity or executed-step throughput is established.'};
}
