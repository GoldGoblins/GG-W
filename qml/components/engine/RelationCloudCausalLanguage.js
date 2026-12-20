/* Own byte-level causal decoder. Parameters supplied here are short-lived
 * observations of the machine's coordinate pages, never a retained mirror.
 * RMSNorm, causal multi-head attention with RoPE, SwiGLU, tied embeddings and
 * their analytic gradients share one flat, explicitly bounded parameter map.
 * A parameter layout is capacity; initialization is not pretrained knowledge.
 */
import {createCooperativeTask} from './RelationCloudPagedGeometry.js';
import {isCoordinateWeightsReader,isCoordinateRegisterBridge} from './RelationCloudGeometricRegisters.js';

export const LANGUAGE_SCHEMA='gg.cloud-causal-language.v1';
export const VOCABULARY=258,EOS=256,BOS=257,SCALE=1024;
export const MAX_PARAMETERS=144000000,MAX_EXECUTION_PARAMETERS=2000000;
const MAX_CACHE_SCALARS=8388608,EPSILON=1e-5;
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const integer=(n,lo,hi,code)=>{need(Number.isSafeInteger(n)&&n>=lo&&n<=hi,code);return n;};
const clock=()=>globalThis.performance?.now?.()??Date.now();
const finite=x=>Number.isFinite(x);
function fields(value,names,code){need(value&&typeof value==='object'&&!Array.isArray(value)
    &&Object.keys(value).every(key=>names.includes(key)),code);}

// Only an operation's opaque cache key retains these owned observations. No
// model, caller array or independently persistent embedding mirror is kept.
const sharedByteInputCaches=new WeakMap();
function sharedInputArray(value,Type,length,code){
    need(value instanceof Type&&value.buffer instanceof ArrayBuffer&&value.length===length,code);
    const owned=new Type(length);Type.prototype.set.call(owned,value);return owned;
}
export function sharedByteInputFeatures(width,embeddingInt16,adapterInt16,tokenBytes,legacyFeatures){
    integer(width,8,1024,'CAUSAL_SHARED_WIDTH_INVALID');
    need(Array.isArray(tokenBytes)&&tokenBytes.length>=1&&tokenBytes.length<=16,'CAUSAL_SHARED_TOKENS_INVALID');
    const count=tokenBytes.length,
        embedding=sharedInputArray(embeddingInt16,Int16Array,VOCABULARY*width,'CAUSAL_SHARED_EMBEDDING_INVALID'),
        adapter=sharedInputArray(adapterInt16,Int16Array,2*width,'CAUSAL_SHARED_ADAPTER_INVALID'),
        features=sharedInputArray(legacyFeatures,Float64Array,2*count,'CAUSAL_SHARED_FEATURES_INVALID');
    need(features.every(finite),'CAUSAL_SHARED_FEATURES_INVALID');
    const bytes=[];
    for(let token=0;token<count;token++){
        const value=tokenBytes[token];
        need(value instanceof Uint8Array&&value.buffer instanceof ArrayBuffer&&value.length<=4,'CAUSAL_SHARED_TOKENS_INVALID');
        bytes.push(sharedInputArray(value,Uint8Array,value.length,'CAUSAL_SHARED_TOKENS_INVALID'));
    }
    const means=new Float64Array(count*width),decodedAdapter=Float64Array.from(adapter,value=>value/SCALE),active=[false,false];
    for(let axis=0;axis<2;axis++)for(let d=0;d<width;d++)if(adapter[axis*width+d]!==0)active[axis]=true;
    for(let token=0;token<count;token++){
        const row=bytes[token];if(!row.length)continue;
        for(let d=0;d<width;d++){
            let sum=0;for(let i=0;i<row.length;i++)sum+=embedding[row[i]*width+d];
            means[token*width+d]=sum/(SCALE*row.length);
        }
        for(let axis=0;axis<2;axis++)if(active[axis]){
            let delta=0;for(let d=0;d<width;d++)delta+=decodedAdapter[axis*width+d]*means[token*width+d];
            features[token*2+axis]+=delta;
        }
    }
    // Skipping an all-zero adapter axis preserves the old feature bits,
    // including negative zero, while its derivative can still learn.
    need(features.every(finite),'CAUSAL_SHARED_FEATURES_INVALID');
    const cache=Object.freeze({});sharedByteInputCaches.set(cache,{width,bytes,means,adapter:decodedAdapter});
    return {features,cache};
}
export function sharedByteInputGradients(cache,dFeatures){
    const owned=sharedByteInputCaches.get(cache);need(owned,'CAUSAL_SHARED_CACHE_INVALID');
    const {width,bytes,means,adapter:weights}=owned,
        derivative=sharedInputArray(dFeatures,Float64Array,2*bytes.length,'CAUSAL_SHARED_GRADIENT_INVALID');
    need(derivative.every(finite),'CAUSAL_SHARED_GRADIENT_INVALID');
    const adapter=new Float64Array(2*width),embedding=new Float64Array(VOCABULARY*width);
    for(let token=0;token<bytes.length;token++){
        const row=bytes[token];if(!row.length)continue;
        for(let axis=0;axis<2;axis++)for(let d=0;d<width;d++)
            adapter[axis*width+d]+=derivative[token*2+axis]*means[token*width+d];
        for(let d=0;d<width;d++){
            let value=0;for(let axis=0;axis<2;axis++)value+=derivative[token*2+axis]*weights[axis*width+d];
            value/=row.length;
            for(let i=0;i<row.length;i++)embedding[row[i]*width+d]+=value;
        }
    }
    need(adapter.every(finite)&&embedding.every(finite),'CAUSAL_SHARED_GRADIENT_INVALID');
    return {adapter,embedding};
}

export function config(input={}){
    fields(input,['width','layers','heads','ffn','context','factorRank'],'CAUSAL_CONFIG_INVALID');
    const c={width:input.width??16,layers:input.layers??1,heads:input.heads??2,ffn:input.ffn??32,context:input.context??32};
    integer(c.width,8,1024,'CAUSAL_WIDTH_INVALID');integer(c.layers,1,24,'CAUSAL_LAYERS_INVALID');
    integer(c.heads,1,32,'CAUSAL_HEADS_INVALID');integer(c.ffn,8,4096,'CAUSAL_FFN_INVALID');
    integer(c.context,2,256,'CAUSAL_CONTEXT_INVALID');need(c.width%c.heads===0&&(c.width/c.heads)%2===0,'CAUSAL_HEAD_DIMENSION_INVALID');
    if(Object.hasOwn(input,'factorRank'))c.factorRank=integer(input.factorRank,1,c.width,'CAUSAL_FACTOR_RANK_INVALID');
    const projection=c.factorRank===undefined?4*c.width*c.width+3*c.width*c.ffn
        :8*c.width*c.factorRank+3*(c.width+c.ffn)*Math.min(c.factorRank,c.ffn);
    need(VOCABULARY*c.width+c.layers*(projection+2*c.width)+c.width<=MAX_PARAMETERS,'CAUSAL_PARAMETER_CAPACITY');
    return c;
}
export function layout(input={}){
    const c=config(input);let at=0,factorParameterCount=0;
    const add=(rows,columns=1)=>{const entry={offset:at,rows,columns,length:rows*columns};at+=entry.length;return entry;};
    const projection=(rows,columns)=>{
        if(c.factorRank===undefined)return add(rows,columns);
        const rank=Math.min(c.factorRank,rows,columns),offset=at,length=(rows+columns)*rank;
        at+=length;factorParameterCount+=length;
        return {offset,rows,columns,length,rank,leftOffset:offset,rightOffset:offset+rows*rank};
    };
    const embedding=add(VOCABULARY,c.width),blocks=[];
    for(let i=0;i<c.layers;i++)blocks.push({attentionNorm:add(c.width),q:projection(c.width,c.width),k:projection(c.width,c.width),
        v:projection(c.width,c.width),o:projection(c.width,c.width),ffnNorm:add(c.width),gate:projection(c.ffn,c.width),up:projection(c.ffn,c.width),down:projection(c.width,c.ffn)});
    return {parameterCount:at+c.width,embedding,blocks,finalNorm:add(c.width),...(c.factorRank===undefined?{}:{
        factorParameterCount,effectiveParameterCount:VOCABULARY*c.width+c.layers*(4*c.width*c.width+3*c.width*c.ffn+2*c.width)+c.width})};
}
function execution(c,count,length=1){
    need(count<=MAX_EXECUTION_PARAMETERS,'CAUSAL_EXECUTION_PARAMETER_LIMIT');
    const cached=c.layers*(c.heads*length*length+length*(12*c.width+4*c.ffn))+length*VOCABULARY;
    need(cached<=MAX_CACHE_SCALARS,'CAUSAL_EXECUTION_MEMORY_LIMIT');
    return cached;
}
// Metadata-only planning uses the very same bounds as actual execution.
// It allocates neither coefficient vectors nor a hypothetical row cache.
export function causalExecutionCapacity(input={},sequenceLength=1){
    const c=config(input);
    integer(sequenceLength,1,c.context,'CAUSAL_SEQUENCE_LENGTH_INVALID');
    const count=layout(c).parameterCount,cached=execution(c,count,sequenceLength);
    return {parameterCount:count,sequenceLength,cachedScalars:cached,
        maxExecutionParameters:MAX_EXECUTION_PARAMETERS,maxCachedScalars:MAX_CACHE_SCALARS};
}
function randomSource(seed){let state=integer(seed,0,0xffffffff,'CAUSAL_SEED_INVALID')>>>0;
    return ()=>{state=(state+0x6d2b79f5)>>>0;let x=state;x=Math.imul(x^(x>>>15),x|1);x^=x+Math.imul(x^(x>>>7),x|61);return ((x^(x>>>14))>>>0)/4294967296;};}
