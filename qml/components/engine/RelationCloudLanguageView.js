/* Language nodes use exactly the positions consumed by the learned pair
 * function. A separate local marker encodes each hidden activation. Camera
 * rotation never changes network geometry or claims another training step. */
import {captureOperands} from './RelationCloudLanguageScene.js';

const need=(ok,code)=>{if(!ok)throw new Error(code);};
const SCALE=.12,EDGE_LIMIT=64;
function finite(values,length,code){
    need(values instanceof Float32Array&&values.length===length,code);
    for(const value of values)need(Number.isFinite(value),code);
}
export function encodeLanguageState(positions,activations,out=null){
    finite(positions,activations.length*3,'LANGUAGE_VIEW_POSITIONS_INVALID');
    finite(activations,positions.length/3,'LANGUAGE_VIEW_ACTIVATIONS_INVALID');
    const result=out||new Float32Array(positions.length);finite(result,positions.length,'LANGUAGE_VIEW_OUTPUT_INVALID');
    need(result.buffer!==positions.buffer,'LANGUAGE_VIEW_ALIAS_INVALID');
    for(let i=0;i<activations.length;i++){
        need(Math.abs(activations[i])<=1.00001,'LANGUAGE_VIEW_ACTIVATIONS_INVALID');
        result[i*3]=positions[i*3];result[i*3+1]=positions[i*3+1]+SCALE*(activations[i]+1);result[i*3+2]=positions[i*3+2];
    }
    return result;
}
export function observeLanguageState(positions,markers,out=null){
    finite(positions,markers.length,'LANGUAGE_VIEW_POSITIONS_INVALID');
    finite(markers,positions.length,'LANGUAGE_VIEW_MARKERS_INVALID');
    need(positions.length%3===0,'LANGUAGE_VIEW_SHAPE_INVALID');
    const result=out||new Float32Array(positions.length/3);finite(result,positions.length/3,'LANGUAGE_VIEW_OUTPUT_INVALID');
    need(result.buffer!==positions.buffer&&result.buffer!==markers.buffer,'LANGUAGE_VIEW_ALIAS_INVALID');
    for(let i=0;i<result.length;i++){
        need(Math.abs(markers[i*3]-positions[i*3])<1e-5&&Math.abs(markers[i*3+2]-positions[i*3+2])<1e-5,'LANGUAGE_VIEW_REFERENCE_MISMATCH');
        result[i]=(markers[i*3+1]-positions[i*3+1])/SCALE-1;
        need(Math.abs(result[i])<=1.0001,'LANGUAGE_VIEW_READOUT_INVALID');
    }
    return result;
}
export function createLanguageView({THREE,group,theme,onSelection=()=>{},sharedSnapshot=null}){
    need(THREE&&group&&typeof theme==='function','LANGUAGE_VIEW_CONFIG_INVALID');
    let visible=false,hidden=0,context=0,vocabulary=0,selected=0,edgeCount=0,radius=2;
    let nodes=null,states=null,inputs=null,outputs=null,edges=null,velocities=null,readout=null;
    let shared=null,sharedModel=null,sharedSample=null,capturedPositions=null,markerBasis=null,activationValues=null,displayTime=0;
    const edgeSigns=new Int8Array(EDGE_LIMIT);
    const objects=()=>[nodes,states,inputs,outputs,edges,velocities].filter(Boolean);
    function release(){for(const mesh of objects()){group.remove(mesh);mesh.geometry.dispose();mesh.material.dispose();}
        nodes=states=inputs=outputs=edges=velocities=null;}
    function points(count,size,color,colored=false){
        const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.BufferAttribute(new Float32Array(count*3),3).setUsage(THREE.DynamicDrawUsage));
        if(colored)geometry.setAttribute('color',new THREE.BufferAttribute(new Float32Array(count*3),3));
        const mesh=new THREE.Points(geometry,new THREE.PointsMaterial({size,sizeAttenuation:false,color,vertexColors:colored}));
        mesh.frustumCulled=false;group.add(mesh);return mesh;
    }
    function lines(count,colored=false){
        const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.BufferAttribute(new Float32Array(count*6),3).setUsage(THREE.DynamicDrawUsage));
        if(colored)geometry.setAttribute('color',new THREE.BufferAttribute(new Float32Array(count*6),3));
        const mesh=new THREE.LineSegments(geometry,new THREE.LineBasicMaterial({color:colored?'#ffffff':theme().dim,vertexColors:colored,transparent:true,opacity:colored?.35:.3}));
        mesh.frustumCulled=false;group.add(mesh);return mesh;
    }
    function allocate(h,k,v){
        release();hidden=h;context=k;vocabulary=v;selected=Math.min(selected,h-1);const t=theme();
        nodes=points(h,4,t.dim);states=points(h,7,'#ffffff',true);inputs=points(k,7,t.accent);outputs=points(v,5,t.warning);
        edges=lines(EDGE_LIMIT,true);velocities=lines(h);readout=new Float32Array(h);markerBasis=null;setVisible(visible);
    }
    function array(mesh,name='position'){return mesh.geometry.attributes[name].array;}
    function dirty(mesh,name='position'){mesh.geometry.attributes[name].needsUpdate=true;}
    function observe(){if(!nodes)return null;
        if(shared){const base=array(nodes),markers=array(states);
            for(let i=0;i<hidden;i++){
                let offset=0;for(let a=0;a<3;a++)offset+=(markers[i*3+a]-base[i*3+a])*markerBasis[i*3+a];
                for(let a=0;a<3;a++)need(Math.abs(markers[i*3+a]-base[i*3+a]-offset*markerBasis[i*3+a])<1e-5,'LANGUAGE_VIEW_REFERENCE_MISMATCH');
                readout[i]=offset/SCALE-1;need(Number.isFinite(readout[i])&&Math.abs(readout[i])<=1.0001,'LANGUAGE_VIEW_READOUT_INVALID');
            }
            return {positions:capturedPositions,activations:readout,worldPositions:base,pointIds:shared.hiddenIds,captureTime:shared.time,currentTime:displayTime};
        }
        observeLanguageState(array(nodes),array(states),readout);return {positions:array(nodes),activations:readout};}
    function updateShared(){
        if(!shared||!sharedModel||!nodes)return false;
        const world=sharedSnapshot();need(world&&world.positions instanceof Float32Array&&world.positions.length===sharedModel.scene.geometry.count*3,'LANGUAGE_VIEW_SHARED_POSITIONS_INVALID');
        need(world.pose?.frames instanceof Float32Array&&world.pose.frames.length===sharedModel.scene.geometry.clouds*9,'LANGUAGE_VIEW_SHARED_FRAMES_INVALID');
        const base=array(nodes),markers=array(states),input=array(inputs),output=array(outputs),pointCount=sharedModel.scene.geometry.pointsPerCloud;
        const put=(target,at,id)=>{for(let a=0;a<3;a++){const value=world.positions[id*3+a];need(Number.isFinite(value),'LANGUAGE_VIEW_SHARED_POSITIONS_INVALID');target[at*3+a]=value;}};
        for(let i=0;i<hidden;i++){
            const id=shared.hiddenIds[i],cloud=Math.floor(id/pointCount),frame=cloud*9;put(base,i,id);
            for(let a=0;a<3;a++){
                markerBasis[i*3+a]=world.pose.frames[frame+3+a];
                markers[i*3+a]=base[i*3+a]+markerBasis[i*3+a]*SCALE*(activationValues[i]+1);
            }
        }
        for(let slot=0;slot<context;slot++)put(input,slot,shared.inputIds[slot*vocabulary+sharedSample.tokenIndices[slot]]);
        for(let token=0;token<vocabulary;token++)put(output,token,shared.outputIds[token]);
        const links=array(edges);sharedSample.edges.forEach((edge,i)=>{
            const from=edge.kind==='input'?shared.inputIds[edge.source*vocabulary+sharedSample.tokenIndices[edge.source]]:shared.hiddenIds[edge.source];
            const to=edge.kind==='input'?shared.hiddenIds[edge.target]:shared.outputIds[edge.target];
            put(links,i*2,from);put(links,i*2+1,to);
        });
        radius=1;for(let at=0;at<world.positions.length;at+=3)radius=Math.max(radius,Math.hypot(world.positions[at],world.positions[at+1],world.positions[at+2])+.3);
        displayTime=Number.isFinite(world.time)?world.time:shared.time;
        for(const mesh of [nodes,states,inputs,outputs,edges])dirty(mesh);return true;
    }
    function paint(){
        if(!nodes)return;const t=theme(),color=new THREE.Color(),values=observe().activations,data=array(states,'color'),links=array(edges,'color');
        for(let i=0;i<hidden;i++)color.set(i===selected?t.warning:(values[i]>=0?t.positive:t.negative)).toArray(data,i*3);
        for(let i=0;i<edgeCount;i++){color.set(edgeSigns[i]>=0?t.positive:t.negative).toArray(links,i*6);color.toArray(links,i*6+3);}
        dirty(states,'color');dirty(edges,'color');
    }
    function present(model,sample){
        const h=model.hidden,k=model.context,v=model.vocab.length;
        need(Number.isInteger(h)&&h>=4&&h<=1024&&Number.isInteger(k)&&k>=1&&k<=8&&v>=2&&v<=64,'LANGUAGE_VIEW_SHAPE_INVALID');
        finite(model.positions,h*3,'LANGUAGE_VIEW_POSITIONS_INVALID');finite(model.velocities,h*3,'LANGUAGE_VIEW_VELOCITIES_INVALID');
        finite(sample.positions,h*3,'LANGUAGE_VIEW_POSITIONS_INVALID');finite(sample.activations,h,'LANGUAGE_VIEW_ACTIVATIONS_INVALID');
        for(const value of sample.activations)need(Math.abs(value)<=1.00001,'LANGUAGE_VIEW_ACTIVATIONS_INVALID');
        finite(sample.inputPositions,k*3,'LANGUAGE_VIEW_INPUT_POSITIONS_INVALID');finite(sample.outputPositions,v*3,'LANGUAGE_VIEW_OUTPUT_POSITIONS_INVALID');
        need(Array.isArray(sample.edges)&&sample.edges.length<=EDGE_LIMIT,'LANGUAGE_VIEW_EDGES_INVALID');
        for(let i=0;i<h*3;i++)need(sample.positions[i]===model.positions[i],'LANGUAGE_VIEW_MODEL_POSITION_MISMATCH');
        for(const edge of sample.edges){need(edge&&['input','output'].includes(edge.kind)&&Array.isArray(edge.from)&&edge.from.length===3&&Array.isArray(edge.to)&&edge.to.length===3&&Number.isFinite(edge.weight),'LANGUAGE_VIEW_EDGE_INVALID');
            for(const x of [...edge.from,...edge.to])need(Number.isFinite(x),'LANGUAGE_VIEW_EDGE_INVALID');}
        const bound=model.scene&&typeof sharedSnapshot==='function'?captureOperands(model.scene,model):null;
        if(bound){need(sample.tokenIndices instanceof Uint16Array&&sample.tokenIndices.length===k,'LANGUAGE_VIEW_TOKENS_INVALID');
            for(const token of sample.tokenIndices)need(token<v,'LANGUAGE_VIEW_TOKENS_INVALID');
            for(const edge of sample.edges)need(Number.isInteger(edge.source)&&edge.source>=0&&edge.source<(edge.kind==='input'?k:h)
                &&Number.isInteger(edge.target)&&edge.target>=0&&edge.target<(edge.kind==='input'?h:v),'LANGUAGE_VIEW_EDGE_INVALID');}
        if(!nodes||hidden!==h||context!==k||vocabulary!==v)allocate(h,k,v);
        // Retain role IDs, not another full world snapshot or unused banks.
        shared=bound?{hiddenIds:bound.hiddenIds,inputIds:bound.inputIds,outputIds:bound.outputIds,time:bound.time}:null;sharedModel=bound?model:null;sharedSample=bound?sample:null;
        if(bound){capturedPositions=sample.positions.slice();activationValues=sample.activations.slice();
            if(!markerBasis||markerBasis.length!==h*3)markerBasis=new Float32Array(h*3);
            edgeCount=sample.edges.length;sample.edges.forEach((edge,i)=>{edgeSigns[i]=edge.weight>=0?1:-1;});
            edges.geometry.setDrawRange(0,edgeCount*2);updateShared();setVisible(visible);paint();
            const observed=observe();for(let i=0;i<h;i++)need(Math.abs(observed.activations[i]-sample.activations[i])<1e-4,'LANGUAGE_VIEW_ACTIVATION_MISMATCH');return observed;
        }
        capturedPositions=activationValues=markerBasis=null;
        array(nodes).set(sample.positions);encodeLanguageState(array(nodes),sample.activations,array(states));
        array(inputs).set(sample.inputPositions);array(outputs).set(sample.outputPositions);
        const velocity=array(velocities);for(let i=0;i<h;i++)for(let axis=0;axis<3;axis++){
            velocity[i*6+axis]=model.positions[i*3+axis];velocity[i*6+3+axis]=model.positions[i*3+axis]+model.velocities[i*3+axis]*.35;
        }
        const linePositions=array(edges);edgeCount=sample.edges.length;
        sample.edges.forEach((edge,i)=>{linePositions.set(edge.from,i*6);linePositions.set(edge.to,i*6+3);
            edgeSigns[i]=edge.weight>=0?1:-1;});
        edges.geometry.setDrawRange(0,edgeCount*2);radius=1;
        for(const mesh of [nodes,states,inputs,outputs]){const data=array(mesh);for(let i=0;i<data.length;i+=3)radius=Math.max(radius,Math.hypot(data[i],data[i+1],data[i+2])+.3);}
        for(const mesh of objects())dirty(mesh);setVisible(visible);paint();
        const observed=observe();for(let i=0;i<h;i++)need(Math.abs(observed.activations[i]-sample.activations[i])<1e-4,'LANGUAGE_VIEW_ACTIVATION_MISMATCH');
        return observed;
    }
    function select(index){need(Number.isInteger(index)&&index>=0&&index<hidden,'LANGUAGE_VIEW_SELECTION_INVALID');selected=index;
        const observed=observe(),value={index,position:Array.from(observed.positions.subarray(index*3,index*3+3)),activation:observed.activations[index],
            ...(shared?{pointId:shared.hiddenIds[index],worldPosition:Array.from(observed.worldPositions.subarray(index*3,index*3+3))}:{})};
        paint();onSelection(value);return value;
    }
    function setVisible(value){visible=!!value;for(const mesh of objects())mesh.visible=visible;if(shared&&nodes){nodes.visible=false;velocities.visible=false;}return visible;}
    function renderBytes(){return objects().reduce((sum,mesh)=>sum+Object.values(mesh.geometry.attributes).reduce((s,a)=>s+a.array.byteLength,0),0);}
    function status(){return {visible,hidden,context,vocabulary,selected,edgeCount,edgeLimit:EDGE_LIMIT,radius,renderBytes:renderBytes(),observerBytes:(readout?.byteLength||0)+edgeSigns.byteLength+(shared?(capturedPositions.byteLength+markerBasis.byteLength+activationValues.byteLength+shared.hiddenIds.byteLength+shared.inputIds.byteLength+shared.outputIds.byteLength):0),geometryEpoch:0,
        shared:!!shared,captureTime:shared?.time??0,currentTime:displayTime};}
    function retheme(){if(!nodes)return;const t=theme();nodes.material.color.set(t.dim);inputs.material.color.set(t.accent);outputs.material.color.set(t.warning);velocities.material.color.set(t.dim);paint();}
    function dispose(){release();readout=null;shared=sharedModel=sharedSample=capturedPositions=markerBasis=activationValues=null;hidden=context=vocabulary=edgeCount=0;radius=2;}
    return {present,observe,select,setVisible,renderBytes,status,retheme,dispose,updateShared,mesh:()=>states};
}
