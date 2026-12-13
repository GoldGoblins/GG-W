/* World projection and observation of an executed rotor state. No arithmetic
 * task or expected answer is used here. The renderer and reader share world
 * coordinate buffers and three observed markers per cloud. */
import {posesAt} from './RelationCloudMath.js';
import {rotorLut} from './RelationCloudDynamics.js';
import {createWorkMotion} from './RelationCloudWorkMotion.js';

const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
function normal(v){const d=Math.hypot(...v);if(!Number.isFinite(d)||d<1e-8)throw Error('DYNAMIC_REFERENCE_INVALID');return v.map(x=>x/d);}

function referenceFrames(references,cloudCount) {
    const frames=[];
    for(let c=0;c<cloudCount;c++){
        const k=c*9,origin=Array.from(references.subarray(k,k+3));
        const z=normal([references[k+6]-references[k],references[k+7]-references[k+1],references[k+8]-references[k+2]]);
        const raw=[references[k+3]-references[k],references[k+4]-references[k+1],references[k+5]-references[k+2]],d=dot(raw,z);
        const x=normal(raw.map((v,a)=>v-d*z[a]));frames.push({origin,x,y:cross(z,x)});
    }
    return frames;
}

const FLOAT32_ROUNDING=2**-24;
const FLOAT32_MAX=(2-2**-23)*2**127;
const precisionAlphabet=new Map();
function alphabetPrecision(scale) {
    if(![90,180,360].includes(scale))throw Error('DYNAMIC_LAYOUT_PRECISION');
    if(precisionAlphabet.has(scale))return precisionAlphabet.get(scale);
    const lut=rotorLut(scale),vectors=[];
    let minRadius=Infinity,maxRadius=0,minGap=Infinity;
    for(let a=0;a<360;a++){
        const x=Math.fround(lut.x[a]/scale),y=Math.fround(lut.y[a]/scale),radius=Math.hypot(x,y);
        minRadius=Math.min(minRadius,radius);maxRadius=Math.max(maxRadius,radius);vectors.push([x,y]);
    }
    for(let a=0;a<360;a++){
        const [x,y]=vectors[a],[nextX,nextY]=vectors[(a+1)%360];
        const gap=Math.atan2(x*nextY-y*nextX,x*nextX+y*nextY);
        if(!(gap>0&&gap<Math.PI))throw Error('DYNAMIC_LAYOUT_PRECISION');
        minGap=Math.min(minGap,gap);
    }
    // Reserve separate angular budgets for world-coordinate error and the final
    // Float32 normalization. Every accepted direction lies within minGap/4 of
    // its original LUT direction, so the 360 direction cones are disjoint.
    const angularBudget=(minGap-64*Number.EPSILON)/8;
    const result={minRadius:minRadius-16*Number.EPSILON,maxRadius:maxRadius+16*Number.EPSILON,
        sineBudget:Math.sin(angularBudget)};
    if(!(result.sineBudget>Math.SQRT2*FLOAT32_ROUNDING+64*Number.EPSILON))
        throw Error('DYNAMIC_LAYOUT_PRECISION');
    precisionAlphabet.set(scale,result);return result;
}

