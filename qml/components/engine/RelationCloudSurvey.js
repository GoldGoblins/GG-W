// The same immutable median tree serves navigation, picking and the renderer.
// The observer is always carried in metres relative to a double precision
// anchor. Float32 is used for catalogue accuracy, never for local motion.
const decoder=new TextDecoder();
export const labels=['','stjärna','stenplanet','gasplanet','ringplanet','planet','galax','nebulosa','svart hål','kvasar',
    'planetarisk nebulosa','supernovarest','öppen stjärnhop','klotformig stjärnhop',
    'galaxhop','pulsar','magnetar','nova','supernova','hypernova','kilonova',
    'gammablixt','elliptisk galax','stoftnebulosa','aktiv galaxkärna','snabb radioblixt'];
export const compact=s=>s.toLowerCase().replace(/\s+/g,'');
const tint=[0,0xffdfa9,0,0,0,0,0xffdba8,0xff7151,0xffa65f,0xb6e5ff,
    0x55e6e2,0xff824c,0x75bfff,0xffdba1,0x9bd5ff,0x77cfff,0xe688ff,0xfdb983,
    0xff743a,0xff9f4b,0xf55338,0x60baff,0xffd69a,0x73bcff,0xffb56b,0x679cff];
// GGS4 stores LGGS in two sky-sorted column blocks. The text pool and
// the second block may start on odd bytes, so align the numeric columns.
function readLGGS(buffer,start){
    const header=new DataView(buffer,start),tables=new Map();
    let at=start+8;
    for(const [name,offset] of [['andromeda',0],['triangeln',4]]){
        const n=header.getUint32(offset,true);
        if(!n||at+17*n>buffer.byteLength-4)throw Error('LGGS');
        const block=buffer.slice(at,at+17*n);
        const i16=k=>new Int16Array(block,n*k,n);
        tables.set(name,{n,ra:new Uint32Array(block,0,n),dec:new Uint32Array(block,4*n,n),
            da:i16(8),db:i16(10),v:i16(12),bv:i16(14),flags:new Uint8Array(block,16*n,n)});
        at+=17*n;
    }
    if(at!==buffer.byteLength-4)throw Error('LGGS length');
    return tables;
}
export function decodeSurvey(buffer,owned=false){
    const U=new Uint32Array(buffer,0,3),n=U[1],end=12+28*n;
    const v4=U[0]===0x34534747;
    if((!v4&&U[0]!==0x33534747)||!n||end+U[2]>=buffer.byteLength)throw Error('GGS');
    const tail=v4?new DataView(buffer).getUint32(buffer.byteLength-4,true):buffer.byteLength;
    const lggs=v4?readLGGS(buffer,tail):new Map();
    const words=new Uint32Array(buffer,12,n*7),f=new Float32Array(buffer,12,n*7);
    const [legacy,systems]=JSON.parse(decoder.decode(new Uint8Array(buffer,end,U[2])));
    const raw=new Uint8Array(buffer,end+U[2],3072*2560*4);
    // The local loader owns its decompressed bytes. Decode its 30 MiB
    // image in place. Keep caller-supplied files reusable for other views.
    const profile=v4&&!owned?raw.slice():raw;
    if(v4)for(let i=3072*4;i<profile.length;i++)profile[i]+=profile[i-3072*4];
    const alpha=new Uint8Array(buffer,raw.byteOffset+raw.byteLength,512*256);
    const gamma=new Uint8Array(buffer,alpha.byteOffset+alpha.byteLength,512*256);
    const pool=gamma.byteOffset+gamma.byteLength;
    const text=new Uint8Array(buffer,pool,tail-pool);
    const planets=new Map();
    for(const [tag,rows] of Object.entries(systems))rows.forEach((row,i)=>{
        row.push(-n-1-planets.size);
        planets.set(compact(row[0]),[tag,i]);
    });
    function read(i){
        const row=decoder.decode(text.subarray(words[7*i+6],(i+1<n?words[7*i+13]:text.length)-1));
        const [names,info]=row.split('\t');
        const k=7*i,bits=words[k+5],type=bits&255,method=(bits>>>8)&255,value=bits>>>16;
        const colour=type===1?(value>9000?0xb7d2ff:value>6500?0xe5edff:value>5200?0xffeed3:value>3900?0xffcd94:0xff9056):tint[type];
        return {name:names.split('|')[0],names,info,type,method,value,colour,
            radius:f[k+3],xyz:[f[k],f[k+1],f[k+2]],index:-i-1,angle:.2+((i*.618034)%1)*5.8};
    }
    // Build the text index only on the command side. The display worker
    // needs just a handful of UTF8 labels, even on a long flight.
    let index,lines,primary;
    // Open addressing keeps a full-name lookup bounded in memory. Compare
    // names after hashing so a collision can never redirect a flight.
    function slotOf(text,start,end){
        let h=0;
        for(let i=start;i<end;i++)h=Math.imul(31,h)+text.charCodeAt(i)|0;
        return h&(primary.length-1);
    }
    function find(name,limit=1,exact=true){
        const s=compact(name);
        if(!s)return [];
        if(!index){
            index='\n'+decoder.decode(text).replace(/\t[^\n]*/g,'').replace(/[^\S\n]/g,'').toLowerCase();
            lines=new Uint32Array(n+1);
            primary=new Uint32Array(2**Math.ceil(Math.log2(n*2)));
            for(let i=0;i<n;i++){
                const start=lines[i]+1;
                lines[i+1]=index.indexOf('\n',start);
                let end=start;
                while(end<lines[i+1]&&index[end]!=='|')end++;
                let slot=slotOf(index,start,end);
                while(primary[slot])slot=(slot+1)&(primary.length-1);
                primary[slot]=i+1;
            }
        }
        if(exact&&limit===1){
            let slot=slotOf(s,0,s.length);
            while(primary[slot]){
                const i=primary[slot]-1,start=lines[i]+1;
                if(index.startsWith(s,start)&&'|\n'.includes(index[start+s.length]))return [read(i)];
                slot=(slot+1)&(primary.length-1);
            }
        }
        const found=[];
        for(let at=index.indexOf(s);at>=0&&found.length<limit;at=index.indexOf(s,at+1)){
            if(exact&&(!'\n|'.includes(index[at-1])||!'\n|'.includes(index[at+s.length])))continue;
            let lo=0,hi=n;
            while(lo+1<hi){
                const mid=(lo+hi)>>1;
                if(lines[mid]<at)lo=mid;else hi=mid;
            }
            found.push(read(lo));at=lines[lo+1]-1;
        }
        return found;
    }
    // Exact nearest centre. For resolved objects, enlarge the search by
    // each subtree's own maximum projected extent, not the global maximum.
    // Many cone entries describe a compact nucleus or an outburst. Its
    // own measured/nominal radius must survive. Give just the *search*
    // tree a second bound for the model host, in light years.
    const hosts=new Float32Array(n),extent=new Float32Array(n);
    function populate(lo,hi){
        if(lo>=hi)return 0;
        const i=(lo+hi)>>1,k=i*7,type=words[k+5]&255;
        const event=type>=18&&type<=21||type===25;
        if(type===9||type===24||event&&Math.hypot(f[k],f[k+1],f[k+2])>5e5){
            const h=(Math.imul(i,2654435761)>>>0)/4294967296;
            // An explosion inside an already mapped galaxy belongs to
            // that field. Do not place a second galaxy over its host.
            let embedded=false;
            if(event)query([f[k],f[k+1],f[k+2]],0,1,j=>{
                const kind=words[j*7+5]&255;
                if(kind===6||kind===22)embedded=true;
            });
            if(!embedded)hosts[i]=(event?12000:23000)+h*44000;
        }
        return extent[i]=Math.max(hosts[i],populate(lo,i),populate(i+1,hi));
    }
    populate(0,n);
    // A dense ordinal for the simulated neighbourhood of each observed
    // active nucleus. The packed tree remains the only spatial index.
    const nuclei=[],ordinal=new Int32Array(n).fill(-1);
    for(let i=0;i<n;i++){
        const type=words[i*7+5]&255;
        if(type===9||type===24){ordinal[i]=nuclei.length;nuclei.push(i);}
    }
    function query(eye,range,detail=0,accept=null,includeHosts=false,nucleiOnly=false){
        let best=range*range,hit=-1;
        function walk(lo,hi,axis,lower){
            if(lo>=hi)return;
            const i=(lo+hi)>>1,k=i*7;
            const span=(includeHosts?Math.max(f[k+4],extent[i]):f[k+4])*detail;
            if(lower>best&&lower>span*span)return;
            const x=f[k]-eye[0],y=f[k+1]-eye[1],z=f[k+2]-eye[2],d=x*x+y*y+z*z;
            if(d<best&&(!nucleiOnly||ordinal[i]>=0)){best=d;hit=i;}
            if(detail){
                const radius=includeHosts&&hosts[i]||f[k+3]/9460730472580800;
                const ratio=radius/Math.sqrt(Math.max(1e-80,d));
                if(ratio*detail>=1)accept(i,ratio);
            }
            const diff=eye[axis]-f[k+axis],next=(axis+1)%3,far=Math.max(lower,diff*diff);
            if(diff<0){walk(lo,i,next,lower);walk(i+1,hi,next,far);}
            else{walk(i+1,hi,next,lower);walk(lo,i,next,far);}
        }
        walk(0,n,0,0);
        return {hit,distance:Math.sqrt(best)};
    }
    return {n,f,words,hosts,legacy,systems,planets,profile,alpha,gamma,lggs,nuclei,ordinal,read,find,query};
}
export let survey=null;
export let surveyStatus='idle';
let loading;
export function installSurvey(buffer,owned=false){
    survey=decodeSurvey(buffer,owned);
    surveyStatus='ready';
    return survey;
}

