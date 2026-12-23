// Local, read-only smoke test of the actual desktop runtime. No network.
// node tools/world/check_qwen4_xyz.mjs [--partial] [--verify] [--chat]
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {position} from '../../qml/components/engine/RelationCloudTritMemory.js';
import {wasm} from '../../qml/components/engine/RelationCloudKernels.js';
import {createColonyTools} from '../../qml/components/engine/RelationCloudColony.js';
import {qwen4Reader,qwen4Forward,qwen4Tokenizer,qwen4Vault} from '../../qml/components/engine/RelationCloudQwen4Full.js';

const root=new URL('../../.runtime/qwen4-xyz/',import.meta.url);
function path(name){
    if(!/^(?:\d{1,2}\.(?:json|xyz)|tiktoken\.model)$/.test(name))throw Error('XYZ filename');
    return new URL(name,root);
}
function io(name,offset,size){
    const fd=fs.openSync(path(name),'r'),data=new ArrayBuffer(size);
    try{
        assert.equal(fs.readSync(fd,new Uint8Array(data),0,size,offset),size);
    }finally{fs.closeSync(fd);}
    return data;
}
io.size=name=>fs.statSync(path(name),{throwIfNoEntry:false})?.size||0;
const port=await createColonyTools(wasm).languagePort();
const stage=async buf=>port.cube.put(new Uint8Array(buf)).slice().buffer;
const book=qwen4Reader(io,position,port.rails);
const tokenizer=qwen4Tokenizer(book.text('tiktoken.model'));
const vault=qwen4Vault(port.rails,stage);
const text='Vad är väder? 10½ π 中文 🙂',tokens=tokenizer.encode(text);
assert.deepEqual(tokens,[53,327,18033,48915,1071,30,220,16,15,25229,50003,220,99986,26594]);
const last=1_000_000_000_000;
await vault.save(last-tokens.length+1,tokens);
assert.equal(tokenizer.decode(await vault.recall(last-tokens.length+1)),text);
assert.deepEqual(await vault.recall(last),tokens.slice(-1));
console.log('Pbit / Qbit / 1T OK',book.status);
const x=Float32Array.from({length:2048},(_,i)=>i%5-2);
const y=book.mul('layers.0.mlp.gate.weight',x);
// Independent BF16 NumPy reference from the first source shard.
assert.ok([1.95937252,-.60025707,-5.03454351,-4.77334493].every((v,i)=>Math.abs(y[i]-v)<1e-6));
if(process.argv.includes('--verify')){
    for(let i=1;i<=33;i++){
        if(!io.size(i+'.json'))continue;
        const hash=createHash('sha256');
        for await(const b of fs.createReadStream(path(i+'.xyz'),{highWaterMark:4<<20}))hash.update(b);
        assert.equal(hash.digest('hex'),book.meta(i+'.json').digest);
    }
    console.log('XYZ checksums OK');
}
if(!process.argv.includes('--partial')){
    assert.deepEqual(book.status,{files:33,params:55518065792,matrices:1102,layers:40});
    const model=qwen4Forward(book,stage),state=model.session();
    const chat=process.argv.includes('--chat');
    const ids=chat?tokenizer.prompt(tokenizer.encode('Svara med enbart siffran. Vad är 2 + 2?')):[248045];
    let lastLayer=0,next;
    const clock=performance.now();
    for(let i=0;i<ids.length;i++){
        next=await model.step(ids[i],state,i===ids.length-1,n=>{lastLayer=n;});
        assert.equal(lastLayer,40);
    }
    assert.ok(Number.isInteger(next)&&next>=0&&next<248320);
    console.log('40 layers,',state.pos,'tokens, next',next,JSON.stringify(tokenizer.decode([next])),
        'elapsed ms',Math.round(performance.now()-clock));
}
