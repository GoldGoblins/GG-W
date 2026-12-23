// Local, portable CPU implementation of the Qwen4 language path.
// Based on Aquarius Lab / Merlin Numa's qwen4_swarm_cuda.cu (Apache-2.0,
// see /qwen4 licens). No scripts or dynamic code from the model directory.
// The worker and the offline regression tests use the same synchronous reader.
import {position} from './RelationCloudTritMemory.js';

export function qwen4Reader(io,position,rails){
    if(rails.join(',')!=='0,1,3')throw Error('Qbit saknar giltiga tritkoder.');
    const text=name=>new TextDecoder().decode(io(name,0,io.size(name)));
    const meta=name=>JSON.parse(text(name));
    const weights=new Map(),layers=[];
    let params=0,files=0;
    for(let i=1;i<=33;i++){
        const name=i+'.json',file=i+'.xyz';
        if(!io.size(name)||!io.size(file))continue;
        if(io.size(name)>1048576)throw Error('Fel på XYZ-indexet.');
        const part=meta(name);
        if(part.format!=='gg.xyz.qwen4.t10.v1'||part.revision!=='c93e56b88723044caa5fb44d752795e41f7a0cc8'||
           part.file!==file||part.size!==io.size(file))throw Error('Fel version eller storlek på '+file);
        for(const [key,r] of Object.entries(part.weights)){
            const id=key.replace(/^model\.language_model\./,'');
            const n=r.shape.reduce((a,b)=>a*b,1);
            const bytes=r.dtype==='BF16'?2:r.dtype==='I64'?8:0;
            const size=bytes===2?4096*Math.ceil(n/2048):n*bytes;
            if(!bytes||!Number.isSafeInteger(n)||n<1||n*bytes!==r.bytes||
               !Number.isSafeInteger(r.offset)||r.offset<0||r.offset+size>part.size||
               weights.has(id))throw Error('Felaktig tensor i '+file);
            weights.set(id,{...r,file,n});
            if(bytes===2)params+=n;
        }
        files++;
    }
    const indices=new Uint16Array(32768);
    for(let i=0;i<indices.length;i++)indices[i]=(i&~2047)+position(i&2047,i>>11);
    // Convert five compact trits through the truth table returned by Qbit.
    const digit=Uint16Array.from({length:243},(_,x)=>{
        let v=0;
        for(let p=1;p<=81;p*=3){
            const r=rails[Math.floor(x/p)%3];
            v+=((r&1)+(r>>1))*p;
        }
        return v;
    });
    const lut=new Float32Array(65536).fill(NaN),bits=new Uint32Array(lut.buffer);
    for(let a=0;a<243;a++)for(let b=0;b<243;b++){
        const folded=digit[a]+243*digit[b];
        bits[a+256*b]=((folded>>1)|((folded&1)<<15))<<16;
    }
    function entry(key){
        const r=weights.get(key);
        if(!r)throw Error('Saknar '+key+' i XYZ.');
        return r;
    }
    function region(key,at,n){
        const r=entry(key);
        if(r.dtype!=='BF16'||!Number.isSafeInteger(at)||!Number.isSafeInteger(n)||at<0||n<=0||at+n>r.n)
            throw Error('Ogiltigt intervall i '+key);
        const first=Math.floor(at/2048)*2048,end=Math.ceil((at+n)/2048)*2048;
        const data=io(r.file,r.offset+first*2,(end-first)*2);
        if(data.byteLength!==(end-first)*2)throw Error('Ofullständig XYZ-sida.');
        return {word:new Uint16Array(data),first,at,n};
    }
    function unpack({word,first,at,n}){
        const out=new Float32Array(n);
        for(let i=0;i<n;i++){
            const k=at+i,j=k-(k&32767)+indices[k&32767]-first;
            out[i]=lut[word[j]];
        }
        return out;
    }
    function vector(key,at=0,n=entry(key).n){return unpack(region(key,at,n));}
    function integer(key){
        const r=entry(key);
        if(r.dtype!=='I64'||r.bytes>1024)throw Error('Fel n-gramtabell.');
        return new BigInt64Array(io(r.file,r.offset,r.bytes));
    }
    // Read a maximum of 8 MiB per tile. The physical XYZ permutation is
    // inverted at the accumulator, with no dense model-sized copy in RAM.
    function mul(key,x,expert=null){
        const r=entry(key),width=x.length,rows=r.shape.at(-2);
        if(r.shape.at(-1)!==width||r.shape.length!==(expert===null?2:3)||
            (expert!==null&&(!Number.isInteger(expert)||expert<0||expert>=256)))throw Error('Fel matrisform för '+key);
        const base=(expert??0)*rows*width,out=new Float32Array(rows);
        const count=Math.floor(4194304/width);
        for(let start=0;start<rows;start+=count){
            const last=Math.min(rows,start+count);
            const {word,first}=region(key,base+start*width,(last-start)*width);
            for(let row=start;row<last;row++){
                const index=base+row*width;
                let v=0;
                for(let j=0;j<width;j++){
                    const k=index+j;
                    v+=lut[word[k-(k&32767)+indices[k&32767]-first]]*x[j];
                }
                if(!Number.isFinite(v))throw Error('Ogiltigt XYZ-värde i '+key);
                out[row]=v;
            }
        }
        return out;
    }
    for(let i=0;i<40;i++)if(weights.has('layers.'+i+'.mlp.gate.weight'))layers.push(i);
    const status={files,params,matrices:weights.size,layers:layers.length};
    return {entry,vector,mul,integer,unpack,region,status,text,meta};
}