function checkLayoutPrecision(pose,observedFrame,cloud,radius,height,alphabet) {
    const at=cloud*9,u=Array.from(pose.frames.subarray(at,at+3));
    const v=Array.from(pose.frames.subarray(at+3,at+6)),n=Array.from(pose.frames.subarray(at+6,at+9));
    const {x,y}=observedFrame;
    // The actual Float32 pose can differ from an orthonormal frame. Bound that
    // distortion and the axial component leaked into the measured radial plane.
    const matrixError=Math.hypot(dot(u,x)-1,dot(v,x),dot(u,y),dot(v,y)-1)
        +128*Number.EPSILON*(Math.hypot(...u)+Math.hypot(...v)+1);
    const axialLeak=Math.hypot(dot(n,x),dot(n,y))+128*Number.EPSILON*(Math.hypot(...n)+1);
    let roundingSquared=0,maxCoordinateBound=0;
    for(let a=0;a<3;a++){
        // All LUT x/y components lie in [-1,1]. This absolute expression also
        // bounds cancellation and the multiply/add rounding before Float32 storage.
        const bound=Math.abs(pose.centers[cloud*3+a])+radius*(Math.abs(u[a])+Math.abs(v[a]))+Math.abs(height*n[a]);
        const arithmetic=32*Number.EPSILON*bound;
        if(!Number.isFinite(bound)||bound+arithmetic>FLOAT32_MAX)throw Error('DYNAMIC_LAYOUT_PRECISION');
        const error=FLOAT32_ROUNDING*(bound+arithmetic)+2**-149+arithmetic;
        roundingSquared+=error*error;maxCoordinateBound=Math.max(maxCoordinateBound,bound);
    }
    // The observed origin is the exact stored Float32 pose center. Subtraction,
    // dot products and normalization still receive a conservative Float64 budget.
    const error=radius*alphabet.maxRadius*matrixError+Math.abs(height)*axialLeak+Math.sqrt(roundingSquared)
        +512*Number.EPSILON*(maxCoordinateBound+radius+Math.abs(height)+1);
    const radialLength=radius*alphabet.minRadius;
    if(!Number.isFinite(error)||!(radialLength-error>1e-8)
            ||!(error<radialLength*alphabet.sineBudget))throw Error('DYNAMIC_LAYOUT_PRECISION');
}

