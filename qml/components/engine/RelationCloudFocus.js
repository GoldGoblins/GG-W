// Compiled focus for the embedded GG model. An entry can only be reached
// through its current Merkle leaf. Decoded records never escape mutable.
import {hashRecord,canonicalRecord} from './RelationCloudMerkle.js';

const schema='gg.logiklabb.focus.v1';
const areas=['arithmetic','geometry','language','logic','science','state'];
function immutable(value){
    if(value&&typeof value==='object'){
        for(const child of Object.values(value))immutable(child);
        Object.freeze(value);
    }
    return value;
}

export function modelFocus(notify=()=>{}){
    const leaves=new Map(),values=new Map(),pending=new Map(),failed=new Set();
    let root=null,generation=0,hits=0,bindings=0,settled=Promise.resolve();
    function stats(){
        return {parts:leaves.size,student:areas.every(name=>leaves.has(name)),
            checkpoint:leaves.has('checkpoint'),numeric:leaves.has('numeric'),
            checking:!!pending.size||(!root&&!!leaves.size&&!failed.size),
            ready:!!root&&!failed.size&&!pending.size,failed:!!failed.size,hits,bindings};
    }
    function rebuild(){
        const id=++generation;
        root=null;
        if(!pending.size&&leaves.size&&!failed.size){
            const children=Object.fromEntries(leaves);
            settled=hashRecord({schema,children}).then(key=>{
                if(id!==generation)return;
                root=key;notify(stats());
            },()=>{if(id===generation){failed.add('root');notify(stats());}});
        }
        notify(stats());
    }
    function remove(name){
        const prior=leaves.get(name);
        if(prior)values.delete(prior);
        leaves.delete(name);
    }
    function checkpoint(digest){
        if(!digest||!/^[a-f0-9]{64}$/.test(digest))throw Error('FOCUS_CHECKPOINT');
        // ModelCodec and the storage acknowledgement already checked the
        // complete file including coordinates, tensors and learning state.
        if(leaves.get('checkpoint')===digest)return;
        leaves.set('checkpoint',digest);
        rebuild();
    }
    function update(key,names,compute){
        const ticket={};
        pending.set(key,ticket);failed.delete(key);failed.delete('root');
        for(const name of names)remove(name);
        rebuild();
        ticket.done=(async()=>{
            try{
                const records=await compute();
                if(pending.get(key)!==ticket)return false;
                for(const {name,id,value} of records){
                    leaves.set(name,id);
                    if(value)values.set(id,value);
                    bindings++;
                }
                return true;
            }catch{
                if(pending.get(key)===ticket)failed.add(key);
                return false;
            }finally{
                if(pending.get(key)===ticket){pending.delete(key);rebuild();}
            }
        })();
        return ticket.done;
    }
    function numeric(bytes){
        if(!bytes){
            pending.delete('numeric');failed.delete('numeric');remove('numeric');rebuild();
            return;
        }
        return update('numeric',['numeric'],async()=>[{
            name:'numeric',id:await hashRecord({schema,name:'numeric',bytes:Array.from(bytes)})
        }]);
    }
    function install(domains,bank){
        return update('student',areas,async()=>{
            const canonical=canonicalRecord(domains);
            const expected=JSON.parse(canonical);
            bank.put(new TextEncoder().encode(canonical));
            const decoded=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bank.read()));
            return Promise.all(areas.map(async name=>{
                const record=value=>hashRecord({schema,name,value});
                const [id,observed]=await Promise.all([record(expected[name]),record(decoded[name])]);
                if(id!==observed)throw Error('FOCUS_ROUNDTRIP');
                return {name,id,value:immutable(decoded[name])};
            }));
        });
    }
    function read(name){
        const value=values.get(leaves.get(name));
        if(!value)throw Error('FOCUS_MISS');
        hits++;
        return value;
    }
    // Private callers can compare snapshots for undo and tests. UI receives
    // counters only. A stale asynchronous completion can never restore a root.
    async function snapshot(){
        while(pending.size)await Promise.all(Array.from(pending.values(),v=>v.done));
        const id=generation;
        await settled;
        return id===generation?root:null;
    }
    return {install,read,numeric,checkpoint,stats,snapshot};
}