export function initialize(input={},seed=20261206){
    const c=config(input),map=layout(c);execution(c,map.parameterCount);
    const random=randomSource(seed),weights=new Int16Array(map.parameterCount),amplitude=Math.sqrt(3/c.width)*.5;
    for(let i=0;i<weights.length;i++)weights[i]=quantize((random()*2-1)*amplitude);
    for(const block of map.blocks)for(const part of [block.attentionNorm,block.ffnNorm])weights.fill(SCALE,part.offset,part.offset+part.length);
    weights.fill(SCALE,map.finalNorm.offset,map.finalNorm.offset+map.finalNorm.length);return weights;
}
function factorizationPlan(input,weights,options,asynchronous){
    fields(options,['rank',...(asynchronous?['budgetMs','shouldCancel']:[])],'CAUSAL_FACTOR_OPTIONS_INVALID');
    const c=config(input);need(c.factorRank===undefined,'CAUSAL_ALREADY_FACTORIZED');
    const rank=integer(options.rank??c.width,1,c.width,'CAUSAL_FACTOR_RANK_INVALID'),
        next=config({...c,factorRank:rank}),before=layout(c),after=layout(next);
    // An arbitrary old projection cannot be silently approximated by a
    // smaller-rank one. Full-rank identity factors retain every coefficient.
    need(rank===c.width,'CAUSAL_FACTOR_EXACT_RANK_REQUIRED');
    execution(c,before.parameterCount,c.context);execution(next,after.parameterCount,next.context);
    need(weights instanceof Int16Array&&weights.buffer instanceof ArrayBuffer&&weights.length===before.parameterCount,'CAUSAL_WEIGHTS_INVALID');
    return {c,next,before,after,source:weights.slice()};
}
function* factorizeWeights(plan){
    const {next,before,after,source}=plan,weights=new Int16Array(after.parameterCount);let copied=0;
    function* part(oldPart,newPart){
        if(newPart.rank===undefined){
            for(let i=0;i<oldPart.length;i++){
                weights[newPart.offset+i]=source[oldPart.offset+i];if((++copied&4095)===0)yield;
            }return;
        }
        const r=newPart.rank;
        if(newPart.columns<=newPart.rows){
            for(let row=0;row<newPart.rows;row++)for(let k=0;k<r;k++){
                weights[newPart.leftOffset+row*r+k]=source[oldPart.offset+row*oldPart.columns+k];
                if((++copied&4095)===0)yield;
            }
            for(let k=0;k<r;k++)weights[newPart.rightOffset+k*r+k]=SCALE;
        }else{
            for(let row=0;row<newPart.rows;row++)weights[newPart.leftOffset+row*r+row]=SCALE;
            for(let column=0;column<newPart.columns;column++)for(let k=0;k<r;k++){
                weights[newPart.rightOffset+column*r+k]=source[oldPart.offset+k*oldPart.columns+column];
                if((++copied&4095)===0)yield;
            }
        }yield;
    }
    yield* part(before.embedding,after.embedding);
    for(let b=0;b<before.blocks.length;b++)for(const name of Object.keys(before.blocks[b]))
        yield* part(before.blocks[b][name],after.blocks[b][name]);
    yield* part(before.finalNorm,after.finalNorm);
    return {status:'PASS',config:next,weights,beforeParameters:before.parameterCount,afterParameters:after.parameterCount};
}
export function factorize(input,weights,options={}){
    return drain(factorizeWeights(factorizationPlan(input,weights,options,false)));
}
export async function factorizeAsync(input,weights,options={}){
    const plan=factorizationPlan(input,weights,options,true),control=asyncControl({...options});
    try{return await control.run(factorizeWeights(plan));}
    catch(error){if(error instanceof BudgetExpired)return {status:'BUDGET',config:plan.next,weights:null,
        beforeParameters:plan.before.parameterCount,afterParameters:plan.after.parameterCount};throw error;}
    finally{control.release();}
}
function growthPlan(input,weights,options,asynchronous){
    fields(options,['kind','add','seed','featureRow',...(asynchronous?['budgetMs','shouldCancel']:[])],'CAUSAL_GROW_OPTIONS_INVALID');
    const c=config(input),kind=options.kind??'ffn',add=integer(options.add??1,1,128,'CAUSAL_GROW_ADD_INVALID'),
        seed=integer(options.seed??20261206,0,0xffffffff,'CAUSAL_SEED_INVALID');
    need(kind==='ffn'||kind==='layer','CAUSAL_GROW_KIND_INVALID');
    const featureRow=options.featureRow===undefined?undefined:integer(options.featureRow,0,c.ffn-1,'CAUSAL_GROW_FEATURE_ROW_INVALID');
    need(featureRow===undefined||kind==='ffn','CAUSAL_GROW_FEATURE_ROW_INVALID');
    const next=config({...c,[kind==='ffn'?'ffn':'layers']:c[kind==='ffn'?'ffn':'layers']+add}),
        before=layout(c),after=layout(next);
    // Both the full execution footprint and the source representation are
    // checked before a caller-sized operand copy or candidate is allocated.
    execution(c,before.parameterCount,c.context);execution(next,after.parameterCount,next.context);
    need(weights instanceof Int16Array&&weights.buffer instanceof ArrayBuffer&&weights.length===before.parameterCount,'CAUSAL_WEIGHTS_INVALID');
    return {c,next,before,after,source:weights.slice(),kind,add,seed,featureRow};
}
function* growWeights(plan){
    const {c,next,before,after,source,kind,add,seed,featureRow}=plan,weights=new Int16Array(after.parameterCount),
        random=randomSource(seed),amplitude=Math.sqrt(3/c.width)*.5;let copied=0;
    function* copyPart(oldPart,newPart){
        if(oldPart.rank!==undefined){
            const dense=(part,left)=>({offset:left?part.leftOffset:part.rightOffset,
                rows:left?part.rows:part.columns,columns:part.rank});
            yield* copyPart(dense(oldPart,true),dense(newPart,true));
            yield* copyPart(dense(oldPart,false),dense(newPart,false));
            // A newly available rank direction starts with a zero left
            // factor and a live right factor, retaining the old function.
            if(newPart.rank>oldPart.rank)for(let row=0;row<newPart.columns;row++)for(let k=oldPart.rank;k<newPart.rank;k++){
                weights[newPart.rightOffset+row*newPart.rank+k]=quantize((random()*2-1)*amplitude);
                if((++copied&4095)===0)yield;
            }return;
        }
        for(let row=0;row<oldPart.rows;row++)for(let column=0;column<oldPart.columns;column++){
            weights[newPart.offset+row*newPart.columns+column]=source[oldPart.offset+row*oldPart.columns+column];
            if((++copied&4095)===0)yield;
        }
    }
    function* seedRows(part,start=0){
        if(part.rank!==undefined){
            yield* seedRows({offset:part.leftOffset,rows:part.rows,columns:part.rank},start);
            if(start===0)yield* seedRows({offset:part.rightOffset,rows:part.columns,columns:part.rank});
            return;
        }
        for(let row=start;row<part.rows;row++){
            let nonzero=false;
            for(let column=0;column<part.columns;column++){
                const index=part.offset+row*part.columns+column,value=quantize((random()*2-1)*amplitude);
                weights[index]=value;nonzero||=value!==0;if((++copied&4095)===0)yield;
            }
            // A new hidden unit must have an initial signal so its zero
            // output coefficients can receive a useful first gradient.
            if(!nonzero)weights[part.offset+row*part.columns]=1;
        }
    }
    yield* copyPart(before.embedding,after.embedding);
    for(let b=0;b<c.layers;b++){
        const oldPart=before.blocks[b],newPart=after.blocks[b];
        for(const name of Object.keys(oldPart))yield* copyPart(oldPart[name],newPart[name]);
        if(kind==='ffn'){
            if(featureRow===undefined){yield* seedRows(newPart.gate,c.ffn);yield* seedRows(newPart.up,c.ffn);}
            else{
                // Reuse a trained feature while its new output remains zero.
                // This preserves the complete old function but gives the new
                // output a useful first TRAIN gradient instead of a weak
                // random feature whose update may quantize back to zero.
                for(const name of ['gate','up']){
                    const old=oldPart[name],part=newPart[name],columns=old.rank??old.columns,
                        oldOffset=old.rank===undefined?old.offset:old.leftOffset,
                        offset=part.rank===undefined?part.offset:part.leftOffset,stride=part.rank??part.columns;
                    for(let row=c.ffn;row<next.ffn;row++)for(let k=0;k<columns;k++){
                        weights[offset+row*stride+k]=source[oldOffset+((featureRow+row-c.ffn)%c.ffn)*columns+k];
                        if((++copied&4095)===0)yield;
                    }
                }
                const down=newPart.down;
                if(down.rank!==undefined)weights.fill(0,down.rightOffset+c.ffn*down.rank,down.rightOffset+down.columns*down.rank);
            }
            // New down-projection columns stay zero. Existing columns keep
            // their exact row/column coordinates despite the larger stride.
        }
        yield;
    }
    if(kind==='layer')for(let b=c.layers;b<next.layers;b++){
        const block=after.blocks[b];
        for(const part of [block.attentionNorm,block.ffnNorm])weights.fill(SCALE,part.offset,part.offset+part.length);
        for(const name of ['q','k','v','gate','up'])yield* seedRows(block[name]);
        for(const name of ['o','down'])if(block[name].rank!==undefined){
            const part=block[name];yield* seedRows({offset:part.rightOffset,rows:part.columns,columns:part.rank});
        }
        // Zero attention output and FFN down projections make this entire
        // residual block an identity before any new training is attempted.
        yield;
    }
    yield* copyPart(before.finalNorm,after.finalNorm);
    return {status:'PASS',config:next,weights,beforeParameters:before.parameterCount,afterParameters:after.parameterCount,kind,add};
}
export function grow(input,weights,options={}){
    return drain(growWeights(growthPlan(input,weights,options,false)));
}
export async function growAsync(input,weights,options={}){
    // Capture every scalar and source coefficient before cancellation code or
    // a task yield can mutate the caller's configuration or weight buffer.
    const plan=growthPlan(input,weights,options,true),control=asyncControl({...options});
    try{return await control.run(growWeights(plan));}
    catch(error){if(error instanceof BudgetExpired)return {status:'BUDGET',config:plan.next,weights:null,
        beforeParameters:plan.before.parameterCount,afterParameters:plan.after.parameterCount,kind:plan.kind,add:plan.add};throw error;}
    finally{control.release();}
}
function quantize(x){need(finite(x),'CAUSAL_NUMERICAL_NONFINITE');return Math.max(-32768,Math.min(32767,Math.round(x*SCALE)));}
function ownedWeights(input,map,dequantized=false){
    need(input instanceof (dequantized?Float64Array:Int16Array)&&input.buffer instanceof ArrayBuffer&&input.length===map.parameterCount,'CAUSAL_WEIGHTS_INVALID');
    // Indexed typed-buffer capture avoids an iterator callback per coefficient.
    // The full independent operand still exists before any cancellation hook.
    const result=new Float64Array(input.length);
    for(let i=0;i<result.length;i++){
        const value=dequantized?input[i]:input[i]/SCALE;
        need(finite(value)&&Math.abs(value)<=32.001,'CAUSAL_WEIGHTS_INVALID');result[i]=value;
    }return result;
}
function ownedTokens(input,c,training=false){
    need(input instanceof Uint16Array&&input.buffer instanceof ArrayBuffer,'CAUSAL_TOKENS_INVALID');
    integer(input.length,training?2:1,c.context+(training?1:0),'CAUSAL_TOKENS_INVALID');
    const result=input.slice();for(const id of result)integer(id,0,VOCABULARY-1,'CAUSAL_TOKENS_INVALID');return result;
}
// Optional virtual-instruction boundary. A bridge projects computed outputs
// into owned geometric registers, then observes them; enter reads those same
// registers afresh. Its returned operands, rather than a decorative trace,
// are consumed below. The CPU still executes each instruction's arithmetic.
function geometryBridge(value){
    if(value===undefined)return null;
    need(value&&typeof value==='object'&&!Array.isArray(value),'CAUSAL_GEOMETRY_BRIDGE_INVALID');
    const transition=value.transition,weights=value.weights,beginScope=value.beginScope,endScope=value.endScope;
    need(typeof transition==='function'&&typeof weights==='function','CAUSAL_GEOMETRY_BRIDGE_INVALID');
    need(beginScope===undefined&&endScope===undefined||typeof beginScope==='function'&&typeof endScope==='function','CAUSAL_GEOMETRY_BRIDGE_INVALID');
    // Capture callable references after public input ownership and before the
    // first cancellation callback/task turn. Later method replacement cannot
    // substitute another bridge in an already running operation.
    // Only the actual register-factory closure can omit a duplicate numeric
    // scan: it freshly observes Int16 coordinate weights and divides by1024.
    // Membership is private to that factory, never an input flag or duck type.
    // Its closure does not use this; call it directly so a replaced .bind on
    // that public function cannot substitute a reader after identity capture.
    const coordinateWeights=isCoordinateWeightsReader(weights),coordinateBridge=isCoordinateRegisterBridge(transition,weights,beginScope,endScope);
    return Object.freeze({transition:coordinateBridge?transition:transition.bind(value),weights:coordinateWeights?weights:weights.bind(value),coordinateWeights,coordinateBridge,
        ...(beginScope===undefined?{}:{beginScope:coordinateBridge?beginScope:beginScope.bind(value),endScope:coordinateBridge?endScope:endScope.bind(value)})});
}
function stateSignature(value,seen=new WeakMap(),depth=0){
    need(depth<=16,'CAUSAL_GEOMETRY_STATE_INVALID');
    if(value===null||typeof value!=='object'){
        need(value===null||['number','string','boolean','undefined'].includes(typeof value),'CAUSAL_GEOMETRY_STATE_INVALID');
        return {kind:'scalar',value};
    }
    if(seen.has(value))return seen.get(value);
    if(ArrayBuffer.isView(value)){
        need([Float64Array,Uint16Array,Int16Array].includes(value.constructor)&&value.buffer instanceof ArrayBuffer,'CAUSAL_GEOMETRY_STATE_INVALID');
        const out={kind:'typed',type:value.constructor,length:value.length};seen.set(value,out);return out;
    }
    need(Array.isArray(value)||Object.getPrototypeOf(value)===Object.prototype||Object.getPrototypeOf(value)===null,'CAUSAL_GEOMETRY_STATE_INVALID');
    const out={kind:Array.isArray(value)?'array':'object',keys:Object.keys(value),children:null,...(Array.isArray(value)?{length:value.length}:{})};seen.set(value,out);
    out.children=out.keys.map(key=>stateSignature(value[key],seen,depth+1));return out;
}
function* checkedState(signature,value,seen=new Map()){
    if(signature.kind==='scalar'){need(Object.is(signature.value,value),'CAUSAL_GEOMETRY_STATE_INVALID');return;}
    need(value&&typeof value==='object','CAUSAL_GEOMETRY_STATE_INVALID');
    if(seen.has(signature)){need(seen.get(signature)===value,'CAUSAL_GEOMETRY_STATE_ALIAS_INVALID');return;}
    seen.set(signature,value);
    if(signature.kind==='typed'){
        need(value instanceof signature.type&&value.buffer instanceof ArrayBuffer&&value.length===signature.length,'CAUSAL_GEOMETRY_STATE_INVALID');
        for(let i=0;i<value.length;i++){
            need(finite(value[i])&&(signature.type!==Uint16Array||value[i]<VOCABULARY),'CAUSAL_GEOMETRY_STATE_INVALID');
            if((i&4095)===4095)yield;
        }return;
    }
    need(Array.isArray(value)===(signature.kind==='array')
        &&(signature.kind!=='array'||value.length===signature.length)
        &&Object.keys(value).length===signature.keys.length&&signature.keys.every(key=>Object.hasOwn(value,key)),'CAUSAL_GEOMETRY_STATE_INVALID');
    for(let i=0;i<signature.keys.length;i++)yield* checkedState(signature.children[i],value[signature.keys[i]],seen);
}
function* geometricState(bridge,phase,mode,value){
    if(!bridge)return value;
    const signature=stateSignature(value),iterator=bridge.transition(phase,mode,value);
    need(iterator&&typeof iterator.next==='function'&&typeof iterator[Symbol.iterator]==='function','CAUSAL_GEOMETRY_BRIDGE_INVALID');
    const observed=yield* iterator;yield* checkedState(signature,observed);return observed;
}
function* geometricWeights(bridge,fallback){
    if(!bridge)return fallback;
    const iterator=bridge.weights(fallback);
    need(iterator&&typeof iterator.next==='function'&&typeof iterator[Symbol.iterator]==='function','CAUSAL_GEOMETRY_BRIDGE_INVALID');
    const observed=yield* iterator;
    need(observed instanceof Float64Array&&observed.buffer instanceof ArrayBuffer&&observed.length===fallback.length,'CAUSAL_GEOMETRY_WEIGHTS_INVALID');
    if(bridge.coordinateWeights)return observed;
    for(let i=0;i<observed.length;i++){
        need(finite(observed[i])&&Math.abs(observed[i])<=32.001,'CAUSAL_GEOMETRY_WEIGHTS_INVALID');if((i&4095)===4095)yield;
    }return observed;
}
export function encode(text){need(typeof text==='string'&&new TextEncoder().encode(text).length<=8192,'CAUSAL_TEXT_INVALID');return Uint16Array.from(new TextEncoder().encode(text));}
export function decode(tokens){need(tokens instanceof Uint16Array&&tokens.buffer instanceof ArrayBuffer,'CAUSAL_TOKENS_INVALID');
    for(const token of tokens)integer(token,0,VOCABULARY-1,'CAUSAL_TOKENS_INVALID');
    return new TextDecoder().decode(Uint8Array.from(tokens.filter(token=>token<256)));}

