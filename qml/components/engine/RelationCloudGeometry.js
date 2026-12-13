/* Hierarchical geometric state with a fixed epoch at t=0. Points rotate in
 * their own cloud coordinates, cloud frames spin, and cloud centers orbit the
 * fixed reference cloud. All three are actual coordinate transformations.
 * This state is separate from the legacy phase-codebook payload. No symbolic
 * answer or training label supplies the observed positions or velocities. */
import {positionsAt,MAX_SCENE_TIME} from './RelationCloudMath.js';

export const GEOMETRY_SCHEMA='gg.cloud.geometry.v1';
export const CHANNELS=32,OBSERVATION_INTERVAL=1/120;
const MAX_POINTS=8192,MAX_TIME=MAX_SCENE_TIME+OBSERVATION_INTERVAL;
const GROUPS=Object.freeze([
    {name:'local',start:0,size:3,scale:1},
    {name:'world',start:3,size:3,scale:8},
    {name:'worldVelocity',start:6,size:3,scale:32},
    {name:'cloudCenter',start:9,size:3,scale:8},
    {name:'orientation',start:12,size:9,scale:1},
    {name:'localVelocity',start:21,size:3,scale:8},
    {name:'nonlinear',start:24,size:8,scale:1}
].map(Object.freeze));
const requireValue=(ok,code)=>{if(!ok)throw new RangeError(code);};
// Shape metadata is immutable. A fresh admission still checks every buffer
// and coordinate; rebuilding these descriptors adds no validation evidence.
const STATE_ARRAYS=Object.freeze([
    ['localPositions','count',3,'GEOMETRY_LOCALPOSITIONS_INVALID'],
    ['pointSpin','count',3,'GEOMETRY_POINTSPIN_INVALID'],
    ['centers','clouds',3,'GEOMETRY_CENTERS_INVALID'],
    ['frames','clouds',9,'GEOMETRY_FRAMES_INVALID'],
    ['orientations','clouds',3,'GEOMETRY_ORIENTATIONS_INVALID'],
    ['cloudSpin','clouds',3,'GEOMETRY_CLOUDSPIN_INVALID'],
    ['cloudOrbit','clouds',3,'GEOMETRY_CLOUDORBIT_INVALID']
].map(Object.freeze));
function integer(value,lo,hi,code){requireValue(Number.isInteger(value)&&value>=lo&&value<=hi,code);return value;}
function finite(value,lo,hi,code){requireValue(typeof value==='number'&&Number.isFinite(value)&&value>=lo&&value<=hi,code);return value;}
function triple(value,limit,code){
    requireValue((Array.isArray(value)||value instanceof Float32Array)&&value.length===3,code);
    return Array.from(value,v=>Math.fround(finite(v,-limit,limit,code)));
}
function typed(value,length,code){requireValue(value instanceof Float32Array&&value.length===length,code);}
function validFrame(frames,k){
    for(let i=0;i<9;i++)finite(frames[k+i],-1.00001,1.00001,'GEOMETRY_FRAME_INVALID');
    for(let col=0;col<3;col++)for(let other=0;other<3;other++){
        let dot=0;for(let a=0;a<3;a++)dot+=frames[k+col*3+a]*frames[k+other*3+a];
        requireValue(Math.abs(dot-(col===other?1:0))<2e-5,'GEOMETRY_FRAME_INVALID');
    }
    const det=frames[k]*(frames[k+4]*frames[k+8]-frames[k+7]*frames[k+5])
        -frames[k+3]*(frames[k+1]*frames[k+8]-frames[k+7]*frames[k+2])
        +frames[k+6]*(frames[k+1]*frames[k+5]-frames[k+4]*frames[k+2]);
    requireValue(Math.abs(det-1)<3e-5,'GEOMETRY_FRAME_INVALID');
}
function validate(state,pointOnly=null){
    requireValue(state&&state.schema===GEOMETRY_SCHEMA,'GEOMETRY_STATE_INVALID');
    integer(state.clouds,1,16,'GEOMETRY_CLOUD_COUNT_INVALID');
    integer(state.pointsPerCloud,1,2048,'GEOMETRY_POINT_COUNT_INVALID');
    requireValue(state.count===state.clouds*state.pointsPerCloud,'GEOMETRY_POINT_COUNT_INVALID');
    integer(state.count,1,MAX_POINTS,'GEOMETRY_POINT_COUNT_INVALID');
    integer(state.centerCloud,0,state.clouds-1,'GEOMETRY_CENTER_INVALID');
    const buffers=new Set();
    for(const [name,extent,multiple,code] of STATE_ARRAYS){typed(state[name],state[extent]*multiple,code);
        requireValue(!buffers.has(state[name].buffer),'GEOMETRY_STATE_ALIAS_INVALID');buffers.add(state[name].buffer);}
    const pointStart=pointOnly===null?0:integer(pointOnly,0,state.count-1,'GEOMETRY_POINT_INDEX_INVALID');
    for(let i=pointStart;i<(pointOnly===null?state.count:pointStart+1);i++){
        const k=i*3;for(let a=0;a<3;a++){
            finite(state.localPositions[k+a],-1,1,'GEOMETRY_POINT_POSITION_INVALID');
            finite(state.pointSpin[k+a],-6,6,'GEOMETRY_POINT_SPIN_INVALID');
        }
        requireValue(Math.hypot(state.localPositions[k],state.localPositions[k+1],state.localPositions[k+2])<=1+2e-7,'GEOMETRY_POINT_POSITION_INVALID');
    }
    const cloudStart=pointOnly===null?0:Math.floor(pointOnly/state.pointsPerCloud);
    for(let c=cloudStart;c<(pointOnly===null?state.clouds:cloudStart+1);c++){
        const k=c*3;validFrame(state.frames,c*9);
        for(let a=0;a<3;a++){
            finite(state.centers[k+a],-8,8,'GEOMETRY_CLOUD_POSITION_INVALID');
            finite(state.orientations[k+a],-180,180,'GEOMETRY_ORIENTATION_INVALID');
            finite(state.cloudSpin[k+a],-2,2,'GEOMETRY_CLOUD_SPIN_INVALID');
            finite(state.cloudOrbit[k+a],-2,2,'GEOMETRY_CLOUD_ORBIT_INVALID');
            if(c===state.centerCloud)requireValue(state.centers[k+a]===0&&state.cloudOrbit[k+a]===0,'GEOMETRY_CENTER_FIXED');
        }
    }
    return state;
}
// Rotation by a constant angular-velocity vector, in radians/second. This is
// Rodrigues' exponential, rather than three Euler-rate integrations.
function rotate(source,k,omega,w,time,out,target){
    const wx=omega[w],wy=omega[w+1],wz=omega[w+2],speed=Math.hypot(wx,wy,wz);
    const x=source[k],y=source[k+1],z=source[k+2];
    if(speed===0||time===0){out[target]=x;out[target+1]=y;out[target+2]=z;return;}
    const ax=wx/speed,ay=wy/speed,az=wz/speed;
    const angle=speed*time,c=Math.cos(angle),s=Math.sin(angle),d=(ax*x+ay*y+az*z)*(1-c);
    out[target]=x*c+(ay*z-az*y)*s+ax*d;
    out[target+1]=y*c+(az*x-ax*z)*s+ay*d;
    out[target+2]=z*c+(ax*y-ay*x)*s+az*d;
}
function eulerFrame(degrees){
    const [x,y,z]=degrees.map(v=>v*Math.PI/180),cx=Math.cos(x),sx=Math.sin(x),cy=Math.cos(y),sy=Math.sin(y),cz=Math.cos(z),sz=Math.sin(z);
    return [cz*cy,sz*cy,-sy,cz*sy*sx-sz*cx,sz*sy*sx+cz*cx,cy*sx,cz*sy*cx+sz*sx,sz*sy*cx-cz*sx,cy*cx];
}
function frameEuler(frame,k){
    const y=Math.asin(Math.max(-1,Math.min(1,-frame[k+2]))),cy=Math.cos(y);
    const x=Math.abs(cy)>1e-6?Math.atan2(frame[k+5],frame[k+8]):Math.atan2(-frame[k+7],frame[k+4]);
    const z=Math.abs(cy)>1e-6?Math.atan2(frame[k+1],frame[k]):0;
    return [x,y,z].map(v=>Math.fround(v*180/Math.PI));
}
export function createGeometry(model,{normalize=false}={}){
    requireValue(model&&Number.isInteger(model.count)&&model.count>=1&&model.count<=MAX_POINTS,'GEOMETRY_MODEL_INVALID');
    requireValue(typeof normalize==='boolean','GEOMETRY_NORMALIZATION_INVALID');
    const observed=positionsAt(model,0),pose=observed.pose||model,centerCloud=model.motion?.centerCloud??0;
    const state={schema:GEOMETRY_SCHEMA,count:model.count,clouds:model.clouds,pointsPerCloud:model.pointsPerCloud,
        phaseBits:model.phaseBits,centerCloud,epoch:0,normalizationScale:1,
        localPositions:new Float32Array(model.count*3),pointSpin:new Float32Array(model.count*3),
        centers:new Float32Array(model.clouds*3),frames:Float32Array.from(pose.frames),
        orientations:new Float32Array(model.clouds*3),cloudSpin:new Float32Array(model.clouds*3),cloudOrbit:new Float32Array(model.clouds*3)};
    const origin=centerCloud*3;let maxLocalRadius=0,maxCenterAbs=0;
    for(let c=0;c<model.clouds;c++){
        const k=c*3,f=c*9;state.orientations.set(frameEuler(state.frames,f),k);
        for(let a=0;a<3;a++){
            state.centers[k+a]=pose.centers[k+a]-pose.centers[origin+a];
            maxCenterAbs=Math.max(maxCenterAbs,Math.abs(state.centers[k+a]));
            state.cloudSpin[k+a]=model.motion?.spin[k+a]??0;
            state.cloudOrbit[k+a]=c===centerCloud?0:model.motion?.orbit[k+a]??0;
        }
        for(let j=0;j<state.pointsPerCloud;j++){
            const i=c*state.pointsPerCloud+j,p=i*3;
            const dx=observed.positions[p]-pose.centers[k],dy=observed.positions[p+1]-pose.centers[k+1],dz=observed.positions[p+2]-pose.centers[k+2];
            for(let a=0;a<3;a++)state.localPositions[p+a]=state.frames[f+a*3]*dx+state.frames[f+a*3+1]*dy+state.frames[f+a*3+2]*dz;
            const radius=Math.hypot(...state.localPositions.subarray(p,p+3));
            requireValue(Number.isFinite(radius)&&(normalize||radius<=1+2e-5),'GEOMETRY_POINT_POSITION_INVALID');
            maxLocalRadius=Math.max(maxLocalRadius,radius);
            // Preserve the original strict factory's tiny Float32 shell
            // rounding correction. Optional normalization uses one shared
            // spatial scale below instead of independently resizing clouds.
            if(!normalize&&radius>1)for(let a=0;a<3;a++)state.localPositions[p+a]/=radius;
            // Independent, reproducible three-axis rates, not stored symbols.
            state.pointSpin.set([(.17+(i%7)*.031)*(i%2?1:-1),.23+(i%11)*.017,.29-(i%13)*.013],p);
        }
    }
    if(normalize){
        const scale=Math.min(1,maxLocalRadius>0?1/maxLocalRadius:1,maxCenterAbs>0?8/maxCenterAbs:1);
        finite(scale,Number.MIN_VALUE,1,'GEOMETRY_NORMALIZATION_INVALID');state.normalizationScale=scale;
        if(scale<1){
            for(let i=0;i<state.localPositions.length;i++)state.localPositions[i]*=scale;
            for(let i=0;i<state.centers.length;i++)state.centers[i]*=scale;
        }
    }
    return validate(state);
}
function makeSnapshot(state){return {positions:new Float32Array(state.count*3),references:new Float32Array(state.clouds*9),
    pose:{centers:new Float32Array(state.clouds*3),frames:new Float32Array(state.clouds*9)}};}
