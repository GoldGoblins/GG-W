/* Exact finite rotor words. This is an integer program, independent of its
 * geometry adapter. SHIFT contraction is ordinary modular algebra; represented
 * ticks are not extra hardware work, independent answers or measured ops/s. */
export const ROTOR_SCHEMA='gg.cloud-gpu.rotor-request.v1';
export const MAX_POINTS=8192,MAX_PROGRAM=64,MAX_WORK=20000000,MAX_GENERAL_TICKS=4096,MAX_OBSERVATIONS=8;
export const MAX_TICKS=1000000000000000n;
const FIELDS=['schema','clouds','pointsPerCloud','bits','ticks','mode','program','words','resume'];
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const now=()=>globalThis.performance?.now?.()??Date.now();
function integer(value,lo,hi,code){need(Number.isInteger(value)&&value>=lo&&value<=hi,code);return value;}
function exact(value,fields,code){need(value&&typeof value==='object'&&!Array.isArray(value)
    &&Object.keys(value).sort().join('|')===[...fields].sort().join('|'),code);}
const modulo=(value,modulus)=>((value%modulus)+modulus)%modulus;
function wordsArray(words,count,bits){
    need(words instanceof Uint32Array&&words.buffer instanceof ArrayBuffer&&words.length===count,'ROTOR_WORD_ARRAY_INVALID');
    const limit=2**bits;for(const value of words)need(value<limit,'ROTOR_WORD_OUT_OF_RANGE');return words;
}
export function encodeWords(words){
    need(words instanceof Uint32Array&&words.buffer instanceof ArrayBuffer,'ROTOR_WORD_ARRAY_INVALID');
    integer(words.length,1,MAX_POINTS,'ROTOR_WORD_COUNT_INVALID');
    const bytes=new Uint8Array(words.length*4),view=new DataView(bytes.buffer);
    for(let i=0;i<words.length;i++)view.setUint32(i*4,words[i],true);
    let binary='';for(let i=0;i<bytes.length;i+=4096)binary+=String.fromCharCode(...bytes.subarray(i,i+4096));
    return btoa(binary);
}
export function decodeWords(text,count,bits=32){
    integer(count,1,MAX_POINTS,'ROTOR_WORD_COUNT_INVALID');integer(bits,1,32,'ROTOR_WORD_BITS_INVALID');
    need(typeof text==='string'&&text.length===4*Math.ceil(count*4/3)
        &&/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(text),'ROTOR_WORD_ENCODING_INVALID');
    let binary;try{binary=atob(text);}catch{throw new RangeError('ROTOR_WORD_ENCODING_INVALID');}
    need(binary.length===count*4&&btoa(binary)===text,'ROTOR_WORD_ENCODING_INVALID');
    const bytes=Uint8Array.from(binary,x=>x.charCodeAt(0)),view=new DataView(bytes.buffer),words=new Uint32Array(count);
    for(let i=0;i<count;i++)words[i]=view.getUint32(i*4,true);
    return wordsArray(words,count,bits);
}
function programCopy(program,clouds){
    need(Array.isArray(program)&&program.length>=1&&program.length<=MAX_PROGRAM,'ROTOR_PROGRAM_LENGTH_INVALID');
    const cloud=(value)=>integer(value,0,clouds-1,'ROTOR_CLOUD_INDEX_INVALID');
    return program.map(value=>{
        need(value&&typeof value==='object'&&!Array.isArray(value),'ROTOR_INSTRUCTION_INVALID');
        if(value.op==='SHIFT'){
            exact(value,['op','target','delta'],'ROTOR_INSTRUCTION_FIELDS_INVALID');cloud(value.target);
            integer(value.delta,-2147483648,2147483647,'ROTOR_SHIFT_DELTA_INVALID');return {...value};
        }
        if(value.op==='ADD'){
            exact(value,['op','source','target','coefficient'],'ROTOR_INSTRUCTION_FIELDS_INVALID');cloud(value.source);cloud(value.target);
            need(value.source!==value.target,'ROTOR_ADD_SELF_INVALID');integer(value.coefficient,-8,8,'ROTOR_COEFFICIENT_INVALID');return {...value};
        }
        if(value.op==='CSWAP'){
            exact(value,['op','control','left','right'],'ROTOR_INSTRUCTION_FIELDS_INVALID');cloud(value.control);cloud(value.left);cloud(value.right);
            need(new Set([value.control,value.left,value.right]).size===3,'ROTOR_CSWAP_ALIAS_INVALID');return {...value};
        }
        if(value.op==='OBSERVE'){exact(value,['op'],'ROTOR_INSTRUCTION_FIELDS_INVALID');return {op:'OBSERVE'};}
        throw new RangeError('ROTOR_OPERATION_UNSUPPORTED');
    });
}
function checked(request){
    exact(request,FIELDS,'ROTOR_REQUEST_FIELDS_INVALID');need(request.schema===ROTOR_SCHEMA,'ROTOR_REQUEST_SCHEMA_INVALID');
    integer(request.clouds,1,16,'ROTOR_CLOUD_COUNT_INVALID');integer(request.pointsPerCloud,1,2048,'ROTOR_POINTS_PER_CLOUD_INVALID');
    const count=request.clouds*request.pointsPerCloud;integer(count,1,MAX_POINTS,'ROTOR_POINT_COUNT_INVALID');
    integer(request.bits,4,16,'ROTOR_BITS_INVALID');need(['literal','contracted'].includes(request.mode),'ROTOR_MODE_INVALID');
    need(typeof request.resume==='boolean','ROTOR_RESUME_INVALID');
    need(typeof request.ticks==='string'&&/^[1-9][0-9]{0,15}$/.test(request.ticks),'ROTOR_TICKS_INVALID');
    const ticks=BigInt(request.ticks);need(ticks<=MAX_TICKS,'ROTOR_TICKS_INVALID');
    const program=programCopy(request.program,request.clouds),pureShift=program.every(value=>value.op==='SHIFT');
    if(!pureShift)need(ticks<=BigInt(MAX_GENERAL_TICKS),'ROTOR_GENERAL_TICKS_LIMIT');
    const observations=program.filter(value=>value.op==='OBSERVE').length;
    need(BigInt(observations)*ticks<=BigInt(MAX_OBSERVATIONS),'ROTOR_OBSERVATION_LIMIT');
    const decoded=decodeWords(request.words,count,request.bits);
    return {request,program,pureShift,ticks,count,decoded,modulus:2**request.bits};
}
function operationUpdates(op,points){return op.op==='CSWAP'?points*2:op.op==='OBSERVE'?0:points;}
function makePlan(meta,mode=meta.request.mode){
    const r=meta.request,mask=meta.modulus-1,originalUpdates=meta.program.reduce((n,op)=>n+operationUpdates(op,r.pointsPerCloud),0);
    let repetitions=Number(meta.ticks),program=[],stages=[];
    function shiftStage(ops){
        if(!ops.length)return;const deltas=new Uint32Array(r.clouds),targets=new Uint16Array(ops.length);
        ops.forEach((op,i)=>{deltas[op.target]=Number(modulo(BigInt(op.delta),BigInt(meta.modulus)));targets[i]=op.target;});
        stages.push({op:'SHIFT',deltas,targets});program.push(...ops.map(op=>({...op})));
    }
    if(mode==='literal'){
        for(const op of meta.program){if(op.op==='SHIFT')shiftStage([op]);else{program.push({...op});stages.push({...op});}}
    }else{
        let pending=new Array(r.clouds).fill(0n);
        const flush=()=>{
            const ops=[];for(let target=0;target<r.clouds;target++){
                const delta=Number(modulo(pending[target],BigInt(meta.modulus)));if(delta)ops.push({op:'SHIFT',target,delta});
            }
            shiftStage(ops);pending=new Array(r.clouds).fill(0n);
        };
        if(meta.pureShift){
            for(const op of meta.program)pending[op.target]+=BigInt(op.delta)*meta.ticks;
            flush();repetitions=stages.length?1:0;
        }else{
            for(const op of meta.program){if(op.op==='SHIFT')pending[op.target]+=BigInt(op.delta);else{flush();program.push({...op});stages.push({...op});}}
            flush();
        }
    }
    const executedPointUpdates=program.reduce((n,op)=>n+operationUpdates(op,r.pointsPerCloud),0)*repetitions;
    const materializedSnapshots=program.filter(op=>op.op==='OBSERVE').length*repetitions;
    const observationWordCopies=materializedSnapshots*meta.count,totalWork=executedPointUpdates+observationWordCopies;
    need(Number.isSafeInteger(totalWork)&&totalWork<=MAX_WORK,mode==='literal'?'ROTOR_LITERAL_WORK_LIMIT':'ROTOR_COMPILED_WORK_LIMIT');
    const stats={representedTicks:r.ticks,executedSweeps:stages.filter(op=>op.op!=='OBSERVE').length*repetitions,
        instructionCount:program.length*repetitions,logicalPointUpdates:(BigInt(originalUpdates)*meta.ticks).toString(),
        executedPointUpdates,materializedSnapshots,observationWordCopies,totalWork,
        sourceInstructionCount:meta.program.length,compiledInstructionCount:program.length,repetitions,
        pureShift:meta.pureShift,mode,count:meta.count,bits:r.bits};
    return {schema:'gg.cloud.rotor-plan.v1',count:meta.count,clouds:r.clouds,pointsPerCloud:r.pointsPerCloud,
        bits:r.bits,modulus:meta.modulus,mask,pureShift:meta.pureShift,mode,repetitions,program,stages,stats};
}
export function validateRequest(request){makePlan(checked(request));return request;}
export function compile(request){return makePlan(checked(request));}
function executeInternal(request,options,literal){
    const began=now();need(options&&typeof options==='object'&&!Array.isArray(options),'ROTOR_EXECUTION_OPTIONS_INVALID');
    for(const key of Object.keys(options))need(['words','shouldCancel'].includes(key),'ROTOR_EXECUTION_OPTIONS_INVALID');
    need(options.shouldCancel===undefined||typeof options.shouldCancel==='function','ROTOR_CANCEL_CALLBACK_INVALID');
    const cancel=()=>{if(options.shouldCancel?.())throw new Error('ROTOR_CANCELLED');};cancel();
    const meta=checked(request),plan=makePlan(meta,literal?'literal':request.mode);
    const words=options.words===undefined?meta.decoded:wordsArray(options.words,meta.count,request.bits).slice();
    const observations=[],P=request.pointsPerCloud,mask=plan.mask,high=2**(request.bits-1);cancel();
    for(let tick=0;tick<plan.repetitions;tick++)for(const op of plan.stages){
        cancel();
        if(op.op==='OBSERVE'){observations.push(words.slice());continue;}
        if(op.op==='SHIFT'){
            for(const target of op.targets){const base=target*P,delta=op.deltas[target];
                for(let j=0;j<P;j++){if((j&255)===0)cancel();words[base+j]=(words[base+j]+delta)&mask;}}
        }else if(op.op==='ADD'){
            const source=op.source*P,target=op.target*P;
            for(let j=0;j<P;j++){if((j&255)===0)cancel();words[target+j]=(words[target+j]+op.coefficient*words[source+j])&mask;}
        }else{
            const control=op.control*P,left=op.left*P,right=op.right*P;
            for(let j=0;j<P;j++){if((j&255)===0)cancel();if(words[control+j]&high){const held=words[left+j];words[left+j]=words[right+j];words[right+j]=held;}}
        }
    }
    cancel();return {words,observations,stats:{...plan.stats},cpuMs:Math.max(0,now()-began)};
}
export function execute(request,options={}){return executeInternal(request,options,false);}
export function executeLiteral(request,options={}){return executeInternal(request,options,true);}