// Every numerical generator yields after bounded projection rows or softmax
// rows. Synchronous reference entrypoints drain it; async UI calls admit real
// task turns every four milliseconds and inspect cancellation at each chunk.
function* linear(x,w,part,rows){const ni=part.columns,no=part.rows,y=new Float64Array(rows*no);
    if(part.rank!==undefined){
        // Consume independent factors directly: no generated dense matrix,
        // including during training. One bounded latent vector is reused.
        const rank=part.rank,z=new Float64Array(rank);
        for(let t=0;t<rows;t++){
            for(let k=0;k<rank;k++){
                let sum=0;for(let i=0;i<ni;i++)sum+=x[t*ni+i]*w[part.rightOffset+i*rank+k];z[k]=sum;
                if((k&15)===15)yield;
            }
            for(let o=0;o<no;o++){
                let sum=0;for(let k=0;k<rank;k++)sum+=z[k]*w[part.leftOffset+o*rank+k];y[t*no+o]=sum;
                if((o&15)===15)yield;
            }
        }return y;
    }
    for(let t=0;t<rows;t++)for(let o=0;o<no;o++){
        let sum=0;for(let i=0;i<ni;i++)sum+=x[t*ni+i]*w[part.offset+o*ni+i];y[t*no+o]=sum;
        if((o&15)===15)yield;
    }return y;}
