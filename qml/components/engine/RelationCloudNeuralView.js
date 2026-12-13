/* One observable layer of a learned ternary geometric network. Every displayed
 * neuron/factor code is a world position relative to its own carrier references.
 * Reading those positions never consults the retained model or expected code. */
import {observeGeometry} from './RelationCloudGeometry.js';
import {MAX_SCENE_TIME} from './RelationCloudMath.js';
import {validateModel,readDirections,projectAngles} from './RelationCloudNeural.js';
import {projectSceneSample} from './RelationCloudDynamicsView.js';

const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const integer=(v,a,b,code)=>{need(Number.isInteger(v)&&v>=a&&v<=b,code);return v;};
const GOLDEN=Math.PI*(3-Math.sqrt(5));
function commonDivisor(a,b){while(b){const next=a%b;a=b;b=next;}return a;}
function hasLearnedFactor(model,index){
    for(let row=0;row<model.factorCount;row++)if(model.factors[row*model.neurons+index]!==90)return true;
    return false;
}
function finiteArray(values,length,code){
    need(values instanceof Float32Array&&values.length===length,code);
    for(let i=0;i<length;i++)need(Number.isFinite(values[i]),code);
}
export function createNeuralLayout(count,cloudCount){
    integer(count,1,2048,'NEURAL_VIEW_COUNT_INVALID');integer(cloudCount,1,16,'NEURAL_VIEW_CLOUD_COUNT_INVALID');
    const layout={count,cloudCount,clouds:new Uint16Array(count),local:new Uint16Array(count),
        radii:new Float32Array(count),heights:new Float32Array(count),cos:new Float64Array(count),sin:new Float64Array(count)};
    for(let i=0;i<count;i++){
        const cloud=i%cloudCount,local=Math.floor(i/cloudCount),perCloud=Math.floor((count-1-cloud)/cloudCount)+1;
        const sphere=.3+.68*Math.cbrt((local+.5)/perCloud);
        const latitude=(2*((((local+.5)*.6180339887498949+cloud*.137)%1))-1)*.92;
        layout.clouds[i]=cloud;layout.local[i]=local;
        layout.radii[i]=sphere*Math.sqrt(1-latitude*latitude);layout.heights[i]=sphere*latitude;
        const phase=local*GOLDEN+cloud*.173;layout.cos[i]=Math.cos(phase);layout.sin[i]=Math.sin(phase);
    }
    return layout;
}
function emptySnapshot(count){return {count,positions:new Float32Array(count*3),references:new Float32Array(count*9)};}
export function projectNeuralGeometry(carrier,codes,layout,out=null){
    const n=integer(layout?.count,1,2048,'NEURAL_VIEW_LAYOUT_INVALID'),k=layout.cloudCount;
    integer(k,1,16,'NEURAL_VIEW_CLOUD_COUNT_INVALID');
    need(carrier&&carrier.clouds===k,'NEURAL_VIEW_CARRIER_INVALID');
    const perCloud=integer(carrier.pointsPerCloud,1,2048,'NEURAL_VIEW_CARRIER_INVALID');
    finiteArray(carrier.positions,k*perCloud*3,'NEURAL_VIEW_CARRIER_INVALID');
    finiteArray(carrier.pose?.centers,k*3,'NEURAL_VIEW_CARRIER_INVALID');
    finiteArray(carrier.pose?.frames,k*9,'NEURAL_VIEW_CARRIER_INVALID');
    need(codes instanceof Uint8Array&&codes.length===n,'NEURAL_VIEW_CODES_INVALID');
    const result=out||emptySnapshot(n);
    need(result.count===n,'NEURAL_VIEW_SNAPSHOT_INVALID');
    finiteArray(result.positions,n*3,'NEURAL_VIEW_SNAPSHOT_INVALID');finiteArray(result.references,n*9,'NEURAL_VIEW_SNAPSHOT_INVALID');
    need(result.positions.buffer!==result.references.buffer
        &&![carrier.positions.buffer,carrier.pose.centers.buffer,carrier.pose.frames.buffer].includes(result.positions.buffer)
        &&![carrier.positions.buffer,carrier.pose.centers.buffer,carrier.pose.frames.buffer].includes(result.references.buffer),'NEURAL_VIEW_ALIAS_INVALID');
    const p=carrier.positions,C=carrier.pose.centers,F=carrier.pose.frames,refs=result.references,world=result.positions;
    for(let i=0;i<n;i++){
        const code=codes[i];need(code===0||code===90||code===180,'NEURAL_VIEW_CODES_INVALID');
        const c=layout.clouds[i],j=c*perCloud+layout.local[i]%perCloud,a=j*3,f=c*9,b=c*3,at=i*3,r=i*9;
        let ux=p[a]-C[b],uy=p[a+1]-C[b+1],uz=p[a+2]-C[b+2],length=Math.hypot(ux,uy,uz);
        if(length<1e-8){ux=F[f];uy=F[f+1];uz=F[f+2];length=Math.hypot(ux,uy,uz);}
        need(length>1e-8,'NEURAL_VIEW_CARRIER_FRAME_INVALID');ux/=length;uy/=length;uz/=length;
        let nx=F[f+6],ny=F[f+7],nz=F[f+8];
        let vx=ny*uz-nz*uy,vy=nz*ux-nx*uz,vz=nx*uy-ny*ux;length=Math.hypot(vx,vy,vz);
        if(length<1e-4){
            const col=Math.abs(F[f]*ux+F[f+1]*uy+F[f+2]*uz)<.9?0:3;
            nx=F[f+col];ny=F[f+col+1];nz=F[f+col+2];
            vx=ny*uz-nz*uy;vy=nz*ux-nx*uz;vz=nx*uy-ny*ux;length=Math.hypot(vx,vy,vz);
        }
        need(length>1e-8,'NEURAL_VIEW_CARRIER_FRAME_INVALID');vx/=length;vy/=length;vz/=length;
        nx=uy*vz-uz*vy;ny=uz*vx-ux*vz;nz=ux*vy-uy*vx;
        const cp=layout.cos[i],sp=layout.sin[i],radius=layout.radii[i],height=layout.heights[i];
        const ax=cp*ux+sp*vx,ay=cp*uy+sp*vy,az=cp*uz+sp*vz;
        const bx=-sp*ux+cp*vx,by=-sp*uy+cp*vy,bz=-sp*uz+cp*vz;
        refs[r]=C[b]+height*nx;refs[r+1]=C[b+1]+height*ny;refs[r+2]=C[b+2]+height*nz;
        refs[r+3]=refs[r]+radius*ax;refs[r+4]=refs[r+1]+radius*ay;refs[r+5]=refs[r+2]+radius*az;
        refs[r+6]=refs[r]+radius*bx;refs[r+7]=refs[r+1]+radius*by;refs[r+8]=refs[r+2]+radius*bz;
        // All codes are represented relative to the stored observable rays.
        // This also avoids using an unrounded origin in the inverse reader.
        for(let axis=0;axis<3;axis++)world[at+axis]=code===0?refs[r+3+axis]:code===90?refs[r+6+axis]:2*refs[r+axis]-refs[r+3+axis];
    }
    result.time=carrier.time;return result;
}
export function observeNeuralGeometry(snapshot,out=null){
    const n=integer(snapshot?.count,1,2048,'NEURAL_VIEW_SNAPSHOT_INVALID');
    finiteArray(snapshot.positions,n*3,'NEURAL_VIEW_GEOMETRY_INVALID');finiteArray(snapshot.references,n*9,'NEURAL_VIEW_GEOMETRY_INVALID');
    const result=out||new Float32Array(n*3);need(result instanceof Float32Array&&result.length===n*3,'NEURAL_VIEW_OBSERVER_INVALID');
    need(result.buffer!==snapshot.positions.buffer&&result.buffer!==snapshot.references.buffer,'NEURAL_VIEW_ALIAS_INVALID');
    const p=snapshot.positions,refs=snapshot.references;
    for(let i=0;i<n;i++){
        const r=i*9,a=i*3,ox=refs[r],oy=refs[r+1],oz=refs[r+2];
        let ux=refs[r+3]-ox,uy=refs[r+4]-oy,uz=refs[r+5]-oz;const radius=Math.hypot(ux,uy,uz);
        need(radius>1e-8,'NEURAL_VIEW_REFERENCE_INVALID');ux/=radius;uy/=radius;uz/=radius;
        let vx=refs[r+6]-ox,vy=refs[r+7]-oy,vz=refs[r+8]-oz;
        const d=vx*ux+vy*uy+vz*uz;vx-=d*ux;vy-=d*uy;vz-=d*uz;const length=Math.hypot(vx,vy,vz);
        need(length>1e-8,'NEURAL_VIEW_REFERENCE_INVALID');vx/=length;vy/=length;vz/=length;
        const dx=p[a]-ox,dy=p[a+1]-oy,dz=p[a+2]-oz;
        result[a]=(dx*ux+dy*uy+dz*uz)/radius;result[a+1]=(dx*vx+dy*vy+dz*vz)/radius;
        result[a+2]=(dx*(uy*vz-uz*vy)+dy*(uz*vx-ux*vz)+dz*(ux*vy-uy*vx))/radius;
    }
    return result;
}
export function projectSharedNeuralGeometry(canonical,codes,{commit=false,out=null}={}){
    need(codes instanceof Uint8Array&&codes.length>=1&&codes.length<=2048,'NEURAL_VIEW_CODES_INVALID');
    const n=codes.length,clouds=canonical?.clouds,perCloud=canonical?.pointsPerCloud;
    const request={mode:'ai',nodeCount:n,caseCount:1,groupCount:clouds,scale:360};
    const projected=projectSceneSample({clouds,pointsPerCloud:perCloud,count:clouds*perCloud},
        {request,positions:projectAngles(codes)},canonical.time??0,{sharedSnapshot:canonical,sharedCommit:commit});
    const result=out||emptySnapshot(n);need(result.count===n,'NEURAL_VIEW_SNAPSHOT_INVALID');
    finiteArray(result.positions,n*3,'NEURAL_VIEW_SNAPSHOT_INVALID');finiteArray(result.references,n*9,'NEURAL_VIEW_SNAPSHOT_INVALID');
    const C=projected.pose.centers,F=projected.pose.frames;
    // The local code basis is the actual shared cloud frame. It never follows
    // the point being decoded, which would turn every arbitrary angle into0.
    const refs=new Float32Array(n*9);
    for(let i=0;i<n;i++){
        const c=projected.clouds[i],b=c*3,f=c*9,r=i*9,radius=projected.radii[i],height=projected.heights[i];
        for(let a=0;a<3;a++){
            refs[r+a]=C[b+a]+height*F[f+6+a];
            refs[r+3+a]=refs[r+a]+radius*F[f+a];refs[r+6+a]=refs[r+a]+radius*F[f+3+a];
        }
    }
    result.positions.set(projected.positions);result.references.set(refs);result.pointIds=projected.pointIds;result.time=canonical.time;
    return result;
}
const typedBytes=object=>object?Object.values(object).reduce((sum,v)=>sum+(ArrayBuffer.isView(v)?v.byteLength:0),0):0;
export function createNeuralView({THREE,group,geometry,theme,onSelection=()=>{},sharedSnapshot=null,publishShared=null}){
    need(THREE&&group&&typeof geometry==='function'&&typeof theme==='function','NEURAL_VIEW_CONFIG_INVALID');
    let model=null,layout=null,snapshot=null,scratch=null,directions=null,carrier=null;
    let points=null,edges=null,markers=null,visible=false,layer=-1,selected=0,lastTime=0,edgeCount=0;
    const targets=new Uint16Array(64),weights=new Int16Array(64);
    function release(mesh){if(mesh){group.remove(mesh);mesh.geometry.dispose();mesh.material.dispose();}}
    function dropMeshes(){release(points);release(edges);release(markers);points=edges=markers=null;}
    function makeMeshes(){
        dropMeshes();const g=new THREE.BufferGeometry();
        g.setAttribute('position',new THREE.BufferAttribute(snapshot.positions,3).setUsage(THREE.DynamicDrawUsage));
        g.setAttribute('color',new THREE.BufferAttribute(new Float32Array(model.neurons*3),3));
        points=new THREE.Points(g,new THREE.PointsMaterial({size:4.5,sizeAttenuation:false,vertexColors:true}));points.frustumCulled=false;group.add(points);
        const e=new THREE.BufferGeometry();e.setAttribute('position',new THREE.BufferAttribute(new Float32Array(64*6),3).setUsage(THREE.DynamicDrawUsage));
        e.setAttribute('color',new THREE.BufferAttribute(new Float32Array(64*6),3));e.setDrawRange(0,0);
        edges=new THREE.LineSegments(e,new THREE.LineBasicMaterial({vertexColors:true,transparent:true,opacity:.35}));edges.frustumCulled=false;group.add(edges);
        const m=new THREE.BufferGeometry();m.setAttribute('position',new THREE.BufferAttribute(new Float32Array(12),3).setUsage(THREE.DynamicDrawUsage));
        markers=new THREE.Points(m,new THREE.PointsMaterial({size:7,sizeAttenuation:false,color:theme().warning}));markers.frustumCulled=false;group.add(markers);
        setVisible(visible);
    }
    function codes(){return layer<0?model.states:model.factors.subarray(layer*model.neurons,(layer+1)*model.neurons);}
    function paint(){
        const color=new THREE.Color(),t=theme(),data=points.geometry.attributes.color.array,values=codes();
        for(let i=0;i<model.neurons;i++){
            color.set(t.clouds?.[layout.clouds[i]%(t.clouds?.length||1)]||t.accent||'#87afd7').toArray(data,i*3);
            const brightness=values[i]===90?.4:values[i]===0?.75:1;
            for(let a=0;a<3;a++)data[i*3+a]*=brightness;
        }
        points.geometry.attributes.color.needsUpdate=true;markers.material.color.set(t.warning);
    }
    function rebuildEdges(){
        edgeCount=0;const color=new THREE.Color(),t=theme(),colors=edges.geometry.attributes.color.array;
        if(layer<0&&model.factorCount&&hasLearnedFactor(model,selected)){
            // A coprime golden-ratio stride visits every candidate once. A
            // fixed 64-bin midpoint sample aliases sparse factors at N=2048:
            // every midpoint then lands on an intentionally zero weight slot.
            let stride=Math.max(1,Math.floor(model.neurons*.6180339887498949));
            while(commonDivisor(stride,model.neurons)!==1)stride++;
            const start=(selected+Math.floor(model.neurons*.3819660112501051))%model.neurons;
            for(let k=0;k<model.neurons&&edgeCount<64;k++){
                const j=(start+k*stride)%model.neurons;if(j===selected)continue;
                // present() validated and privately copied the model. Derive
                // this actual off-diagonal A^T A entry in O(P), without
                // revalidating all N*P angles for every sampled candidate.
                let weight=0;for(let row=0;row<model.factorCount;row++){
                    const base=row*model.neurons;
                    weight+=(model.factors[base+selected]/90-1)*(model.factors[base+j]/90-1);
                }
                if(weight===0)continue;
                targets[edgeCount]=j;weights[edgeCount]=weight;
                color.set(weight>0?t.positive||'#87af87':t.negative||'#d78787').toArray(colors,edgeCount*6);
                color.toArray(colors,edgeCount*6+3);edgeCount++;
            }
        }
        edges.geometry.setDrawRange(0,edgeCount*2);edges.geometry.attributes.color.needsUpdate=true;
    }
    function auxiliary(){
        const positions=snapshot.positions,edgePositions=edges.geometry.attributes.position.array;
        for(let k=0;k<edgeCount;k++){
            for(let axis=0;axis<3;axis++){
                edgePositions[k*6+axis]=positions[selected*3+axis];
                edgePositions[k*6+3+axis]=positions[targets[k]*3+axis];
            }
        }
        edges.geometry.attributes.position.needsUpdate=true;
        const marker=markers.geometry.attributes.position.array,r=selected*9;
        for(let axis=0;axis<9;axis++)marker[axis]=snapshot.references[r+axis];
        for(let axis=0;axis<3;axis++)marker[9+axis]=positions[selected*3+axis];
        markers.geometry.attributes.position.needsUpdate=true;
    }
    function present(value,{layer:nextLayer=-1,time=lastTime,sharedCommit=false}={}){
        validateModel(value);integer(nextLayer,-1,value.factorCount-1,'NEURAL_VIEW_LAYER_INVALID');
        need(Number.isFinite(time)&&time>=0&&time<=MAX_SCENE_TIME,'NEURAL_VIEW_TIME_INVALID');
        const copy={schema:value.schema,neurons:value.neurons,factorCount:value.factorCount,factors:value.factors.slice(),states:value.states.slice()};
        const source=geometry(),nextLayout=layout?.count===copy.neurons&&layout.cloudCount===source.clouds?layout:createNeuralLayout(copy.neurons,source.clouds);
        const canonical=typeof sharedSnapshot==='function'?sharedSnapshot():null;
        const nextCarrier=canonical||observeGeometry(source,time,carrier&&carrier.clouds===source.clouds&&carrier.pointsPerCloud===source.pointsPerCloud?carrier:null);
        const candidate=scratch?.count===copy.neurons?scratch:emptySnapshot(copy.neurons);
        const values=nextLayer<0?copy.states:copy.factors.subarray(nextLayer*copy.neurons,(nextLayer+1)*copy.neurons);
        if(canonical)projectSharedNeuralGeometry(canonical,values,{commit:sharedCommit,out:candidate});
        else projectNeuralGeometry(nextCarrier,values,nextLayout,candidate);
        const observation=observeNeuralGeometry(candidate);
        if(!canonical||sharedCommit){const read=readDirections(observation);
            for(let i=0;i<read.length;i++)need(read[i]===values[i],'NEURAL_VIEW_READBACK_MISMATCH');}
        if(canonical&&sharedCommit){need(typeof publishShared==='function','NEURAL_SHARED_PUBLISH_UNAVAILABLE');
            const result=publishShared({positions:candidate.positions,pointIds:candidate.pointIds,role:'neural'});
            need(!result?.then,'NEURAL_SHARED_PUBLISH_MUST_BE_SYNCHRONOUS');}
        const resize=!snapshot||snapshot.count!==copy.neurons,firstLearning=(!model||model.factorCount===0)&&copy.factorCount>0;
        let nextSelected=Math.min(selected,copy.neurons-1);
        if(firstLearning&&!hasLearnedFactor(copy,nextSelected)){
            nextSelected=0;for(let i=0;i<copy.neurons;i++)if(hasLearnedFactor(copy,i)){nextSelected=i;break;}
        }
        model=copy;layout=nextLayout;carrier=nextCarrier;layer=nextLayer;selected=nextSelected;lastTime=time;
        if(resize){snapshot=emptySnapshot(copy.neurons);directions=new Float32Array(copy.neurons*3);}
        snapshot.positions.set(candidate.positions);snapshot.references.set(candidate.references);snapshot.time=time;snapshot.pointIds=candidate.pointIds?.slice()||null;scratch=candidate;
        if(resize||!points)makeMeshes();paint();rebuildEdges();auxiliary();points.geometry.attributes.position.needsUpdate=true;
        directions.set(observation);return {directions,shared:!!canonical};
    }
    function update(time){
        if(!model)return null;need(Number.isFinite(time)&&time>=0&&time<=MAX_SCENE_TIME,'NEURAL_VIEW_TIME_INVALID');
        if(typeof sharedSnapshot==='function')return updateShared();
        const source=geometry();
        if(source.clouds!==layout.cloudCount){layout=createNeuralLayout(model.neurons,source.clouds);paint();}
        carrier=observeGeometry(source,time,carrier&&carrier.clouds===source.clouds&&carrier.pointsPerCloud===source.pointsPerCloud?carrier:null);
        projectNeuralGeometry(carrier,codes(),layout,snapshot);lastTime=time;auxiliary();points.geometry.attributes.position.needsUpdate=true;return snapshot;
    }
    function updateShared(){
        if(typeof sharedSnapshot!=='function'||!model||!snapshot)return null;
        const canonical=sharedSnapshot();
        if(model.neurons>canonical.clouds*canonical.pointsPerCloud){setVisible(false);return null;}
        if(layout.cloudCount!==canonical.clouds){layout=createNeuralLayout(model.neurons,canonical.clouds);paint();}
        projectSharedNeuralGeometry(canonical,codes(),{out:snapshot});
        carrier=canonical;lastTime=canonical.time;auxiliary();points.geometry.attributes.position.needsUpdate=true;points.geometry.computeBoundingSphere?.();return snapshot;
    }
    function readCodes(){if(typeof sharedSnapshot==='function')need(updateShared(),'NEURAL_SHARED_CAPACITY_EXCEEDED');need(snapshot,'NEURAL_VIEW_NO_MODEL');return readDirections(observe());}
    function observe(){return snapshot?observeNeuralGeometry(snapshot,directions):null;}
    function setVisible(value){
        const canonical=value&&model&&typeof sharedSnapshot==='function'?sharedSnapshot():null;
        visible=!!value&&(!canonical||model.neurons<=canonical.clouds*canonical.pointsPerCloud);
        for(const m of [points,edges,markers])if(m)m.visible=visible;return visible;
    }
    function setLayer(value,time=lastTime){need(model,'NEURAL_VIEW_NO_MODEL');return present(model,{layer:value,time});}
    function inspect(index=selected){
        need(model&&snapshot,'NEURAL_VIEW_NO_MODEL');integer(index,0,model.neurons-1,'NEURAL_VIEW_SELECTION_INVALID');
        const result=observe();let code=null;
        try{code=readDirections(result.subarray(index*3,index*3+3))[0];}catch(error){if(!snapshot.pointIds)throw error;}
        const angle=code??((Math.atan2(result[index*3+1],result[index*3])*180/Math.PI+360)%360);
        return {index,pointId:snapshot.pointIds?.[index]??null,cloud:layout.clouds[index],layer,angle,value:code===null?null:code/90-1,settled:code!==null,time:lastTime,
            position:Array.from(snapshot.positions.subarray(index*3,index*3+3)),references:Array.from(snapshot.references.subarray(index*9,index*9+9))};
    }
    function select(index){const result=inspect(index);selected=index;rebuildEdges();auxiliary();onSelection(result);return result;}
    function renderBytes(){let sum=0;for(const m of [points,edges,markers])if(m)for(const a of Object.values(m.geometry.attributes))sum+=a.array.byteLength;return sum;}
    function status(){return {visible,shared:typeof sharedSnapshot==='function',pointCount:model?.neurons||0,factorCount:model?.factorCount||0,
        modelAngleCount:model?model.neurons*(model.factorCount+1):0,layer,selected,time:lastTime,
        edgeCount,edgeLimit:64,renderBytes:renderBytes(),observerBytes:(snapshot?.references.byteLength||0)+(snapshot?.pointIds?.byteLength||0)+(directions?.byteLength||0)+typedBytes(layout)+typedBytes(scratch)+targets.byteLength+weights.byteLength,
        scratchBytes:typedBytes(scratch),
        carrierBytes:carrier&&typeof sharedSnapshot!=='function'?typedBytes(carrier)+typedBytes(carrier.pose):0,
        sharedCarrierBytes:carrier&&typeof sharedSnapshot==='function'?typedBytes(carrier)+typedBytes(carrier.pose):0,
        modelBytes:model?model.states.byteLength+model.factors.byteLength:0};}
    function dispose(){dropMeshes();model=layout=snapshot=scratch=directions=carrier=null;edgeCount=0;layer=-1;selected=0;lastTime=0;}
    function retheme(){if(model&&points){paint();rebuildEdges();auxiliary();}}
    return {present,update,updateShared,readCodes,setVisible,setLayer,select,observe,status,renderBytes,dispose,retheme,
        worldState:()=>snapshot?{positions:snapshot.positions.slice(),pointIds:snapshot.pointIds?.slice()||null,role:'neural'}:null,
        mesh:()=>points,pose:()=>carrier?.pose||null};
}