export function qwen4Tokenizer(source){
    const ranks=new Map(),words=[],encoder=new TextEncoder();
    for(const line of source.trim().split(/\r?\n/)){
        const [encoded,id]=line.split(' ');
        const bytes=atob(encoded);
        words[Number(id)]=bytes;ranks.set(bytes,Number(id));
    }
    if(ranks.size!==248044||words.length!==248044)throw Error('Fel version av Qwen4-tokeniseraren.');
    // Qwen4's pretokenize_regex, with scoped case-insensitivity for contractions.
    const pattern=/'(?:[sStdDmM]|[rR][eE]|[vV][eE]|[lL][lL])|[^\r\n\p{L}\p{N}]?[\p{L}\p{M}]+|\p{N}| ?[^\s\p{L}\p{M}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+/gu;
    function encode(s){
        const ids=[];
        for(const m of s.matchAll(pattern)){
            const symbols=Array.from(encoder.encode(m[0]),b=>String.fromCharCode(b));
            while(symbols.length>1){
                let min=Infinity,at=-1;
                for(let i=0;i+1<symbols.length;i++){
                    const r=ranks.get(symbols[i]+symbols[i+1]);
                    if(r<min){min=r;at=i;}
                }
                if(at<0)break;
                symbols.splice(at,2,symbols[at]+symbols[at+1]);
            }
            for(const word of symbols)ids.push(ranks.get(word));
        }
        return ids;
    }
    function decode(ids){
        return new TextDecoder().decode(Uint8Array.from(Array.from(ids,i=>words[i]??'').join(''),c=>c.charCodeAt(0)));
    }
    function prompt(ids,follow=false){
        const nl=encode('\n');
        const head=follow?[]:[248045,...encode('system\nReasoning effort is set to off.')];
        return [...head,248046,...nl,248045,...encode('user\n'),...ids,248046,...nl,
            248045,...encode('assistant\n'),248068,248069];
    }
    return {encode,decode,prompt};
}

