/* Structured W=F F^T. v1 observes XYZ; v2 accepts up to 32 geometry/motion
 * channels. Entries are derived relationships with rank at most channels. */
export const MATRIX_SCHEMA='gg.cloud-gpu.matrix-request.v1';
export const MATRIX_FEATURE_SCHEMA='gg.cloud-gpu.matrix-request.v2';
export const MAX_POINTS=8192,MAX_CHANNELS=32,DENSE_LIMIT=256;
const now=()=>globalThis.performance?.now?.()??Date.now();
function need(ok,code){if(!ok)throw new RangeError(code);}
function integer(v,lo,hi,code){need(Number.isSafeInteger(v)&&v>=lo&&v<=hi,code);return v;}
function number(v,bound,code){need(typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=bound&&Math.fround(v)===v,code);return v;}
export function encodeFloat32(values){
    need(values instanceof Float32Array&&values.length<=MAX_POINTS*MAX_CHANNELS,'MATRIX_ENCODING_INVALID');
    const bytes=new Uint8Array(values.length*4),view=new DataView(bytes.buffer);
    for(let i=0;i<values.length;i++)view.setFloat32(i*4,values[i],true);
    let text='';for(let i=0;i<bytes.length;i+=16384)text+=String.fromCharCode(...bytes.subarray(i,i+16384));return btoa(text);
}
export function decodeFloat32(text,count,bound=Infinity){
    integer(count,1,MAX_POINTS*MAX_CHANNELS,'MATRIX_ENCODING_COUNT_INVALID');
    need(typeof text==='string'&&text.length===4*Math.ceil(count*4/3)&&/^[A-Za-z0-9+/]*={0,2}$/.test(text),'MATRIX_ENCODING_INVALID');
    let raw;try{raw=atob(text);}catch{throw new RangeError('MATRIX_ENCODING_INVALID');}
    need(raw.length===count*4&&btoa(raw)===text,'MATRIX_ENCODING_INVALID');
    const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0)),view=new DataView(bytes.buffer),out=new Float32Array(count);
    for(let i=0;i<count;i++)out[i]=number(view.getFloat32(i*4,true),bound,'MATRIX_ENCODING_VALUE_INVALID');return out;
}
function data(request){
    need(request&&typeof request==='object'&&!Array.isArray(request),'MATRIX_REQUEST_FIELDS_INVALID');
    const fields=Object.keys(request).sort().join('|');
    if(request.schema===MATRIX_SCHEMA){
        need(fields==='input|positions|schema','MATRIX_REQUEST_FIELDS_INVALID');need(Array.isArray(request.input),'MATRIX_INPUT_INVALID');
        const count=integer(request.input.length,1,MAX_POINTS,'MATRIX_POINT_COUNT_INVALID');
        need(Array.isArray(request.positions)&&request.positions.length===count*3,'MATRIX_POSITIONS_INVALID');
        for(const v of request.positions)number(v,16,'MATRIX_POSITIONS_INVALID');for(const v of request.input)number(v,1,'MATRIX_INPUT_INVALID');
        return {count,channels:3,features:request.positions,input:request.input};
    }
    need(request.schema===MATRIX_FEATURE_SCHEMA,'MATRIX_REQUEST_SCHEMA_INVALID');
    need(fields==='channels|count|features|input|schema','MATRIX_REQUEST_FIELDS_INVALID');
    const count=integer(request.count,1,MAX_POINTS,'MATRIX_POINT_COUNT_INVALID'),channels=integer(request.channels,1,MAX_CHANNELS,'MATRIX_CHANNEL_COUNT_INVALID');
    return {count,channels,features:decodeFloat32(request.features,count*channels,16),input:decodeFloat32(request.input,count,1)};
}
export function validateRequest(request){data(request);return request;}
export function requestShape(request){const {count,channels}=data(request);return {count,channels};}
export function featureArray(request){return Float32Array.from(data(request).features);}
export function inputArray(request){return Float32Array.from(data(request).input);}
function canonical(values,bound,code){
    need(Array.isArray(values)||values instanceof Float32Array,code);
    return Array.from(values,v=>{need(typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=bound,code);return Math.fround(v);});
}
export function createRequest({positions,input}={}){
    need(input&&(Array.isArray(input)||input instanceof Float32Array),'MATRIX_INPUT_INVALID');
    const count=integer(input.length,1,MAX_POINTS,'MATRIX_POINT_COUNT_INVALID');
    need(positions&&(Array.isArray(positions)||positions instanceof Float32Array)&&positions.length===count*3,'MATRIX_POSITIONS_INVALID');
    return validateRequest({schema:MATRIX_SCHEMA,positions:canonical(positions,16,'MATRIX_POSITIONS_INVALID'),input:canonical(input,1,'MATRIX_INPUT_INVALID')});
}
export function createFeatureRequest({features,input,channels}={}){
    integer(channels,1,MAX_CHANNELS,'MATRIX_CHANNEL_COUNT_INVALID');need(input instanceof Float32Array,'MATRIX_INPUT_INVALID');
    const count=integer(input.length,1,MAX_POINTS,'MATRIX_POINT_COUNT_INVALID');
    need(features instanceof Float32Array&&features.length===count*channels,'MATRIX_FEATURES_INVALID');
    for(const v of features)number(v,16,'MATRIX_FEATURES_INVALID');for(const v of input)number(v,1,'MATRIX_INPUT_INVALID');
    return {schema:MATRIX_FEATURE_SCHEMA,count,channels,features:encodeFloat32(features),input:encodeFloat32(input)};
}
function accumulate(d){
    const moments=new Float64Array(d.channels),absolute=new Float64Array(d.channels);
    for(let j=0;j<d.count;j++)for(let a=0;a<d.channels;a++){const term=d.features[j*d.channels+a]*d.input[j];moments[a]+=term;absolute[a]+=Math.abs(term);}
    return {moments,absolute};
}
function dot(d,i,j){let sum=0;for(let a=0;a<d.channels;a++)sum+=d.features[i*d.channels+a]*d.features[j*d.channels+a];return sum;}
function rowMoment(d,i,m){let sum=0;for(let a=0;a<d.channels;a++)sum+=d.features[i*d.channels+a]*m[a];return sum;}
function reference(d){const {moments}=accumulate(d),output=new Float32Array(d.count);for(let i=0;i<d.count;i++)output[i]=rowMoment(d,i,moments);return {count:d.count,channels:d.channels,output,moments};}
export function referenceMatrix(request){const start=now(),result=reference(data(request));if(request.schema===MATRIX_SCHEMA)delete result.channels;return {...result,cpuMs:now()-start};}
export function cell(request,row,column){const d=data(request);integer(row,0,d.count-1,'MATRIX_ROW_INVALID');integer(column,0,d.count-1,'MATRIX_COLUMN_INVALID');return dot(d,row,column);}
export function compareDense(request){
    const start=now(),d=data(request),count=d.count;need(count<=DENSE_LIMIT,'MATRIX_DENSE_BUDGET_EXCEEDED');
    const dense=new Float64Array(count*count),{moments}=accumulate(d),output=new Float32Array(count);
    for(let i=0;i<count;i++)for(let j=0;j<count;j++)dense[i*count+j]=dot(d,i,j);
    let maxAbsError=0,maxRelativeError=0,maxWork=1;
    for(let i=0;i<count;i++){
        let expected=0,work=0;for(let j=0;j<count;j++){expected+=dense[i*count+j]*d.input[j];for(let a=0;a<d.channels;a++)work+=Math.abs(d.features[i*d.channels+a]*d.features[j*d.channels+a]*d.input[j]);}
        const actual=rowMoment(d,i,moments),error=Math.abs(actual-expected);output[i]=actual;
        maxAbsError=Math.max(maxAbsError,error);maxRelativeError=Math.max(maxRelativeError,error/Math.max(1,Math.abs(expected)));maxWork=Math.max(maxWork,work);
    }
    const tolerance=64*Number.EPSILON*count*d.channels*maxWork;
    return {status:maxAbsError<=tolerance?'PASS':'FAIL',count,channels:d.channels,maxAbsError,maxRelativeError,tolerance,denseBytes:dense.byteLength,checkedEntries:count*count,output,cpuMs:now()-start};
}
function boundsFor(d,ref){
    const n=d.count,groups=Math.ceil(n/256),u=2**-24,gamma=k=>k*u/(1-k*u),minimumNormal=2**-126;
    const {absolute}=accumulate(d),moments=new Float64Array(d.channels),output=new Float64Array(n);
    for(let a=0;a<d.channels;a++)moments[a]=gamma(8+groups+2)*absolute[a]+(n+groups+16)*minimumNormal;
    const dg=gamma(2*d.channels+1);
    for(let i=0;i<n;i++){
        let propagated=0,work=0;for(let a=0;a<d.channels;a++){propagated+=Math.abs(d.features[i*d.channels+a])*moments[a];work+=Math.abs(d.features[i*d.channels+a]*ref.moments[a]);}
        output[i]=(1+dg)*propagated+dg*work+(64*n+64)*d.channels*minimumNormal;
    }
    return {moments,output};
}
export function errorBounds(request){const d=data(request);return boundsFor(d,reference(d));}
export function verifyOutput(request,output,moments){
    const d=data(request);need((Array.isArray(output)||output instanceof Float32Array)&&output.length===d.count,'MATRIX_GPU_OUTPUT_INVALID');
    need((Array.isArray(moments)||moments instanceof Float32Array||moments instanceof Float64Array)&&moments.length===d.channels,'MATRIX_GPU_MOMENTS_INVALID');
    const ref=reference(d),bounds=boundsFor(d,ref);let maxAbsError=0,maxMomentError=0,maxOutputTolerance=0,maxMomentTolerance=0;
    for(let a=0;a<d.channels;a++){need(typeof moments[a]==='number'&&Number.isFinite(moments[a]),'MATRIX_GPU_MOMENTS_INVALID');const e=Math.abs(moments[a]-ref.moments[a]);need(e<=bounds.moments[a],'MATRIX_GPU_MOMENTS_MISMATCH');maxMomentError=Math.max(maxMomentError,e);maxMomentTolerance=Math.max(maxMomentTolerance,bounds.moments[a]);}
    for(let i=0;i<d.count;i++){need(typeof output[i]==='number'&&Number.isFinite(output[i]),'MATRIX_GPU_OUTPUT_INVALID');const e=Math.abs(output[i]-rowMoment(d,i,ref.moments));need(e<=bounds.output[i],'MATRIX_GPU_OUTPUT_MISMATCH');maxAbsError=Math.max(maxAbsError,e);maxOutputTolerance=Math.max(maxOutputTolerance,bounds.output[i]);}
    return {status:'PASS',maxAbsError,maxMomentError,maxOutputTolerance,maxMomentTolerance};
}

