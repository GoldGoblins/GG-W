import * as Paged from './RelationCloudPagedGeometry.js';
import {packedProfile,unpackProfile,manifest,tritsAt,readTritAddress,fold,predictSlot} from './RelationCloudRecoveryModel.js';

export const CHUNK=4*1024*1024;
const TOP=3n**2048n-1n;
const equal=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);

// The current source defines the byte offsets. Never substitute the training
// lengths for changed files in a mounted folder.
export function layout(sizeOf=(_name,size)=>size){
    let total=0,resized=0;
    const files=manifest.map(([name,original,group],id)=>{
        const size=sizeOf(name,original);
        const start=total;
        total+=size;
        if(!Number.isSafeInteger(total)||!Number.isSafeInteger(size)||size<=0)
            throw Error('Ogiltig filstorlek för '+name);
        if(size!==original)resized++;
        return {id,name,size,start,group};
    });
    const span=BigInt(total-1);
    function address(id,offset){
        const file=files[id];
        if(!file||!Number.isSafeInteger(offset)||offset<0||offset>=file.size)
            throw Error('Välj en byte inom filen.');
        return BigInt(file.start+offset)*TOP/span;
    }
    function locate(key){
        if(key<0n||key>TOP)throw Error('Adressen ligger utanför 3²⁰⁴⁸.');
        const position=Number((key*span+TOP-1n)/TOP);
        let lo=0,hi=files.length;
        while(hi-lo>1){
            const mid=(lo+hi)>>1;
            if(files[mid].start<=position)lo=mid;else hi=mid;
        }
        const offset=position-files[lo].start;
        if(address(lo,offset)!==key)throw Error('Ingen byte på den adressen.');
        return {id:lo,offset};
    }
    return {files,total,resized,address,locate};
}

async function readBlock(read,file,start,end){
    const block=await read(file,start,end);
    if(!(block instanceof Uint8Array)||block.length!==end-start)
        throw Error('Ofullständig läsning av '+file.name);
    return block;
}

export function createRecovery(index,read){
    const pose={centers:new Float32Array(27),frames:new Float32Array(81)};
    for(let i=0;i<9;i++)for(let j=0;j<3;j++)pose.frames[i*9+j*4]=1;
    const ram=Paged.prepareMemory(Paged.createMemory({byteLength:4096,fixedCloud:8}),pose);
    function xyz(at,bytes){
        Paged.loadBytes(ram,at,bytes);
        return Paged.readBytes(ram,at,bytes.length);
    }
    let code;
    try{
        const record=Uint8Array.from(atob(packedProfile),ch=>ch.charCodeAt(0));
        const stored=xyz(0,record);
        if(!equal(stored,record))throw Error('Profilen kunde inte läsas ur XYZ-minnet.');
        code=unpackProfile(stored);
    }catch(error){
        Paged.releaseMemory(ram);
        throw error;
    }

    async function preview(id,offset){
        const key=index.address(id,offset);
        const point=index.locate(readTritAddress(xyz(512,tritsAt(key))));
        if(point.id!==id||point.offset!==offset)throw Error('Fel vid återgång från XYZ.');
        const file=index.files[id],start=offset-offset%512,end=Math.min(file.size,start+512);
        const predicted=code[predictSlot(file.group,offset)];
        const info={id,offset,start,key:String(key),predicted};
        if(!read)return info;
        const bytes=await readBlock(read,file,start,end);
        const residual=new Uint8Array(bytes.length),restored=new Uint8Array(bytes.length);
        fold(bytes,residual,code,file.group,start,false);
        fold(xyz(1024,residual),restored,code,file.group,start,true);
        if(!equal(bytes,restored))throw Error('Återläsningen avviker i '+file.name);
        return {...info,restored};
    }

    // Only the profile and inspected pages use the XYZ store. The bulk pass
    // reuses two bounded work buffers and compares every inverse to its input.
    async function verify(report=()=>{}){
        if(!read)throw Error('Anslut en källa för att återställa.');
        const scratch=new Uint8Array(CHUNK),output=new Uint8Array(CHUNK);
        const result={checked:0,correct:0,matched:0,verified:0,good:0};
        const t0=performance.now();
        let last=t0;
        for(const file of index.files){
            let predicted=0;
            for(let start=0;start<file.size;start+=CHUNK){
                const end=Math.min(start+CHUNK,file.size);
                const bytes=await readBlock(read,file,start,end);
                const residual=scratch.subarray(0,bytes.length),restored=output.subarray(0,bytes.length);
                fold(bytes,residual,code,file.group,start,false);
                fold(residual,restored,code,file.group,start,true);
                let hits=0;
                for(let i=0;i<bytes.length;i++){
                    if(restored[i]!==bytes[i])throw Error('Avvikelse i '+file.name+' vid byte '+(start+i));
                    // Permutation changes order only. Zero means no correction.
                    hits+=Number(residual[i]===0);
                }
                predicted+=hits;
                result.correct+=hits;
                result.checked+=bytes.length;
                if(end===file.size){
                    result.verified++;
                    result.good++;
                    if(predicted===file.size)result.matched++;
                }
                const now=performance.now();
                if(now-last>200){
                    report({...result,name:file.name,ms:now-t0});
                    last=now;
                }
            }
        }
        return {...result,ms:performance.now()-t0};
    }
    return {preview,verify,locate:index.locate,close:()=>Paged.releaseMemory(ram)};
}
