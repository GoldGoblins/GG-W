/* Coupled geometric rotor state. Each executed tick changes integer angles
 * according to other points' observed-direction torque. No arithmetic task or
 * answer is an updater instruction. Display refresh is not the logical clock.
 * Grouped field execution is an exact integer contraction of the direct field
 * rule for cloud-block-constant weights; it does not skip logical ticks.
 */
export const DYNAMICS_SCHEMA='gg.cloud-gpu.dynamics-request.v1';
const FIELDS=['schema','mode','nodeCount','caseCount','groupCount','scale','stepDegrees','ticks',
    'inputDegrees','rates','pinned','links','weights'];
// Below 90, distinct integer degrees can collapse onto the same xy codeword.
const SCALES=[90,180,360], MODES=['logic','field-direct','field-grouped'];
const now=()=>globalThis.performance?.now?.()??Date.now();
function requireValue(ok,code){if(!ok)throw new RangeError(code);}
function integer(value,lo,hi,code){requireValue(Number.isInteger(value)&&value>=lo&&value<=hi,code);return value;}
function array(value,length,lo,hi,code){
    requireValue(Array.isArray(value)&&value.length===length,code);
    for(const entry of value)integer(entry,lo,hi,code);
}
function finite(value,lo,hi,code){requireValue(typeof value==='number'&&Number.isFinite(value)&&value>=lo&&value<=hi,code);return value;}
function wrap(value){return ((value%360)+360)%360;}

export function validateRequest(request){
    requireValue(request&&typeof request==='object'&&!Array.isArray(request)
        &&Object.keys(request).sort().join('|')===[...FIELDS].sort().join('|'),'DYNAMICS_REQUEST_FIELDS_INVALID');
    requireValue(request.schema===DYNAMICS_SCHEMA,'DYNAMICS_REQUEST_SCHEMA_INVALID');
    requireValue(MODES.includes(request.mode),'DYNAMICS_MODE_INVALID');
    const n=integer(request.nodeCount,1,8192,'DYNAMICS_NODE_COUNT_INVALID');
    const cases=integer(request.caseCount,1,256,'DYNAMICS_CASE_COUNT_INVALID'),count=n*cases;
    requireValue(count<=8192,'DYNAMICS_POINT_BUDGET_EXCEEDED');
    const groups=integer(request.groupCount,1,16,'DYNAMICS_GROUP_COUNT_INVALID');
    requireValue(SCALES.includes(request.scale),'DYNAMICS_SCALE_INVALID');
    integer(request.stepDegrees,1,15,'DYNAMICS_ANGLE_STEP_INVALID');
    integer(request.ticks,1,4096,'DYNAMICS_TICK_COUNT_INVALID');
    requireValue(2*count*request.scale**2<2147483648,'DYNAMICS_INTEGER_TORQUE_OVERFLOW');
    array(request.inputDegrees,count,0,359,'DYNAMICS_INPUT_DEGREES_INVALID');
    array(request.rates,n,-15,15,'DYNAMICS_RATES_INVALID');
    array(request.pinned,n,0,1,'DYNAMICS_PINNED_INVALID');
    if(request.mode==='logic'){
        requireValue(n<=64&&groups===1,'DYNAMICS_LOGIC_SHAPE_INVALID');
        array(request.links,n*3,0,n-1,'DYNAMICS_LINKS_INVALID');
        array(request.weights,0,-1,1,'DYNAMICS_WEIGHTS_INVALID');
        requireValue(request.rates.every(value=>value===0),'DYNAMICS_LOGIC_RATE_INVALID');
    }else{
        requireValue(cases===1&&n%groups===0,'DYNAMICS_FIELD_SHAPE_INVALID');
        array(request.links,0,0,n-1,'DYNAMICS_LINKS_INVALID');
        array(request.weights,groups*groups,-1,1,'DYNAMICS_WEIGHTS_INVALID');
        const work=request.mode==='field-direct'?n*n*request.ticks:n*groups*request.ticks;
        requireValue(work<=(request.mode==='field-direct'?1e9:2e8),'DYNAMICS_WORK_BUDGET_EXCEEDED');
    }
    return request;
}

// First quadrant plus exact quadrant symmetry is shared with the independent
// native/GPU protocol. Cardinal vectors are exactly (R,0),(0,R),(-R,0),(0,-R).
export function rotorLut(scale){
    requireValue(SCALES.includes(scale),'DYNAMICS_SCALE_INVALID');
    const x=new Int32Array(360),y=new Int32Array(360);
    for(let degree=0;degree<90;degree++){
        const a=degree*Math.PI/180,c=Math.floor(scale*Math.cos(a)+.5),s=Math.floor(scale*Math.sin(a)+.5);
        x[degree]=c;y[degree]=s;x[degree+90]=-s;y[degree+90]=c;
        x[degree+180]=-c;y[degree+180]=-s;x[degree+270]=s;y[degree+270]=-c;
    }
    return {x,y};
}

