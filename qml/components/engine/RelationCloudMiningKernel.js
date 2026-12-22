// Private Logiklabb compute page. No network handles, wallet or pool credentials.
// Each row holds a 76-byte Bitcoin header prefix, first nonce, count and target.
// Only Logiklabb's packed XYZ cells cross the WebGPU input boundary.
(async()=>{
    'use strict';
    const check=(ok,name)=>{if(!ok)throw Error(name);};
    const hex=bytes=>Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
    const config=window.ggLogicLabConfig;
    window.ggLogicLabConfig=null;
    try{
        const {memory:RAM,hilbert,core,pbit}=window.ggXYZModules;
        delete window.ggXYZModules;
        const {device,errors,adapter}=window.ggCloudGPUHashSession;
        check(adapter.fallback===false && !/swiftshader|llvmpipe|software/i.test(adapter.description),'HARDWARE_REQUIRED');
        const mod=await WebAssembly.compile(core);
        check(!WebAssembly.Module.imports(mod).length,'AQUARIUS_IMPORT');
        const aq=(await WebAssembly.instantiate(mod)).exports;
        const pmod=await WebAssembly.compile(pbit);
        check(!WebAssembly.Module.imports(pmod).length,'PBIT_IMPORT');
        const pb=new WebAssembly.Instance(pmod).exports;
        pb.pbit_init(1n<<62n,0n);
        const book=new DataView(pb.memory.buffer);
        const key=Array.from({length:128},(_,i)=>pb.pbit_hilbert48_encode(i&7,(i>>3)&7,i>>6));
        check(new Set(key).size===128,'PBIT_ADDRESS');
        function interval(row,active){
            const ptr=pb.pbit_probe(0n,key[row]);
            check(book.getBigUint64(ptr,true)===0n&&book.getBigUint64(ptr+8,true)===key[row]&&
                book.getUint32(ptr+64,true)===1&&book.getUint32(ptr+68,true)===1&&
                (book.getUint32(ptr+60,true)===2)===active,'PBIT_PROBE');
            return book.getBigUint64(ptr+40,true);
        }
        const input=new Uint8Array(aq.memory.buffer,aq.ss_core_io_ptr(),80);
        const output=new Uint8Array(aq.memory.buffer,aq.ss_core_aux_ptr(),32);
        function verify(header){
            input.set(header);
            aq.ss_core_sha256(0,80,0);
            input.set(output);
            aq.ss_core_sha256(0,32,0);
            const bytes=output.slice().reverse();
            input.fill(0);output.fill(0);
            return bytes;
        }
        const source=window.ggCloudGPUHashHelpers.sha256WGSL()+`
@group(0) @binding(0) var<storage, read> xyz:array<u32>;
struct Results { count:atomic<u32>, sample:array<u32,8>, hits:array<atomic<u32>,128> }
@group(0) @binding(1) var<storage,read_write> result:Results;

// Inverse of RelationCloudPagedGeometry.encodePacked, 11/11/10 bits.
fn shiftAt(word:u32, axis:u32)->u32 {
    var x=word+(axis+1u)*0x9e3779b1u;
    x^=x>>16u; x*=0x7feb352du; x^=x>>15u; x*=0x846ca68bu;
    return x^(x>>16u);
}
fn readCell(word:u32)->u32 {
    let v=xyz[word];
    return ((v-shiftAt(word,0u))&2047u) |
           ((((v>>11u)-shiftAt(word,1u))&2047u)<<11u) |
           ((((v>>22u)-shiftAt(word,2u))&1023u)<<22u);
}
fn swapBytes(v:u32)->u32 {
    return (v<<24u)|((v&0xff00u)<<8u)|((v>>8u)&0xff00u)|(v>>24u);
}
@compute @workgroup_size(64)
fn main(@builtin(global_invocation_id) id:vec3<u32>,@builtin(num_workgroups) dims:vec3<u32>){
    // A compact dispatch shares one header. Each y selects a distinct
    // virtual lane and x selects a single attempt in that lane.
    let stride=readCell(29u);
    let compact=stride!=0u;
    let base=select(id.y*32u,0u,compact);
    let offset=id.y*stride;
    let length=readCell(base+20u);
    let size=select(length,min(stride,length-offset),compact);
    if(id.x>=size){return;}
    let nonce=readCell(base+19u)+offset+id.x;
    var words:array<u32,16>;
    for(var i=0u;i<16u;i++){words[i]=readCell(base+i);}
    let h=compress256(initialHash,words);
    var tail:array<u32,16>;
    tail[0]=readCell(base+16u);tail[1]=readCell(base+17u);tail[2]=readCell(base+18u);
    tail[3]=swapBytes(nonce);tail[4]=0x80000000u;tail[15]=640u;
    let first=compress256(h,tail);
    var second:array<u32,16>;
    for(var i=0u;i<8u;i++){second[i]=first[i];}
    second[8]=0x80000000u;second[15]=256u;
    let digest=compress256(initialHash,second);
    if(compact && id.x+1u==size){atomicAdd(&result.hits[86u],size);}
    if(id.y+1u==dims.y && id.x+1u==size){
        for(var i=0u;i<8u;i++){result.sample[i]=swapBytes(digest[7u-i]);}
        if(compact){
            atomicStore(&result.hits[80u],readCell(30u));
            atomicStore(&result.hits[81u],readCell(31u));
        }
    }
    for(var i=0u;i<8u;i++){
        let part=swapBytes(digest[7u-i]);let bound=readCell(base+21u+i);
        if(part>bound){return;}
        if(part<bound){break;}
    }
    let slot=atomicAdd(&result.count,1u);
    if(compact){
        if(slot<80u){atomicStore(&result.hits[slot],nonce);}
    }else if(slot<64u){
        atomicStore(&result.hits[2u*slot],id.y);
        atomicStore(&result.hits[2u*slot+1u],nonce);
    }
}`;
        device.pushErrorScope('validation');
        const module=device.createShaderModule({code:source});
        const pipeline=await device.createComputePipelineAsync({layout:'auto',compute:{module,entryPoint:'main'}});
        const gpu=device.createBuffer({size:16384,usage:GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST});
        const result=device.createBuffer({size:548,usage:GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_SRC|GPUBufferUsage.COPY_DST});
        const readback=device.createBuffer({size:548,usage:GPUBufferUsage.MAP_READ|GPUBufferUsage.COPY_DST});
        const bind=device.createBindGroup({layout:pipeline.getBindGroupLayout(0),entries:[
            {binding:0,resource:{buffer:gpu}},{binding:1,resource:{buffer:result}}]});
        check(!await device.popErrorScope(),'PIPELINE_INVALID');
        const memory=RAM.createMemory({byteLength:20480,fixedCloud:8});
        const handle=RAM.prepareMemory(memory,RAM.identityPose());
        const order=Array.from({length:128},(_,i)=>({i,h:hilbert(i&7,(i>>3)&7,i>>6)}))
            .sort((a,b)=>a.h<b.h?-1:a.h>b.h?1:0).map(e=>e.i);
        // A self-inverse XOR store into the real packed pages. Empty pages
        // decode to zero. Both sides of the transfer are checked on removal.
        function toggle(address,words){
            const cells=RAM.read32Range(handle,address,words.length);
            for(let i=0;i<words.length;i++)cells[i]^=words[i];
            RAM.write32Range(handle,address,cells);
        }
        function remove(address,words){
            toggle(address,words);
            check(!RAM.read32Range(handle,address,words.length).some(Boolean),'XYZ_UNDO');
            words.fill(0);
        }
        window.ggXYZBatch=async({rows,wire})=>{
            check(Number.isInteger(rows)&&rows>=1&&rows<=128&&wire.length<24000,'ROWS_INVALID');
            const data=Uint8Array.from(atob(wire),c=>c.charCodeAt(0));
            check(data.length===rows*128,'SIZE_INVALID');
            const sorted=order.filter(i=>i<rows);
            const words=new Uint32Array(data.buffer),payload=new Uint32Array(words.length);
            const stride=words[29],compact=stride!==0;
            if(compact){
                check(rows===1&&stride===1000&&words[30]<1250000&&
                    words[31]*stride===words[19]&&words[19]+words[20]<=4000000000,'GPU_ADDRESS');
            }
            const replyBytes=compact?384:548;
            // Pbit owns each (count,first) pair until its dispatch has been checked.
            // The overlay never exceeds 128 of its 1024 undo entries.
            check(pb.pbit_undo_depth()===0,'PBIT_DIRTY');
            for(let i=0;i<rows;i++){
                const start=i*32;
                const range=BigInt(words[start+20])<<32n|BigInt(words[start+19]);
                check(pb.pbit_write(0n,key[i],range,2)===0,'PBIT_WRITE');
                words[start+19]=0;words[start+20]=0;
            }
            check(pb.pbit_undo_depth()===rows,'PBIT_DEPTH');
            let max=0,total=0;
            for(let i=0;i<rows;i++){
                const start=sorted[i]*32,range=interval(sorted[i],true);
                const first=Number(range&0xffffffffn),n=Number(range>>32n);
                check(n>0&&n<=(compact?4000000:10000)&&first+n<=4294967296,'RANGE_INVALID');
                max=Math.max(max,n);total+=n;
                payload.set(words.subarray(start,start+32),i*32);
                payload[i*32+19]=first;payload[i*32+20]=n;
            }
            data.fill(0);
            toggle(0,payload);
            device.pushErrorScope('validation');
            for(const page of memory.pages){
                const start=page.index*4096;
                if(start<payload.byteLength){
                    const used=Math.min(1024,(payload.byteLength-start)/4);
                    device.queue.writeBuffer(gpu,start,page.cells.subarray(0,used));
                }
            }
            const enc=device.createCommandEncoder();
            enc.clearBuffer(result);
            const pass=enc.beginComputePass();
            pass.setPipeline(pipeline);pass.setBindGroup(0,bind);
            if(compact)pass.dispatchWorkgroups(Math.ceil(Math.min(stride,max)/64),Math.ceil(max/stride));
            else pass.dispatchWorkgroups(Math.ceil(max/64),rows);
            pass.end();
            enc.copyBufferToBuffer(result,0,readback,0,replyBytes);
            enc.clearBuffer(result);enc.clearBuffer(gpu);
            device.queue.submit([enc.finish()]);
            await readback.mapAsync(GPUMapMode.READ,0,replyBytes);
            const answer=new Uint32Array(readback.getMappedRange(0,replyBytes)).slice();
            readback.unmap();
            const clear=device.createCommandEncoder();
            clear.clearBuffer(readback);
            device.queue.submit([clear.finish()]);
            check(!await device.popErrorScope()&&!errors.length,'GPU_FAILED');
            toggle(16384,answer);
            const verified=RAM.read32Range(handle,16384,replyBytes/4);
            check(verified[0]<=(compact?80:64),'HITS_OVERFLOW');
            if(compact)check(verified[95]===total&&verified[89]===payload[30]&&
                verified[90]===payload[31],'GPU_COVERAGE');
            function observe(row,nonce){
                check(row<rows,'ROW_INVALID');
                const src=RAM.read32Range(handle,row*128,29);
                const header=new DataView(new ArrayBuffer(80));
                for(let i=0;i<19;i++)header.setUint32(4*i,src[i],false);
                const n=nonce??src[19]+src[20]-1;
                check(n>=src[19]&&n<src[19]+src[20],'NONCE_INVALID');
                header.setUint32(76,n,true);
                const digest=verify(new Uint8Array(header.buffer));
                const limit=Array.from(src.subarray(21),x=>x.toString(16).padStart(8,'0')).join('');
                return {row:sorted[row],nonce:n,digest:hex(digest),limit};
            }
            const sample=observe(rows-1);
            const actual=Array.from(verified.subarray(1,9),x=>x.toString(16).padStart(8,'0')).join('');
            check(actual===sample.digest,'AQUARIUS_MISMATCH');
            const hits=[];
            for(let i=0;i<verified[0];i++){
                const h=compact?observe(0,verified[9+i]):observe(verified[9+2*i],verified[10+2*i]);
                check(h.digest<=h.limit,'FALSE_HIT');
                if(!compact)hits.push([h.row,h.nonce,h.digest]);
            }
            const output=compact?{receipt:btoa(String.fromCharCode(...new Uint8Array(
                verified.buffer,verified.byteOffset,replyBytes)))}:
                {total,nonce:sample.nonce,row:sample.row,digest:actual,hits};
            remove(16384,answer);remove(0,payload);
            check(pb.pbit_rewind(rows)===rows&&pb.pbit_undo_depth()===0,'PBIT_REWIND');
            for(let i=0;i<rows;i++)interval(i,false);
            verified.fill(0);
            window.ggLogicLabResult={status:'PASS',...output,restored:true,pbitRows:rows,
                xyzBytes:RAM.stats(memory).coordinateBytes};
        };
        window.ggLogicLabResult={status:'READY',vendor:adapter.vendor};
    }catch(error){
        window.ggLogicLabResult={status:'ERROR',error:/^[A-Z_]+$/.test(error.message)?error.message:error.name};
    }
})();
