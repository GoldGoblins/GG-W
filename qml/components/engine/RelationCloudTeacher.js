// Optional local, read-only two-position reference. BF16 Llama 3.1 70B
// in Hugging Face tensor layout. No executable model files or model cache.
const reference={d:8192,ffn:28672,head:128,kv:1024,layers:80,vocab:128256,bos:128000};
const requireValid=ok=>{if(!ok)throw Error('TEACHER_FORMAT');};
const slab=4*1024*1024;
const size=shape=>shape.reduce((a,b)=>a*b,1);
async function read(file,start,bytes){
    requireValid(Number.isSafeInteger(start)&&start>=0&&bytes>0&&bytes<=slab&&start+bytes<=file.size);
    const result=await file.slice(start,start+bytes).arrayBuffer();
    requireValid(result.byteLength===bytes);return result;
}
async function tensors(files,shape){
    const {d,ffn,kv,layers,vocab}=shape;
    const expected=new Map([['model.embed_tokens.weight',[vocab,d]],['lm_head.weight',[vocab,d]],
        ['model.norm.weight',[d]]]);
    for(let i=0;i<layers;i++){
        const key='model.layers.'+i+'.';
        for(const name of ['input_layernorm','post_attention_layernorm'])expected.set(key+name+'.weight',[d]);
        for(const name of ['q','k','v','o'])
            expected.set(key+'self_attn.'+name+'_proj.weight',[[ 'k','v' ].includes(name)?kv:d,d]);
        for(const name of ['up','gate','down'])
            expected.set(key+'mlp.'+name+'_proj.weight',name==='down'?[d,ffn]:[ffn,d]);
    }
    requireValid(files.length>0&&files.length<=expected.size);
    const index=new Map();
    for(const file of files){
        const n=Number(new DataView(await read(file,0,8)).getBigUint64(0,true));
        const header=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await read(file,8,n)));
        const ranges=[];
        for(const [name,entry] of Object.entries(header)){
            if(name==='__metadata__')continue;
            const dims=expected.get(name);
            requireValid(dims&&!index.has(name)&&entry.dtype==='BF16'&&Array.isArray(entry.shape)
                &&entry.shape.length===dims.length&&dims.every((v,i)=>entry.shape[i]===v)
                &&Array.isArray(entry.data_offsets)&&entry.data_offsets.length===2);
            const [begin,end]=entry.data_offsets;
            requireValid(Number.isSafeInteger(begin)&&Number.isSafeInteger(end)
                &&begin>=0&&end-begin===size(dims)*2&&end<=file.size-8-n);
            ranges.push([begin,end]);index.set(name,{file,start:8+n+begin,dims});
        }
        let next=0;
        for(const [begin,end] of ranges.sort((a,b)=>a[0]-b[0])){requireValid(begin===next);next=end;}
        requireValid(ranges.length&&next===file.size-8-n);
    }
    requireValid(index.size===expected.size);
    return index;
}