// Sparse K/V positions. Adapted from the 4160-coordinate RoPE map in
// kv_cavity_o1.cuh. Keep unrotated keys, since the map moves as the
// window advances. Never allocate pages for the intervening positions.
export function qwen4Window(){
    const sink=[],recent=[],archive=[];
    let tail=-1;
    // Frozen pages are a bounded session working set, separate from the
    // user's explicit token records. Rank older pages with Qwen index keys.
    function compress(x){
        let abs=0;
        for(const y of x)abs=Math.max(abs,Math.abs(y));
        const scale=abs/127||1;
        return {scale,bytes:Int8Array.from(x,y=>Math.round(y/scale))};
    }
    const expand=x=>Float32Array.from(x.bytes,b=>b*x.scale);
    function archiveRow(row){
        if(!row.key)return;
        let page=archive.at(-1);
        const id=Math.floor(row.pos/64);
        if(page?.id!==id){
            page={id,center:new Float32Array(128),rows:[]};
            archive.push(page);
            if(archive.length>32)archive.shift();
        }
        for(let i=0;i<128;i++)page.center[i]+=row.key[i];
        page.rows.push({pos:row.pos,k:compress(row.k),value:compress(row.value)});
    }
    function append(pos,k,value,key){
        if(!Number.isSafeInteger(pos)||pos<=tail||pos>=2**40)throw Error('Ogiltig KV-position.');
        const row={pos,k,value,key};
        if(pos<64)sink.push(row);
        else{
            recent.push(row);
            while(recent.length&&recent[0].pos<=pos-2048)archiveRow(recent.shift());
        }
        tail=pos;
    }
    function coordinate(pos){
        if(tail<4160||pos<64)return pos;
        const left=tail+1-2048;
        return pos>=left?2112+(pos-left):64+2047*Math.log1p(pos-64)/Math.log1p(left-64);
    }
    function active(query){
        if(!query||!archive.length)return sink.concat(recent);
        const ranked=archive.map(page=>{
            let score=0;
            for(let i=0;i<512;i+=128){
                let dot=0;
                for(let j=0;j<128;j++)dot+=page.center[j]*query[i+j];
                score+=Math.max(0,dot)/page.rows.length;
            }
            return {page,score};
        }).sort((a,b)=>b.score-a.score).slice(0,4);
        const saved=ranked.flatMap(({page})=>page.rows.map(r=>({
            pos:r.pos,k:expand(r.k),value:expand(r.value)
        })));
        return sink.concat(saved,recent);
    }
    return {append,coordinate,active};
}