function checkedSnapshot(state,out){
    const result=out||makeSnapshot(state);typed(result.positions,state.count*3,'GEOMETRY_SNAPSHOT_INVALID');
    typed(result.references,state.clouds*9,'GEOMETRY_SNAPSHOT_INVALID');
    if(!result.pose)result.pose={centers:new Float32Array(state.clouds*3),frames:new Float32Array(state.clouds*9)};
    typed(result.pose.centers,state.clouds*3,'GEOMETRY_SNAPSHOT_INVALID');typed(result.pose.frames,state.clouds*9,'GEOMETRY_SNAPSHOT_INVALID');
    const arrays=[result.positions,result.references,result.pose.centers,result.pose.frames];
    const forbidden=new Set(Object.values(state).filter(v=>v instanceof Float32Array).map(v=>v.buffer));
    for(const a of arrays){requireValue(!forbidden.has(a.buffer),'GEOMETRY_SNAPSHOT_ALIAS_INVALID');forbidden.add(a.buffer);}
    return result;
}
function observePose(state,time,pose,references=null){
    for(let c=0;c<state.clouds;c++){
        const k=c*3,f=c*9;
        rotate(state.centers,k,state.cloudOrbit,k,time,pose.centers,k);
        for(let col=0;col<3;col++)rotate(state.frames,f+col*3,state.cloudSpin,k,time,pose.frames,f+col*3);
        if(references)for(let a=0;a<3;a++){
            references[f+a]=pose.centers[k+a];
            references[f+3+a]=pose.centers[k+a]+1.3*pose.frames[f+a];
            references[f+6+a]=pose.centers[k+a]+1.3*pose.frames[f+6+a];
        }
    }
}
export function observeGeometry(state,time,out=null){
    validate(state);finite(time,0,MAX_TIME,'GEOMETRY_TIME_INVALID');const result=checkedSnapshot(state,out),pose=result.pose;
    observePose(state,time,pose,result.references);
    const local=new Float64Array(3);
    for(let c=0;c<state.clouds;c++){
        const k=c*3,f=c*9;
        for(let j=0;j<state.pointsPerCloud;j++){
            const p=(c*state.pointsPerCloud+j)*3;
            rotate(state.localPositions,p,state.pointSpin,p,time,local,0);
            for(let a=0;a<3;a++)result.positions[p+a]=pose.centers[k+a]+pose.frames[f+a]*local[0]+pose.frames[f+3+a]*local[1]+pose.frames[f+6+a]*local[2];
        }
    }
    result.time=time;result.clouds=state.clouds;result.pointsPerCloud=state.pointsPerCloud;result.phaseBits=state.phaseBits;
    return result;
}
// Operation-local preparation for an exclusively owned, zero-point-spin
// coordinate machine. Only the immutable Float32 cloud pose is prepared;
// every requested point is read afresh from the current coordinate buffer.
// The owner must retain the static geometry and time for this operation.
const ownedObservations=new WeakMap();
export function prepareOwnedObservation(state,time){
    // Admission still checks every point and carrier array. Preparing the
    // fixed pose does not need a discarded all-point world projection: the
    // caller observes the actual requested coordinates immediately afterward.
    validate(state);finite(time,0,MAX_TIME,'GEOMETRY_TIME_INVALID');
    for(const spin of state.pointSpin)requireValue(spin===0,'GEOMETRY_PREPARED_SPIN_INVALID');
    const pose={centers:new Float32Array(state.clouds*3),frames:new Float32Array(state.clouds*9)};observePose(state,time,pose);
    const handle=Object.freeze({});
    ownedObservations.set(handle,{state,time,count:state.count,clouds:state.clouds,pointsPerCloud:state.pointsPerCloud,
        pose,arrays:Object.fromEntries(['pointSpin','centers','frames','orientations','cloudSpin','cloudOrbit']
            .map(name=>[name,{reference:state[name],values:name==='pointSpin'?null:state[name].slice()}]))});
    return handle;
}
export function observePreparedPoints(handle,indices=null,positions=null,packed=false){
    const prepared=ownedObservations.get(handle);requireValue(prepared,'GEOMETRY_PREPARED_INVALID');
    const {state,time,pose}=prepared;
    requireValue(state.count===prepared.count&&state.clouds===prepared.clouds&&state.pointsPerCloud===prepared.pointsPerCloud,'GEOMETRY_PREPARED_STALE');
    for(const [name,array] of Object.entries(prepared.arrays)){
        requireValue(state[name]===array.reference,'GEOMETRY_PREPARED_STALE');
        if(array.values)for(let i=0;i<array.values.length;i++)requireValue(state[name][i]===array.values[i],'GEOMETRY_PREPARED_STALE');
    }
    const source=positions??state.localPositions;typed(source,state.count*3,'GEOMETRY_PREPARED_POSITIONS_INVALID');
    requireValue(indices===null||Array.isArray(indices)||indices instanceof Uint32Array,'GEOMETRY_POINT_INDEX_INVALID');
    requireValue(typeof packed==='boolean','GEOMETRY_PREPARED_PACKING_INVALID');
    const compact=packed&&indices!==null;
    const result={positions:new Float32Array(compact?indices.length*3:state.count*3),pose:{centers:pose.centers.slice(),frames:pose.frames.slice()},
        time,clouds:state.clouds,pointsPerCloud:state.pointsPerCloud,phaseBits:state.phaseBits};
    if(compact)result.packed=true;
    const R=pose.frames,C=pose.centers;
    for(let n=0;n<(indices===null?state.count:indices.length);n++){
        const index=indices===null?n:integer(indices[n],0,state.count-1,'GEOMETRY_POINT_INDEX_INVALID'),
            cloud=Math.floor(index/state.pointsPerCloud),p=index*3,k=cloud*3,f=cloud*9,
            x=source[p],y=source[p+1],z=source[p+2],target=compact?n*3:p;
        requireValue(state.pointSpin[p]===0&&state.pointSpin[p+1]===0&&state.pointSpin[p+2]===0,'GEOMETRY_PREPARED_SPIN_INVALID');
        for(let a=0;a<3;a++)result.positions[target+a]=C[k+a]+R[f+a]*x+R[f+3+a]*y+R[f+6+a]*z;
    }
    return result;
}
export function releaseOwnedObservation(handle){ownedObservations.delete(handle);}
const pointFrame=new Float32Array(9),pointCenter=new Float32Array(3),pointLocal=new Float64Array(3);
// Bounded O(1) observation for sparse trail rendering. It follows the same
// intermediate Float32 pose rounding as the full snapshot, without all N work.
export function observePoint(state,index,time,out=new Float32Array(3)){
    validate(state,index);finite(time,0,MAX_TIME,'GEOMETRY_TIME_INVALID');typed(out,3,'GEOMETRY_POINT_OUTPUT_INVALID');
    requireValue(!Object.values(state).some(value=>value instanceof Float32Array&&value.buffer===out.buffer),'GEOMETRY_SNAPSHOT_ALIAS_INVALID');
    const cloud=Math.floor(index/state.pointsPerCloud),p=index*3,k=cloud*3,f=cloud*9;
    rotate(state.centers,k,state.cloudOrbit,k,time,pointCenter,0);
    for(let col=0;col<3;col++)rotate(state.frames,f+col*3,state.cloudSpin,k,time,pointFrame,col*3);
    rotate(state.localPositions,p,state.pointSpin,p,time,pointLocal,0);
    for(let a=0;a<3;a++)out[a]=pointCenter[a]+pointFrame[a]*pointLocal[0]+pointFrame[3+a]*pointLocal[1]+pointFrame[6+a]*pointLocal[2];
    return out;
}
function observedLocal(snapshot,point,cloud,axis){
    const p=point*3,k=cloud*3,f=cloud*9+axis*3,R=snapshot.pose.frames,C=snapshot.pose.centers;
    return R[f]*(snapshot.positions[p]-C[k])+R[f+1]*(snapshot.positions[p+1]-C[k+1])+R[f+2]*(snapshot.positions[p+2]-C[k+2]);
}
export function sampleFeatures(state,time,{snapshot:current=null}={}){
    finite(time,0,MAX_SCENE_TIME,'GEOMETRY_TIME_INVALID');
    validate(state);
    if(current)requireValue(current.time===time&&current.clouds===state.clouds&&current.pointsPerCloud===state.pointsPerCloud,'GEOMETRY_OBSERVATION_METADATA_INVALID');
    const snapshot=current?checkedSnapshot(state,current):observeGeometry(state,time),next=observeGeometry(state,time+OBSERVATION_INTERVAL);
    for(let c=0;c<state.clouds;c++)validFrame(snapshot.pose.frames,c*9);
    const features=new Float32Array(state.count*CHANNELS),local=new Float64Array(3),world=new Float64Array(3),velocity=new Float64Array(3);
    for(let i=0;i<state.count;i++){
        const c=Math.floor(i/state.pointsPerCloud),p=i*3,k=c*3,f=c*9,offset=i*CHANNELS;
        for(let a=0;a<3;a++){
            local[a]=observedLocal(snapshot,i,c,a);world[a]=snapshot.positions[p+a]/8;
            velocity[a]=(next.positions[p+a]-snapshot.positions[p+a])/OBSERVATION_INTERVAL/32;
            features[offset+a]=local[a];features[offset+3+a]=world[a];features[offset+6+a]=velocity[a];
            features[offset+9+a]=snapshot.pose.centers[k+a]/8;
            features[offset+21+a]=(observedLocal(next,i,c,a)-local[a])/OBSERVATION_INTERVAL/8;
            features[offset+24+a]=local[a]*local[a];
        }
        for(let a=0;a<9;a++)features[offset+12+a]=snapshot.pose.frames[f+a];
        features[offset+27]=local[0]*local[1];features[offset+28]=local[0]*local[2];features[offset+29]=local[1]*local[2];
        features[offset+30]=velocity[0]**2+velocity[1]**2+velocity[2]**2;
        features[offset+31]=local[0]*world[0]+local[1]*world[1]+local[2]*world[2];
    }
    for(const value of features)finite(value,-16,16,'GEOMETRY_FEATURE_BOUND_EXCEEDED');
    return {snapshot,features,channels:CHANNELS,interval:OBSERVATION_INTERVAL,groups:GROUPS.map(group=>({...group}))};
}
export function editPoint(state,index,patch){
    validate(state);integer(index,0,state.count-1,'GEOMETRY_POINT_INDEX_INVALID');
    requireValue(patch&&typeof patch==='object'&&!Array.isArray(patch)&&Object.keys(patch).length>0&&Object.keys(patch).every(k=>k==='position'||k==='spin'),'GEOMETRY_POINT_EDIT_INVALID');
    const position=patch.position===undefined?null:triple(patch.position,1,'GEOMETRY_POINT_POSITION_INVALID');
    const spin=patch.spin===undefined?null:triple(patch.spin,4,'GEOMETRY_POINT_SPIN_INVALID');
    if(position)requireValue(Math.hypot(...position)<=1+2e-7,'GEOMETRY_POINT_POSITION_INVALID');
    if(position)state.localPositions.set(position,index*3);if(spin)state.pointSpin.set(spin,index*3);
    return inspectGeometry(state,index);
}
export function editCloud(state,index,patch){
    validate(state);integer(index,0,state.clouds-1,'GEOMETRY_CLOUD_INDEX_INVALID');
    requireValue(patch&&typeof patch==='object'&&!Array.isArray(patch)&&Object.keys(patch).length>0&&Object.keys(patch).every(k=>['position','orientation','spin','orbit'].includes(k)),'GEOMETRY_CLOUD_EDIT_INVALID');
    const values={};for(const [name,limit] of [['position',8],['orientation',180],['spin',2],['orbit',2]])
        if(patch[name]!==undefined)values[name]=triple(patch[name],limit,'GEOMETRY_CLOUD_'+name.toUpperCase()+'_INVALID');
    if(index===state.centerCloud)for(const name of ['position','orbit'])if(values[name])requireValue(values[name].every(v=>v===0),'GEOMETRY_CENTER_FIXED');
    const k=index*3;
    if(values.position)state.centers.set(values.position,k);
    if(values.orientation){state.orientations.set(values.orientation,k);state.frames.set(eulerFrame(values.orientation),index*9);}
    if(values.spin)state.cloudSpin.set(values.spin,k);if(values.orbit)state.cloudOrbit.set(values.orbit,k);
    return state;
}
export function inspectGeometry(state,index){
    validate(state);integer(index,0,state.count-1,'GEOMETRY_POINT_INDEX_INVALID');
    const cloud=Math.floor(index/state.pointsPerCloud),p=index*3,k=cloud*3;
    return {index,cloud,position:Array.from(state.localPositions.subarray(p,p+3)),spin:Array.from(state.pointSpin.subarray(p,p+3)),
        cloudPose:{position:Array.from(state.centers.subarray(k,k+3)),orientation:Array.from(state.orientations.subarray(k,k+3)),
            spin:Array.from(state.cloudSpin.subarray(k,k+3)),orbit:Array.from(state.cloudOrbit.subarray(k,k+3))},
        centerCloud:state.centerCloud,epoch:0};
}
export function storageBytes(state){
    validate(state);return Object.values(state).filter(value=>value instanceof Float32Array).reduce((sum,array)=>sum+array.byteLength,0);
}