export function projectSceneSample(model,sample,time=0,{sharedSnapshot=null,sharedCommit=true,sharedLayout=null}={}) {
    const request=sample.request,count=request.nodeCount*request.caseCount;
    if(!(sample.positions instanceof Float32Array)||sample.positions.length!==count*3)
        throw Error('DYNAMIC_GEOMETRY_SHAPE_INVALID');
    const shared=sharedSnapshot!==null;
    if(shared){
        if(sharedSnapshot.clouds!==model.clouds||sharedSnapshot.pointsPerCloud!==model.pointsPerCloud
            ||!(sharedSnapshot.positions instanceof Float32Array)||sharedSnapshot.positions.length!==model.count*3
            ||!(sharedSnapshot.references instanceof Float32Array)||sharedSnapshot.references.length!==model.clouds*9
            ||!(sharedSnapshot.pose?.centers instanceof Float32Array)||sharedSnapshot.pose.centers.length!==model.clouds*3
            ||!(sharedSnapshot.pose?.frames instanceof Float32Array)||sharedSnapshot.pose.frames.length!==model.clouds*9)
            throw Error('DYNAMIC_SHARED_SNAPSHOT_INVALID');
        if(count>model.count)throw Error('DYNAMIC_SHARED_CAPACITY_EXCEEDED');
        for(const array of [sharedSnapshot.positions,sharedSnapshot.references,sharedSnapshot.pose.centers,sharedSnapshot.pose.frames])
            for(const value of array)if(!Number.isFinite(value))throw Error('DYNAMIC_SHARED_SNAPSHOT_INVALID');
    }
    const pose=shared?sharedSnapshot.pose:posesAt(model,time),positions=new Float32Array(count*3),references=new Float32Array(model.clouds*9);
    const clouds=new Uint16Array(count),radii=new Float32Array(count),heights=new Float32Array(count);
    const pointIds=shared?new Uint32Array(count):null;
    function world(c,x,y,z,out,at){for(let a=0;a<3;a++)out[at+a]=pose.centers[c*3+a]
        +pose.frames[c*9+a]*x+pose.frames[c*9+3+a]*y+pose.frames[c*9+6+a]*z;}
    for(let c=0;c<model.clouds;c++){
        world(c,0,0,0,references,c*9);world(c,1.3,0,0,references,c*9+3);world(c,0,0,1.3,references,c*9+6);
    }
    const alphabet=alphabetPrecision(request.scale),frames=referenceFrames(references,model.clouds),checked=new Set();
    const distributed=request.mode==='logic'||request.mode==='ai';
    for(let i=0;i<count;i++){
        const c=distributed?i%model.clouds:Math.floor(i/(request.nodeCount/request.groupCount));
        if(c>=model.clouds)throw Error('DYNAMIC_CLOUD_MAPPING_INVALID');
        const local=distributed?Math.floor(i/model.clouds):i%(request.nodeCount/request.groupCount);
        const perCloud=distributed?Math.ceil(count/model.clouds):request.nodeCount/request.groupCount;
        const j=shared?local:Math.min(model.pointsPerCloud-1,Math.floor((local+.5)*model.pointsPerCloud/perCloud));
        if(shared&&j>=model.pointsPerCloud)throw Error('DYNAMIC_SHARED_CAPACITY_EXCEEDED');
        const at=c*model.pointsPerCloud+j;let r=shared?0:model.radii[at],h=shared?0:model.heights[at];
        if(shared){
            pointIds[i]=at;const p=at*3,b=c*3,f=c*9,v=Array.from({length:3},(_,a)=>sharedSnapshot.positions[p+a]-pose.centers[b+a]);
            const x=v.reduce((sum,z,a)=>sum+z*pose.frames[f+a],0),y=v.reduce((sum,z,a)=>sum+z*pose.frames[f+3+a],0);
            h=v.reduce((sum,z,a)=>sum+z*pose.frames[f+6+a],0);r=Math.hypot(x,y);
            if(Math.hypot(r,h)>1+2e-5)throw Error('DYNAMIC_SHARED_POINT_OUTSIDE_CLOUD');
            if(sharedLayout){
                if(!(sharedLayout.pointIds instanceof Uint32Array)||sharedLayout.pointIds.length!==count||sharedLayout.pointIds[i]!==at
                    ||!(sharedLayout.radii instanceof Float32Array)||sharedLayout.radii.length!==count
                    ||!(sharedLayout.heights instanceof Float32Array)||sharedLayout.heights.length!==count)throw Error('DYNAMIC_SHARED_LAYOUT_INVALID');
                r=sharedLayout.radii[i];h=sharedLayout.heights[i];
                if(!Number.isFinite(r)||!Number.isFinite(h)||r<=0||Math.hypot(r,h)>1+2e-5)throw Error('DYNAMIC_SHARED_LAYOUT_INVALID');
            }
            // Integer LUT directions have a small radial rounding envelope.
            // Reserve world-Float32 rounding space before a real shared write.
            if(sharedCommit){const room=(1-2e-6)**2-h*h;if(!(room>0))throw Error('DYNAMIC_LAYOUT_PRECISION');r=Math.min(r,Math.sqrt(room)/alphabet.maxRadius);}
            r=Math.fround(r);h=Math.fround(h);
        }
        if(!Number.isFinite(r)||r<=0||!Number.isFinite(h))throw Error('DYNAMIC_POINT_LAYOUT_INVALID');
        // Check a repeated layout slot once, independent of the current angle.
        // The bound covers all 360 possible states before any display is replaced.
        if(!checked.has(at)){checkLayoutPrecision(pose,frames[c],c,r,h,alphabet);checked.add(at);}
        clouds[i]=c;radii[i]=r;heights[i]=h;
        if(shared&&!sharedCommit)positions.set(sharedSnapshot.positions.subarray(at*3,at*3+3),i*3);
        else world(c,r*sample.positions[i*3],r*sample.positions[i*3+1],h,positions,i*3);
    }
    return {positions,references,clouds,cloudCount:model.clouds,count,pose,radii,heights,pointIds,shared};
}

// Reconstruct normalized local radial directions from the same world positions
// sent to WebGL. Neither rotor degrees, expected answers nor layout radii enter.
export function observeScenePhases(snapshot) {
    const {positions:p,references:r,clouds,count,cloudCount}=snapshot;
    if(!(p instanceof Float32Array)||p.length!==count*3||!(r instanceof Float32Array)
        ||r.length!==cloudCount*9||!(clouds instanceof Uint16Array)||clouds.length!==count)
        throw Error('DYNAMIC_OBSERVATION_SHAPE_INVALID');
    const frames=referenceFrames(r,cloudCount);
    const observed=new Float32Array(count*3);
    for(let i=0;i<count;i++){
        const f=frames[clouds[i]];if(!f)throw Error('DYNAMIC_CLOUD_MAPPING_INVALID');
        const v=[p[i*3]-f.origin[0],p[i*3+1]-f.origin[1],p[i*3+2]-f.origin[2]];
        const x=dot(v,f.x),y=dot(v,f.y),length=Math.hypot(x,y);
        if(!Number.isFinite(length)||length<1e-8)throw Error('DYNAMIC_RADIAL_OBSERVATION_INVALID');
        observed[i*3]=x/length;observed[i*3+1]=y/length;observed[i*3+2]=0;
    }
    return observed;
}

