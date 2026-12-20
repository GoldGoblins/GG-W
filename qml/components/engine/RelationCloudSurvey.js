import {atlasBytes} from './RelationCloudAtlasIO.js';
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
// GGS5 appends a second median tree, keeping the GGS4 row numbers and
// the ordinals used for all existing model-star addresses. Search the
// column store in place. IDs from these surveys can exceed 2^53.
function readRedshifts(buffer,start,m,n,delta,owned){
    const column=i=>new Uint32Array(buffer,start+4*m*i,m);
    function identifiers(i){
        if(!delta)return column(i);
        const source=new Uint8Array(buffer,start+4*m*i,4*m);
        const bytes=owned?source.slice():source;
        const out=owned?column(i):new Uint32Array(m);
        let value=0;
        for(let j=0;j<m;j++){
            const diff=bytes[j]|bytes[m+j]<<8|bytes[2*m+j]<<16|bytes[3*m+j]<<24;
            out[j]=value=(value+diff)>>>0;
        }
        return out;
    }
    const flags=column(0),lo=identifiers(1),hi=identifiers(2);
    const val=new Float32Array(buffer,start+12*m,m),err=new Float32Array(buffer,start+16*m,m);
    const head=new Uint32Array(n),next=new Uint32Array(m);
    const key=i=>flags[i]&0xffffff,source=i=>(flags[i]>>>24)&127;
    const names=['','CF4 PGC','DESI','SDSS DR17','Euclid','DESI'];
    const releases=['','Cosmicflows-4','DESI DR1','SDSS DR17','Euclid DR1 · galaxkandidat','DESI DR1 · stjärna'];
    const counts=new Uint32Array(6);
    let direct=0;
    // Linked records may sort before the preferred measurement. Build
    // reverse links in two passes so the preferred record is always first.
    for(let i=m-1;i>=0;i--){
        const r=key(i),c=source(i);
        if(r>=n||!c||c>=names.length||!(val[i]>0&&err[i]>0&&Number.isFinite(val[i]+err[i])))
            throw Error('Survey measurement');
        if(c===2||c===5)direct++;
        if(!(flags[i]>>>31)){counts[c]++;continue;}
        next[i]=head[r];
        head[r]=i+1;
    }
    const desiRows=new Uint32Array(direct);
    for(let i=m-1;i>=0;i--){
        const r=key(i);
        if(source(i)===2||source(i)===5)desiRows[--direct]=r;
        if(flags[i]>>>31)continue;
        if(head[r]&&!(flags[head[r]-1]>>>31))throw Error('Duplicate primary');
        next[i]=head[r];
        head[r]=i+1;
    }
    if(counts.reduce((a,b)=>a+b,0)!==n||head.some(p=>!p||flags[p-1]>>>31))throw Error('Survey links');
    const id=i=>(BigInt(hi[i])<<32n)|BigInt(lo[i]);
    const label=i=>names[source(i)]+' '+(source(i)===4?BigInt.asIntN(64,id(i)):id(i));
    function describe(row){
        const first=head[row]-1,match=next[first]!==0;
        const main=label(first),name=match?main:main+' (trolig)';
        const measurements=[],aliases=[name];
        if(!match)aliases.push(main);
        for(let i=first;i>=0;i=next[i]-1){
            const c=source(i),tag=i===first?releases[c]:label(i);
            if(i!==first)aliases.push(tag);
            if(c===5){
                measurements.push(tag+' · parallax '+Number(val[i].toPrecision(6))+' mas · G '+Number(err[i].toPrecision(5))+' mag · osäkerhet saknas');
                continue;
            }
            measurements.push(tag+' · '+(c===1?'DM ':'z ')+Number(val[i].toPrecision(7))+
                ' ± '+Number(err[i].toPrecision(3))+(c===1?' mag':''));
        }
        const level=match?'katalogmatchning':'en katalog';
        return [aliases.join('|'),level+' · '+measurements.join(' · ')+' · beräknat avstånd · modellerad form'];
    }
    function search(s,limit,exact,stars=false){
        const parsed=/^(cf4pgc|cf4|desi|sdssdr17|sdss|euclid)(-?\d{0,20})(?:\(trolig\))?$/.exec(s);
        if(!parsed)return null;
        const c=stars?5:({cf4pgc:1,cf4:1,desi:2,sdssdr17:3,sdss:3,euclid:4})[parsed[1]];
        const code=parsed[2];
        if(code==='-'||(!code&&exact))return [];
        const value=BigInt(code||'0');
        if(c===4?BigInt.asIntN(64,value)!==value:BigInt.asUintN(64,value)!==value)return [];
        const target=BigInt.asUintN(64,value);
        let a=0,b=m;
        while(a<b){
            const i=(a+b)>>>1;
            if(source(i)<c||source(i)===c&&exact&&id(i)<target)a=i+1;
            else b=i;
        }
        if(exact){
            if(a<m&&source(a)===c&&id(a)===target)return [key(a)];
            return c===2?search(s,limit,true,true):[];
        }
        const hits=[];
        for(;a<m&&source(a)===c&&hits.length<limit;a++)
            if(!code||label(a).split(' ').at(-1).startsWith(code))hits.push(key(a));
        return c===2&&hits.length<limit?hits.concat(search(s,limit-hits.length,false,true)):hits;
    }
    return {describe,search,counts,catalogue:row=>source(head[row]-1),measurements:m,desiRows};
}
// Every DR1 primary belongs either to one direct link or to one
// class/distance/sky bin. Prefixes map public ordinals to 4x4 tiles.
function readCensus(buffer,start,links){
    const header=new DataView(buffer,start);
    const lat=header.getUint32(0,true),depth=header.getUint32(4,true);
    if(!lat||lat%4||lat>256||depth!==130)throw Error('DR1 geometry');
    const size=lat*lat*2*depth,bytes=new Uint8Array(buffer,start+8,2*size);
    const count=i=>bytes[i]+256*bytes[size+i];
    const prefix=new Uint32Array(1+size/16);
    const direct=links.desiRows;
    prefix[0]=direct.length;
    for(let i=0;i<size;i+=16){
        let sum=prefix[i/16];
        for(let j=i;j<i+16;j++)sum+=count(j);
        prefix[i/16+1]=sum;
    }
    const total=prefix.at(-1),stride=lat*lat/8;
    if(total!==20415123)throw Error('DR1 partition');
    function tileOf(number){
        if(!Number.isInteger(number)||number<=direct.length||number>total)return -1;
        let lo=0,hi=prefix.length-1;
        while(lo+1<hi){
            const mid=(lo+hi)>>1;
            if(prefix[mid]<number)lo=mid;else hi=mid;
        }
        return lo;
    }
    return {lat,depth,count,prefix,total,stride,tileOf,direct};
}
export function decodeSurvey(buffer,owned=false){
    const U=new Uint32Array(buffer,0,5),n=U[1],v6=U[0]===0x36534747,v5=v6||U[0]===0x35534747;
    const v4=v5||U[0]===0x34534747,baseCount=v5?U[3]:n,start=v5?20:12;
    const extra=start+28*n,after=extra+(v5?20*U[4]:0);
    const redshifts=v5?readRedshifts(buffer,extra,U[4],n-baseCount,v6,owned):null;
    const dr1=v6?readCensus(buffer,after,redshifts):null;
    if(v5&&!v6)redshifts.grid=new Uint8Array(buffer,after,112**3);
    const end=after+(v6?8+4*dr1.lat**2*dr1.depth:v5?112**3:0);
    if((!v4&&U[0]!==0x33534747)||!baseCount||baseCount>n||end+U[2]>=buffer.byteLength)throw Error('GGS');
    const tail=v4?new DataView(buffer).getUint32(buffer.byteLength-4,true):buffer.byteLength;
    const lggs=v4?readLGGS(buffer,tail):new Map();
    const words=new Uint32Array(buffer,start,n*7),f=new Float32Array(buffer,start,n*7);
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
        const [names,info]=i>=baseCount?redshifts.describe(i-baseCount):
            decoder.decode(text.subarray(words[7*i+6],(i+1<baseCount?words[7*i+13]:text.length)-1)).split('\t');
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
        let s=compact(name);
        if(v6&&/^cf4(pgc)?17223$/.test(s))s='lmc';
        if(v6&&/^cf4(pgc)?3085$/.test(s))s='smc';
        if(v6&&/^cf4(pgc)?46957$/.test(s))s='ngc5128';
        if(!s)return [];
        const matches=redshifts?.search(s,limit,exact);
        if(matches?.length)return matches.map(j=>read(baseCount+j));
        if(!index){
            index='\n'+decoder.decode(text).replace(/\t[^\n]*/g,'').replace(/[^\S\n]/g,'').toLowerCase();
            lines=new Uint32Array(baseCount+1);
            primary=new Uint32Array(2**Math.ceil(Math.log2(baseCount*2)));
            for(let i=0;i<baseCount;i++){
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
            let lo=0,hi=baseCount;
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
    populate(0,baseCount);
    if(redshifts)populate(baseCount,n);
    // A dense ordinal for the simulated neighbourhood of each observed
    // active nucleus. The packed tree remains the only spatial index.
    const nuclei=[],ordinal=new Int32Array(n).fill(-1);
    for(let i=0;i<baseCount;i++){
        const type=words[i*7+5]&255;
        if(type===9||type===24){ordinal[i]=nuclei.length;nuclei.push(i);}
    }
    function query(eye,range,detail=0,accept=null,includeHosts=false,nucleiOnly=false,within=0){
        let best=range*range,hit=-1;
        function walk(lo,hi,axis,lower){
            if(lo>=hi)return;
            const i=(lo+hi)>>1,k=i*7;
            const span=(includeHosts?Math.max(f[k+4],extent[i]):f[k+4])*detail;
            if(lower>best&&lower>span*span&&lower>within*within)return;
            const x=f[k]-eye[0],y=f[k+1]-eye[1],z=f[k+2]-eye[2],d=x*x+y*y+z*z;
            if(d<best&&(!nucleiOnly||ordinal[i]>=0)){best=d;hit=i;}
            if(within){
                if(d<=within*within)accept(i,d);
            }else if(detail){
                const radius=includeHosts&&hosts[i]||f[k+3]/9460730472580800;
                const ratio=radius/Math.sqrt(Math.max(1e-80,d));
                if(ratio*detail>=1)accept(i,ratio);
            }
            const diff=eye[axis]-f[k+axis],next=(axis+1)%3,far=Math.max(lower,diff*diff);
            if(diff<0){walk(lo,i,next,lower);walk(i+1,hi,next,far);}
            else{walk(i+1,hi,next,lower);walk(lo,i,next,far);}
        }
        walk(0,baseCount,0,0);
        if(redshifts&&!nucleiOnly)walk(baseCount,n,0,0);
        return {hit,distance:Math.sqrt(best)};
    }
    return {n,baseCount,redshifts,dr1,f,words,hosts,legacy,systems,planets,profile,alpha,gamma,lggs,nuclei,ordinal,read,find,query};
}
export let survey=null;
export let surveyStatus='idle';
let loading;
export function installSurvey(buffer,owned=false){
    survey=decodeSurvey(buffer,owned);
    surveyStatus='ready';
    return survey;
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