// Cooperative versions use the identical full component checks, but retain one
// decoded snapshot and yield input/paint events between bounded chunks. No
// result is published until the complete operation passes. CPU time excludes
// the awaited yields; it is separate from elapsed job time and GPU duration.
function cooperative(options){
    need(options&&typeof options==='object'&&!Array.isArray(options),'MATRIX_ASYNC_OPTIONS_INVALID');
    const sliceMs=options.sliceMs??4,readNow=options.now??now,
        yieldControl=options.yieldControl??(()=>new Promise(resolve=>setTimeout(resolve,0))),
        isCancelled=options.isCancelled??(()=>false);
    need(typeof sliceMs==='number'&&Number.isFinite(sliceMs)&&sliceMs>0&&sliceMs<=16
        &&typeof readNow==='function'&&typeof yieldControl==='function'&&typeof isCancelled==='function','MATRIX_ASYNC_OPTIONS_INVALID');
    let cpuMs=0,yields=0,last=-Infinity;
    function stamp(){const at=readNow();need(typeof at==='number'&&Number.isFinite(at)&&at>=0&&at>=last,'MATRIX_ASYNC_CLOCK_INVALID');last=at;return at;}
    function check(){need(!isCancelled(),'MATRIX_CANCELLED');}
    let began=stamp();
    function checkpoint(force=false){
        check();const at=stamp();if(!force&&at-began<sliceMs)return null;
        cpuMs+=at-began;
        return (async()=>{await yieldControl();began=stamp();yields++;check();})();
    }
    function finish(){check();cpuMs+=stamp()-began;return {cpuMs,yields};}
    return {checkpoint,finish,check};
}
async function decodeFloat32Cooperative(text,count,bound,work){
    integer(count,1,MAX_POINTS*MAX_CHANNELS,'MATRIX_ENCODING_COUNT_INVALID');
    need(typeof text==='string'&&text.length===4*Math.ceil(count*4/3)
        &&/^[A-Za-z0-9+/]*={0,2}$/.test(text),'MATRIX_ENCODING_INVALID');
    work.check();let raw;try{raw=atob(text);}catch{throw new RangeError('MATRIX_ENCODING_INVALID');}
    need(raw.length===count*4&&btoa(raw)===text,'MATRIX_ENCODING_INVALID');
    const out=new Float32Array(count),bytes=new Uint8Array(out.buffer),view=new DataView(out.buffer);
    for(let start=0;start<count;start+=1024){
        const end=Math.min(count,start+1024);
        for(let i=start*4;i<end*4;i++)bytes[i]=raw.charCodeAt(i);
        // Reading/writing each element separately also preserves the little-
        // endian protocol on a host with a different native byte order.
        for(let i=start;i<end;i++)out[i]=number(view.getFloat32(i*4,true),bound,'MATRIX_ENCODING_VALUE_INVALID');
        const pause=work.checkpoint();if(pause)await pause;
    }
    return out;
}
async function cooperativeData(request,work){
    work.check();need(request&&typeof request==='object'&&!Array.isArray(request),'MATRIX_REQUEST_FIELDS_INVALID');
    const fields=Object.keys(request).sort().join('|');
    let count,channels,features,input;
    if(request.schema===MATRIX_SCHEMA){
        need(fields==='input|positions|schema','MATRIX_REQUEST_FIELDS_INVALID');need(Array.isArray(request.input),'MATRIX_INPUT_INVALID');
        count=integer(request.input.length,1,MAX_POINTS,'MATRIX_POINT_COUNT_INVALID');channels=3;
        need(Array.isArray(request.positions)&&request.positions.length===count*3,'MATRIX_POSITIONS_INVALID');
        // Snapshot synchronously before the first yield. A caller changing the
        // public request while it waits cannot change the admitted operation.
        const positions=request.positions.slice(),stimulus=request.input.slice();
        features=new Float32Array(count*3);input=new Float32Array(count);
        for(let start=0;start<positions.length;start+=2048){
            for(let i=start;i<Math.min(positions.length,start+2048);i++)features[i]=number(positions[i],16,'MATRIX_POSITIONS_INVALID');
            const pause=work.checkpoint();if(pause)await pause;
        }
        for(let start=0;start<count;start+=2048){
            for(let i=start;i<Math.min(count,start+2048);i++)input[i]=number(stimulus[i],1,'MATRIX_INPUT_INVALID');
            const pause=work.checkpoint();if(pause)await pause;
        }
    }else{
        need(request.schema===MATRIX_FEATURE_SCHEMA,'MATRIX_REQUEST_SCHEMA_INVALID');
        need(fields==='channels|count|features|input|schema','MATRIX_REQUEST_FIELDS_INVALID');
        count=integer(request.count,1,MAX_POINTS,'MATRIX_POINT_COUNT_INVALID');channels=integer(request.channels,1,MAX_CHANNELS,'MATRIX_CHANNEL_COUNT_INVALID');
        // Strings are immutable; capture both before awaiting the first decode.
        const encodedFeatures=request.features,encodedInput=request.input;
        features=await decodeFloat32Cooperative(encodedFeatures,count*channels,16,work);
        input=await decodeFloat32Cooperative(encodedInput,count,1,work);
    }
    const pause=work.checkpoint(true);if(pause)await pause;
    return {count,channels,features,input};
}
async function cooperativeMoments(d,work){
    const moments=new Float64Array(d.channels),absolute=new Float64Array(d.channels),rows=Math.max(1,Math.floor(2048/d.channels));
    for(let start=0;start<d.count;start+=rows){
        for(let j=start;j<Math.min(d.count,start+rows);j++)for(let a=0;a<d.channels;a++){
            const term=d.features[j*d.channels+a]*d.input[j];moments[a]+=term;absolute[a]+=Math.abs(term);
        }
        const pause=work.checkpoint();if(pause)await pause;
    }
    const pause=work.checkpoint(true);if(pause)await pause;
    return {moments,absolute};
}
export async function referenceMatrixAsync(request,options={}){
    const work=cooperative(options),schema=request?.schema,d=await cooperativeData(request,work),{moments}=await cooperativeMoments(d,work);
    const output=new Float32Array(d.count),rows=Math.max(1,Math.floor(2048/d.channels));
    for(let start=0;start<d.count;start+=rows){
        for(let i=start;i<Math.min(d.count,start+rows);i++)output[i]=rowMoment(d,i,moments);
        const pause=work.checkpoint();if(pause)await pause;
    }
    const result={count:d.count,channels:d.channels,output,moments,...work.finish()};
    if(schema===MATRIX_SCHEMA)delete result.channels;return result;
}
export async function verifyOutputAsync(request,output,moments,options={}){
    const work=cooperative(options);
    // Copy caller-owned outputs before an await, preserving ordinary Number
    // arrays exactly rather than silently rounding invalid data to Float32.
    need(Array.isArray(output)||output instanceof Float32Array,'MATRIX_GPU_OUTPUT_INVALID');
    need(Array.isArray(moments)||moments instanceof Float32Array||moments instanceof Float64Array,'MATRIX_GPU_MOMENTS_INVALID');
    need(output.length>=1&&output.length<=MAX_POINTS,'MATRIX_GPU_OUTPUT_INVALID');
    need(moments.length>=1&&moments.length<=MAX_CHANNELS,'MATRIX_GPU_MOMENTS_INVALID');
    const observedOutput=output.slice(),observedMoments=moments.slice(),d=await cooperativeData(request,work);
    need(observedOutput.length===d.count,'MATRIX_GPU_OUTPUT_INVALID');need(observedMoments.length===d.channels,'MATRIX_GPU_MOMENTS_INVALID');
    const ref=await cooperativeMoments(d,work),groups=Math.ceil(d.count/256),u=2**-24,
        gamma=k=>k*u/(1-k*u),minimumNormal=2**-126,allowance=new Float64Array(d.channels),dg=gamma(2*d.channels+1);
    let maxAbsError=0,maxMomentError=0,maxOutputTolerance=0,maxMomentTolerance=0;
    for(let a=0;a<d.channels;a++){
        allowance[a]=gamma(8+groups+2)*ref.absolute[a]+(d.count+groups+16)*minimumNormal;
        need(typeof observedMoments[a]==='number'&&Number.isFinite(observedMoments[a]),'MATRIX_GPU_MOMENTS_INVALID');
        const e=Math.abs(observedMoments[a]-ref.moments[a]);need(e<=allowance[a],'MATRIX_GPU_MOMENTS_MISMATCH');
        maxMomentError=Math.max(maxMomentError,e);maxMomentTolerance=Math.max(maxMomentTolerance,allowance[a]);
    }
    const rows=Math.max(1,Math.floor(2048/d.channels));
    for(let start=0;start<d.count;start+=rows){
        for(let i=start;i<Math.min(d.count,start+rows);i++){
            let expected=0,propagated=0,magnitude=0;
            for(let a=0;a<d.channels;a++){
                const f=d.features[i*d.channels+a];expected+=f*ref.moments[a];
                propagated+=Math.abs(f)*allowance[a];magnitude+=Math.abs(f*ref.moments[a]);
            }
            const tolerance=(1+dg)*propagated+dg*magnitude+(64*d.count+64)*d.channels*minimumNormal;
            const value=observedOutput[i];need(typeof value==='number'&&Number.isFinite(value),'MATRIX_GPU_OUTPUT_INVALID');
            const e=Math.abs(value-expected);need(e<=tolerance,'MATRIX_GPU_OUTPUT_MISMATCH');
            maxAbsError=Math.max(maxAbsError,e);maxOutputTolerance=Math.max(maxOutputTolerance,tolerance);
        }
        const pause=work.checkpoint();if(pause)await pause;
    }
    return {status:'PASS',maxAbsError,maxMomentError,maxOutputTolerance,maxMomentTolerance,...work.finish()};
}
export function describe(count,{channels=3,rotors=count,statesPerRotor=360}={}){
    integer(count,1,MAX_POINTS,'MATRIX_POINT_COUNT_INVALID');integer(channels,1,MAX_CHANNELS,'MATRIX_CHANNEL_COUNT_INVALID');
    integer(rotors,0,MAX_POINTS*3,'MATRIX_ROTOR_COUNT_INVALID');integer(statesPerRotor,1,Number.MAX_SAFE_INTEGER,'MATRIX_ROTOR_RESOLUTION_INVALID');
    return {derivedEntries:count*count,unorderedPairs:count*(count-1)/2,newPairsWithOne:count,channels,featureBytes:count*channels*4,
        fp32DenseBytes:count*count*4,modelPositionBytes:count*channels*4,inputBytes:count*4,outputBytes:count*4,rankUpperBound:Math.min(channels,count),
        rotorIndependentStateBits:rotors*Math.log2(statesPerRotor),log10Configurations:rotors*Math.log10(statesPerRotor)};
}