// Qwen4-MoE incremental text forward. FP32 CPU accumulators. No GPU,
// vision tower, speculative branch or executable model files.
export function qwen4Forward(book,stage){
    const {vector:v,mul:mm,integer}=book;
    const zeros=n=>new Float32Array(n);
    const sigmoid=x=>1/(1+Math.exp(-x)),silu=x=>x*sigmoid(x);
    function dot(a,b){
        let s=0;for(let i=0;i<a.length;i++)s+=a[i]*b[i];return s;
    }
    function rms(x,w,size,bias=1){
        const y=zeros(x.length);
        for(let i=0;i<x.length;i+=size){
            const h=x.subarray(i,i+size);
            const scale=1/Math.sqrt(dot(h,h)/size+1e-6);
            for(let j=0;j<size;j++)y[i+j]=x[i+j]*scale*(bias+w[(i+j)%w.length]);
        }
        return y;
    }
    function mix(x,key,final=false){
        const y=rms(x,v(key+'hc_norm.weight'),2048);
        const low=mm(key+'input_mix_weight_down.weight',y).map(t=>silu(t/4));
        const up=mm(key+'input_mix_weight_up.weight',low),z=zeros(2048);
        for(let i=0;i<8192;i++)z[i&2047]+=sigmoid(up[i])*y[i]/4;
        if(final)return z;
        const alpha=mm(key+'block_inject_weight.weight',y).map(t=>2*sigmoid(t/4));
        return {z,add(block){
            for(let i=0;i<8192;i++)x[i]+=alpha[i>>11]*block[i&2047];
        }};
    }
    function conv(x,w,history,dilation=1){
        const out=zeros(x.length);
        for(let t=0;t<4;t++){
            const item=t===3?x:history[history.length-(3-t)*dilation];
            if(item)for(let i=0;i<x.length;i++)out[i]+=item[i]*w[i*4+t];
        }
        history.push(x);if(history.length>3*dilation)history.shift();
        return out.map(silu);
    }
    function ple(h,tokens,history){
        const p='layers.1.ple.',k=p+'ple_embedding.';
        const factors=integer(k+'layer_multipliers'),offset=integer(k+'ngram_heads_offsets');
        const sizes=integer(k+'ngram_heads_vocab_sizes'),e=zeros(2048);
        let mixed=0n;
        for(let i=0;i<3;i++){
            mixed=BigInt.asIntN(64,mixed^(BigInt(tokens[i])*factors[i]));
            if(!i)continue;
            for(let head=8*(i-1);head<i*8;head++){
                const m=sizes[head],index=Number(offset[head]+(mixed%m+m)%m);
                const shard=Math.floor(index/1250028);
                e.set(v(k+'ngram_embedding.shard_'+shard+'.weight',index%1250028*128,128),head*128);
            }
        }
        const keys=rms(mm(p+'key_proj.weight',e),v(p+'norm_key.weight'),2048);
        const query=rms(h,v(p+'norm_query.weight'),2048),value=mm(p+'value_proj.weight',e);
        const gated=zeros(8192);
        for(let i=0;i<8192;i+=2048){
            const a=dot(keys.subarray(i,i+2048),query.subarray(i,i+2048))/Math.sqrt(2048);
            const g=sigmoid((a<0?-1:1)*Math.sqrt(Math.max(1e-6,Math.abs(a))));
            for(let j=0;j<2048;j++)gated[i+j]=g*value[j];
        }
        const y=conv(rms(gated,v(p+'norm_conv.weight'),2048),v(p+'conv1d.weight'),history,3);
        for(let i=0;i<8192;i++)h[i]+=gated[i]+y[i];
    }
    function linear(x,p,state){
        const qkv=conv(mm(p+'in_proj_qkv.weight',x),v(p+'conv1d.weight'),state.history);
        const z=mm(p+'in_proj_z.weight',x),a=mm(p+'in_proj_a.weight',x),b=mm(p+'in_proj_b.weight',x);
        const log=v(p+'A_log'),bias=v(p+'dt_bias'),out=zeros(4096);
        const memory=state.matrix??=zeros(32*128*128);
        for(let head=0;head<32;head++){
            const i=(head>>1)*128,j=head*128;
            const q=qkv.subarray(i,i+128),k=qkv.subarray(2048+i,2176+i);
            const sq=1/Math.sqrt(128*(dot(q,q)+1e-6)),sk=1/Math.sqrt(dot(k,k)+1e-6);
            const t=a[head]+bias[head],beta=sigmoid(b[head]);
            const decay=Math.exp(-Math.exp(log[head])*(Math.max(0,t)+Math.log1p(Math.exp(-Math.abs(t)))));
            const delta=qkv.slice(4096+j,4096+j+128);
            for(let r=0;r<128;r++){
                const offset=(j+r)*128,key=k[r]*sk;
                for(let d=0;d<128;d++)delta[d]-=(memory[offset+d]*=decay)*key;
            }
            for(let r=0;r<128;r++){
                const offset=(j+r)*128,key=k[r]*sk*beta,query=q[r]*sq;
                for(let d=0;d<128;d++)out[j+d]+=(memory[offset+d]+=key*delta[d])*query;
            }
        }
        const gated=rms(out,v(p+'norm.weight'),128,0).map((t,i)=>t*sigmoid(z[i]));
        return mm(p+'out_proj.weight',gated);
    }
    function rope(x,pos){
        for(let j=0;j<32;j++){
            const phase=pos/Math.pow(1e7,j/32),a=Math.cos(phase),b=Math.sin(phase);
            for(let i=j;i<x.length;i+=256){
                const lo=x[i],hi=x[i+32];x[i]=lo*a-hi*b;x[i+32]=hi*a+lo*b;
            }
        }
        return x;
    }
    function attention(x,p,state,pos){
        const both=mm(p+'q_proj.weight',x),q=zeros(4096);
        for(let i=0;i<16;i++)q.set(both.subarray(512*i,512*i+256),i*256);
        const window=state.kv??=qwen4Window();
        const k=rms(mm(p+'k_proj.weight',x),v(p+'k_norm.weight'),256);
        const value=mm(p+'v_proj.weight',x),out=zeros(4096);
        const index=p+'indexer.',ix=mm(index+'index_qk_proj.weight',x);
        function normalized(group,w){
            for(let i=0;i<group.length;i+=128){
                const h=group.subarray(i,i+128),avg=h.reduce((a,b)=>a+b)/128;
                for(let j=0;j<128;j++)h[j]-=avg;
            }
            return rms(group,w,128,0);
        }
        const key=normalized(ix.subarray(512),v(index+'k_layernorm.weight'));
        const query=normalized(ix.subarray(0,512),v(index+'q_layernorm.weight'));
        window.append(pos,k,value,key);
        const queries=rope(rms(q,v(p+'q_norm.weight'),256),window.coordinate(pos));
        const keys=window.active(query).map(row=>({k:rope(row.k.slice(),window.coordinate(row.pos)),value:row.value}));
        for(let h=0;h<16;h++){
            const i=h*256,j=(h>>3)*256,head=queries.subarray(i,i+256);
            let mx=-Infinity,total=0;
            for(const pair of keys){
                const score=dot(head,pair.k.subarray(j,j+256))/16;
                const m=Math.max(score,mx),a=Math.exp(mx-m),b=Math.exp(score-m);
                total=total*a+b;mx=m;
                for(let d=0;d<256;d++)out[i+d]=out[i+d]*a+b*pair.value[j+d];
            }
            for(let d=0;d<256;d++)out[i+d]*=sigmoid(both[2*i+256+d])/total;
        }
        return mm(p+'o_proj.weight',out);
    }
    function moe(x,p){
        const logits=mm(p+'gate.weight',x);
        const top=Array.from(logits.keys()).sort((a,b)=>logits[b]-logits[a]).slice(0,8);
        const scores=top.map(i=>Math.exp(logits[i]-logits[top[0]]));
        const total=scores.reduce((a,b)=>a+b,0);
        const shared=p+'shared_expert.';
        const gate=mm(shared+'gate_proj.weight',x),up=mm(shared+'up_proj.weight',x);
        const block=mm(shared+'down_proj.weight',gate.map((t,i)=>silu(t)*up[i]));
        const g=sigmoid(mm(p+'shared_expert_gate.weight',x)[0]);
        for(let i=0;i<2048;i++)block[i]*=g;
        top.forEach((e,j)=>{
            const gu=mm(p+'experts.gate_up_proj',x,e);
            const hidden=gu.slice(0,512).map((t,i)=>silu(t)*gu[i+512]);
            const down=mm(p+'experts.down_proj',hidden,e);
            for(let i=0;i<2048;i++)block[i]+=down[i]*scores[j]/total;
        });
        return block;
    }
    function session(){
        return {pos:0,prev:[248044,248044],conv:[],layers:Array.from({length:40},()=>({history:[]}))};
    }
    async function step(id,s,logits=true,progress=()=>{}){
        if(!Number.isInteger(id)||id<0||id>=248320||s.pos>=2**40)throw Error('Utanför Qwen4:s sekvens.');
        const part=book.region('embed_tokens.weight',id*2048,2048);
        part.word=new Uint16Array(await stage(part.word.buffer));
        const embedding=book.unpack(part),h=zeros(8192);
        for(let i=0;i<4;i++)h.set(embedding,i*2048);
        if(id===248044)s.prev=[248044,248044];
        for(let l=0;l<40;l++){
            const key='layers.'+l+'.',state=s.layers[l];
            if(l===1)ple(h,[id,...s.prev],s.conv);
            const a=mix(h,key+'attn_hyper_connection.');
            a.add(l%4===3?attention(a.z,key+'self_attn.',state,s.pos):linear(a.z,key+'linear_attn.',state));
            const m=mix(h,key+'mlp_hyper_connection.');
            m.add(moe(m.z,key+'mlp.'));
            progress(l+1);
        }
        s.pos++;s.prev=[id,s.prev[0]];
        if(!logits)return null;
        const scores=mm('lm_head.weight',mix(h,'hyper_connection_mixer.',true));
        let best=0;
        for(let i=1;i<scores.length;i++)if(scores[i]>scores[best])best=i;
        return best;
    }
    return {step,session,linear,attention,moe,mix};
}

