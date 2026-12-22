// A sparse next-byte readout on the nine existing coordinate frames.
// One block per sphere. The row address selects a suffix and a candidate
// byte, the column selects a second suffix. Two factors count evidence
// before and after the block's time split. Only active cells get pages.
import * as P from './RelationCloudPagedGeometry.js';
import * as F from './RelationCloudFactorizedGeometry.js';

export const coastPrompt=/^@(strand|lagun|atoll|ny ö|ö [0-9]{1,6})$/i;
export const MAX_BYTES=4_000_000;
export const ROWS=4_000_000, WIDTHS=[4_166_667,4_166_667,4_166_666];
const rowOrders=[1,3,8],columnOrders=[2,5,12];
const check=(condition)=>{if(!condition)throw Error('CONTEXT_INPUT_INVALID');};
const suffix=(bytes,end,order,limit)=>{
    let h=2166136261;
    for(let i=Math.max(0,end-order);i<end;i++) h=Math.imul(h^bytes[i],16777619);
    return ((h^(h>>>16))>>>0)%limit;
};
const pair=(n,half)=>{
    let a=n&65535,b=n>>>16;
    if((half?b:a)===32767){a=Math.ceil(a/2);b=Math.ceil(b/2);}
    return ((a+Number(!half))|((b+Number(half))<<16))>>>0;
};

export function buildBlock(id,bytes,pose,onProgress=()=>{}) {
    check(Number.isInteger(id)&&id>=0&&id<9&&bytes instanceof Uint8Array
        &&bytes.length>=2&&bytes.length<=MAX_BYTES);
    const row=Math.floor(id/3),col=id%3,columns=WIDTHS[col];
    const matrix=F.createMatrix({rows:ROWS,columns,rank:2,cloud:id});
    const rowOrder=rowOrders[row],columnOrder=columnOrders[col];
    const split=Math.floor(bytes.length*(id+1)/10);
    // Keep short texts local. Every column is reachable at full length.
    const rowCount=Math.min(ROWS/256,Math.max(256,Math.ceil(bytes.length/4)));
    const columnCount=Math.min(columns,Math.max(1024,Math.ceil(columns*bytes.length/MAX_BYTES)));
    const staging=[],indices=[];
    // Keep sparse rows/columns in one deterministic permutation per axis.
    // This saves a 4 KiB page for many isolated counts. Switch to direct
    // pages before a large JS Map outweighs the packed coordinates.
    const active=[new Map(),new Map()];
    let touched=0;
    function pageAt(index){
        const key=index>>>10;
        let page=staging[key];
        if(!page){page=new Uint32Array(1024);staging[key]=page;indices.push(key);}
        return page;
    }
    function increment(index,half){
        const offset=index&1023;
        const axis=Number(index>=ROWS),keys=active[axis];
        const page=keys?null:pageAt(index);
        const old=keys?(keys.get(index)??0):page[offset];
        if(!(half ? old>>>16 : old&65535)) touched++;
        if(!keys){page[offset]=pair(old,half);return;}
        keys.set(index,pair(old,half));
        // A sparse 8-byte suffix can touch every page of the 4M-row axis
        // long before it fills it. Keep up to 128K sorted row keys instead
        // of crossing the old 64K cliff into three 16 MB allocations.
        if(keys.size>=(axis===0?131072:65536)){
            for(const [key,value] of keys)pageAt(key)[key&1023]=value;
            active[axis]=null;
        }
    }
    const started=performance.now();
    for(let at=1;at<bytes.length;at++) {
        const half=at>=split;
        increment((rowOrder===1?bytes[at-1]:suffix(bytes,at,rowOrder,rowCount))*256+bytes[at],half);
        increment(ROWS+suffix(bytes,at,columnOrder,columnCount),half);
        if(!(at&131071)) onProgress(at/bytes.length*.7);
    }
    // Make the decision separately for each axis so a row permutation is
    // identical across its three column blocks (and vice versa).
    const [rows,cols]=active.map((counts,axis)=>{
        if(!counts)return null;
        const keys=Uint32Array.from(counts.keys()).sort();
        for(let i=0;i<keys.length;i++){
            const dest=axis*ROWS+i;
            pageAt(dest)[dest&1023]=counts.get(keys[i]);
        }
        active[axis]=null;
        return keys;
    });
    const handle=P.prepareMemory(matrix.memory,pose);
    try {
        indices.sort((a,b)=>a-b);
        // Write contiguous runs together, preserving the existing page codec.
        const batch=new Uint32Array(4096);
        for(let i=0;i<indices.length;) {
            const start=indices[i];let n=0;
            while(n<4&&indices[i]===start+n){
                const index=indices[i++];
                batch.set(staging[index],n*1024);staging[index]=null;n++;
            }
            const used=Math.min(n*1024,ROWS+columns-start*1024);
            P.write32Range(handle,start*4096,batch.subarray(0,used));
            if(!(i%128))onProgress(.7+.3*i/indices.length);
        }
    } finally {P.releaseMemory(handle);}
    const info=F.stats(matrix);
    return {matrix,rows,cols,rowCount,columnCount,rowOrder,columnOrder,stats:{
        id,touched,bytes:info.coordinateBytes,entries:info.logicalWeights,
        indexBytes:(rows?.byteLength??0)+(cols?.byteLength??0),
        slots:info.independentFactorWeights,transitions:bytes.length-1,elapsed:performance.now()-started}};
}