export function createDynamicsView({THREE,group,model,time,theme,onSelection=()=>{},sharedSnapshot=null,publishShared=null}) {
    let sample=null,snapshot=null,observed=null,visible=false,selected=0,points=null,edges=null,markers=null,selection=null,edgePairs=[];
    let committedLayout=null,committedLayoutRevision=null;
    const motion=createWorkMotion({limit:64,durationMs:480});
    let workPoints=null,workGeometry=null,workLut=null,workScale=null,motionFrames=0,motionCpuMs=0;
    function ensureWorkPoints(){
        if(workPoints)return;
        workGeometry=new THREE.BufferGeometry();
        workGeometry.setAttribute('position',new THREE.BufferAttribute(new Float32Array(64*3),3));
        workGeometry.setDrawRange(0,0);
        workPoints=new THREE.Points(workGeometry,new THREE.PointsMaterial({size:9,sizeAttenuation:false,
            color:theme().orange,transparent:true,opacity:.8,depthWrite:false,depthTest:false}));
        workPoints.frustumCulled=false;workPoints.visible=false;group.add(workPoints);
    }
    function cancelWorkMotion(){motion.cancel();if(workPoints)workPoints.visible=false;}
    function workTransition(previous,next,options={}){
        if(!visible||!snapshot)return false;
        motion.transition(previous,next,options);
        if(motion.active())ensureWorkPoints();return motion.active();
    }
    function setWorking(value){
        motion.setWorking(!!value&&visible&&!!snapshot);
        if(motion.active())ensureWorkPoints();
    }
    function hasWorkMotion(stamp=performance.now()){
        return visible&&!!snapshot&&(motion.active(stamp)||!!workPoints?.visible);
    }
    function advanceWorkMotion(stamp){
        if(!visible||!snapshot){if(workPoints)workPoints.visible=false;return false;}
        const began=performance.now(),frame=motion.sample(stamp);
        if(!frame.active){if(workPoints)workPoints.visible=false;return false;}
        ensureWorkPoints();
        const out=workGeometry.attributes.position.array;
        let count=frame.count;
        if(frame.kind==='working'){
            const first=sample.request.mode==='ai'?sample.request.neurons**2:0;
            const available=snapshot.count-first;count=Math.min(6,available);
            for(let j=0;j<count;j++){
                const index=first+Math.floor((j+.5)*available/count);
                out.set(snapshot.positions.subarray(index*3,index*3+3),j*3);
            }
        }else{
            if(workScale!==sample.request.scale){workScale=sample.request.scale;workLut=rotorLut(workScale);}
            for(let j=0;j<count;j++){
                const i=frame.indices[j],c=snapshot.clouds[i],p=c*9,r=snapshot.radii[i],h=snapshot.heights[i];
                const angle=((frame.angles[j]%360)+360)%360,lo=Math.floor(angle),hi=(lo+1)%360,f=angle-lo;
                const x=r*((1-f)*workLut.x[lo]+f*workLut.x[hi])/workScale;
                const y=r*((1-f)*workLut.y[lo]+f*workLut.y[hi])/workScale;
                for(let a=0;a<3;a++)out[j*3+a]=snapshot.pose.centers[c*3+a]
                    +snapshot.pose.frames[p+a]*x+snapshot.pose.frames[p+3+a]*y+snapshot.pose.frames[p+6+a]*h;
            }
        }
        workGeometry.setDrawRange(0,count);workGeometry.attributes.position.needsUpdate=true;
        workPoints.material.opacity=frame.opacity;workPoints.visible=count>0;
        motionFrames++;motionCpuMs+=performance.now()-began;return true;
    }
    function release(mesh){if(mesh){group.remove(mesh);mesh.geometry.dispose();mesh.material.dispose();}}
    function disposeMeshes(){for(const mesh of [points,edges,markers,selection])release(mesh);points=edges=markers=selection=null;}
    function line(data,color,opacity){const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.BufferAttribute(Float32Array.from(data),3));g.computeBoundingSphere();
        const mesh=new THREE.LineSegments(g,new THREE.LineBasicMaterial({color,transparent:true,opacity}));group.add(mesh);return mesh;}
    function colors(){const out=new Float32Array(snapshot.count*3),color=new THREE.Color(),t=theme();
        for(let i=0;i<snapshot.count;i++){
            const c=snapshot.clouds[i],pinned=sample.request.pinned[i%sample.request.nodeCount];
            color.set(sample.request.mode==='ai'&&i>=sample.request.neurons**2?t.positive:
                pinned?t.warning:t.clouds[c%t.clouds.length]).toArray(out,i*3);
        }return out;}
    function showSelection(){
        if(!snapshot)return;
        selection.position.fromArray(snapshot.positions,selected*3);
        onSelection(inspect(selected));
    }
    function setVisible(value){visible=!!value;for(const m of [points,edges,markers,selection])if(m)m.visible=visible;
        if(!visible)cancelWorkMotion();}
    function present(value,{sharedCommit=false}={}){
        const canonical=typeof sharedSnapshot==='function'?sharedSnapshot():null;
        const request=value.request,bindingKey=canonical?[canonical.clouds,canonical.pointsPerCloud,
            request.mode==='logic'||request.mode==='ai'?'distributed':'field',request.nodeCount,request.caseCount,request.scale,
            request.mode==='logic'||request.mode==='ai'?0:request.groupCount].join(':'):null;
        const useLayout=canonical&&Number.isSafeInteger(canonical.revision)&&canonical.revision===committedLayoutRevision
            &&committedLayout?.bindingKey===bindingKey?committedLayout:null;
        const next=projectSceneSample(model(),value,time(),{sharedSnapshot:canonical,sharedCommit,sharedLayout:useLayout});
        // Validate readout before replacing the last displayed state.
        const nextObserved=observeScenePhases(next);
        if(canonical&&sharedCommit){if(typeof publishShared!=='function')throw Error('DYNAMIC_SHARED_PUBLISH_UNAVAILABLE');
            const result=publishShared({positions:next.positions,pointIds:next.pointIds,role:'dynamics'});
            if(result?.then)throw Error('DYNAMIC_SHARED_PUBLISH_MUST_BE_SYNCHRONOUS');
            committedLayout=Number.isSafeInteger(result?.revision)?{bindingKey,pointIds:next.pointIds.slice(),radii:next.radii.slice(),heights:next.heights.slice()}:null;
            committedLayoutRevision=committedLayout?result.revision:null;
        }
        const previous=sample;
        const sameMode=previous?.request.mode===value.request.mode&&previous.degrees.length===value.degrees.length;
        if(!sameMode||value.completedTicks<previous.completedTicks)cancelWorkMotion();
        disposeMeshes();sample=value;snapshot=next;observed=nextObserved;selected=Math.min(selected,next.count-1);
        const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.BufferAttribute(next.positions,3));
        g.setAttribute('color',new THREE.BufferAttribute(colors(),3));g.computeBoundingSphere();
        points=new THREE.Points(g,new THREE.PointsMaterial({size:value.request.mode==='logic'?7:4.2,sizeAttenuation:false,vertexColors:true}));group.add(points);
        const mg=new THREE.BufferGeometry();mg.setAttribute('position',new THREE.BufferAttribute(next.references,3));mg.computeBoundingSphere();
        markers=new THREE.Points(mg,new THREE.PointsMaterial({size:5,sizeAttenuation:false,color:theme().warning}));group.add(markers);
        const segments=[],r=value.request;edgePairs=[];
        if(r.mode==='logic'){
            for(let i=0;i<r.nodeCount;i++)if(!r.pinned[i])for(let k=0;k<3;k++){
                const j=r.links[i*3+k];edgePairs.push([i,j]);segments.push(...next.positions.subarray(i*3,i*3+3),...next.positions.subarray(j*3,j*3+3));
            }
        }else if(r.mode==='ai'){
            const n=r.neurons,offset=n*n;
            // Actual trained neuron-to-neuron edges; weight slots remain
            // visible and determine the signed strengths, including zero.
            for(let i=0;i<n;i++)for(let j=i+1;j<n;j++)if(value.degrees[i*n+j]!==180){
                edgePairs.push([offset+i,offset+j]);segments.push(...next.positions.subarray((offset+i)*3,(offset+i)*3+3),
                    ...next.positions.subarray((offset+j)*3,(offset+j)*3+3));}
        }else{
            // Actual order-parameter directions, not an all-pair line drawing.
            for(let c=0;c<r.groupCount;c++){
                let x=0,y=0;const n=r.nodeCount/r.groupCount;
                for(let j=0;j<n;j++){const i=c*n+j;x+=value.positions[i*3]/n;y+=value.positions[i*3+1]/n;}
                const o=next.pose.centers.subarray(c*3,c*3+3),f=c*9;
                segments.push(...o,...Array.from({length:3},(_,a)=>o[a]+1.2*(next.pose.frames[f+a]*x+next.pose.frames[f+3+a]*y)));
            }
        }
        edges=line(segments,theme().cyan,r.mode==='ai'?.22:r.mode==='logic'?.3:.9);
        selection=new THREE.Mesh(new THREE.IcosahedronGeometry(.08,1),new THREE.MeshBasicMaterial({color:theme().orange,wireframe:true}));group.add(selection);
        setVisible(visible);showSelection();
        if(sameMode&&value.request.mode!=='ai'&&value.completedTicks>previous.completedTicks)
            workTransition(previous.degrees,value.degrees);
        return {positions:observed,shared:!!canonical};
    }
    function updateShared(){
        if(typeof sharedSnapshot!=='function'||!sample||!snapshot)return null;
        const next=projectSceneSample(model(),sample,time(),{sharedSnapshot:sharedSnapshot(),sharedCommit:false});
        const nextObserved=observeScenePhases(next);snapshot.positions.set(next.positions);snapshot.references.set(next.references);
        snapshot={...next,positions:snapshot.positions,references:snapshot.references};observed=nextObserved;
        points.geometry.attributes.position.needsUpdate=true;markers.geometry.attributes.position.needsUpdate=true;
        points.geometry.computeBoundingSphere();markers.geometry.computeBoundingSphere();
        const out=edges.geometry.attributes.position.array;
        if(edgePairs.length){edgePairs.forEach(([a,b],k)=>{out.set(snapshot.positions.subarray(a*3,a*3+3),k*6);out.set(snapshot.positions.subarray(b*3,b*3+3),k*6+3);});edges.geometry.attributes.position.needsUpdate=true;}
        else if(sample.request.mode.startsWith('field')){
            const r=sample.request,n=r.nodeCount/r.groupCount;
            for(let c=0;c<r.groupCount;c++){
                let x=0,y=0;for(let j=0;j<n;j++){const i=c*n+j;x+=observed[i*3]/n;y+=observed[i*3+1]/n;}
                const f=c*9;for(let a=0;a<3;a++){out[c*6+a]=next.pose.centers[c*3+a];out[c*6+3+a]=out[c*6+a]+1.2*(next.pose.frames[f+a]*x+next.pose.frames[f+3+a]*y);}
            }
            edges.geometry.attributes.position.needsUpdate=true;
        }
        selection.position.fromArray(snapshot.positions,selected*3);return snapshot;
    }
    function readCodes(request=sample?.request){
        if(typeof sharedSnapshot!=='function')return sample?.degrees?.slice()||null;
        if(!request)throw Error('DYNAMIC_SHARED_REQUEST_REQUIRED');
        const count=request.nodeCount*request.caseCount,value={request,positions:new Float32Array(count*3)};
        const next=projectSceneSample(model(),value,time(),{sharedSnapshot:sharedSnapshot(),sharedCommit:false}),directions=observeScenePhases(next);
        const lut=rotorLut(request.scale),degrees=new Uint32Array(count);
        for(let i=0;i<count;i++){
            let best=-Infinity,angle=0;for(let candidate=0;candidate<360;candidate++){
                const norm=Math.hypot(lut.x[candidate],lut.y[candidate]),score=(directions[i*3]*lut.x[candidate]+directions[i*3+1]*lut.y[candidate])/norm;
                if(score>best){best=score;angle=candidate;}
            }degrees[i]=angle;
        }
        return degrees;
    }
    function inspect(index=selected){
        if(!snapshot||!Number.isInteger(index)||index<0||index>=snapshot.count)throw Error('DYNAMIC_SELECTION_INVALID');
        const x=observed[index*3],y=observed[index*3+1],r=sample.request;
        return {index,pointId:snapshot.pointIds?.[index]??null,cloud:snapshot.clouds[index],position:Array.from(snapshot.positions.subarray(index*3,index*3+3)),
            angleDegrees:(Math.atan2(y,x)*180/Math.PI+360)%360,pinned:!!r.pinned[index%r.nodeCount],
            links:r.mode==='logic'?r.links.slice((index%r.nodeCount)*3,(index%r.nodeCount)*3+3):null,
            completedTicks:sample.completedTicks};
    }
    function select(index){const result=inspect(index);selected=index;showSelection();return result;}
    function bytes(){let sum=0;for(const m of [points,edges,markers,selection,workPoints])if(m){for(const a of Object.values(m.geometry.attributes))sum+=a.array.byteLength;if(m.geometry.index)sum+=m.geometry.index.array.byteLength;}return sum;}
    return {present,setVisible,select,inspect,updateShared,readCodes,
        worldState:()=>snapshot?{positions:snapshot.positions.slice(),pointIds:snapshot.pointIds?.slice()||null,role:'dynamics'}:null,
        mesh:()=>points,renderBytes:bytes,
        workTransition,setWorking,hasWorkMotion,advanceWorkMotion,cancelWorkMotion,
        setWorkMotionEnabled(value){motion.setEnabled(!!value);if(!value&&workPoints)workPoints.visible=false;},
        workMotionStatus:()=>{const info=motion.status();return {...info,frames:motionFrames,cpuMs:motionCpuMs,
            source:info.sourceKind,
            markerBufferBytes:workGeometry?.attributes.position.array.byteLength||0,
            lookupBytes:workLut?workLut.x.byteLength+workLut.y.byteLength:0};},
        observeWorkMotion:()=>({visible:!!workPoints?.visible,
            positions:workGeometry?Array.from(workGeometry.attributes.position.array.subarray(0,workGeometry.drawRange.count*3)):[]}),
        observe:()=>snapshot?observeScenePhases(snapshot):null,
        status:()=>({visible,shared:typeof sharedSnapshot==='function',pointCount:snapshot?.count||0,completedTicks:sample?.completedTicks||0,
            sharedLayoutBytes:committedLayout?committedLayout.pointIds.byteLength+committedLayout.radii.byteLength+committedLayout.heights.byteLength:0,
            observerBytes:(observed?.byteLength||0)+(snapshot?.clouds.byteLength||0)+(snapshot?.radii.byteLength||0)+(snapshot?.heights.byteLength||0)+(snapshot?.pointIds?.byteLength||0),
            mode:sample?.request.mode||null,renderBytes:bytes(),selected:snapshot?inspect():null,
            worldCoordinates:snapshot?Array.from(snapshot.positions.subarray(selected*3,selected*3+3)):null}),
        dispose(){cancelWorkMotion();disposeMeshes();release(workPoints);workPoints=workGeometry=null;workLut=null;workScale=null;sample=snapshot=observed=null;committedLayout=null;committedLayoutRevision=null;},
        retheme(){if(workPoints)workPoints.material.color.set(theme().orange);if(sample)present(sample);}};
}