// Sparse 1-based token addresses. A record occupies its actual interval,
// and a missing interval is never fabricated. Only explicitly recalled
// records enter the short attention window. No chat data is written to disk.
export function qwen4Vault(rails,stage){
    const limit=1000000000000,records=new Map(),values=new Int8Array(4).fill(-1);
    rails.forEach((v,i)=>values[v]=i);
    async function through(raw){
        const result=new Uint8Array(raw.length);
        for(let i=0;i<raw.length;i+=4096){
            const part=raw.slice(i,i+4096);
            const bytes=new Uint8Array(await stage(part.slice().buffer));
            if(bytes.length!==part.length||!bytes.every((v,j)=>v===part[j]))throw Error('Fel vid Pbit-återläsning.');
            result.set(bytes,i);
        }
        return result;
    }
    async function save(start,ids){
        if(!Number.isSafeInteger(start)||start<1||start+ids.length-1>limit||!ids.length)
            throw Error('Välj en ledig position mellan 1 och 1 000 000 000 000.');
        for(const [at,item] of records)if(start<at+item.length/3&&at<start+ids.length)
            throw Error('Positionen används redan.');
        const bytes=new Uint8Array(ids.length*3);
        ids.forEach((id,i)=>{
            if(!Number.isInteger(id)||id<0||id>=248320)throw Error('Felaktigt token.');
            for(let k=0;k<12;k++){
                bytes[i*3+(k>>2)]|=rails[id%3]<<(2*(k&3));id=Math.floor(id/3);
            }
        });
        records.set(start,await through(bytes));
    }
    async function recall(start){
        if(!Number.isSafeInteger(start)||start<1||start>limit)throw Error('Ogiltig adress.');
        for(const [at,item] of records)if(start>=at&&start<at+item.length/3){
            const bytes=await through(item.slice((start-at)*3)),ids=[];
            for(let i=0;i<bytes.length;i+=3){
                let id=0;
                for(let k=11;k>=0;k--){
                    const trit=values[bytes[i+(k>>2)]>>(2*(k&3))&3];
                    if(trit<0)throw Error('Ogiltig trit i kontexten.');
                    id=3*id+trit;
                }
                if(id>=248320)throw Error('Ogiltig kontext.');
                ids.push(id);
            }
            return ids;
        }
        throw Error('Ingen text sparad på adressen.');
    }
    return {save,recall};
}

