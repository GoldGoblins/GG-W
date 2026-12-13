/* One-sphere low-rank geometric matrix. The independently stored signed16
 * factors share one paged coordinate stream: L[row,k], then R[column,k].
 * W=L*R^T is generated, not a second dense array and not independent weights.
 * Every present factor is observed through fresh world Float32 geometry.
 */
import * as P from './RelationCloudPagedGeometry.js';

export const MATRIX_SCHEMA='gg.cloud-geometric-tensor.factorized.v1';
// The logical square may generate2^44 entries. Its independently stored
// factors still share the same512MiB address cap and bounded tile work.
export const MAX_LOGICAL_SIDE=4194304,MAX_RANK=512,MAX_TILE_WEIGHTS=65536,MAX_TILE_PRODUCTS=4194304;
export const BITS=16,SCALE=1024;
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const integer=(n,lo,hi,code)=>{need(Number.isSafeInteger(n)&&n>=lo&&n<=hi,code);return n;};
const fields=(value,names,code)=>need(value&&typeof value==='object'&&!Array.isArray(value)
    &&Object.keys(value).sort().join('|')===names.slice().sort().join('|'),code);
const clock=()=>globalThis.performance?.now?.()??Date.now();
function identityPose(){const frames=new Float32Array(81);
    for(let cloud=0;cloud<9;cloud++)for(let axis=0;axis<3;axis++)frames[cloud*9+axis*4]=1;
    return {centers:new Float32Array(27),frames};
}
function dimensions(rows,columns,rank){
    integer(rows,1,MAX_LOGICAL_SIDE,'FACTORIZED_ROWS_INVALID');integer(columns,1,MAX_LOGICAL_SIDE,'FACTORIZED_COLUMNS_INVALID');
    integer(rank,1,MAX_RANK,'FACTORIZED_RANK_INVALID');
    const factors=(rows+columns)*rank,bytes=Math.ceil(factors*2/4)*4;
    need(Number.isSafeInteger(factors)&&bytes<=P.MAX_SINGLE_CLOUD_BYTES,'FACTORIZED_MEMORY_BUDGET');
    return {factors,bytes};
}
function shape(matrix){
    fields(matrix,['schema','rows','columns','rank','bits','scale','memory'],'FACTORIZED_FIELDS_INVALID');
    need(matrix.schema===MATRIX_SCHEMA&&matrix.bits===BITS&&matrix.scale===SCALE,'FACTORIZED_SCHEMA_INVALID');
    const d=dimensions(matrix.rows,matrix.columns,matrix.rank);
    need(matrix.memory?.schema===P.SINGLE_CLOUD_MEMORY_SCHEMA&&matrix.memory.byteLength===d.bytes,'FACTORIZED_MEMORY_INVALID');
    P.validateMemory(matrix.memory,{full:false});return matrix;
}
function descriptor(matrix,memory){return {schema:MATRIX_SCHEMA,rows:matrix.rows,columns:matrix.columns,rank:matrix.rank,bits:BITS,scale:SCALE,memory};}
function padding(matrix,pose){
    if(((matrix.rows+matrix.columns)*matrix.rank)%2){const h=P.prepareMemory(matrix.memory,pose,{admitted:true});
        try{need(P.read16(h,matrix.memory.byteLength-2)===0,'FACTORIZED_PADDING_INVALID');}finally{P.releaseMemory(h);}}
}
function rectangle(rows,columns,tile,limit=MAX_TILE_WEIGHTS){
    fields(tile,['row','column','rows','columns'],'FACTORIZED_TILE_INVALID');
    integer(tile.row,0,rows-1,'FACTORIZED_TILE_INVALID');integer(tile.column,0,columns-1,'FACTORIZED_TILE_INVALID');
    integer(tile.rows,1,rows-tile.row,'FACTORIZED_TILE_INVALID');integer(tile.columns,1,columns-tile.column,'FACTORIZED_TILE_INVALID');
    need(tile.rows*tile.columns<=limit,'FACTORIZED_TILE_TOO_LARGE');
    return {row:tile.row,column:tile.column,rows:tile.rows,columns:tile.columns};
}
function factorShape(matrix,which){
    need(which==='left'||which==='right','FACTORIZED_FACTOR_INVALID');
    return {rows:which==='left'?matrix.rows:matrix.columns,columns:matrix.rank,offset:which==='left'?0:matrix.rows*matrix.rank};
}
function factorAddresses(matrix,which,tile){
    const f=factorShape(matrix,which),addresses=new Uint32Array(tile.rows*tile.columns);let at=0;
    for(let row=0;row<tile.rows;row++)for(let column=0;column<tile.columns;column++)
        addresses[at++]=2*(f.offset+(tile.row+row)*f.columns+tile.column+column);
    return addresses;
}
function signed(value){return value>=32768?value-65536:value;}
export function createMatrix({rows=65536,columns=65536,rank=128,cloud=0}={}){
    const d=dimensions(rows,columns,rank);integer(cloud,0,8,'FACTORIZED_CLOUD_INVALID');
    return {schema:MATRIX_SCHEMA,rows,columns,rank,bits:BITS,scale:SCALE,
        memory:P.createMemory({byteLength:d.bytes,fixedCloud:cloud})};
}
export function validateMatrix(matrix,{pose,full=true}={}){
    need(typeof full==='boolean','FACTORIZED_OPTIONS_INVALID');shape(matrix);
    P.validateMemory(matrix.memory,{pose,full});if(full)padding(matrix,pose??identityPose());return matrix;
}
export function cloneMatrix(matrix,{pose}={}){
    validateMatrix(matrix,{pose});return descriptor(matrix,P.cloneMemory(matrix.memory,{admitted:true}));
}
async function ownedSnapshot(matrix,{pose,shouldCancel}={}){
    shape(matrix);need(shouldCancel===undefined||typeof shouldCancel==='function','FACTORIZED_OPTIONS_INVALID');
    const result=descriptor(matrix,null);let entryCheck=true;
    const owned=await P.cloneMemoryAndPoseAsync(matrix.memory,{pose,shouldCancel:()=>{
        // Paged's first check precedes ownership capture. Do not invoke user
        // callbacks until its pages and original pose have been captured.
        if(entryCheck){entryCheck=false;return false;}return shouldCancel?.()??false;
    }});
    result.memory=owned.memory;shape(result);padding(result,owned.pose);return {matrix:result,pose:owned.pose};
}
export async function cloneMatrixAsync(matrix,options={}){return (await ownedSnapshot(matrix,options)).matrix;}
export function readFactorTile(matrix,pose,which,tile){
    shape(matrix);const f=factorShape(matrix,which),selected=rectangle(f.rows,f.columns,tile),addresses=factorAddresses(matrix,which,selected),
        values=new Int16Array(addresses.length),h=P.prepareMemory(matrix.memory,pose??identityPose(),{admitted:true});
    try{for(let i=0;i<addresses.length;i++)values[i]=P.read16(h,addresses[i]);return values;}finally{P.releaseMemory(h);}
}
export function writeFactorTile(matrix,pose,which,tile,values,{shouldCancel}={}){
    shape(matrix);const f=factorShape(matrix,which),selected=rectangle(f.rows,f.columns,tile);
    need(values instanceof Int16Array&&values.buffer instanceof ArrayBuffer&&values.length===selected.rows*selected.columns,'FACTORIZED_VALUES_INVALID');
    need(shouldCancel===undefined||typeof shouldCancel==='function','FACTORIZED_OPTIONS_INVALID');
    const input=Uint16Array.from(values,value=>value&65535),result=cloneMatrix(matrix,{pose}),
        h=P.prepareMemory(result.memory,pose??identityPose(),{admitted:true});
    try{P.write16Batch(h,factorAddresses(result,which,selected),input,{shouldCancel});return result;}finally{P.releaseMemory(h);}
}
export function readTile(matrix,pose,tile){
    shape(matrix);const selected=rectangle(matrix.rows,matrix.columns,tile);
    need(selected.rows*selected.columns*matrix.rank<=MAX_TILE_PRODUCTS,'FACTORIZED_TILE_WORK_LIMIT');
    const values=new Float64Array(selected.rows*selected.columns),right=new Int16Array(selected.columns*matrix.rank),left=new Int16Array(matrix.rank),
        h=P.prepareMemory(matrix.memory,pose??identityPose(),{admitted:true}),offset=matrix.rows*matrix.rank;
    try{
        for(let column=0;column<selected.columns;column++)for(let k=0;k<matrix.rank;k++)
            right[column*matrix.rank+k]=P.read16(h,2*(offset+(selected.column+column)*matrix.rank+k));
        for(let row=0;row<selected.rows;row++){
            for(let k=0;k<matrix.rank;k++)left[k]=P.read16(h,2*((selected.row+row)*matrix.rank+k));
            for(let column=0;column<selected.columns;column++){
                let numerator=0;for(let k=0;k<matrix.rank;k++)numerator+=left[k]*right[column*matrix.rank+k];
                values[row*selected.columns+column]=numerator;
            }
        }
        return values;
    }finally{P.releaseMemory(h);}
}
export function stats(matrix){
    shape(matrix);const memory=P.stats(matrix.memory),factors=(matrix.rows+matrix.columns)*matrix.rank;
    return {rows:matrix.rows,columns:matrix.columns,cloud:matrix.memory.fixedCloud,rank:matrix.rank,bits:BITS,scale:SCALE,
        representation:'factorized',reservedWeights:matrix.rows*matrix.columns,logicalWeights:matrix.rows*matrix.columns,
        independentFactorWeights:factors,logicalBytes:factors*2,generatedWeightScale:SCALE*SCALE,...memory,
        fullyAllocatedCoordinateBytes:Math.ceil(matrix.memory.byteLength/P.PAGE_BYTES)*P.PAGE_BYTES};
}
class BudgetExpired extends Error{}
export async function multiplyAsync(matrix,input,{pose,shouldCancel,budgetMs=15000}={}){
    shape(matrix);need(input instanceof Int16Array&&input.buffer instanceof ArrayBuffer&&input.length===matrix.columns,'FACTORIZED_INPUT_INVALID');
    need(shouldCancel===undefined||typeof shouldCancel==='function','FACTORIZED_OPTIONS_INVALID');
    need(Number.isFinite(budgetMs)&&budgetMs>=0&&budgetMs<=3600000,'FACTORIZED_BUDGET_INVALID');
    const began=clock(),values=input.slice(),metadata=descriptor(matrix,null),independentFactorWeights=(matrix.rows+matrix.columns)*matrix.rank,
        logicalWeights=matrix.rows*matrix.columns,allocatedCoordinateBytes=P.stats(matrix.memory).coordinateBytes;
    let visitedFactorWeights=0,task=null,h=null,lastYield=began;
    const guard=()=>{if(shouldCancel?.())throw new Error('GEOMETRIC_CANCELLED');if(budgetMs>0&&clock()-began>=budgetMs)throw new BudgetExpired();};
    const tick=async()=>{guard();if(clock()-lastYield>=4){await task.yield();lastYield=clock();guard();}};
    const result=(status,output,exactNumerators)=>({status,output,exactNumerators,outputScale:SCALE**3,logicalWeights,
        visitedFactorWeights,independentFactorWeights,allocatedCoordinateBytes,cpuMs:clock()-began});
    try{
        const owned=await ownedSnapshot(matrix,{pose,shouldCancel:()=>{guard();return false;}}),m=owned.matrix;
        need(m.rows===metadata.rows&&m.columns===metadata.columns&&m.rank===metadata.rank,'FACTORIZED_SOURCE_CHANGED');guard();
        h=P.prepareMemory(m.memory,owned.pose,{admitted:true});task=P.createCooperativeTask();
        const leftCount=m.rows*m.rank,total=(m.rows+m.columns)*m.rank,inner=new Float64Array(m.rank);
        // Missing coordinate pages are architectural zero factors. Visit only
        // allocated right-factor cells; no dense W or zero-page scan exists.
        for(const page of m.memory.pages){
            const first=Math.max(leftCount,page.index*2048),last=Math.min(total,(page.index+1)*2048);
            for(let index=first;index<last;index++){
                const at=index-leftCount,k=at%m.rank,column=Math.floor(at/m.rank),value=signed(P.read16(h,index*2));
                inner[k]+=value*values[column];visitedFactorWeights++;if((index&63)===63)await tick();
            }
            await tick();
        }
        // Each inner sum is an exact integer below 2^53. The following
        // products can exceed that bound, so retain exact BigInt numerators.
        const exactInner=Array.from(inner,value=>BigInt(value)),exactNumerators=new Array(m.rows).fill(0n);
        for(const page of m.memory.pages){
            const first=page.index*2048,last=Math.min(leftCount,(page.index+1)*2048);
            for(let index=first;index<last;index++){
                const k=index%m.rank,row=Math.floor(index/m.rank),value=signed(P.read16(h,index*2));
                if(value&&exactInner[k])exactNumerators[row]+=BigInt(value)*exactInner[k];
                visitedFactorWeights++;if((index&63)===63)await tick();
            }
            await tick();
        }
        const output=new Float64Array(m.rows);
        for(let row=0;row<m.rows;row++){output[row]=Number(exactNumerators[row]);if((row&1023)===1023)await tick();}
        guard();return result('PASS',output,exactNumerators);
    }catch(error){if(error instanceof BudgetExpired)return result('BUDGET',null,null);throw error;
    }finally{if(h)P.releaseMemory(h);task?.close();}
}