function checkedDegrees(degrees,count){
    requireValue((degrees instanceof Uint32Array||Array.isArray(degrees))&&degrees.length===count,
        'DYNAMICS_DEGREE_STATE_INVALID');
    for(const value of degrees)integer(value,0,359,'DYNAMICS_DEGREE_STATE_INVALID');
}
function projection(request,degrees,lut){
    const positions=new Float32Array(degrees.length*3);
    for(let i=0;i<degrees.length;i++){
        positions[i*3]=lut.x[degrees[i]]/request.scale;
        positions[i*3+1]=lut.y[degrees[i]]/request.scale;
        positions[i*3+2]=(i%request.nodeCount)/request.nodeCount;
    }
    return positions;
}
export function projectDegrees(request,degrees){
    validateRequest(request);checkedDegrees(degrees,request.nodeCount*request.caseCount);
    return projection(request,degrees,rotorLut(request.scale));
}

export function evolve(request){
    const began=now();validateRequest(request);
    const n=request.nodeCount,count=n*request.caseCount,g=request.groupCount,size=n/g;
    const lut=rotorLut(request.scale),{x,y}=lut;
    let source=Uint32Array.from(request.inputDegrees),target=new Uint32Array(count);
    const sumX=new Int32Array(g),sumY=new Int32Array(g);
    for(let tick=0;tick<request.ticks;tick++){
        if(request.mode==='field-grouped'){
            sumX.fill(0);sumY.fill(0);
            for(let j=0;j<n;j++){
                const group=Math.floor(j/size),angle=source[j];sumX[group]+=x[angle];sumY[group]+=y[angle];
            }
        }
        for(let i=0;i<count;i++){
            const node=i%n,base=i-node,angle=source[i];
            if(request.pinned[node]){target[i]=angle;continue;}
            let torque=0;
            if(request.mode==='logic'){
                for(let k=0;k<3;k++){
                    const other=source[base+request.links[node*3+k]];
                    torque+=x[angle]*y[other]-y[angle]*x[other];
                }
                target[i]=wrap(angle-Math.sign(torque)*request.stepDegrees);
            }else{
                const group=Math.floor(node/size);
                if(request.mode==='field-direct'){
                    for(let j=0;j<n;j++){
                        const weight=request.weights[group*g+Math.floor(j/size)],other=source[j];
                        torque+=weight*(x[angle]*y[other]-y[angle]*x[other]);
                    }
                }else{
                    let weightedX=0,weightedY=0;
                    for(let d=0;d<g;d++){
                        const weight=request.weights[group*g+d];weightedX+=weight*sumX[d];weightedY+=weight*sumY[d];
                    }
                    torque=x[angle]*weightedY-y[angle]*weightedX;
                }
                target[i]=wrap(angle+request.rates[node]+Math.sign(torque)*request.stepDegrees);
            }
        }
        [source,target]=[target,source];
    }
    const positions=projection(request,source,lut);
    return {degrees:source,positions,cpuMs:now()-began,executedTicks:request.ticks,updates:count*request.ticks,
        stateBytes:count*8,lutBytes:2880,fieldBytes:sumX.byteLength+sumY.byteLength,
        positionBytes:positions.byteLength,interpretation:'Executed integer coupled-motion ticks; CPU wall time includes validation, allocation and projection. Not energy or general-purpose speedup.'};
}