export function qwen4Worker(){
    let book,tokenizer,vault,model,pending,dialog=null,busy=false;
    const note=text=>postMessage({note:text});
    function stage(buffer){
        return new Promise((resolve,reject)=>{
            pending={resolve,reject};
            postMessage({stage:buffer},[buffer]);
        });
    }
    async function command({files,rails,value}){
        if(files){
            const directory=new Map(files.map(f=>[f.name,f]));
            const reader=new FileReaderSync();
            const io=(name,at,size)=>reader.readAsArrayBuffer(directory.get(name).slice(at,at+size));
            io.size=name=>directory.get(name)?.size??0;
            book=qwen4Reader(io,position,rails);
            tokenizer=qwen4Tokenizer(book.text('tiktoken.model'));
            vault=qwen4Vault(rails,stage);
            const {files:n,params,matrices}=book.status;
            if(n===33&&params===55518065792&&matrices===1102)model=qwen4Forward(book,stage);
            return n+'/33 XYZ-filer · '+params.toLocaleString('sv-SE')+' BF16-värden\n'+
                (model?'Språkmodell ansluten · /qwen4 fråga Hej':'Ofullständig import. Anslut mappen igen efter importen.')+
                '\nGles kontext · /qwen4 spara 100 text · /qwen4 läs 100';
        }
        if(!tokenizer)throw Error('Välj /qwen4 öppna först.');
        const save=/^spara\s+(\d+)\s+([\s\S]+)$/i.exec(value),read=/^läs\s+(\d+)$/i.exec(value);
        if(save){
            const ids=tokenizer.encode(save[2]);
            await vault.save(Number(save[1]),ids);
            return ids.length+' token · Pbit verifierat · adress '+save[1]+' · endast under denna session';
        }
        if(read)return tokenizer.decode(await vault.recall(Number(read[1])));
        const ask=/^fråga\s+(?:@(\d+)\s+)?([\s\S]+)$/i.exec(value);
        if(!ask)throw Error('Exempel · /qwen4 fråga @100 Vad står i texten?');
        if(!model)throw Error('Alla 33 XYZ-filer behövs för språkmodellen.');
        const context=ask[1]?[...await vault.recall(Number(ask[1])),...tokenizer.encode('\n')]:[];
        const ids=tokenizer.prompt([...context,...tokenizer.encode(ask[2])],!!dialog);
        const lead=ids.indexOf(248045,1)+1+tokenizer.encode('user\n').length;
        if(ids.length>1048512)throw Error('Dela upp frågan i mindre delar.');
        const state=dialog??model.session(),answer=[];
        dialog=null; // failed or interrupted turns cannot be continued half-written
        const status=n=>layer=>{
            if(layer%10===0)note('Läser token '+(n+1)+' av '+ids.length+' · lager '+layer+'/40');
        };
        let next;
        for(let i=0;i<ids.length;i++){
            if(i===lead&&ask[1])state.pos=Math.max(state.pos,Number(ask[1])-1);
            next=await model.step(ids[i],state,i===ids.length-1,status(i));
        }
        for(let t=0;t<64&&next<248044;t++){
            answer.push(next);
            note(tokenizer.decode(answer));
            next=await model.step(next,state,t<63);
        }
        dialog=state;
        return (tokenizer.decode(answer)||'Modellen avslutade utan text.')+(answer.length===64?'\n[64 token]':'');
    }
    onmessage=async({data})=>{
        if(pending&&('result' in data||data.failure)){
            const call=pending;pending=null;
            if(data.failure)call.reject(Error(data.failure));else call.resolve(data.result);
            return;
        }
        if(busy)return;
        busy=true;
        try{postMessage({reply:await command(data),ready:!!model});}
        catch(error){postMessage({error:error.message});}
        finally{busy=false;}
    };
}