// Only called with a freshly built private block, never an imported file.
export function openBlock({matrix,rows,cols,rowCount,columnCount,rowOrder,columnOrder},pose){
    const handle=P.prepareMemory(matrix.memory,pose,{admitted:true});
    function query(prefix) {
        check(prefix instanceof Uint8Array&&prefix.length>0&&prefix.length<=8192);
        const rowKey=(rowOrder===1?prefix.at(-1):suffix(prefix,prefix.length,rowOrder,rowCount))*256;
        const colKey=ROWS+suffix(prefix,prefix.length,columnOrder,columnCount);
        const first=rows?lowerBound(rows,rowKey):rowKey;
        const column=cols?lowerBound(cols,colKey):colKey-ROWS;
        const right=cols&&cols[column]!==colKey?0:P.read32(handle,(ROWS+column)*4);
        const values=new Float64Array(256);
        if(right) {
            const n=rows?lowerBound(rows,rowKey+256)-first:256;
            const left=P.read32Range(handle,first*4,n);
            for(let i=0;i<n;i++)
                values[rows?rows[first+i]-rowKey:i]=(left[i]&65535)*(right&65535)+(left[i]>>>16)*(right>>>16);
        }
        return {values,rowOrder,columnOrder,first,column,evidence:(right&65535)+(right>>>16)};
    }
    return {query,read:(first,n)=>P.read32Range(handle,first*4,n),close(){P.releaseMemory(handle);}};
}
// Apply W to a vector of ones without materializing either W or the 12M
// outputs. The rank-two factors are nonnegative, so a dot product is
// nonzero exactly when the two support masks overlap. Count each pair once.
export function projectAll(blocks,pose,progress=()=>{}){
    check(blocks.length===9&&blocks.every((b,id)=>b.stats.id===id));
    const tile=4096,output=new Float64Array(tile);
    let nonzero=0,activeRows=0,max=0,mass=0;
    for(let start=0;start<9;start+=3){
        const readers=[];
        try{
            for(let j=0;j<3;j++){
                const block=blocks[start+j],reader=openBlock(block,pose);
                readers.push(reader);
                let a=0,b=0,both=0,first=0,second=0;
                const length=block.cols?.length??block.matrix.columns;
                for(let at=0;at<length;at+=tile){
                    const words=reader.read(ROWS+at,Math.min(tile,length-at));
                    for(let i=0;i<words.length;i++){
                        const x=words[i]&65535,y=words[i]>>>16;
                        a+=x;b+=y;first+=Number(x>0);second+=Number(y>0);both+=Number(x>0&&y>0);
                    }
                }
                reader.right=[a,b,first,second,both];
            }
            const length=blocks[start].rows?.length??ROWS;
            for(let at=0;at<length;at+=tile){
                const n=Math.min(tile,length-at);
                output.fill(0,0,n);
                for(const reader of readers){
                    const [a,b,first,second,both]=reader.right,words=reader.read(at,n);
                    for(let i=0;i<n;i++){
                        const x=words[i]&65535,y=words[i]>>>16;
                        output[i]+=x*a+y*b;
                        nonzero+=x?(y?first+second-both:first):(y?second:0);
                    }
                }
                for(let i=0;i<n;i++){
                    activeRows+=Number(output[i]>0);max=Math.max(max,output[i]);mass+=output[i];
                }
            }
            progress((start+3)/9);
        }finally{for(const r of readers)r.close();}
    }
    return {nonzero,activeRows,max,mass};
}
function lowerBound(a,key){
    let start=0,end=a.length;
    while(start<end){
        const mid=(start+end)>>>1;
        if(a[mid]<key)start=mid+1;else end=mid;
    }
    return start;
}

// Combine suffix evidence with the actual checkpoint's next-byte distribution.
// Longer matches receive more weight. A miss backs off to the decoder alone.
export function combine(hits,logits) {
    const votes=new Float64Array(258);
    let mass=0,best=0;
    for(const {values,rowOrder,columnOrder,evidence} of hits) {
        if(!evidence) continue;
        const total=values.reduce((a,b)=>a+b,0);
        if(!total) continue;
        const length=Math.min(rowOrder,columnOrder);
        const weight=length**3*Math.min(4,Math.sqrt(evidence));
        for(let i=0;i<256;i++) votes[i]+=weight*values[i]/total;
        mass+=weight;best=Math.max(best,length);
    }
    const trust=mass ? Math.min(.95,mass/(mass+10)) : 0;
    if(logits){
        const top=Math.max(...logits.subarray(0,257)),prob=logits.map((x,i)=>i===257?0:Math.exp(x-top));
        const total=prob.reduce((a,b)=>a+b,0);
        for(let i=0;i<votes.length;i++) votes[i]=(1-trust)*prob[i]/total+(mass?trust*votes[i]/mass:0);
    }else if(mass)for(let i=0;i<votes.length;i++) votes[i]/=mass;
    return {token:mass||logits?votes.indexOf(Math.max(...votes)):256,order:best,trust,distribution:votes};
}