function* linearBack(x,dy,w,part,rows,gradient){const ni=part.columns,no=part.rows,dx=new Float64Array(rows*ni);
    if(part.rank!==undefined){
        const rank=part.rank,z=new Float64Array(rank),dz=new Float64Array(rank);
        for(let t=0;t<rows;t++){
            dz.fill(0);
            for(let k=0;k<rank;k++){
                let sum=0;for(let i=0;i<ni;i++)sum+=x[t*ni+i]*w[part.rightOffset+i*rank+k];z[k]=sum;
                if((k&15)===15)yield;
            }
            for(let o=0;o<no;o++){
                const d=dy[t*no+o],base=part.leftOffset+o*rank;
                for(let k=0;k<rank;k++){gradient[base+k]+=d*z[k];dz[k]+=d*w[base+k];}
                if((o&15)===15)yield;
            }
            for(let i=0;i<ni;i++){
                const base=part.rightOffset+i*rank;let sum=0;
                for(let k=0;k<rank;k++){gradient[base+k]+=x[t*ni+i]*dz[k];sum+=dz[k]*w[base+k];}
                dx[t*ni+i]=sum;if((i&15)===15)yield;
            }
        }return dx;
    }
    for(let t=0;t<rows;t++)for(let o=0;o<no;o++){
        const d=dy[t*no+o],base=part.offset+o*ni;
        for(let i=0;i<ni;i++){dx[t*ni+i]+=d*w[base+i];gradient[base+i]+=d*x[t*ni+i];}
        if((o&15)===15)yield;
    }return dx;}
function* rms(x,w,part,rows){const width=part.rows,y=new Float64Array(x.length),inverse=new Float64Array(rows);
    for(let t=0;t<rows;t++){
        let sum=0;for(let i=0;i<width;i++)sum+=x[t*width+i]**2;
        const r=inverse[t]=1/Math.sqrt(sum/width+EPSILON);
        for(let i=0;i<width;i++)y[t*width+i]=x[t*width+i]*r*w[part.offset+i];yield;
    }return {x,y,inverse};}
function* rmsBack(cache,dy,w,part,rows,gradient){const width=part.rows,dx=new Float64Array(dy.length);
    for(let t=0;t<rows;t++){
        const base=t*width,r=cache.inverse[t];let dot=0;
        for(let i=0;i<width;i++)dot+=dy[base+i]*w[part.offset+i]*cache.x[base+i];
        for(let i=0;i<width;i++){
            gradient[part.offset+i]+=dy[base+i]*cache.x[base+i]*r;
            dx[base+i]=r*dy[base+i]*w[part.offset+i]-cache.x[base+i]*r*r*r*dot/width;
        }yield;
    }return dx;}
function* rotate(x,c,rows,inverse=false,rowStart=0){const width=c.width,head=width/c.heads;
    for(let t=0;t<rows;t++)for(let h=0;h<c.heads;h++){
        const base=t*width+h*head;
        for(let i=0;i<head;i+=2){const angle=(t+rowStart)*10000**(-i/head)*(inverse?-1:1),co=Math.cos(angle),si=Math.sin(angle),a=x[base+i],b=x[base+i+1];
            x[base+i]=a*co-b*si;x[base+i+1]=a*si+b*co;
        }yield;
    }return x;}
function* attention(q,k,v,c,rows,queryStart=0,queryCount=rows){const width=c.width,head=width/c.heads,scale=1/Math.sqrt(head),
    p=new Float64Array(c.heads*queryCount*rows),y=new Float64Array(queryCount*width);
    for(let h=0;h<c.heads;h++)for(let t=0;t<queryCount;t++){
        const pt=(h*queryCount+t)*rows,last=queryStart+t;let max=-Infinity;
        for(let s=0;s<=last;s++){let dot=0;for(let i=0;i<head;i++)dot+=q[t*width+h*head+i]*k[s*width+h*head+i];p[pt+s]=dot*scale;max=Math.max(max,p[pt+s]);}
        let sum=0;for(let s=0;s<=last;s++){p[pt+s]=Math.exp(p[pt+s]-max);sum+=p[pt+s];}
        for(let s=0;s<=last;s++){p[pt+s]/=sum;for(let i=0;i<head;i++)y[t*width+h*head+i]+=p[pt+s]*v[s*width+h*head+i];}yield;
    }return {q,k,v,p,y,...(queryStart!==0||queryCount!==rows?{queryStart,queryCount}:{})};}
function* attentionBack(cache,dy,c,rows){const width=c.width,head=width/c.heads,scale=1/Math.sqrt(head),
    queryStart=cache.queryStart??0,queryCount=cache.queryCount??rows,
    dq=new Float64Array(queryCount*width),dk=new Float64Array(rows*width),dv=new Float64Array(rows*width),dp=new Float64Array(rows);
    for(let h=0;h<c.heads;h++)for(let t=0;t<queryCount;t++){
        const pt=(h*queryCount+t)*rows,last=queryStart+t;let mean=0;
        for(let s=0;s<=last;s++){
            let dot=0;for(let i=0;i<head;i++){
                const out=t*width+h*head+i,key=s*width+h*head+i;
                dot+=dy[out]*cache.v[key];dv[key]+=cache.p[pt+s]*dy[out];
            }dp[s]=dot;mean+=cache.p[pt+s]*dot;
        }
        for(let s=0;s<=last;s++){
            const ds=cache.p[pt+s]*(dp[s]-mean)*scale;
            for(let i=0;i<head;i++){
                const out=t*width+h*head+i,key=s*width+h*head+i;
                dq[out]+=ds*cache.k[key];dk[key]+=ds*cache.q[out];
            }
        }yield;
    }
    yield* rotate(dq,c,queryCount,true,queryStart);yield* rotate(dk,c,rows,true);return {dq,dk,dv};}
