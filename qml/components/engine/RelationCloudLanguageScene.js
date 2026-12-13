/* Language operands observed from the shared cloud installation. The slot
 * banks are stable across hidden-width growth, and every role owns a distinct
 * canonical point ID. A scene is an owned epoch/time snapshot, never a cache
 * over mutable caller arrays. No language-core import is used here. */
import {GEOMETRY_SCHEMA,OBSERVATION_INTERVAL,observeGeometry,storageBytes} from './RelationCloudGeometry.js';
import {MAX_SCENE_TIME} from './RelationCloudMath.js';

export const SCENE_SCHEMA='gg.cloud-language.scene.v1';
export const BOUND_MODEL_SCHEMA='gg.cloud-language.model.v2';
export const GEOMETRY_ARRAY_FIELDS=Object.freeze(['localPositions','pointSpin','centers','frames','orientations','cloudSpin','cloudOrbit']);
export const POSITION_SCALE=16,VELOCITY_SCALE=128;
const MAX_HIDDEN=1024,MAX_CONTEXT=8,MAX_VOCAB=64,MAX_TIME=MAX_SCENE_TIME;
const NORMALIZED_TOLERANCE=1e-5;
const GEOMETRY_FIELDS=['schema','count','clouds','pointsPerCloud','phaseBits','centerCloud','epoch','normalizationScale',...GEOMETRY_ARRAY_FIELDS];
const MODEL_ARRAY_FIELDS=['input','hiddenBias','output','outputBias','generator','positions','velocities'];
const MODEL_FIELDS=['schema','vocab','context','hidden','seed','rng','steps',...MODEL_ARRAY_FIELDS];
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
function integer(value,lo,hi,code){need(Number.isInteger(value)&&value>=lo&&value<=hi,code);return value;}
function keys(value,fields,code){need(value&&typeof value==='object'&&!Array.isArray(value)
    &&Object.keys(value).sort().join('|')===[...fields].sort().join('|'),code);}

function checkScene(scene,observe){
    keys(scene,['schema','time','geometry',...(scene?.roles?['roles']:[])],'LANGUAGE_SCENE_FIELDS_INVALID');
    need(scene.schema===SCENE_SCHEMA,'LANGUAGE_SCENE_SCHEMA_INVALID');
    need(typeof scene.time==='number'&&Number.isFinite(scene.time)&&scene.time>=0&&scene.time<=MAX_TIME,'LANGUAGE_SCENE_TIME_INVALID');
    const g=scene.geometry;keys(g,GEOMETRY_FIELDS,'LANGUAGE_SCENE_GEOMETRY_FIELDS_INVALID');
    need(g.schema===GEOMETRY_SCHEMA,'LANGUAGE_SCENE_GEOMETRY_SCHEMA_INVALID');
    integer(g.phaseBits,2,12,'LANGUAGE_SCENE_PHASE_BITS_INVALID');
    need(g.epoch===0,'LANGUAGE_SCENE_EPOCH_INVALID');
    need(typeof g.normalizationScale==='number'&&Number.isFinite(g.normalizationScale)
        &&g.normalizationScale>0&&g.normalizationScale<=1,'LANGUAGE_SCENE_NORMALIZATION_INVALID');
    // SharedArrayBuffer would permit changes during validation/copying. The
    // installation and portable model formats use ordinary owned buffers.
    for(const field of GEOMETRY_ARRAY_FIELDS)need(g[field] instanceof Float32Array
        &&g[field].buffer instanceof ArrayBuffer,'LANGUAGE_SCENE_ARRAY_INVALID');
    // Reuse the canonical geometry validator: bounds, proper orthonormal
    // frames, fixed central cloud, array shape and buffer independence.
    const snapshot=observe?observeGeometry(g,scene.time):null;
    if(!observe)storageBytes(g);
    if(scene.roles){
        keys(scene.roles,['schema','baseVocab','hiddenBank'],'LANGUAGE_SCENE_ROLES_INVALID');
        need(scene.roles.schema==='gg.cloud-language.roles.v1','LANGUAGE_SCENE_ROLES_INVALID');
        integer(scene.roles.baseVocab,2,64,'LANGUAGE_SCENE_ROLES_INVALID');
        integer(scene.roles.hiddenBank,4,1024,'LANGUAGE_SCENE_ROLES_INVALID');
    }
    return snapshot;
}
export function validateScene(scene){checkScene(scene,false);return scene;}
// Fuse fresh scene admission and observation. No certificate or decoded state
// is retained: every call checks all geometry, including unused filler points.
export function observeScene(scene){return checkScene(scene,true);}