// Native three-region observation of three actual points. No phase/volume
// words, expected symbols or token values supply this readout. Interval boxes
// include Float32 observation rounding and a declared six-sigma noise envelope;
// a Gaussian envelope is not an absolute bound on every possible noise sample.
const ternaryBits=new DataView(new ArrayBuffer(8));
function ternaryNext(value,up){
    if(!Number.isFinite(value))return value;
    if(value===0)return up?Number.MIN_VALUE:-Number.MIN_VALUE;
    ternaryBits.setFloat64(0,value);const bits=ternaryBits.getBigUint64(0);
    ternaryBits.setBigUint64(0,bits+((value>0)===up?1n:-1n));return ternaryBits.getFloat64(0);
}
const ternaryRange=(lo,hi)=>[ternaryNext(lo,false),ternaryNext(hi,true)];
const ternaryAdd=(a,b)=>ternaryRange(a[0]+b[0],a[1]+b[1]);
const ternarySub=(a,b)=>ternaryRange(a[0]-b[1],a[1]-b[0]);
function ternaryProduct(a,b){const values=[a[0]*b[0],a[0]*b[1],a[1]*b[0],a[1]*b[1]];return ternaryRange(Math.min(...values),Math.max(...values));}
function ternarySquare(a){
    const lo=a[0]<=0&&a[1]>=0?0:Math.min(a[0]*a[0],a[1]*a[1]);
    const out=ternaryRange(lo,Math.max(a[0]*a[0],a[1]*a[1]));out[0]=Math.max(0,out[0]);return out;
}
function ternaryDivide(a,b){const values=[a[0]/b[0],a[0]/b[1],a[1]/b[0],a[1]/b[1]];return ternaryRange(Math.min(...values),Math.max(...values));}
function ternarySnapshot(snapshot){
    requireValue(snapshot&&typeof snapshot==='object','GEOMETRY_TERNARY_SNAPSHOT_INVALID');
    const clouds=integer(snapshot.clouds,1,16,'GEOMETRY_TERNARY_SNAPSHOT_INVALID'),
        points=integer(snapshot.pointsPerCloud,1,2048,'GEOMETRY_TERNARY_SNAPSHOT_INVALID'),count=clouds*points;
    requireValue(count<=MAX_POINTS&&(snapshot.count===undefined||snapshot.count===count),'GEOMETRY_TERNARY_SNAPSHOT_INVALID');
    typed(snapshot.positions,count*3,'GEOMETRY_TERNARY_SNAPSHOT_INVALID');
    requireValue(snapshot.positions.buffer instanceof ArrayBuffer,'GEOMETRY_TERNARY_SNAPSHOT_INVALID');
    for(const value of snapshot.positions)finite(value,-10,10,'GEOMETRY_TERNARY_POSITION_INVALID');
    finite(snapshot.time,0,MAX_TIME,'GEOMETRY_TERNARY_TIME_INVALID');return {clouds,points,count};
}
function ternarySample(snapshot,point,origin,reference,threshold,noise){
    const vectors=[],boxes=[];
    for(const index of [point,origin,reference]){
        const values=Array.from(snapshot.positions.subarray(index*3,index*3+3));vectors.push(values);
        boxes.push(values.map(value=>{
            // The final arithmetic cushion also covers construction of the
            // measurement-error bound, before directed endpoint rounding.
            const error=2**-24*Math.abs(value)+2**-150+6*noise+128*Number.EPSILON*(1+Math.abs(value)+noise);
            return ternaryRange(value-error,value+error);
        }));
    }
    let numerator=0,denominator=0,n=[0,0],d=[0,0];
    for(let axis=0;axis<3;axis++){
        const delta=vectors[0][axis]-vectors[1][axis],anchor=vectors[2][axis]-vectors[1][axis],
            deltaBox=ternarySub(boxes[0][axis],boxes[1][axis]),anchorBox=ternarySub(boxes[2][axis],boxes[1][axis]);
        numerator-=delta*anchor;denominator+=anchor*anchor;
        const product=ternaryProduct(deltaBox,anchorBox);n=ternarySub(n,product);d=ternaryAdd(d,ternarySquare(anchorBox));
    }
    requireValue(denominator>0&&Number.isFinite(denominator),'GEOMETRY_TERNARY_REFERENCE_DEGENERATE');
    const measured=numerator/denominator,scalar=measured===0?0:measured;
    requireValue(Number.isFinite(scalar),'GEOMETRY_TERNARY_SCALAR_INVALID');
    const bounds=d[0]>0?ternaryDivide(n,d):null;
    if(!bounds||!bounds.every(Number.isFinite))return {state:'UNSETTLED',value:null,scalar,bounds:null,margin:0,reason:'REFERENCE_UNRESOLVED'};
    const error=ternaryNext(Math.max(Math.abs(scalar-bounds[0]),Math.abs(bounds[1]-scalar)),true),
        distance=Math.max(0,ternaryNext(scalar<-threshold?-threshold-scalar:scalar>threshold?scalar-threshold:Math.min(scalar+threshold,threshold-scalar),false)),
        margin=Math.max(0,ternaryNext(distance/error,false));
    const value=margin>=4?(bounds[1]<-threshold?-1:bounds[0]>threshold?1:bounds[0]>-threshold&&bounds[1]<threshold?0:null):null;
    return {state:value===null?'UNSETTLED':value<0?'NEGATIVE':value>0?'POSITIVE':'NEUTRAL',value,scalar,bounds,margin,reason:value===null?'REGION_BOUNDARY':null};
}
function ternaryQuery(snapshot,options,admit){
    requireValue(options&&typeof options==='object'&&!Array.isArray(options)
        &&Object.keys(options).every(key=>['point','origin','reference','threshold','noise','previous','interval'].includes(key)),'GEOMETRY_TERNARY_OPTIONS_INVALID');
    const {point,origin,reference,threshold=.25,noise=0,previous=null,interval}=options,size=admit(snapshot);
    for(const index of [point,origin,reference])integer(index,0,size.count-1,'GEOMETRY_TERNARY_POINT_INVALID');
    finite(threshold,Number.EPSILON,1,'GEOMETRY_TERNARY_THRESHOLD_INVALID');finite(noise,0,1,'GEOMETRY_TERNARY_NOISE_INVALID');
    const result={...ternarySample(snapshot,point,origin,reference,threshold,noise),point,origin,reference,threshold,
        noiseSigma:noise,noiseEnvelopeSigmas:6,requiredMargin:4,motion:null,
        noiseScope:'Six sigma per world axis is a declared envelope, not an absolute Gaussian guarantee.'};
    if(previous!==null){
        const beforeSize=admit(previous),elapsed=snapshot.time-previous.time;
        requireValue(beforeSize.clouds===size.clouds&&beforeSize.points===size.points,'GEOMETRY_TERNARY_PREVIOUS_INVALID');
        requireValue(Number.isFinite(elapsed)&&elapsed>0,'GEOMETRY_TERNARY_INTERVAL_INVALID');
        if(interval!==undefined)requireValue(Number.isFinite(interval)&&interval>0
            &&Math.abs(interval-elapsed)<=16*Number.EPSILON*Math.max(1,snapshot.time,previous.time),'GEOMETRY_TERNARY_INTERVAL_INVALID');
        const before=ternarySample(previous,point,origin,reference,threshold,noise),scalar=(result.scalar-before.scalar)/elapsed,
            elapsedBounds=ternarySub([snapshot.time,snapshot.time],[previous.time,previous.time]),
            bounds=result.bounds&&before.bounds&&elapsedBounds[0]>0?ternaryDivide(ternarySub(result.bounds,before.bounds),elapsedBounds):null;
        requireValue(Number.isFinite(scalar),'GEOMETRY_TERNARY_MOTION_INVALID');
        result.motion={scalar,bounds:bounds?.every(Number.isFinite)?bounds:null,interval:elapsed,intervalBounds:elapsedBounds};
    }else requireValue(interval===undefined,'GEOMETRY_TERNARY_INTERVAL_INVALID');
    return result;
}
function ternaryAdmission(){
    // Only admitted dimensions are reused during this synchronous call. The
    // caller owns stable, non-shared snapshots; decoded relations are never
    // cached, and every result/bounds array is independently owned.
    const admitted=new Map();return snapshot=>{
        if(!admitted.has(snapshot))admitted.set(snapshot,ternarySnapshot(snapshot));return admitted.get(snapshot);
    };
}
export function readTernaryRelation(snapshot,options={}){return ternaryQuery(snapshot,options,ternaryAdmission());}
export function readTernaryRelations(snapshot,queries){
    requireValue(Array.isArray(queries)&&queries.length<=2048,'GEOMETRY_TERNARY_QUERIES_INVALID');
    const count=queries.length,admit=ternaryAdmission(),results=[];admit(snapshot);
    for(let i=0;i<count;i++)results.push(ternaryQuery(snapshot,queries[i],admit));return results;
}