const sigmoid=x=>x>=0?1/(1+Math.exp(-x)):Math.exp(x)/(1+Math.exp(x));
function* evaluate(c,map,w,tokens,training=false,bridge=null,outputSelection=null,documentRead=null){
    ({tokens}=yield* geometricState(bridge,'INPUT','enter',{tokens}));w=yield* geometricWeights(bridge,w);
    const rows=tokens.length,width=c.width,embedding=map.embedding,blocks=[],
        // Only the last block's selected outputs can reach the requested
        // answer loss. Keep every prefix key/value and all earlier blocks;
        // omit last-block prefix queries/FFN outputs with identically zero
        // reverse dependencies. Custom bridges retain their full old tape.
        partialLast=(!bridge||bridge.coordinateBridge)&&outputSelection
            &&(outputSelection.start!==0||outputSelection.count!==rows)?{start:outputSelection.start,count:outputSelection.count}:null;
    let x=new Float64Array(rows*width);
    for(let t=0;t<rows;t++)for(let i=0;i<width;i++)x[t*width+i]=w[embedding.offset+tokens[t]*width+i];
    ({x}=yield* geometricState(bridge,'EMBED','leave',{x}));
    for(const part of map.blocks){
        ({x}=yield* geometricState(bridge,'ATTENTION','enter',{x}));w=yield* geometricWeights(bridge,w);
        let n1=yield* rms(x,w,part.attentionNorm,rows);
        const selectedQueries=partialLast&&part===map.blocks.at(-1),queryStart=selectedQueries?partialLast.start:0,
            queryRows=selectedQueries?partialLast.count:rows,
            queryInput=selectedQueries?n1.y.subarray(queryStart*width,(queryStart+queryRows)*width):n1.y,
            q=yield* linear(queryInput,w,part.q,queryRows),k=yield* linear(n1.y,w,part.k,rows),v=yield* linear(n1.y,w,part.v,rows);
        yield* rotate(q,c,queryRows,false,queryStart);yield* rotate(k,c,rows);
        let att=yield* attention(q,k,v,c,rows,queryStart,queryRows),h1=new Float64Array(queryRows*width);
        if(documentRead&&part===map.blocks[0])att.y.set(documentRead,att.y.length-width);
        const projected=yield* linear(att.y,w,part.o,queryRows);
        for(let i=0;i<h1.length;i++)h1[i]=x[queryStart*width+i]+projected[i];
        // A scoring forward has no reverse pass. Only h1 is consumed at its
        // next instruction; exporting n1/att would allocate coordinate memory
        // for an unreachable backward tape. Training retains its entire tape.
        if(training)({h1,n1,att}=yield* geometricState(bridge,'ATTENTION','leave',{h1,n1,att}));
        else ({h1}=yield* geometricState(bridge,'ATTENTION','leave',{h1}));
        ({h1}=yield* geometricState(bridge,'FFN','enter',{h1}));w=yield* geometricWeights(bridge,w);
        let n2=yield* rms(h1,w,part.ffnNorm,queryRows),gate=yield* linear(n2.y,w,part.gate,queryRows),up=yield* linear(n2.y,w,part.up,queryRows),product=new Float64Array(gate.length);
        for(let i=0;i<product.length;i++)product[i]=gate[i]*sigmoid(gate[i])*up[i];
        const down=yield* linear(product,w,part.down,queryRows);let next=new Float64Array(h1.length);
        for(let i=0;i<next.length;i++)next[i]=h1[i]+down[i];
        if(training)({next,n2,gate,up,product}=yield* geometricState(bridge,'FFN','leave',{next,n2,gate,up,product}));
        else ({next}=yield* geometricState(bridge,'FFN','leave',{next}));
        if(training)blocks.push({part,n1,att,n2,gate,up,product,...(selectedQueries?{selectedRows:partialLast}:{})});x=next;yield;
    }
    ({x}=yield* geometricState(bridge,'OUTPUT','enter',{x}));w=yield* geometricWeights(bridge,w);
    // Attention still sees the complete causal prefix. Answer scoring only
    // consumes selected output rows, so do not project or store logits for
    // prefix positions which cannot enter that score. Row-local RMS and
    // projection keep the full forward's exact arithmetic order.
    const outputRows=outputSelection?.count??rows,selected=outputSelection&&(outputSelection.start!==0||outputRows!==rows),
        outputX=partialLast?x:selected&&!training?x.subarray(outputSelection.start*width,(outputSelection.start+outputRows)*width):x;
    let final=yield* rms(outputX,w,map.finalNorm,partialLast?partialLast.count:training?rows:outputRows);
    const projected=selected&&training&&!partialLast?final.y.subarray(outputSelection.start*width,(outputSelection.start+outputRows)*width):final.y;
    let logits=yield* linear(projected,w,embedding,outputRows);
    if(training)({logits,final}=yield* geometricState(bridge,'OUTPUT','leave',{logits,final}));
    else ({logits}=yield* geometricState(bridge,'OUTPUT','leave',{logits}));
    for(const value of logits)need(finite(value),'CAUSAL_NUMERICAL_NONFINITE');
    return {logits,positions:outputRows,vocabulary:VOCABULARY,...(training?{cache:{blocks,final,tokens,...(partialLast?{partialLast}:{})}}:{})};
}
function supervisedPositions(rows,options){
    const start=integer(options.targetStart??0,0,rows-1,'CAUSAL_TARGET_RANGE_INVALID'),
        count=integer(options.targetCount??rows-start,1,rows-start,'CAUSAL_TARGET_RANGE_INVALID');
    return {start,count};
}
function* derivatives(c,map,w,sequence,selection,bridge=null,scoreRow=null){
    ({sequence}=yield* geometricState(bridge,'SUPERVISION','enter',{sequence}));
    const compact=selection.start!==0||selection.count!==sequence.length-1;
    let result=yield* evaluate(c,map,w,sequence.subarray(0,sequence.length-1),true,bridge,compact?selection:null),
        gradient=new Float64Array(w.length),dy=new Float64Array(result.logits.length);
    ({sequence,logits:result.logits}=yield* geometricState(bridge,'LOSS','enter',{sequence,logits:result.logits}));
    const rows=sequence.length-1,width=c.width,{start,count}=selection;let loss=0,answerLoss=0,correct=true;
    for(let t=0;t<rows;t++){
        // Prefix symbols remain visible to causal attention and receive its
        // gradients, but only selected answer positions contribute a target
        // loss. Unselected logit gradients retain their initial exact zero.
        if(t<start||t>=start+count){yield;continue;}
        const at=(t-(compact?start:0))*VOCABULARY,target=sequence[t+1];let max=-Infinity,sum=0,best=0;
        for(let id=0;id<VOCABULARY;id++){if(result.logits[at+id]>max)best=id;max=Math.max(max,result.logits[at+id]);}
        for(let id=0;id<VOCABULARY;id++){dy[at+id]=Math.exp(result.logits[at+id]-max);sum+=dy[at+id];}
        const value=Math.log(sum)+max-result.logits[at+target];loss+=value/count;
        if(scoreRow){answerLoss+=value;correct&&=best===target;}
        for(let id=0;id<VOCABULARY;id++)dy[at+id]=(dy[at+id]/sum-(id===target?1:0))/count;yield;
    }
    if(scoreRow){scoreRow.loss=answerLoss/count;scoreRow.accuracy=Number(correct);}
    ({dy}=yield* geometricState(bridge,'LOSS','leave',{dy}));
    ({cache:result.cache,dy}=yield* geometricState(bridge,'BACKWARD','enter',{cache:result.cache,dy}));w=yield* geometricWeights(bridge,w);
    const tokens=result.cache.tokens,partialLast=result.cache.partialLast;
    const headInput=compact&&!partialLast?result.cache.final.y.subarray(start*width,(start+count)*width):result.cache.final.y,
        headDx=yield* linearBack(headInput,dy,w,map.embedding,compact?count:rows,gradient);
    let dx=headDx;
    if(compact&&!partialLast){dx=new Float64Array(rows*width);dx.set(headDx,start*width);}
    dx=yield* rmsBack(result.cache.final,dx,w,map.finalNorm,partialLast?partialLast.count:rows,gradient);
    for(let b=result.cache.blocks.length-1;b>=0;b--){
        const cache=result.cache.blocks[b],part=cache.part,ffnRows=cache.selectedRows?cache.selectedRows.count:rows,
            dh1=dx.slice(),dproduct=yield* linearBack(cache.product,dx,w,part.down,ffnRows,gradient),
            dgate=new Float64Array(cache.gate.length),dup=new Float64Array(cache.up.length);
        for(let i=0;i<dproduct.length;i++){const s=sigmoid(cache.gate[i]);
            dgate[i]=dproduct[i]*cache.up[i]*s*(1+cache.gate[i]*(1-s));dup[i]=dproduct[i]*cache.gate[i]*s;}
        const dn2=yield* linearBack(cache.n2.y,dgate,w,part.gate,ffnRows,gradient),dn2b=yield* linearBack(cache.n2.y,dup,w,part.up,ffnRows,gradient);
        for(let i=0;i<dn2.length;i++)dn2[i]+=dn2b[i];
        const add1=yield* rmsBack(cache.n2,dn2,w,part.ffnNorm,ffnRows,gradient);
        for(let i=0;i<dh1.length;i++)dh1[i]+=add1[i];
        const queryStart=cache.selectedRows?cache.selectedRows.start:0,queryRows=cache.selectedRows?cache.selectedRows.count:rows,
            queryInput=cache.selectedRows?cache.n1.y.subarray(queryStart*width,(queryStart+queryRows)*width):cache.n1.y,
            da=yield* linearBack(cache.att.y,dh1,w,part.o,queryRows,gradient),datt=yield* attentionBack(cache.att,da,c,rows),
            queryDx=yield* linearBack(queryInput,datt.dq,w,part.q,queryRows,gradient),
            dn1k=yield* linearBack(cache.n1.y,datt.dk,w,part.k,rows,gradient),dn1v=yield* linearBack(cache.n1.y,datt.dv,w,part.v,rows,gradient),
            dn1=cache.selectedRows?new Float64Array(rows*width):queryDx;
        if(cache.selectedRows)dn1.set(queryDx,queryStart*width);
        for(let i=0;i<dn1.length;i++)dn1[i]+=dn1k[i]+dn1v[i];
        const add0=yield* rmsBack(cache.n1,dn1,w,part.attentionNorm,rows,gradient);
        dx=cache.selectedRows?new Float64Array(rows*width):dh1;if(cache.selectedRows)dx.set(dh1,queryStart*width);
        for(let i=0;i<dx.length;i++)dx[i]+=add0[i];yield;
    }
    for(let t=0;t<rows;t++){for(let i=0;i<width;i++)gradient[map.embedding.offset+tokens[t]*width+i]+=dx[t*width+i];yield;}
    ({gradient}=yield* geometricState(bridge,'BACKWARD','leave',{gradient}));
    let squared=0;for(const value of gradient){need(finite(value),'CAUSAL_NUMERICAL_NONFINITE');squared+=value*value;}
    need(finite(loss)&&finite(squared),'CAUSAL_NUMERICAL_NONFINITE');return {loss,gradients:gradient,gradNorm:Math.sqrt(squared)};
}
function drain(generator){let next;do{next=generator.next();}while(!next.done);return next.value;}
function prepared(input,weights,tokens,training=false,dequantized=false){const c=config(input),map=layout(c),sequence=ownedTokens(tokens,c,training);
    execution(c,map.parameterCount,sequence.length-(training?1:0));return {c,map,w:ownedWeights(weights,map,dequantized),sequence};}
export function forward(input,weights,tokens){const p=prepared(input,weights,tokens);return drain(evaluate(p.c,p.map,p.w,p.sequence));}
export function forwardNext(input,weights,tokens){
    const p=prepared(input,weights,tokens);
    return drain(evaluate(p.c,p.map,p.w,p.sequence,false,null,{start:p.sequence.length-1,count:1})).logits;
}

// Exact first-block final query over the complete byte sequence, up to
// floating point reduction order. Other queries and subsequent blocks use
// the normal local window. This read-only path never allocates a T x T cache.
export function forwardDocument(input,weights,document,prompt=new Uint8Array(),progress=()=>{}){
    need(document instanceof Uint8Array&&document.length>0&&document.length<=4000000
        &&prompt instanceof Uint8Array&&prompt.length<=2048,'CAUSAL_DOCUMENT_INVALID');
    const total=document.length+prompt.length,c=config(input);
    const byte=i=>i<document.length?document[i]:prompt[i-document.length];
    const n=Math.min(total,c.context);
    const tokens=Uint16Array.from({length:n},(_,i)=>byte(total-n+i));
    if(n===total)return forwardNext(c,weights,tokens);
    const {w,map}=prepared(c,weights,tokens),part=map.blocks[0],d=c.width,head=d/c.heads;
    // At depth zero K and V are functions of one byte before RoPE, even
    // for a factorized projection. Reuse the exact decoder arithmetic.
    const embeddings=w.subarray(map.embedding.offset,map.embedding.offset+256*d);
    const norm=drain(rms(embeddings,w,part.attentionNorm,256)).y;
    const keys=drain(linear(norm,w,part.k,256)),values=drain(linear(norm,w,part.v,256));
    const last=byte(total-1)*d,q=drain(linear(norm.subarray(last,last+d),w,part.q,1));
    drain(rotate(q,c,1,false,total-1));
    const max=new Float64Array(c.heads).fill(-Infinity),sums=new Float64Array(c.heads);
    const y=new Float64Array(d),scale=1/Math.sqrt(head);
    const freq=Float64Array.from({length:head/2},(_,i)=>10000**(-2*i/head));
    const cos=new Float64Array(freq.length),sin=new Float64Array(freq.length);
    for(let t=0;t<total;t++){
        if(!(t&65535))progress(t/total);
        const base=byte(t)*d;
        for(let j=0;j<freq.length;j++){
            const angle=t*freq[j];cos[j]=Math.cos(angle);sin[j]=Math.sin(angle);
        }
        for(let h=0;h<c.heads;h++){
            const off=h*head;
            let dot=0;
            for(let j=0;j<freq.length;j++){
                const i=off+2*j,a=keys[base+i],b=keys[base+i+1];
                dot+=q[i]*(a*cos[j]-b*sin[j]);dot+=q[i+1]*(a*sin[j]+b*cos[j]);
            }
            const score=dot*scale,top=Math.max(max[h],score);
            const carry=Math.exp(max[h]-top),add=Math.exp(score-top);
            sums[h]=sums[h]*carry+add;max[h]=top;
            for(let i=off;i<off+head;i++)y[i]=y[i]*carry+add*values[base+i];
        }
    }
    for(let i=0;i<d;i++)y[i]/=sums[Math.floor(i/head)];
    return drain(evaluate(c,map,w,tokens,false,null,{start:n-1,count:1},y)).logits;
}
export function lossAndGradients(input,weights,tokens,options={}){
    fields(options,['targetStart','targetCount'],'CAUSAL_TARGET_OPTIONS_INVALID');
    const settings={targetStart:options.targetStart,targetCount:options.targetCount},p=prepared(input,weights,tokens,true,true),
        selection=supervisedPositions(p.sequence.length-1,settings);
    return drain(derivatives(p.c,p.map,p.w,p.sequence,selection));
}
function trainingOptions(options,asynchronous=false){fields(options,['learningRate','clipNorm','shouldCancel','budgetMs','targetStart','targetCount',...(asynchronous?['geometryBridge']:[])],'CAUSAL_TRAIN_OPTIONS_INVALID');
    const learningRate=options.learningRate??.1,clipNorm=options.clipNorm??1;
    need(finite(learningRate)&&learningRate>0&&learningRate<=4,'CAUSAL_LEARNING_RATE_INVALID');need(finite(clipNorm)&&clipNorm>0&&clipNorm<=100,'CAUSAL_CLIP_NORM_INVALID');
    return {learningRate,clipNorm,targetStart:options.targetStart,targetCount:options.targetCount};}