export function cloneScene(scene){
    validateScene(scene);const geometry={...scene.geometry};
    for(const field of GEOMETRY_ARRAY_FIELDS)geometry[field]=scene.geometry[field].slice();
    return {schema:SCENE_SCHEMA,time:scene.time,geometry,...(scene.roles?{roles:{...scene.roles}}:{})};
}
export function captureScene(state,time){return cloneScene({schema:SCENE_SCHEMA,time,geometry:state});}
export function sceneBytes(scene){validateScene(scene);return GEOMETRY_ARRAY_FIELDS.reduce((sum,key)=>sum+scene.geometry[key].byteLength,0);}

function roleShape(scene,{hidden,context,vocab}={}){
    integer(hidden,4,MAX_HIDDEN,'LANGUAGE_SCENE_HIDDEN_INVALID');
    integer(context,1,MAX_CONTEXT,'LANGUAGE_SCENE_CONTEXT_INVALID');
    const size=Array.isArray(vocab)?vocab.length:vocab;integer(size,2,MAX_VOCAB,'LANGUAGE_SCENE_VOCAB_INVALID');
    const base=scene.roles?.baseVocab??size;
    const capacity=scene.roles?.hiddenBank??Math.min(MAX_HIDDEN,scene.geometry.count-context*size-size);
    if(scene.roles)need(base<=size&&capacity===Math.min(MAX_HIDDEN,scene.geometry.count-(context+1)*base)
        &&capacity+(context+1)*size<=scene.geometry.count,'LANGUAGE_SCENE_ROLE_CAPACITY_EXCEEDED');
    need(capacity>=hidden,'LANGUAGE_SCENE_CAPACITY_EXCEEDED');return {hidden,context,vocabulary:size,capacity,base};
}
function pointId(scene,slot){
    const g=scene.geometry,cloud=slot%g.clouds,local=Math.floor(slot/g.clouds);
    need(local<g.pointsPerCloud,'LANGUAGE_SCENE_POINT_MAPPING_INVALID');return cloud*g.pointsPerCloud+local;
}
function normalizedVector(values,code){
    need(values.every(Number.isFinite)&&Math.hypot(...values)<=1+NORMALIZED_TOLERANCE,code);return values;
}
export function captureOperands(scene,options){
    validateScene(scene);const shape=roleShape(scene,options),g=scene.geometry;
    const worldSnapshot=observeGeometry(g,scene.time),next=observeGeometry(g,scene.time+OBSERVATION_INTERVAL);
    const center=g.centerCloud*3,origin=Array.from(worldSnapshot.pose.centers.subarray(center,center+3));
    const nextOrigin=Array.from(next.pose.centers.subarray(center,center+3));
    const hiddenPositions=new Float32Array(shape.hidden*3),hiddenVelocities=new Float32Array(shape.hidden*3);
    const hiddenIds=new Uint32Array(shape.hidden),inputIds=new Uint32Array(shape.context*shape.vocabulary),outputIds=new Uint32Array(shape.vocabulary);
    const input=[],output=[];
    function operand(slot){
        const id=pointId(scene,slot),at=id*3,p=[],v=[];
        for(let axis=0;axis<3;axis++){
            const relative=worldSnapshot.positions[at+axis]-origin[axis];
            const nextRelative=next.positions[at+axis]-nextOrigin[axis];
            p.push(Math.fround(relative/POSITION_SCALE));
            v.push(Math.fround((nextRelative-relative)/OBSERVATION_INTERVAL/VELOCITY_SCALE));
        }
        normalizedVector(p,'LANGUAGE_SCENE_POSITION_NORMALIZATION_INVALID');
        normalizedVector(v,'LANGUAGE_SCENE_VELOCITY_NORMALIZATION_INVALID');
        return {p,v,pointId:id};
    }
    for(let i=0;i<shape.hidden;i++){
        const value=operand(i);hiddenIds[i]=value.pointId;hiddenPositions.set(value.p,i*3);hiddenVelocities.set(value.v,i*3);
    }
    // Reserve the entire capacity, rather than only today's hidden width.
    // Growing hidden layers therefore never moves existing input/output roles.
    for(let slot=0;slot<shape.context;slot++)for(let token=0;token<shape.vocabulary;token++){
        const index=slot*shape.vocabulary+token;
        const role=token<shape.base?shape.capacity+slot*shape.base+token:
            shape.capacity+(shape.context+1)*shape.base+(token-shape.base)*(shape.context+1)+slot;
        const value=operand(role);inputIds[index]=value.pointId;input.push(value);
    }
    for(let token=0;token<shape.vocabulary;token++){
        const role=token<shape.base?shape.capacity+shape.context*shape.base+token:
            shape.capacity+(shape.context+1)*shape.base+(token-shape.base)*(shape.context+1)+shape.context;
        const value=operand(role);outputIds[token]=value.pointId;output.push(value);
    }
    return {hiddenPositions,hiddenVelocities,input,output,inputs:input,outputs:output,
        hiddenIds,inputIds,outputIds,worldSnapshot,origin,scale:POSITION_SCALE,velocityScale:VELOCITY_SCALE,
        capacity:shape.capacity,time:scene.time};
}

