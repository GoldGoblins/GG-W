import {buildBlock,openBlock,combine,projectAll,MAX_BYTES} from './RelationCloudContext.js';
import * as C from './RelationCloudCausalLanguage.js';

let source,blocks,aquarius,painter;
const report=progress=>postMessage({progress});
function buildPart({bytes,pose,first}){
    return Array.from({length:3},(_,i)=>buildBlock(first+i,bytes,pose,p=>report((i+p)/3)));
}

// Small inputs stay in one worker. For a larger document, each row group
// builds its three clouds concurrently with the other groups. Transfer
// the two remote page sets once. No UI round trip in the generation loop.
async function build({bytes,pose}){
    source=bytes;
    if(bytes.length<=65536){
        blocks=Array.from({length:9},(_,id)=>buildBlock(id,bytes,pose,p=>report((id+p)/9)));
    }else{
        const helpers=[],progress=new Float64Array(3);
        const remote=group=>new Promise((resolve,reject)=>{
            const worker=new Worker(import.meta.url,{type:'module'});
            helpers.push(worker);
            worker.onerror=worker.onmessageerror=()=>reject(Error('CONTEXT_BUILD'));
            worker.onmessage=({data})=>{
                if(data.error){reject(Error('CONTEXT_BUILD'));return;}
                progress[group]=data.progress??1;report((progress[0]+progress[1]+progress[2])/3);
                if(data.value)resolve(data.value);
            };
            worker.postMessage({op:'part',bytes,pose,first:group*3});
        });
        try{
            const a=remote(1),b=remote(2);
            const first=Array.from({length:3},(_,id)=>buildBlock(id,bytes,pose,p=>{
                progress[0]=(id+p)/3;report(progress[0]/3);
            }));
            progress[0]=1;
            const [second,third]=await Promise.all([a,b]);
            blocks=[...first,...second,...third];
        }finally{for(const worker of helpers)worker.terminate();}
    }
    return blocks.map(block=>block.stats);
}
function infer({op,pose,neural,prefix,data}){
    if(op==='project')return projectAll(blocks,pose,report);
    if(op==='document')return C.forwardDocument(neural.config,neural.weights,source,prefix,report);
    const readers=[];
    try{
        for(const block of blocks)readers.push(openBlock(block,pose));
        const read=(input,distribution=false)=>{
            const hits=readers.map(block=>block.query(input));
            let logits;
            if(neural){
                const tokens=Uint16Array.from([C.BOS,...input].slice(-neural.config.context));
                logits=C.forwardNext(neural.config,neural.weights,tokens);
            }
            const joint=combine(hits,logits);
            if(distribution)return joint.distribution;
            return {joint:joint.token,base:logits?combine([],logits).token:null};
        };
        if(op==='coast')return read(prefix,true);
        if(op==='lesson'){
            // Teacher proposes real operators. Rank a bounded shortlist with the
            // checkpoint and all nine clouds, never by rewriting the physical law.
            const names=data.map(operator=>new TextEncoder().encode(operator.cue??operator.name));
            const prompt=Array.from(prefix.slice(-256));
            const cache=new Map();
            let best=-Infinity,selected;
            for(let i=0;i<names.length;i++){
                const bytes=names[i],context=prompt.slice();
                let score=data[i].cue?0:-Math.log1p(i);
                for(const byte of bytes.slice(0,4)){
                    const key=context.slice(prompt.length).join(',');
                    if(!cache.has(key))cache.set(key,read(Uint8Array.from(context),true));
                    score+=Math.log(1e-6+cache.get(key)[byte])/4;
                    context.push(byte);
                }
                if(score>best){best=score;selected=data[i];}
            }
            return selected;
        }
        if(op==='check'){
            const count=Math.min(32,data.length-1);
            let jointHits=0,baseHits=0;
            for(let i=0;i<count;i++){
                const at=1+Math.floor((i+.5)*(data.length-1)/count);
                const {joint,base}=read(data.subarray(Math.max(0,at-256),at));
                jointHits+=Number(joint===data[at]);baseHits+=Number(base===data[at]);
            }
            return {jointHits,baseHits,count};
        }
        if(op!=='generate')throw Error('CONTEXT_OPERATION_INVALID');
        const result=new Uint8Array(prefix.length+32);result.set(prefix);
        let count=0,end=prefix.length;
        while(end<result.length){
            const {joint}=read(result.subarray(0,end));
            count++;
            if(joint>=256)break;
            result[end++]=joint;
            if(!(count%8))postMessage({partial:result.slice(prefix.length,end)});
        }
        return {bytes:result.slice(prefix.length,end),count};
    }finally{for(const reader of readers)reader.close();}
}
self.onmessage=async({data})=>{
    try{
        if(data.op==='aquarius'){
            const {openAquarius}=await import('./RelationCloudAquarius.js');
            aquarius=await openAquarius();
            let bytes=aquarius.bytes;
            if(data.bytes){
                if(bytes.length+1+data.bytes.length>MAX_BYTES)throw Error('AQUARIUS_SOURCE_LIMIT');
                const combined=new Uint8Array(bytes.length+1+data.bytes.length);
                combined.set(bytes);combined[bytes.length]=10;combined.set(data.bytes,bytes.length+1);
                bytes=combined;
            }
            const stats=await build({bytes,pose:data.pose});
            aquarius.bytes=null;
            postMessage({value:{...aquarius.info,stats,length:source.length}});return;
        }
        if(data.op==='forecast'){
            const {forecast}=await import('./RelationCloudForecast.js');
            postMessage({value:forecast(data.lon,data.lat,data.basin,data.from)});
            return;
        }
        if(data.op==='field'){
            const {image}=aquarius.fieldTick(data);
            postMessage({value:{image}},[image.pixels.buffer]);return;
        }
        if(data.op==='fire'){
            const value=aquarius.fireTick(data);
            postMessage({value},[(value.fields??value.image.pixels).buffer]);return;
        }
        if(data.op==='paint-fire'){
            if(!painter){
                const {createFirePainter}=await import('./RelationCloudAquarius.js');
                painter=await createFirePainter();
            }
            const image=painter.paint(data.fields,data.width,data.view);
            postMessage({value:{image,bytes:painter.bytes}},[image.pixels.buffer]);return;
        }
        if(data.op==='resolve'){
            const choose=ops=>infer({...data,op:'lesson',prefix:new TextEncoder().encode(data.query+' '),data:ops});
            const value=await aquarius.resolve(data.query,choose,data.move,data.view,data.live);
            if(value.camera?.island&&data.coast){
                // Text-only workers never load camera, traffic or planet data.
                const {coastGround,coastProfile,coastSeed,rankRidges,transferCoast}=await import('./RelationCloudCoast.js');
                const g=value.camera.ground;
                const seed=coastSeed(g,data.coast.serial);
                value.camera.initialCoast=transferCoast(g,seed,data.coast.memory);
                const terrain=coastGround(g,value.camera.initialCoast,seed);
                const prefix=new TextEncoder().encode('@r:'+coastProfile(terrain));
                value.camera.priority=rankRidges(infer({...data,op:'coast',prefix}));
            }
            postMessage({value},value.image?[value.image.pixels.buffer]:[]);return;
        }
        if(data.op==='teacher'){
            const {referencePair}=await import('./RelationCloudTeacher.js');
            postMessage({value:await referencePair(data.files,data.token,report)});return;
        }
        if(data.op==='part'){
            const value=buildPart(data),transfer=[];
            for(const block of value){
                if(block.rows)transfer.push(block.rows.buffer);
                if(block.cols)transfer.push(block.cols.buffer);
                for(const page of block.matrix.memory.pages)transfer.push(page.cells.buffer);
            }
            postMessage({value},transfer);return;
        }
        const value=data.op==='build'?await build(data):infer(data);
        postMessage({value});
    }catch(error){postMessage({error:error.message});}
};