export function parseProgram(text,clouds){
    integer(clouds,1,16,'ROTOR_CLOUD_COUNT_INVALID');need(typeof text==='string'&&text.length<=16384,'ROTOR_PROGRAM_TEXT_INVALID');
    const program=[],number=token=>{need(typeof token==='string'&&/^[+-]?[0-9]+$/.test(token),'ROTOR_PROGRAM_NUMBER_INVALID');const n=Number(token);need(Number.isSafeInteger(n),'ROTOR_PROGRAM_NUMBER_INVALID');return n;};
    for(const raw of text.split(/\r?\n/)){
        const line=raw.split('#',1)[0].split('//',1)[0].trim();if(!line)continue;
        const [name,...args]=line.split(/\s+/),op=name.toUpperCase();
        if(op==='SHIFT'){need(args.length===2,'ROTOR_PROGRAM_SYNTAX_INVALID');program.push({op,target:number(args[0]),delta:number(args[1])});}
        else if(op==='ADD'){need(args.length===3,'ROTOR_PROGRAM_SYNTAX_INVALID');program.push({op,source:number(args[0]),target:number(args[1]),coefficient:number(args[2])});}
        else if(op==='CSWAP'){need(args.length===3,'ROTOR_PROGRAM_SYNTAX_INVALID');program.push({op,control:number(args[0]),left:number(args[1]),right:number(args[2])});}
        else if(op==='OBSERVE'){need(args.length===0,'ROTOR_PROGRAM_SYNTAX_INVALID');program.push({op});}
        else throw new RangeError('ROTOR_OPERATION_UNSUPPORTED');
    }
    return programCopy(program,clouds);
}
export function formatProgram(program,clouds=16){
    integer(clouds,1,16,'ROTOR_CLOUD_COUNT_INVALID');return programCopy(program,clouds).map(op=>op.op==='SHIFT'?`SHIFT ${op.target} ${op.delta}`:
        op.op==='ADD'?`ADD ${op.source} ${op.target} ${op.coefficient}`:op.op==='CSWAP'?`CSWAP ${op.control} ${op.left} ${op.right}`:'OBSERVE').join('\n');
}
export function invertProgram(program,clouds,bits=16){
    integer(clouds,1,16,'ROTOR_CLOUD_COUNT_INVALID');integer(bits,4,16,'ROTOR_BITS_INVALID');const modulus=BigInt(2**bits);
    return programCopy(program,clouds).reverse().map(op=>op.op==='SHIFT'?{...op,delta:Number(modulo(-BigInt(op.delta),modulus))}:
        op.op==='ADD'?{...op,coefficient:-op.coefficient}:{...op});
}