function logicGraph(width,disconnected){
    const links=Array.from({length:1+2*width},(_,i)=>[i,i,i]),pinned=new Array(1+2*width).fill(1);
    const nand=(a,b)=>{const index=links.length;links.push([a,b,0]);pinned.push(0);return index;};
    let carry=0;const outputIndices=[];
    for(let bit=0;bit<width;bit++){
        const a=1+bit,b=1+width+bit,common=nand(a,b);
        const left=nand(a,common),right=nand(b,common),either=nand(left,right);
        const combined=nand(either,carry),low=nand(either,combined),high=nand(carry,combined);
        outputIndices.push(nand(low,high));carry=nand(common,combined);
    }
    outputIndices.push(carry);
    if(disconnected)for(let i=0;i<links.length;i++)if(!pinned[i])links[i]=[i,i,i];
    return {links:links.flat(),pinned,outputIndices};
}
export function createLogicBatch(cases,{width=4,ticks=2048,scale=360,stepDegrees=1,disconnected=false}={}){
    integer(width,1,4,'DYNAMICS_LOGIC_WIDTH_INVALID');
    requireValue(typeof disconnected==='boolean','DYNAMICS_DISCONNECTED_INVALID');
    requireValue(Array.isArray(cases)&&cases.length>=1&&cases.length<=256,'DYNAMICS_CASE_INPUTS_INVALID');
    const limit=2**width;
    for(const pair of cases){requireValue(Array.isArray(pair)&&pair.length===2,'DYNAMICS_CASE_INPUTS_INVALID');
        integer(pair[0],0,limit-1,'DYNAMICS_OPERAND_INVALID');integer(pair[1],0,limit-1,'DYNAMICS_OPERAND_INVALID');}
    const graph=logicGraph(width,disconnected),n=graph.pinned.length;
    requireValue(n*cases.length<=8192,'DYNAMICS_POINT_BUDGET_EXCEEDED');
    const inputDegrees=[];
    for(const [a,b] of cases)for(let node=0;node<n;node++){
        let degree;
        if(node===0)degree=0;
        else if(node<=width)degree=((a>>(node-1))&1)*180;
        else if(node<=2*width)degree=((b>>(node-width-1))&1)*180;
        else degree=90+Math.round(6*Math.sin((node+1)*1.71+((20261203&0xffff)*.0001)));
        inputDegrees.push(degree);
    }
    const request={schema:DYNAMICS_SCHEMA,mode:'logic',nodeCount:n,caseCount:cases.length,groupCount:1,
        scale,stepDegrees,ticks,inputDegrees,rates:new Array(n).fill(0),pinned:graph.pinned,links:graph.links,weights:[]};
    validateRequest(request);
    return {request,readout:{outputIndices:graph.outputIndices,referenceIndex:0,width},
        inputs:cases.map(([a,b])=>({a,b}))};
}
export function createLogicRequest({a=7,b=5,width=4,ticks=2048,scale=360,stepDegrees=1,disconnected=false}={}){
    const plan=createLogicBatch([[a,b]],{width,ticks,scale,stepDegrees,disconnected});
    return {...plan,inputs:plan.inputs[0]};
}

function rngSource(seed){
    let state=seed>>>0;
    return ()=>{state=(state+0x6d2b79f5)>>>0;let t=state;t=Math.imul(t^(t>>>15),t|1);
        t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296;};
}
export function createFieldRequest({clouds=9,pointsPerCloud=256,mode='field-grouped',ticks=128,
    scale=360,stepDegrees=1,seed=20261203,disconnected=false}={}){
    integer(clouds,1,16,'DYNAMICS_GROUP_COUNT_INVALID');
    integer(pointsPerCloud,1,2048,'DYNAMICS_POINTS_PER_GROUP_INVALID');
    integer(seed,0,0xffffffff,'DYNAMICS_SEED_INVALID');
    requireValue(mode==='field-direct'||mode==='field-grouped','DYNAMICS_MODE_INVALID');
    requireValue(typeof disconnected==='boolean','DYNAMICS_DISCONNECTED_INVALID');
    const n=clouds*pointsPerCloud;requireValue(n<=8192,'DYNAMICS_POINT_BUDGET_EXCEEDED');
    const rng=rngSource(seed),inputDegrees=Array.from({length:n},()=>Math.floor(rng()*360));
    const rates=Array.from({length:n},(_,i)=>i%2===0?1:-1);
    // Every pair of cloud groups has a nonzero relation; signs allow opposition.
    const weights=Array.from({length:clouds*clouds},(_,i)=>disconnected?0:(i%4===0?-1:1));
    return validateRequest({schema:DYNAMICS_SCHEMA,mode,nodeCount:n,caseCount:1,groupCount:clouds,
        scale,stepDegrees,ticks,inputDegrees,rates,pinned:new Array(n).fill(0),links:[],weights});
}