function* update(w,result,options,bridge=null){
    let gradients=result.gradients,gradNorm=result.gradNorm;
    if(bridge){
        ({gradients}=yield* geometricState(bridge,'UPDATE','enter',{gradients}));w=yield* geometricWeights(bridge,w);
        let squared=0;for(let i=0;i<gradients.length;i++){squared+=gradients[i]*gradients[i];if((i&4095)===4095)yield;}
        need(finite(squared),'CAUSAL_NUMERICAL_NONFINITE');gradNorm=Math.sqrt(squared);
    }
    const fraction=gradNorm>options.clipNorm?options.clipNorm/gradNorm:1;let weights=new Int16Array(w.length);
    for(let i=0;i<w.length;i++){
        weights[i]=quantize(w[i]-options.learningRate*fraction*gradients[i]);
        if((i&4095)===4095)yield;
    }
    ({weights}=yield* geometricState(bridge,'UPDATE','leave',{weights}));
    return {status:'PASS',weights,loss:result.loss,gradNorm};}
export function trainStep(input,weights,tokens,options={}){
    const settings=trainingOptions(options),p=prepared(input,weights,tokens,true),selection=supervisedPositions(p.sequence.length-1,settings);
    return drain(update(p.w,drain(derivatives(p.c,p.map,p.w,p.sequence,selection)),settings));
}
const BATCH_GROUPS=new Set(['language','arithmetic','logic','geometry','science','state','replay']);
const MAX_DOMAIN_GRADIENT_BYTES=16*1024*1024;
// One rank component is a complete outer product, not a row of the dense
// matrix. A sweep visits both sides of each projection without allocating W.
const PROJECTIONS=['q','k','v','o','gate','up','down'];
export function factorComponentCount(c){
    if(!Number.isInteger(c?.factorRank)||c.factorRank<1||c.factorRank>1024
        ||!Number.isInteger(c.layers)||c.layers<1||c.layers>24||!Number.isInteger(c.ffn)||c.ffn<8||c.ffn>4096)return 0;
    return c.layers*(4*c.factorRank+3*Math.min(c.ffn,c.factorRank));
}
export function isFactorMask(kind,c){
    return typeof kind==='string'&&/^factor-(0|[1-9][0-9]{0,5})$/.test(kind)
        &&Number(kind.slice(7))<factorComponentCount(c);
}
export function factorComponent(c,kind){
    need(isFactorMask(kind,c),'CAUSAL_BATCH_GRADIENT_MASK_INVALID');
    const index=Number(kind.slice(7)),layer=index%c.layers,ordinal=Math.floor(index/c.layers),
        common=Math.min(c.ffn,c.factorRank)*7,
        name=PROJECTIONS[ordinal<common?ordinal%7:(ordinal-common)%4],
        k=ordinal<common?Math.floor(ordinal/7):Math.min(c.ffn,c.factorRank)+Math.floor((ordinal-common)/4);
    const part=layout(c).blocks[layer][name];
    return {layer,name,k,part};
}
// Only this one outer product can have changed in an admitted component
// trial. Count the resulting matrix differences exactly, including zeroes
// and reciprocal rescalings, without materialising a rows x columns array.
export function factorChanges(rows,oldPair,newPair){
    need(oldPair instanceof Int16Array&&newPair instanceof Int16Array&&oldPair.length===newPair.length
        &&Number.isInteger(rows)&&rows>0&&rows<oldPair.length&&oldPair.length<=5120,'CAUSAL_FACTOR_PAIR_INVALID');
    let coefficients=0,nonzero=0,entries=0;
    const ratios=new Map();
    // Two distinct fractions of signed16 integers differ by at least
    // 1/32768², greater than a double ULP anywhere in the possible range.
    const ratio=(a,b)=>b===0?Infinity:a/b;
    for(let i=0;i<oldPair.length;i++){
        const a=oldPair[i],b=newPair[i];if(a!==b)coefficients++;
        if(!a&&!b)continue;
        if(i<rows){
            const key=ratio(a,b);ratios.set(key,(ratios.get(key)??0)+1);nonzero++;
        }else entries+=nonzero-(ratios.get(ratio(b,a))??0);
    }
    return {coefficients,entries};
}
function batchGradientMask(c,map,kind,growthBase){
    const component=isFactorMask(kind,c);
    need(component||['all','norm','norm-growth'].includes(kind),'CAUSAL_BATCH_GRADIENT_MASK_INVALID');
    need(kind==='norm-growth'||growthBase===undefined,'CAUSAL_BATCH_GROWTH_BASE_INVALID');
    if(kind==='all')return null;
    let base=null;
    if(kind==='norm-growth'){
        fields(growthBase,['ffn','layers'],'CAUSAL_BATCH_GROWTH_BASE_INVALID');
        base={ffn:integer(growthBase.ffn,8,c.ffn,'CAUSAL_BATCH_GROWTH_BASE_INVALID'),
            layers:integer(growthBase.layers,1,c.layers,'CAUSAL_BATCH_GROWTH_BASE_INVALID')};
        need((base.ffn<c.ffn)!==(base.layers<c.layers),'CAUSAL_BATCH_GROWTH_BASE_INVALID');
        config({...c,...base});
    }
    const mask=new Uint8Array(map.parameterCount),include=part=>mask.fill(1,part.offset,part.offset+part.length);
    if(component){
        const {part,k}=factorComponent(c,kind);
        for(let i=part.offset+k;i<part.offset+part.length;i+=part.rank)mask[i]=1;
        return mask;
    }
    include(map.finalNorm);
    for(let b=0;b<map.blocks.length;b++){
        const block=map.blocks[b];include(block.attentionNorm);include(block.ffnNorm);
        if(!base)continue;
        if(b>=base.layers){
            // A new residual block has zero output factors. Its already
            // seeded input factors remain fixed during this first update.
            for(const name of ['o','down']){
                const part=block[name];
                if(part.rank===undefined)include(part);
                else mask.fill(1,part.leftOffset,part.rightOffset);
            }
        }else if(base.ffn<c.ffn){
            const part=block.down;
            if(part.rank!==undefined)mask.fill(1,part.rightOffset+base.ffn*part.rank,part.rightOffset+part.columns*part.rank);
            else for(let row=0;row<part.rows;row++)mask.fill(1,part.offset+row*part.columns+base.ffn,part.offset+(row+1)*part.columns);
        }
    }
    return mask;
}
// Read-only planning for the same bounded batch update, including native
// execution. Keep one mask builder so either executor permits exactly the
// same coefficients. Every returned non-default mask is caller-owned.
export function batchParameterMask(input={},options={}){
    fields(options,['gradientMask','growthBase'],'CAUSAL_BATCH_OPTIONS_INVALID');
    const c=config(input),map=layout(c);execution(c,map.parameterCount);
    return batchGradientMask(c,map,options.gradientMask===undefined?'all':options.gradientMask,options.growthBase);
}
function prepareBatch(input,weights,examples,options,asynchronous=false){
    fields(options,['learningRate','clipNorm','shouldCancel','budgetMs','gradientStrategy','gradientMask','growthBase',...(asynchronous?['geometryBridge']:[])],'CAUSAL_BATCH_OPTIONS_INVALID');
    const gradientStrategy=options.gradientStrategy===undefined?'mean':options.gradientStrategy;
    need(gradientStrategy==='mean'||gradientStrategy==='domain-minnorm','CAUSAL_BATCH_GRADIENT_STRATEGY_INVALID');
    const {gradientStrategy:unused,gradientMask='all',growthBase,...training}=options,
        settings=trainingOptions(training,asynchronous),c=config(input),map=layout(c),owned=[],groupCounts=new Map();
    execution(c,map.parameterCount);
    const mask=batchGradientMask(c,map,gradientMask,growthBase);
    need(Array.isArray(examples)&&examples.length>=1&&examples.length<=32,'CAUSAL_BATCH_EXAMPLES_INVALID');
    for(const example of examples){
        need(example&&typeof example==='object'&&!Array.isArray(example)
            &&Object.keys(example).sort().join('|')==='group|targetCount|targetStart|tokens','CAUSAL_BATCH_EXAMPLE_INVALID');
        const group=example.group,targetStart=example.targetStart,targetCount=example.targetCount,
            sequence=ownedTokens(example.tokens,c,true);
        need(BATCH_GROUPS.has(group),'CAUSAL_BATCH_GROUP_INVALID');
        integer(targetStart,0,sequence.length-2,'CAUSAL_TARGET_RANGE_INVALID');
        integer(targetCount,1,sequence.length-1-targetStart,'CAUSAL_TARGET_RANGE_INVALID');
        execution(c,map.parameterCount,sequence.length-1);
        owned.push({group,sequence,selection:{start:targetStart,count:targetCount}});
        groupCounts.set(group,(groupCounts.get(group)??0)+1);
    }
    // Domain balancing owns one mean vector per present training area. Check
    // its complete footprint before the parameter observation or allocation.
    if(gradientStrategy==='domain-minnorm')need(groupCounts.size*map.parameterCount*8<=MAX_DOMAIN_GRADIENT_BYTES,'CAUSAL_BATCH_DOMAIN_BYTE_LIMIT');
    return {c,map,w:ownedWeights(weights,map),examples:owned,groupCounts,settings,gradientStrategy,mask};
}
const MAX_GRADIENT_SHARD_BYTES=16*1024*1024;
function ownedGradientShards(prepared,shards){
    need(Array.isArray(shards)&&shards.length===prepared.examples.length,'CAUSAL_BATCH_SHARDS_INVALID');
    const captured=[];let bytes=0;
    for(let index=0;index<shards.length;index++){
        const shard=shards[index];
        need(shard&&typeof shard==='object'&&!Array.isArray(shard)
            &&Object.keys(shard).sort().join('|')==='accuracy|answerLoss|gradients|group|loss','CAUSAL_BATCH_SHARD_INVALID');
        const {gradients,loss,answerLoss,accuracy,group}=shard;
        need(group===prepared.examples[index].group,'CAUSAL_BATCH_SHARD_ORDER_INVALID');
        need(gradients instanceof Float64Array&&gradients.buffer instanceof ArrayBuffer
            &&gradients.length===prepared.w.length,'CAUSAL_BATCH_SHARD_GRADIENTS_INVALID');
        need(finite(loss)&&loss>=0&&finite(answerLoss)&&answerLoss>=0&&(accuracy===0||accuracy===1),'CAUSAL_BATCH_SHARD_SCORE_INVALID');
        bytes+=gradients.byteLength;need(bytes<=MAX_GRADIENT_SHARD_BYTES,'CAUSAL_BATCH_SHARD_BYTE_LIMIT');
        captured.push({gradients,loss,answerLoss,accuracy,group});
    }
    // Validate the entire receipt budget before copying. The final owner is
    // established before cancellation callbacks or cooperative task turns.
    return captured.map(shard=>{
        const gradients=new Float64Array(shard.gradients);
        for(const value of gradients)need(finite(value),'CAUSAL_NUMERICAL_NONFINITE');
        return {...shard,gradients};
    });
}
function* domainDirection(domainGradients,gradients,bridge,mask=null){
    // These are actual training-only domain means. Read the coordinate-backed
    // vectors before constructing their small Gram matrix; validation examples
    // never enter this direction or its bounded coefficient search.
    ({domainGradients}=yield* geometricState(bridge,'DOMAIN','enter',{domainGradients}));
    if(mask){
        // Balance the directions that this update can actually take. A
        // minimum-norm direction in discarded coordinates need not protect
        // the training domains after projection onto the permitted cells.
        for(const domain of domainGradients)for(let i=0;i<domain.length;i++){
            need(finite(domain[i]),'CAUSAL_NUMERICAL_NONFINITE');
            if(!mask[i])domain[i]=0;if((i&4095)===4095)yield;
        }
        ({domainGradients}=yield* geometricState(bridge,'DOMAIN','leave',{domainGradients}));
        ({domainGradients}=yield* geometricState(bridge,'DOMAIN','enter',{domainGradients}));
    }
    const n=domainGradients.length;let gram=new Float64Array(n*n),coefficients=new Float64Array(n).fill(1/n);
    for(let row=0;row<n;row++)for(let column=0;column<=row;column++){
        let value=0;for(let i=0;i<gradients.length;i++){
            value+=domainGradients[row][i]*domainGradients[column][i];if((i&4095)===4095)yield;
        }
        need(finite(value),'CAUSAL_NUMERICAL_NONFINITE');gram[row*n+column]=gram[column*n+row]=value;
    }
    ({gram,coefficients}=yield* geometricState(bridge,'BALANCE','leave',{gram,coefficients}));
    ({gram,coefficients}=yield* geometricState(bridge,'BALANCE','enter',{gram,coefficients}));
    function validCoefficients(){
        let sum=0;for(const value of coefficients){need(finite(value)&&value>=0&&value<=1,'CAUSAL_BATCH_BALANCE_INVALID');sum+=value;}
        need(Math.abs(sum-1)<=1e-8,'CAUSAL_BATCH_BALANCE_INVALID');
    }
    validCoefficients();
    // Frank-Wolfe minimizes the squared norm inside the convex hull of the
    // domain gradients. Unlike a plain mean, its direction accounts for
    // conflicting areas without learning from a held-out answer or relaxing
    // admission. The iteration bound and all vector loops are cooperative.
    const products=new Float64Array(n);
    for(let iteration=0;iteration<2048;iteration++){
        let squared=0,least=Infinity,index=0;
        for(let row=0;row<n;row++){
            let value=0;for(let column=0;column<n;column++)value+=gram[row*n+column]*coefficients[column];
            need(finite(value),'CAUSAL_NUMERICAL_NONFINITE');products[row]=value;squared+=value*coefficients[row];
            if(value<least){least=value;index=row;}
        }
        const gap=squared-least;need(finite(squared)&&finite(gap),'CAUSAL_NUMERICAL_NONFINITE');
        if(gap<=1e-10)break;
        const denominator=squared+gram[index*n+index]-2*least;
        need(finite(denominator)&&denominator>0,'CAUSAL_BATCH_BALANCE_INVALID');
        const fraction=Math.min(1,Math.max(0,gap/denominator));
        for(let row=0;row<n;row++)coefficients[row]*=1-fraction;
        coefficients[index]+=fraction;if((iteration&31)===31)yield;
    }
    ({gram,coefficients}=yield* geometricState(bridge,'BALANCE','leave',{gram,coefficients}));
    ({gram,coefficients}=yield* geometricState(bridge,'BALANCE','enter',{gram,coefficients}));
    validCoefficients();
    for(let i=0;i<gradients.length;i++){
        let value=0;for(let row=0;row<n;row++)value+=coefficients[row]*domainGradients[row][i];
        need(finite(value),'CAUSAL_NUMERICAL_NONFINITE');gradients[i]=value;if((i&4095)===4095)yield;
    }
    ({gradients}=yield* geometricState(bridge,'ACCUMULATE','leave',{gradients}));return gradients;
}
function* batchDerivatives(prepared,bridge=null,shards=null){
    const {c,map,w,examples,groupCounts}=prepared,groups={},balanced=prepared.gradientStrategy==='domain-minnorm',
        domainNames=balanced?[...groupCounts.keys()]:null;
    let gradients=new Float64Array(w.length),domainGradients=balanced?domainNames.map(()=>new Float64Array(w.length)):null,loss=0;
    ({gradients}=yield* geometricState(bridge,'ACCUMULATE','leave',{gradients}));
    if(balanced)({domainGradients}=yield* geometricState(bridge,'DOMAIN','leave',{domainGradients}));
    for(let index=0;index<examples.length;index++){
        const scoped=!!bridge?.beginScope,scope=scoped?bridge.beginScope():null;
        try{
        const example=examples[index];
        // Every example sees the same initial weights. Accumulate one mean
        // gradient, with equal domain weight even for unequal group sizes.
        const scoreRow={},metric=groups[example.group]??={loss:0,accuracy:0,examples:0};
        let current;
        if(shards){
            // The serial derivative sums loss/count per target, while its
            // score divides the sum at the end. Keep both rounding paths.
            const shard=shards[index];scoreRow.loss=shard.answerLoss;scoreRow.accuracy=shard.accuracy;
            current={loss:shard.loss,gradients:shard.gradients};
        }else current=yield* derivatives(c,map,w,example.sequence,example.selection,bridge,scoreRow);
        let currentGradient=current.gradients;
        metric.loss+=scoreRow.loss;metric.accuracy+=scoreRow.accuracy;metric.examples++;
        const domainIndex=balanced?domainNames.indexOf(example.group):-1;
        let domainGradient=balanced?domainGradients[domainIndex]:null;
        if(balanced)({currentGradient,domainGradient}=yield* geometricState(bridge,'DOMAIN','enter',{currentGradient,domainGradient}));
        else ({gradients,currentGradient}=yield* geometricState(bridge,'ACCUMULATE','enter',{gradients,currentGradient}));
        // The group count is invariant for this whole derivative vector.
        // Keep the original division/order, without repeating a Map lookup
        // for every independently stored coefficient.
        const groupCount=groupCounts.get(example.group),fraction=1/(groupCounts.size*groupCount);loss+=current.loss*fraction;
        for(let i=0;i<gradients.length;i++){
            if(balanced)domainGradient[i]+=currentGradient[i]/groupCount;
            else gradients[i]+=fraction*currentGradient[i];
            if((i&4095)===4095)yield;
        }
        if(balanced){({domainGradient}=yield* geometricState(bridge,'DOMAIN','leave',{domainGradient}));domainGradients[domainIndex]=domainGradient;}
        else ({gradients}=yield* geometricState(bridge,'ACCUMULATE','leave',{gradients}));
        current=null;yield; // Release the local derivative before the next row.
        }finally{if(scoped)bridge.endScope(scope);}
    }
    if(balanced)gradients=yield* domainDirection(domainGradients,gradients,bridge,prepared.mask);
    ({gradients}=yield* geometricState(bridge,'ACCUMULATE','enter',{gradients}));
    if(prepared.mask){
        // The balanced means already use this subspace. Apply the same
        // restriction to the plain mean, and reassert it after geometric
        // observation before clipping or updating.
        for(let i=0;i<gradients.length;i++){
            need(finite(gradients[i]),'CAUSAL_NUMERICAL_NONFINITE');
            if(!prepared.mask[i])gradients[i]=0;if((i&4095)===4095)yield;
        }
        ({gradients}=yield* geometricState(bridge,'ACCUMULATE','leave',{gradients}));
        ({gradients}=yield* geometricState(bridge,'ACCUMULATE','enter',{gradients}));
    }
    let squared=0;for(let i=0;i<gradients.length;i++){
        need(finite(gradients[i]),'CAUSAL_NUMERICAL_NONFINITE');squared+=gradients[i]*gradients[i];if((i&4095)===4095)yield;
    }
    for(const metric of Object.values(groups)){metric.loss/=metric.examples;metric.accuracy/=metric.examples;}
    const values=Object.values(groups),before={loss:values.reduce((sum,value)=>sum+value.loss,0)/values.length,
        accuracy:values.reduce((sum,value)=>sum+value.accuracy,0)/values.length,examples:examples.length,groups,
        scope:'Teacher-forced answer-byte loss and exact-byte accuracy; macro average over present knowledge groups.'};
    need(finite(loss)&&finite(squared),'CAUSAL_NUMERICAL_NONFINITE');return {loss,gradients,gradNorm:Math.sqrt(squared),before};
}
function batchReceipt(result,prepared,before=null){return {...result,examples:prepared.examples.length,groups:[...prepared.groupCounts.keys()],before};}
export function trainBatch(input,weights,examples,options={}){
    const prepared=prepareBatch(input,weights,examples,options),result=drain(batchDerivatives(prepared));
    return batchReceipt(drain(update(prepared.w,result,prepared.settings)),prepared,result.before);
}
export async function trainBatchAsync(input,weights,examples,options={}){
    // All coefficients, token arrays, masks and group labels are owned before
    // cancellation callbacks or cooperative task turns can inspect them.
    const prepared=prepareBatch(input,weights,examples,options,true),bridge=geometryBridge(options.geometryBridge),control=asyncControl({...options});
    try{const result=await control.run(batchDerivatives(prepared,bridge));
        return batchReceipt(await control.run(update(prepared.w,result,prepared.settings,bridge)),prepared,result.before);
    }catch(error){if(error instanceof BudgetExpired)return batchReceipt({status:'BUDGET',weights:null,loss:null,gradNorm:null},prepared);throw error;}
    finally{control.release();}
}
export async function gradientBatchAsync(input,weights,examples,options={}){
    const prepared=prepareBatch(input,weights,examples,options,true),bridge=geometryBridge(options.geometryBridge),control=asyncControl({...options});
    try{const result=await control.run(batchDerivatives(prepared,bridge));
        return {status:'PASS',gradients:result.gradients,before:result.before,loss:result.loss,gradNorm:result.gradNorm};
    }catch(error){if(error instanceof BudgetExpired)return {status:'BUDGET',gradients:null,before:null,loss:null,gradNorm:null};throw error;}
    finally{control.release();}
}
export async function trainBatchFromGradientsAsync(input,weights,examples,shards,options={}){
    const prepared=prepareBatch(input,weights,examples,options,true),ownedShards=ownedGradientShards(prepared,shards),
        bridge=geometryBridge(options.geometryBridge),control=asyncControl({...options});
    // Only the transport binds each receipt to its original token row. This
    // reducer accepts that exact order, reuses geometric ACCUMULATE, and clips
    // once after the complete macro-average; it never updates per shard.
    try{const result=await control.run(batchDerivatives(prepared,bridge,ownedShards));
        return batchReceipt(await control.run(update(prepared.w,result,prepared.settings,bridge)),prepared,result.before);
    }catch(error){if(error instanceof BudgetExpired)return batchReceipt({status:'BUDGET',weights:null,loss:null,gradNorm:null},prepared);throw error;}
    finally{control.release();}
}
function asyncControl(options){
    const shouldCancel=options.shouldCancel,budgetMs=options.budgetMs??15000;
    need(shouldCancel===undefined||typeof shouldCancel==='function','CAUSAL_CANCEL_INVALID');
    need(finite(budgetMs)&&budgetMs>=0&&budgetMs<=3600000,'CAUSAL_BUDGET_INVALID');
    const started=clock(),task=createCooperativeTask();let lastYield=started;
    const guard=()=>{if(shouldCancel?.())throw new Error('GEOMETRIC_CANCELLED');if(budgetMs>0&&clock()-started>=budgetMs)throw new BudgetExpired();};
    return {guard,release:()=>task.close(),async run(generator){let next,failure=null;
        try{do{guard();next=generator.next();
            if(!next.done&&clock()-lastYield>=4){await task.yield();lastYield=clock();guard();}}while(!next.done);guard();return next.value;
        }catch(error){failure=error;throw error;}
        finally{if(!next?.done&&typeof generator.return==='function')try{generator.return();}catch(error){if(!failure)throw error;}}},
        async turn(){guard();await task.yield();lastYield=clock();guard();}};
}
class BudgetExpired extends Error{}
export async function forwardAsync(input,weights,tokens,options={}){
    fields(options,['shouldCancel','budgetMs','geometryBridge'],'CAUSAL_FORWARD_OPTIONS_INVALID');
    const p=prepared(input,weights,tokens),bridge=geometryBridge(options.geometryBridge),control=asyncControl({...options});
    try{return {status:'PASS',...await control.run(evaluate(p.c,p.map,p.w,p.sequence,false,bridge))};}
    catch(error){if(error instanceof BudgetExpired)return {status:'BUDGET',logits:null,positions:p.sequence.length,vocabulary:VOCABULARY};throw error;}
    finally{control.release();}
}
export async function forwardSelectedAsync(input,weights,tokens,options={}){
    fields(options,['targetStart','targetCount','shouldCancel','budgetMs','geometryBridge'],'CAUSAL_FORWARD_OPTIONS_INVALID');
    const p=prepared(input,weights,tokens),selection=supervisedPositions(p.sequence.length,{targetStart:options.targetStart,targetCount:options.targetCount}),
        bridge=geometryBridge(options.geometryBridge),control=asyncControl({...options});
    try{return {status:'PASS',...await control.run(evaluate(p.c,p.map,p.w,p.sequence,false,bridge,selection))};}
    catch(error){if(error instanceof BudgetExpired)return {status:'BUDGET',logits:null,positions:selection.count,vocabulary:VOCABULARY};throw error;}
    finally{control.release();}
}
export async function trainStepAsync(input,weights,tokens,options={}){
    const settings=trainingOptions(options,true),p=prepared(input,weights,tokens,true),selection=supervisedPositions(p.sequence.length-1,settings),
        bridge=geometryBridge(options.geometryBridge),control=asyncControl({...options});
    try{const result=await control.run(derivatives(p.c,p.map,p.w,p.sequence,selection,bridge));return await control.run(update(p.w,result,settings,bridge));}
    catch(error){if(error instanceof BudgetExpired)return {status:'BUDGET',weights:null,loss:null,gradNorm:null};throw error;}
    finally{control.release();}
}
export async function generateAsync(input,weights,prompt,options={}){
    fields(options,['maxTokens','temperature','seed','shouldCancel','budgetMs','geometryBridge'],'CAUSAL_GENERATE_OPTIONS_INVALID');
    const maxTokens=integer(options.maxTokens??32,1,128,'CAUSAL_GENERATE_LENGTH_INVALID'),temperature=options.temperature??0;
    need(finite(temperature)&&temperature>=0&&temperature<=4,'CAUSAL_TEMPERATURE_INVALID');
    const c=config(input),map=layout(c),bytes=encode(prompt);
    // Reject unsupported capacity before inspecting or copying the supplied
    // parameter buffer: a valid large layout must not allocate a huge mirror.
    execution(c,map.parameterCount,Math.min(c.context,bytes.length+1));
    const w=ownedWeights(weights,map),ids=[BOS,...bytes],generated=[],random=randomSource(options.seed??1),
        bridge=geometryBridge(options.geometryBridge),control=asyncControl({...options});
    const result=status=>({status,text:decode(Uint16Array.from(generated)),tokens:Uint16Array.from(generated),generatedTokens:generated.length});
    try{
        for(let n=0;n<maxTokens;n++){
            // Generation consumes only the last row. Custom bridges may inspect
            // or modify earlier rows, so preserve their complete forward tape.
            const sequence=Uint16Array.from(ids.slice(-c.context)),
                selection=!bridge||bridge.coordinateBridge?{start:sequence.length-1,count:1}:null,
                out=await control.run(evaluate(c,map,w,sequence,false,bridge,selection)),at=(out.positions-1)*VOCABULARY;
            let selected=0,max=-Infinity;
            for(let id=0;id<VOCABULARY;id++)if(id!==BOS&&out.logits[at+id]>max){max=out.logits[at+id];selected=id;}
            if(temperature>0){const probabilities=new Float64Array(VOCABULARY);let sum=0;
                for(let id=0;id<VOCABULARY;id++)if(id!==BOS){probabilities[id]=Math.exp((out.logits[at+id]-max)/temperature);sum+=probabilities[id];}
                let draw=random()*sum;for(let id=0;id<VOCABULARY;id++){draw-=probabilities[id];if(draw<=0&&id!==BOS){selected=id;break;}}
            }
            generated.push(selected);ids.push(selected);if(selected===EOS)break;await control.turn();
        }control.guard();return result('PASS');
    }catch(error){if(error instanceof BudgetExpired)return result('BUDGET');throw error;}
    finally{control.release();}
}
