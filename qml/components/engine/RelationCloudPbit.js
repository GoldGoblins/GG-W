// pbit is a deterministic coordinate space plus a *bounded* sparse overlay.
// Never feed the same instance a 1025th live write. The C core continues
// writing after the undo array fills. Each additional page here owns its
// memory and its undo stack. Only the compact event stream crosses windows.
import {kernel} from './RelationCloudKernels.js';

const side=2**40,mask=(1n<<48n)-1n,banks=1n<<62n,pageSize=1024,capacity=pageSize*4;
const circle=Math.PI*2;
const guard=test=>{if(!test)throw Error('PBIT_INVALID');};
const elements=['','H','C','O','Si','Ca','He','N','Cu','Fe','Na','Cl','P','Mg','S'];
const media=['unknown','water','quartz','lime','timber','gas','star','iron','co2','air','copper','leaf'];
let compiled;
export async function openPbit(log){
    const mod=await (compiled??=kernel('pbit'));
    return specimenBook(mod,log);
}

// Angular cell address in the rotating body frame. The longitude of the
// pole is canonical and ±180° share a cell. Store 40 bits per angle. The
// native probe rotates the bank into its Hilbert key, so undo that rotation
// when constructing its input. The three decoded limbs recover both angles.
function address(api,body,u){
    guard(Number.isInteger(body)&&body>=0&&body<2**30&&u?.length===3&&
        Math.abs(Math.hypot(...u)-1)<1e-6);
    const r=Math.hypot(u[0],u[2]),lon=r<1e-14?0:Math.atan2(u[2],-u[0]);
    const v=Math.round((.5+Math.atan2(u[1],r)/Math.PI)*(side-1));
    const a=(!v||v===side-1)?side/2:Math.round((.5+lon/circle)*side)%side;
    const bank=BigInt(body)<<32n|BigInt(Math.floor(a/2**24))<<16n|BigInt(Math.floor(v/2**24));
    const key=api.pbit_hilbert48_encode(a&65535,v&65535,(a>>>16&255)+(v>>>16&255)*256);
    return [bank,key^((bank<<13n|bank>>51n)&mask)];
}
function coordinates(data,p,bank){
    const z=data.getUint32(p+56,true);
    const a=Number(bank>>16n&65535n)*2**24+(z&255)*65536+data.getUint32(p+48,true);
    const b=Number(bank&65535n)*2**24+(z>>>8)*65536+data.getUint32(p+52,true);
    const lon=(a/side-.5)*circle,lat=(b/(side-1)-.5)*Math.PI,c=Math.cos(lat);
    return {body:Number(bank>>32n),up:[-c*Math.cos(lon),Math.sin(lat),c*Math.sin(lon)]};
}
// Signed millimetres, log width in millidecades and a selected atom.
// These are the user's model choices. They never alter survey data.
function encode({medium,element,scale,h=0,index}){
    const i=media.indexOf(medium),k=elements.indexOf(element??'');
    const height=Math.round(h*1000),w=Math.round((scale+36)*1000);
    const site=Number.isInteger(index)?index+1:0;
    guard(i>=0&&k>=0&&height>=-(2**25)&&height<2**25&&w>=0&&w<65536&&site>=0&&site<16384);
    return BigInt.asUintN(26,BigInt(height))|BigInt(w)<<26n|BigInt(i)<<42n|BigInt(k)<<46n|BigInt(site)<<50n;
}
function decode(word){
    const medium=media[Number(word>>42n&15n)],element=elements[Number(word>>46n&15n)];
    guard(medium&&element!==undefined);
    const result={h:Number(BigInt.asIntN(26,word))/1000,scale:(Number(word>>26n&65535n)-36000)/1000,
        medium,element};
    const site=Number(word>>50n);
    if(site)result.index=site-1;
    return result;
}
function specimenBook(mod,previous){
    function page(){
        const api=new WebAssembly.Instance(mod).exports;
        api.pbit_init(banks,0n);
        return {api,data:new DataView(api.memory.buffer)};
    }
    const pages=[page()],base=pages[0].api;
    let length=0,journal=new BigUint64Array(3*pageSize);
    function probe(bank,coord){
        for(let i=pages.length-1;i>=0;i--){
            const {api,data}=pages[i];
            const p=api.pbit_probe(bank,coord);
            guard(data.getBigUint64(p,true)===bank&&data.getBigUint64(p+8,true)===coord&&
                data.getUint32(p+64,true)===1&&data.getUint32(p+68,true)===1);
            // The procedural regimes (0 and 1) never mean "observed".
            if(data.getUint32(p+60,true)===2)
                return {...coordinates(data,p,bank),...decode(data.getBigUint64(p+40,true))};
        }
        return null;
    }
    function write(bank,coord,value){
        guard(bank<banks&&coord<=mask);
        if(length===capacity)return false;
        if(length===journal.length/3){
            const copy=new BigUint64Array(journal.length+3*pageSize);
            copy.set(journal);journal=copy;
        }
        const idx=Math.floor(length/pageSize);
        const {api}=pages[idx]??(pages[idx]=page());
        guard(api.pbit_undo_depth()===length%pageSize);
        guard(api.pbit_write(bank,coord,value,2)===0);
        const n=3*length;
        journal[n]=bank;journal[n+1]=coord;journal[n+2]=value;length++;
        return true;
    }
    function undo(){
        if(!length)return false;
        const {api}=pages.at(-1);
        guard(api.pbit_rewind(1)===1);
        length--;
        if(length>0&&!(length%pageSize))pages.pop();
        return true;
    }
    if(previous!=null){
        guard(previous instanceof BigUint64Array&&previous.length<=capacity*3&&previous.length%3===0);
        for(let j=0;j<previous.length;j+=3){
            decode(previous[j+2]);
            write(previous[j],previous[j+1],previous[j+2]);
        }
    }
    return {
        save:item=>write(...address(base,item.body,item.up),encode(item)),
        find:(body,u)=>probe(...address(base,body,u)),
        identity:(body,u)=>address(base,body,u),
        undo,
        snapshot:()=>journal.slice(0,3*length),
        latest:()=>{
            const seen=new Set(),rows=[];
            for(let i=length-1;i>=0;i--){
                const b=journal[3*i],c=journal[3*i+1],key=b<<48n|c;
                if(seen.has(key))continue;
                const rec=probe(b,c);
                guard(rec);seen.add(key);rows.push(rec);
            }
            return rows;
        },
        usage:()=>({writes:length,capacity,pages:pages.length,
            slab:pages.length*base.pbit_resident_slab_bytes(),
            wasm:pages.length*base.memory.buffer.byteLength,journal:journal.byteLength})
    };
}

// Own the WASM instance in the same document as the simulation. The
// projection can ask for a page, save or undo, but never compiles code.
// Reply with only the current page; do not broadcast the journal.
export function sampleOwner(state){
    let opening,cache;
    const batch=24;
    return async function read({op,page=0,record}){
        if(!['page','undo','save'].includes(op)||!Number.isInteger(page))return;
        let book,error='';
        try{
            book=await (opening??=openPbit(state.specimenLog));
        }catch{
            opening=null;
            return {error:'Provboken kunde inte läsas'};
        }
        try{
            if(op!=='page'){
                const ok=op==='undo'?book.undo():book.save(record);
                if(ok){
                    cache=null;
                    state.specimenLog=book.snapshot();
                    page=0;
                }else error=op==='undo'?'Inga prov att ångra':'Provboken full · ångra för att frigöra en plats';
            }
        }catch{error='Prov utanför bokens gränser';}
        const rows=cache??=book.latest();
        page=Math.min(Math.max(0,page),Math.max(0,Math.ceil(rows.length/batch)-1));
        return {page,error,rows:rows.slice(page*batch,(page+1)*batch),writes:book.usage().writes,
            all:rows.length,last:(page+1)*batch>=rows.length,first:1+page*batch};
    };
}
