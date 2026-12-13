/* A small trainable associative network whose learned weights and neuron
 * states are geometric angle codewords. Training changes the weight slots;
 * recall uses only those weights and a stimulus, never saved examples. */
import {rotorLut,encodeDegrees,decodeDegrees,encodeCoordinates,decodeCoordinates} from './RelationCloudDynamics.js';
export {encodeDegrees,decodeDegrees,encodeCoordinates,decodeCoordinates};
export const AI_SCHEMA='gg.cloud-gpu.ai-request.v1';
export const NEURONS=16,STATE_COUNT=272;
export const DEFAULT_PATTERNS=['0000000011111111','0000111100001111','0011001100110011'].map(s=>Array.from(s,Number));
const FIELDS=['schema','operation','resume','neurons','scale','states','trainedPatterns','patterns','input','sweeps'];
const now=()=>globalThis.performance?.now?.()??Date.now();
function requireValue(ok,code){if(!ok)throw new RangeError(code);}
function integer(v,a,b,code){requireValue(Number.isInteger(v)&&v>=a&&v<=b,code);return v;}
function bits(value){requireValue(Array.isArray(value)&&value.length===16&&value.every(v=>Number.isInteger(v)&&(v===0||v===1)),'AI_PATTERN_INVALID');return value;}
export function createState(){const value=new Uint32Array(STATE_COUNT);value.fill(180,0,256);return value;}
export function parseInput(text){requireValue(typeof text==='string','AI_PATTERN_INVALID');const compact=text.replace(/\s+/g,'');requireValue(/^[01]{16}$/.test(compact),'AI_PATTERN_INVALID');return Array.from(compact,Number);}
export function parsePatterns(text){requireValue(typeof text==='string'&&text.length<=4096,'AI_PATTERNS_INVALID');const lines=text.trim().split(/[\r\n;]+/).filter(s=>s.trim());requireValue(lines.length>0&&lines.length<=32,'AI_PATTERNS_INVALID');return lines.map(parseInput);}
export function validateRequest(request){
    requireValue(request&&typeof request==='object'&&!Array.isArray(request)&&Object.keys(request).sort().join('|')===[...FIELDS].sort().join('|'),'AI_REQUEST_FIELDS_INVALID');
    requireValue(request.schema===AI_SCHEMA,'AI_REQUEST_SCHEMA_INVALID');
    requireValue(['train','recall'].includes(request.operation)&&typeof request.resume==='boolean','AI_OPERATION_INVALID');
    requireValue(request.neurons===16&&request.scale===360,'AI_SHAPE_INVALID');
    integer(request.trainedPatterns,0,32,'AI_TRAINING_COUNT_INVALID');integer(request.sweeps,1,32,'AI_SWEEPS_INVALID');
    requireValue(Array.isArray(request.states)&&request.states.length===272,'AI_STATE_INVALID');
    for(let i=0;i<256;i++){
        const w=integer(request.states[i],148,212,'AI_WEIGHT_INVALID')-180;
        requireValue(Math.abs(w)<=request.trainedPatterns&&request.states[i]===request.states[(i%16)*16+Math.floor(i/16)],'AI_WEIGHT_INVALID');
        requireValue(i%17===0?w===0:(w-request.trainedPatterns)%2===0,'AI_WEIGHT_INVALID');
    }
    for(let i=256;i<272;i++)requireValue(request.states[i]===0||request.states[i]===180,'AI_NEURON_INVALID');
    requireValue(Array.isArray(request.patterns)&&Array.isArray(request.input),'AI_PATTERNS_INVALID');
    if(request.operation==='train'){
        requireValue(request.sweeps===1&&request.input.length===0&&request.patterns.length>=1&&request.patterns.length+request.trainedPatterns<=32,'AI_TRAINING_BUDGET_INVALID');
        request.patterns.forEach(bits);
    }else{requireValue(request.patterns.length===0,'AI_RECALL_ORACLE_FORBIDDEN');bits(request.input);}
    return request;
}
export function createTrainRequest({states=createState(),trainedPatterns=0,patterns=DEFAULT_PATTERNS,resume=false}={}){
    return validateRequest({schema:AI_SCHEMA,operation:'train',resume,neurons:16,scale:360,states:Array.from(states),trainedPatterns,patterns:patterns.map(p=>[...p]),input:[],sweeps:1});
}
export function createRecallRequest({states=createState(),trainedPatterns=0,input,sweeps=4,resume=false}={}){
    return validateRequest({schema:AI_SCHEMA,operation:'recall',resume,neurons:16,scale:360,states:Array.from(states),trainedPatterns,patterns:[],input:typeof input==='string'?parseInput(input):Array.isArray(input)?[...input]:input,sweeps});
}
export function projectDegrees(degrees){
    requireValue((degrees instanceof Uint32Array||Array.isArray(degrees))&&degrees.length===272,'AI_STATE_INVALID');
    const {x,y}=rotorLut(360),positions=new Float32Array(816);
    for(let i=0;i<272;i++){const a=integer(degrees[i],0,359,'AI_STATE_INVALID');positions[i*3]=x[a]/360;positions[i*3+1]=y[a]/360;positions[i*3+2]=i/272;}
    return positions;
}
export function referenceAI(request){
    const start=now();validateRequest(request);const degrees=Uint32Array.from(request.states);
    let trainedPatterns=request.trainedPatterns,neuronUpdates=0,trainingWeightUpdates=0;
    if(request.operation==='train'){
        for(const pattern of request.patterns)for(let i=0;i<16;i++)for(let j=0;j<16;j++)if(i!==j){degrees[i*16+j]+=(pattern[i]?1:-1)*(pattern[j]?1:-1);trainingWeightUpdates++;}
        trainedPatterns+=request.patterns.length;
    }else{
        request.input.forEach((v,i)=>degrees[256+i]=v*180);
        for(let sweep=0;sweep<request.sweeps;sweep++)for(let i=0;i<16;i++){
            let field=0;for(let j=0;j<16;j++)field+=(degrees[i*16+j]-180)*(degrees[256+j]===180?1:-1);
            if(field!==0)degrees[256+i]=field>0?180:0;neuronUpdates++;
        }
    }
    const positions=projectDegrees(degrees);
    return {degrees,positions,trainedPatterns,neuronUpdates,trainingWeightUpdates,cpuMs:now()-start};
}
// Positions are normalized directions observed through the scene's reference
// markers. No retained degree, weights, examples or expected answer is read.
export function readGeometry(positions){
    requireValue(positions instanceof Float32Array&&positions.length===816,'AI_GEOMETRY_INVALID');
    const angles=[],weights=[],output=[];let minMargin=1;
    for(let i=0;i<272;i++){
        const x=positions[i*3],y=positions[i*3+1],length=Math.hypot(x,y);
        requireValue(Number.isFinite(length)&&length>1e-8,'AI_GEOMETRY_INVALID');
        const angle=(Math.round(Math.atan2(y,x)*180/Math.PI)+360)%360;angles.push(angle);
        if(i<256){requireValue(angle>=148&&angle<=212,'AI_GEOMETRIC_WEIGHT_INVALID');weights.push(angle-180);}
        else{const score=x/length;requireValue(Math.abs(score)>=.9,'AI_GEOMETRIC_NEURON_UNSETTLED');output.push(score<0?1:0);minMargin=Math.min(minMargin,Math.abs(score));}
    }
    return {bits:output,text:output.join(''),angles,weights,minMargin};
}