// The app always uses the fixed reference shape. The small test shape runs
// the same parser, tensor reads, projections and attention on known weights.
export async function referencePair(files,token,progress=()=>{},shape=reference){
    const {d,ffn,head,kv,layers,vocab,bos}=shape;
    requireValid(Number.isInteger(token)&&token>=0&&token<vocab&&d%kv===0&&kv%head===0&&head%2===0);
    const index=await tensors(files,shape);
    const table=new Float32Array(65536),bits=new Uint32Array(table.buffer);
    for(let i=0;i<table.length;i++)bits[i]=i<<16;
    let bytes=0,last=0;
    const parameters=Array.from(index.values()).reduce((a,t)=>a+size(t.dims),0);
    const total=2*(parameters-(vocab-2)*d);
    async function words(t,offset,count){
        const buf=await read(t.file,t.start+offset*2,count*2);bytes+=buf.byteLength;
        if(bytes-last>=128*1024*1024){last=bytes;progress(bytes/total);}
        return new Uint16Array(buf);
    }
    async function vector(name,offset=0){
        const values=await words(index.get(name+'.weight'),offset,d);
        const result=Float64Array.from(values,x=>table[x]);
        requireValid(result.every(Number.isFinite));return result;
    }
    async function product(name,inputs){
        const t=index.get(name+'.weight'),[rows,cols]=t.dims;
        const step=Math.floor(slab/(2*cols)),out=inputs.map(()=>new Float64Array(rows));
        for(let row=0;row<rows;row+=step){
            const count=Math.min(step,rows-row),values=await words(t,row*cols,count*cols);
            for(let r=0;r<count;r++){
                let a=0,b=0;
                for(let j=0;j<cols;j++){
                    const w=table[values[r*cols+j]];
                    a+=inputs[0][j]*w;
                    if(inputs.length===2)b+=inputs[1][j]*w;
                }
                requireValid(Number.isFinite(a)&&Number.isFinite(b));
                out[0][row+r]=a;if(inputs.length===2)out[1][row+r]=b;
            }
        }
        return out;
    }
    async function norm(name,x){
        const gain=await vector(name);
        return x.map(row=>{
            const inv=1/Math.sqrt(row.reduce((s,v)=>s+v*v,0)/d+1e-5);
            return row.map((v,i)=>v*inv*gain[i]);
        });
    }
    function rotate(row){
        // Position zero is unchanged. HF stores the two halves separately.
        for(let start=0;start<row.length;start+=head)for(let j=0;j<head/2;j++){
            const freq=500000**(-2*j/head),mix=Math.min(1,Math.max(0,(8192*freq/(2*Math.PI)-1)/3));
            const angle=freq*((1-mix)/8+mix),c=Math.cos(angle),s=Math.sin(angle);
            const i=start+j,k=i+head/2,a=row[i],b=row[k];
            row[i]=a*c-b*s;row[k]=a*s+b*c;
        }
    }
    const plus=(x,y)=>x.map((row,t)=>row.map((v,j)=>v+y[t][j]));
    let x=[await vector('model.embed_tokens',bos*d),await vector('model.embed_tokens',token*d)];
    for(let i=0;i<layers;i++){
        const key='model.layers.'+i+'.',att=key+'self_attn.',mlp=key+'mlp.';
        const n=await norm(key+'input_layernorm',x);
        const q=await product(att+'q_proj',n),k=await product(att+'k_proj',n),v=await product(att+'v_proj',n);
        rotate(q[1]);rotate(k[1]);
        const y=[new Float64Array(d),new Float64Array(d)];
        for(let j=0;j<d;j+=head){
            const offset=Math.floor(j/(head*(d/kv)))*head;
            let diff=0;
            for(let z=0;z<head;z++)diff+=q[1][j+z]*(k[1][offset+z]-k[0][offset+z]);
            const p=1/(1+Math.exp(diff/Math.sqrt(head)));
            for(let z=0;z<head;z++){
                y[0][j+z]=v[0][offset+z];
                y[1][j+z]=p*v[0][offset+z]+(1-p)*v[1][offset+z];
            }
        }
        x=plus(x,await product(att+'o_proj',y));
        const h=await norm(key+'post_attention_layernorm',x);
        const gate=await product(mlp+'gate_proj',h),up=await product(mlp+'up_proj',h);
        const activated=gate.map((row,t)=>row.map((z,j)=>z/(1+Math.exp(-z))*up[t][j]));
        x=plus(x,await product(mlp+'down_proj',activated));
    }
    const [logits]=await product('lm_head',await norm('model.norm',[x[1]]));
    requireValid(bytes===total);
    let best=0;
    for(let i=1;i<logits.length;i++)if(logits[i]>logits[best])best=i;
    const probability=1/logits.reduce((s,v)=>s+Math.exp(v-logits[best]),0);
    return {parameters,bytes,token:best,probability};
}