function validateSourceModel(model){
    const bound=model?.schema===BOUND_MODEL_SCHEMA;
    keys(model,bound?[...MODEL_FIELDS,'scene']:MODEL_FIELDS,'LANGUAGE_SCENE_MODEL_FIELDS_INVALID');
    need(bound||model.schema==='gg.cloud-language.model.v1','LANGUAGE_SCENE_MODEL_SCHEMA_INVALID');
    integer(model.hidden,4,MAX_HIDDEN,'LANGUAGE_SCENE_HIDDEN_INVALID');integer(model.context,1,MAX_CONTEXT,'LANGUAGE_SCENE_CONTEXT_INVALID');
    const vocab=model.vocab;need(Array.isArray(vocab)&&vocab.length>=2&&vocab.length<=MAX_VOCAB
        &&vocab[0]==='\ufffd'&&new Set(vocab).size===vocab.length,'LANGUAGE_SCENE_VOCAB_INVALID');
    for(const token of vocab)need(typeof token==='string'&&Array.from(token).length===1
        &&!(token.length===1&&token.charCodeAt(0)>=0xd800&&token.charCodeAt(0)<=0xdfff),'LANGUAGE_SCENE_VOCAB_INVALID');
    for(const counter of ['seed','rng','steps'])integer(model[counter],0,0xffffffff,'LANGUAGE_SCENE_MODEL_COUNTER_INVALID');
    const lengths={input:model.hidden*model.context*8,hiddenBias:model.hidden,output:vocab.length*model.hidden,
        outputBias:vocab.length,generator:8,positions:model.hidden*3,velocities:model.hidden*3};
    const buffers=new Set();
    for(const name of MODEL_ARRAY_FIELDS){
        const array=model[name];need(array instanceof Float32Array&&array.buffer instanceof ArrayBuffer&&array.length===lengths[name],'LANGUAGE_SCENE_MODEL_ARRAY_INVALID');
        need(!buffers.has(array.buffer),'LANGUAGE_SCENE_MODEL_ALIAS_INVALID');buffers.add(array.buffer);
        for(const value of array)need(Number.isFinite(value)&&Math.abs(value)<=64,'LANGUAGE_SCENE_MODEL_PARAMETER_INVALID');
    }
    for(const name of ['positions','velocities'])for(let i=0;i<model.hidden;i++)normalizedVector(Array.from(model[name].subarray(i*3,i*3+3)),'LANGUAGE_SCENE_MODEL_GEOMETRY_INVALID');
    if(bound){validateScene(model.scene);for(const field of GEOMETRY_ARRAY_FIELDS)need(!buffers.has(model.scene.geometry[field].buffer),'LANGUAGE_SCENE_MODEL_ALIAS_INVALID');}
}
export function installModelGeometry(model,scene){
    validateSourceModel(model);const captured=cloneScene(scene),operands=captureOperands(captured,model);
    const result={...model,schema:BOUND_MODEL_SCHEMA,vocab:[...model.vocab],scene:captured};
    for(const name of MODEL_ARRAY_FIELDS)result[name]=model[name].slice();
    result.positions=operands.hiddenPositions;result.velocities=operands.hiddenVelocities;
    return result;
}