function encodeBytes(bytes){
    let text='';for(let i=0;i<bytes.length;i+=16384)text+=String.fromCharCode(...bytes.subarray(i,i+16384));
    return btoa(text);
}
function rawBytes(text,byteCount){
    requireValue(typeof text==='string'&&text.length===4*Math.ceil(byteCount/3)
        &&/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(text),
        'DYNAMICS_COORDINATE_ENCODING_INVALID');
    const raw=atob(text);requireValue(raw.length===byteCount&&btoa(raw)===text,'DYNAMICS_COORDINATE_ENCODING_INVALID');
    return Uint8Array.from(raw,x=>x.charCodeAt(0));
}
export function encodeDegrees(degrees){
    integer(degrees?.length,1,8192,'DYNAMICS_POINT_COUNT_INVALID');checkedDegrees(degrees,degrees.length);
    const bytes=new Uint8Array(degrees.length*4),view=new DataView(bytes.buffer);
    degrees.forEach((v,i)=>view.setUint32(i*4,v,true));return encodeBytes(bytes);
}
export function decodeDegrees(text,count){
    integer(count,1,8192,'DYNAMICS_POINT_COUNT_INVALID');const bytes=rawBytes(text,count*4);
    const view=new DataView(bytes.buffer),out=new Uint32Array(count);
    for(let i=0;i<count;i++)out[i]=view.getUint32(i*4,true);
    checkedDegrees(out,count);return out;
}
export function encodeCoordinates(positions){
    requireValue(positions instanceof Float32Array&&positions.length%3===0,'DYNAMICS_COORDINATE_SHAPE_INVALID');
    integer(positions.length/3,1,8192,'DYNAMICS_POINT_COUNT_INVALID');
    const bytes=new Uint8Array(positions.length*4),view=new DataView(bytes.buffer);
    positions.forEach((v,i)=>{finite(v,-1e10,1e10,'DYNAMICS_COORDINATE_NONFINITE');view.setFloat32(i*4,v,true);});
    return encodeBytes(bytes);
}
export function decodeCoordinates(text,count){
    integer(count,1,8192,'DYNAMICS_POINT_COUNT_INVALID');const bytes=rawBytes(text,count*12);
    const view=new DataView(bytes.buffer),out=new Float32Array(count*3);
    for(let i=0;i<out.length;i++)out[i]=finite(view.getFloat32(i*4,true),-1e10,1e10,'DYNAMICS_COORDINATE_NONFINITE');
    return out;
}

// Only public dimensions/readout wiring and observed xyz enter this reader.
// It deliberately does not validate/read request.inputDegrees, rates or links.
export function decodeLogicPositions(positions,request,readout,{noise=0,stepsPerRadius=360,seed=819,minMargin=.9}={}){
    requireValue(request?.schema===DYNAMICS_SCHEMA&&request.mode==='logic','DYNAMICS_LOGIC_READOUT_INVALID');
    const n=integer(request.nodeCount,1,64,'DYNAMICS_NODE_COUNT_INVALID');
    const cases=integer(request.caseCount,1,256,'DYNAMICS_CASE_COUNT_INVALID'),count=n*cases;
    requireValue(count<=8192&&positions instanceof Float32Array&&positions.length===count*3,
        'DYNAMICS_COORDINATE_SHAPE_INVALID');
    finite(noise,0,.25,'DYNAMICS_NOISE_INVALID');integer(stepsPerRadius,1,720,'DYNAMICS_CELL_RESOLUTION_INVALID');
    integer(seed,0,0xffffffff,'DYNAMICS_SEED_INVALID');finite(minMargin,Number.EPSILON,1-Number.EPSILON,'DYNAMICS_READOUT_MARGIN_INVALID');
    const width=integer(readout?.width,1,4,'DYNAMICS_LOGIC_WIDTH_INVALID');
    const ref=integer(readout.referenceIndex,0,n-1,'DYNAMICS_REFERENCE_INDEX_INVALID');
    requireValue(Array.isArray(readout.outputIndices)&&readout.outputIndices.length===width+1
        &&new Set(readout.outputIndices).size===width+1,'DYNAMICS_OUTPUT_INDICES_INVALID');
    for(const index of readout.outputIndices)integer(index,0,n-1,'DYNAMICS_OUTPUT_INDICES_INVALID');
    const observed=new Float32Array(positions.length),rng=rngSource(seed);
    const normal=()=>Math.sqrt(-2*Math.log(Math.max(Number.EPSILON,rng())))*Math.cos(2*Math.PI*rng());
    for(let i=0;i<positions.length;i++){
        finite(positions[i],-1e10,1e10,'DYNAMICS_COORDINATE_NONFINITE');
        observed[i]=Math.round((positions[i]+(noise?noise*normal():0))*stepsPerRadius)/stepsPerRadius;
    }
    const values=[],caseMargins=[];let minimum=1,unsettledNodes=0;
    for(let c=0;c<cases;c++){
        const r=(c*n+ref)*3,rx=observed[r],ry=observed[r+1],rl=Math.hypot(rx,ry);
        let value=0,settled=rl>1e-8,margin=1;
        for(let bit=0;bit<readout.outputIndices.length;bit++){
            const k=(c*n+readout.outputIndices[bit])*3,x=observed[k],y=observed[k+1];
            const length=rl*Math.hypot(x,y),score=length>1e-16?(rx*x+ry*y)/length:0;
            const confidence=Math.min(1,Math.abs(score));minimum=Math.min(minimum,confidence);margin=Math.min(margin,confidence);
            if(confidence<minMargin){settled=false;unsettledNodes++;}
            if(score<0)value|=1<<bit;
        }
        values.push(settled?value:null);caseMargins.push(margin);
    }
    return {values,caseMargins,minMargin:minimum,unsettledNodes,count,noise,stepsPerRadius,
        interpretation:'Relative xy geometry readout with synthetic coordinate noise and cell quantization; no expected-answer access and no noise-immunity guarantee.'};
}
