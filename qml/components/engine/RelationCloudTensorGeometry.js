/* Sparse signed16 matrices in one of the existing nine sphere poses.
 * Logical extent reserves addresses, never trained values or free storage.
 * Only paged exact geometric cell coordinates retain mutable values. Tile reads are
 * local observations; validateMatrix(full:true) admits every allocated cell.
 */
import * as P from './RelationCloudPagedGeometry.js';

export const MATRIX_SCHEMA='gg.cloud-geometric-tensor.matrix.v1';
export const MAX_SIDE=12000,MAX_TILE_WEIGHTS=65536,BITS=16,SCALE=1024;
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const integer=(n,lo,hi,code)=>{need(Number.isSafeInteger(n)&&n>=lo&&n<=hi,code);return n;};
const fields=(value,names,code)=>need(value&&typeof value==='object'&&!Array.isArray(value)
    &&Object.keys(value).sort().join('|')===names.slice().sort().join('|'),code);
function identityPose(){const frames=new Float32Array(81);
    for(let cloud=0;cloud<9;cloud++)for(let axis=0;axis<3;axis++)frames[cloud*9+axis*4]=1;
    return {centers:new Float32Array(27),frames};
}
function shape(matrix){
    fields(matrix,['schema','rows','columns','bits','scale','memory'],'TENSOR_FIELDS_INVALID');
    need(matrix.schema===MATRIX_SCHEMA&&matrix.bits===BITS&&matrix.scale===SCALE,'TENSOR_SCHEMA_INVALID');
    integer(matrix.rows,1,MAX_SIDE,'TENSOR_ROWS_INVALID');integer(matrix.columns,1,MAX_SIDE,'TENSOR_COLUMNS_INVALID');
    need(matrix.memory?.schema===P.SINGLE_CLOUD_MEMORY_SCHEMA
        &&matrix.memory.byteLength===Math.ceil(matrix.rows*matrix.columns*2/4)*4,'TENSOR_MEMORY_INVALID');
    P.validateMemory(matrix.memory,{full:false});return matrix;
}
function descriptor(matrix,memory){return {schema:MATRIX_SCHEMA,rows:matrix.rows,columns:matrix.columns,bits:BITS,scale:SCALE,memory};}
function rectangle(matrix,tile){
    fields(tile,['row','column','rows','columns'],'TENSOR_TILE_INVALID');
    integer(tile.row,0,matrix.rows-1,'TENSOR_TILE_INVALID');integer(tile.column,0,matrix.columns-1,'TENSOR_TILE_INVALID');
    integer(tile.rows,1,matrix.rows-tile.row,'TENSOR_TILE_INVALID');integer(tile.columns,1,matrix.columns-tile.column,'TENSOR_TILE_INVALID');
    need(tile.rows*tile.columns<=MAX_TILE_WEIGHTS,'TENSOR_TILE_TOO_LARGE');
    return {row:tile.row,column:tile.column,rows:tile.rows,columns:tile.columns};
}
function addresses(matrix,tile){
    const result=new Uint32Array(tile.rows*tile.columns);let at=0;
    for(let row=0;row<tile.rows;row++)for(let column=0;column<tile.columns;column++)
        result[at++]=2*((tile.row+row)*matrix.columns+tile.column+column);
    return result;
}
function checkedValues(values,length){
    need(values instanceof Int16Array&&values.buffer instanceof ArrayBuffer&&values.length===length,'TENSOR_VALUES_INVALID');
    // Capture before cancellation callbacks can edit the caller's buffer.
    return Uint16Array.from(values,value=>value&65535);
}
function readRectangle(handle,matrix,tile){
    const positions=addresses(matrix,tile),values=new Int16Array(positions.length);
    for(let i=0;i<positions.length;i++)values[i]=P.read16(handle,positions[i]);return values;
}
function padding(matrix,pose){
    if((matrix.rows*matrix.columns)%2){const handle=P.prepareMemory(matrix.memory,pose,{admitted:true});
        try{need(P.read16(handle,matrix.memory.byteLength-2)===0,'TENSOR_PADDING_INVALID');}finally{P.releaseMemory(handle);}}
}
export function createMatrix({rows,columns,cloud=0}={}){
    integer(rows,1,MAX_SIDE,'TENSOR_ROWS_INVALID');integer(columns,1,MAX_SIDE,'TENSOR_COLUMNS_INVALID');
    integer(cloud,0,8,'TENSOR_CLOUD_INVALID');
    return {schema:MATRIX_SCHEMA,rows,columns,bits:BITS,scale:SCALE,
        memory:P.createMemory({byteLength:Math.ceil(rows*columns*2/4)*4,fixedCloud:cloud})};
}
export function validateMatrix(matrix,{pose,full=true}={}){
    need(typeof full==='boolean','TENSOR_OPTIONS_INVALID');shape(matrix);
    P.validateMemory(matrix.memory,{pose,full});if(full)padding(matrix,pose??identityPose());return matrix;
}
export function cloneMatrix(matrix,{pose}={}){
    validateMatrix(matrix,{pose});return descriptor(matrix,P.cloneMemory(matrix.memory,{admitted:true}));
}
export async function cloneMatrixAsync(matrix,{pose,shouldCancel}={}){
    shape(matrix);need(shouldCancel===undefined||typeof shouldCancel==='function','TENSOR_OPTIONS_INVALID');
    // Metadata, pose and every allocated page belong to this operation before
    // the first cooperative yield, even if the caller changes its objects.
    const result=descriptor(matrix,null),owned=await P.cloneMemoryAndPoseAsync(matrix.memory,{pose,shouldCancel});
    result.memory=owned.memory;shape(result);padding(result,owned.pose);
    if(shouldCancel?.())throw new Error('GEOMETRIC_CANCELLED');return result;
}
export function readTile(matrix,pose,tile){
    shape(matrix);const selected=rectangle(matrix,tile),handle=P.prepareMemory(matrix.memory,pose??identityPose(),{admitted:true});
    try{return readRectangle(handle,matrix,selected);}finally{P.releaseMemory(handle);}
}
export function writeTile(matrix,pose,tile,values,{shouldCancel}={}){
    shape(matrix);const selected=rectangle(matrix,tile),input=checkedValues(values,selected.rows*selected.columns);
    need(shouldCancel===undefined||typeof shouldCancel==='function','TENSOR_OPTIONS_INVALID');
    if(shouldCancel?.())throw new Error('GEOMETRIC_CANCELLED');
    // A public caller still owns mutable source arrays. Own all allocated
    // pages here; private execution handles below amortize that one clone.
    const result=cloneMatrix(matrix,{pose}),captured=rectangle(result,selected),handle=P.prepareMemory(result.memory,pose??identityPose(),{admitted:true});
    try{P.write16Batch(handle,addresses(result,captured),input,{shouldCancel});return result;}finally{P.releaseMemory(handle);}
}
const owners=new WeakMap();
function owner(handle){const record=owners.get(handle);need(record,'TENSOR_HANDLE_INVALID');return record;}
export function prepareMatrix(matrix,pose){
    const model=cloneMatrix(matrix,{pose}),handle=Object.freeze({}),memory=P.prepareMemory(model.memory,pose??identityPose(),{admitted:true});
    owners.set(handle,{matrix:model,memory});return handle;
}
export function readPreparedTile(handle,tile){const record=owner(handle),selected=rectangle(record.matrix,tile);
    return readRectangle(record.memory,record.matrix,selected);}
export function writePreparedTile(handle,tile,values,options={}){
    const record=owner(handle),selected=rectangle(record.matrix,tile),input=checkedValues(values,selected.rows*selected.columns);
    return P.write16Batch(record.memory,addresses(record.matrix,selected),input,options);
}
export function snapshotMatrix(handle){const record=owner(handle);P.read16(record.memory,0);return cloneMatrix(record.matrix);}
export function releaseMatrix(handle){const record=owners.get(handle);if(!record)return false;
    P.releaseMemory(record.memory);owners.delete(handle);return true;}
export function stats(matrix){
    shape(matrix);const memory=P.stats(matrix.memory),weights=matrix.rows*matrix.columns;
    return {rows:matrix.rows,columns:matrix.columns,cloud:matrix.memory.fixedCloud,bits:BITS,scale:SCALE,
        reservedWeights:weights,logicalBytes:weights*2,...memory,
        fullyAllocatedCoordinateBytes:Math.ceil(matrix.memory.byteLength/P.PAGE_BYTES)*P.PAGE_BYTES};
}