// The display worker can read the bundled atlas directly. The document
// has connect-src 'none'. Run this same fixed local reader as a one-shot
// module worker there, transferring ownership of the decompressed bytes.
function readAtlas(){
    return new Promise((resolve,reject)=>{
        const req=new XMLHttpRequest();
        req.open('GET',new URL('./RelationCloudSurvey.bin',import.meta.url).href);
        req.responseType='arraybuffer';
        req.onerror=req.ontimeout=()=>reject(Error('atlas'));
        req.timeout=30000;
        req.onload=async()=>{
            try{
                const stream=new Blob([req.response]).stream().pipeThrough(new DecompressionStream('gzip'));
                resolve(await new Response(stream).arrayBuffer());
            }catch(e){reject(e);}
        };
        req.send();
    });
}
if(globalThis.location?.href===import.meta.url&&typeof document==='undefined'){
    readAtlas().then(buffer=>postMessage(buffer,[buffer]),()=>postMessage(null));
}

async function atlasBytes(){
    if(typeof document==='undefined')return readAtlas();
    const reader=new Worker(import.meta.url,{type:'module'});
    let timer;
    try{
        return await new Promise((resolve,reject)=>{
            const fail=()=>reject(Error('atlas'));
            reader.onerror=reader.onmessageerror=fail;
            reader.onmessage=({data})=>data instanceof ArrayBuffer?resolve(data):fail();
            timer=setTimeout(fail,35000);
        });
    }finally{
        clearTimeout(timer);
        reader.terminate();
    }
}

export function loadSurvey(){
    if(survey)return Promise.resolve(survey);
    if(!loading){
        surveyStatus='loading';
        loading=atlasBytes().then(buffer=>installSurvey(buffer,true)).catch(()=>{
            loading=null;
            surveyStatus='failed';
            return null;
        });
    }
    return loading;
}