export function createQwen4Language(colony){
    let worker=null,request=null,port=null,epoch=0,ready=false;
    function close(){
        epoch++;worker?.terminate();worker=port=null;ready=false;
        if(request)request.reply('Qwen4 stoppad. Sessionsminnet har frigjorts.','OMNI');
        request=null;
    }
    function send(data,turn){
        if(request)throw Error('Qwen4 arbetar. Avbryt med /qwen4 stopp.');
        if(!worker)throw Error('Anslut mappen .runtime/qwen4-xyz med /qwen4 öppna.');
        request=turn;
        turn.reply('Qwen4 · arbetar lokalt…','OMNI');
        try{worker.postMessage(data);}catch(e){close();throw e;}
    }
    async function start(files,turn,stamp){
        const list=Array.from(files).filter(f=>/^(?:[1-9]|[12]\d|3[0-3])\.(?:xyz|json)$|^tiktoken\.model$/.test(f.name)&&
            (!f.webkitRelativePath||f.webkitRelativePath.split('/').length===2));
        if(!list.some(f=>f.name==='tiktoken.model')||new Set(list.map(f=>f.name)).size!==list.length)
            throw Error('Välj GG:s mapp .runtime/qwen4-xyz.');
        const link=await colony.languagePort();
        if(stamp!==epoch)return;
        close();port=link;
        const code=[position,qwen4Reader,qwen4Tokenizer,qwen4Window,qwen4Forward,qwen4Vault,qwen4Worker].map(fn=>fn.toString()).join('\n')+
            '\nqwen4Worker();';
        const url=URL.createObjectURL(new Blob([code],{type:'text/javascript'}));
        try{worker=new Worker(url);}finally{URL.revokeObjectURL(url);}
        const current=worker;
        worker.onerror=event=>{
            if(worker!==current)return;
            const turn=request;close();turn?.reply(event.message||'Kunde inte läsa XYZ-modellen.','FEL');
        };
        worker.onmessage=({data})=>{
            if(worker!==current||!request)return;
            if(data.stage){
                try{
                    const bytes=port.cube.put(new Uint8Array(data.stage));
                    const result=bytes.slice().buffer;
                    worker.postMessage({result},[result]);
                }catch(e){worker.postMessage({failure:e.message});}
            }else if('note' in data)request.reply(data.note,'QWEN4 · XYZ');
            else{
                if('ready' in data)ready=data.ready;
                request.reply(data.error??data.reply,data.error?'FEL':'QWEN4 · XYZ');
                request=null;
            }
        };
        send({files:list,rails:Array.from(link.rails)},turn);
    }
    function handle(value,turn){
        const q=value.trim();
        if(/^stopp$/i.test(q)){close();turn.reply('Qwen4 frånkopplad.','OMNI');return true;}
        if(/^öppna$/i.test(q)){
            if(request)throw Error('Avbryt först med /qwen4 stopp.');
            const input=document.createElement('input'),stamp=++epoch;
            input.type='file';input.multiple=true;input.webkitdirectory=true;
            input.onchange=()=>start(input.files,turn,stamp).catch(e=>turn.reply(e.message,'FEL'));
            turn.reply('Välj mappen .runtime/qwen4-xyz i GG. Filerna läses lokalt.','OMNI');
            input.click();return true;
        }
        if(/^(?:spara|läs|fråga)(?:\s|$)/i.test(q)){send({value:q},turn);return true;}
        return false;
    }
    window.addEventListener('pagehide',close,{once:true});
    return {handle,close,get ready(){return ready;}};
}
