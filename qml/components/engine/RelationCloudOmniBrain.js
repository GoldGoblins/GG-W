// Shared feed-forward graph for the desktop and portable view.
// All three sets of learned coefficients receive the same 16 inputs.
// Each plastic neuron uses all 48 projected features, plus the 16 inputs.
import {programRows,programLinks} from './RelationCloudProgramData.js';
import {waterAt,phaseDiagram} from './RelationCloudThermodynamics.js';
import {createPrecision} from './RelationCloudOmniPrecision.js';
import {phi256} from './RelationCloudPhiData.js';
import {omniSamples} from './RelationCloudOmniSamples.js';
import {student512} from './RelationCloudBrainData.js';
import {createRouter} from './RelationCloudQwen4.js';
import {position} from './RelationCloudTritMemory.js';

export const topics=['SMHI','Vatten','Banor','Gaia DR3','DESI DR1','Räkning'];
const planets=['Merkurius','Venus','Jorden','Mars','Jupiter','Saturnus','Uranus','Neptunus'];
const classNames=[['Öst–väst','Nord–syd'],['Is','Flytande vatten','Vattenånga'],['Närmare solen','Längre från solen'],
    ['Första himmelscellen','Andra himmelscellen'],['Första DESI-cellen','Andra DESI-cellen'],['Under 100','Minst 100']];
const labels=classNames.flat(),base=[0,2,5,7,9,11];
const teachers=Uint8Array.from(atob(student512)+atob(phi256),c=>c.charCodeAt(0));
function unroll(book=teachers){
    if(book.length<768)throw Error('Fel på grundvikter.');
    const w=new Int8Array(3072);
    for(let i=0;i<3072;i++){
        const j=i<2048?position(i,0):2048+position(i-2048,0)%1024;
        w[i]=((book[j>>2]>>(2*(j&3)))&3)-1;
        if(w[i]>1)throw Error('Fel på trit.');
    }
    return w;
}
const fixed=unroll();
const clamp=x=>Math.round(Math.max(-3,Math.min(3,x)));
function encode(lane,row){
    const x=new Int8Array(16);
    x[lane]=3;
    const [u,a,b,c]=row;
    let r,s;
    if(lane===1){
        r=(a-315)/42;s=(b-100)/60;
        x[10]=clamp((c-20)/12);
        x[11]=clamp((a-273)/5);x[12]=clamp((a-373)/8);
    }else if(lane===5){
        r=(a-50)/20;s=(b-50)/20;
        x[11]=clamp((r+s)*3);
    }else{
        const l=lane===0?Math.abs(a):lane===2?b:a;
        const h=lane===0?Math.abs(b):lane===2?c:b;
        const m=Math.max(1,l,h);
        r=3*l/m;s=3*h/m;
        x[10]=lane===2?clamp(Math.sign(l-h)*Math.log2(1+Math.abs(l-h))):clamp((l-h)/m*14);
        x[11]=clamp(Math.log10(m)-3);
    }
    x[6]=clamp(r);x[7]=clamp(s);x[8]=clamp(r+s);x[9]=clamp(r-s);
    x[13]=clamp(r*2);x[14]=clamp(s*2);x[15]=1;
    return x;
}
function truth(lane,[id,a,b,c]){
    return base[lane]+(lane===0?+(Math.abs(b)>Math.abs(a)):lane===1?id:lane===2?+(c>b):
        lane===5?+(a+b>=100):+(b>a));
}
// The volume machine interleaves one point from each cloud, then
// advances the local index. Trit pages use precisely that address order.
// Activations occupy a separate channel so a query never edits payload XYZ.
function pointField(g){
    const {count,clouds,pointsPerCloud:size,centerCloud:centre}=g;
    if(clouds!==9||!Number.isInteger(size)||size<42||count!==9*size||count>8192||centre<0||centre>=9||!Number.isInteger(centre))return null;
    const ids=new Uint32Array(365),values=new Int16Array(count);
    // Fixed slots keep every point stable across growth and checkpoint reload.
    // 16 inputs + 13 answers in the centre, 12 + 6 + 24 in each outer cloud.
    for(let i=0;i<365;i++){
        const central=i<16||i>=352,k=central?(i<16?i:i-336):i-16;
        const c=central?centre:(centre+1+k%8)%9;
        ids[i]=c*size+Math.floor(((central?k:Math.floor(k/8))+.5)*size/(central?29:42));
    }
    const trits=new Int8Array(3072+192*64);
    trits.set(fixed);
    return {count,size,centre,ids,values,trits,
        bytes:ids.byteLength+values.byteLength+trits.byteLength,
        point(k){const q=k%count;return q%9*size+Math.floor(q/9);},
        slot(point){return point%size*9+Math.floor(point/size);}};
}
export function fusion(input,field=null){
    const h=new Int16Array(96),response=new Int16Array(48);
    const v=field?.values,ids=field?.ids,w=field?.trits??fixed;
    if(field)for(let i=0;i<16;i++)v[ids[i]]=input[i];
    for(let j=0;j<96;j++){
        const offset=(j>>5)*1024+(j&31);
        let sum=0;
        for(let i=0;i<16;i++)sum+=(field?v[ids[i]]:input[i])*w[offset+32*i];
        h[j]=Math.max(-16,Math.min(16,sum));
        if(field)v[ids[16+j]]=h[j];
    }
    for(let j=0;j<96;j++){
        const p=(j>>5)*1024+512+(j&31)*16;
        const value=field?v[ids[16+j]]:h[j];
        for(let i=0;i<16;i++)response[(j>>5)*16+i]+=value*w[p+i];
    }
    const feature=new Int8Array(64);
    for(let i=0;i<16;i++)feature[i]=Math.sign(field?v[ids[i]]:input[i]);
    for(let i=0;i<48;i++){
        const value=field?(v[ids[112+i]]=response[i]):response[i];
        feature[16+i]=Math.abs(value)>=6?Math.sign(value):0;
    }
    return {input,h,response,feature};
}
// A pair of rails per trit, 16 trits per word. The sum in each
// nibble never exceeds 4. Fold four words two at a time to avoid carry.
function nibbles(x){
    x-=(x>>>1)&0x55555555;
    return (x&0x33333333)+((x>>>2)&0x33333333);
}
function tally(x){
    return ((x&0x0f0f0f0f)+((x>>>4)&0x0f0f0f0f));
}
function railDistance(a,b){
    const lo=nibbles(a[0]^b[0])+nibbles(a[1]^b[1]);
    const hi=nibbles(a[2]^b[2])+nibbles(a[3]^b[3]);
    return Math.imul(tally(lo)+tally(hi),0x01010101)>>>24;
}
function railNetwork(codes,source=fixed){
    if(codes?.length!==3||codes[0]!==0||codes[1]!==1||codes[2]!==3)throw Error('OMNI_RAILS');
    const lookup=new Uint8Array(codes);
    const pack=values=>{
        const words=new Int32Array(4);
        for(let i=0;i<64;i++)words[i>>4]|=lookup[values[i]+1]<<((i&15)*2);
        return words;
    };
    // Compile the immutable teachers to two short lists per dot product.
    // Codes 00 and 11 route a subtract and add. Code 01 contributes zero.
    const ranges=new Uint16Array(289),src=new Uint8Array(3072);
    let at=0;
    for(let j=0;j<144;j++){
        const index=i=>j<96?(j>>5)*1024+(j&31)+32*i:
            ((j-96)>>4)*1024+512+(j&15)+16*i;
        const shift=j<96?0:((j-96)>>4)*32;
        for(const code of [3,0]){
            ranges[j*2+(code===0?1:0)]=at;
            for(let i=0;i<(j<96?16:32);i++)if(lookup[source[index(i)]+1]===code)src[at++]=shift+i;
        }
    }
    ranges[288]=at;
    function project(input,field){
        const h=new Int16Array(96),response=new Int16Array(48),feature=new Int8Array(64);
        const v=field?.values,ids=field?.ids;
        for(let i=0;i<16;i++){
            if(field)v[ids[i]]=input[i];
            feature[i]=Math.sign(input[i]);
        }
        let k=0;
        for(let j=0;j<144;j++){
            const layer=j<96?input:h;
            let sum=0;
            while(k<ranges[2*j+1])sum+=layer[src[k++]];
            while(k<ranges[2*j+2])sum-=layer[src[k++]];
            if(j<96)h[j]=sum=Math.max(-16,Math.min(16,sum));
            else{
                response[j-96]=sum;
                feature[j-80]=Math.abs(sum)>=6?Math.sign(sum):0;
            }
            if(field)v[ids[16+j]]=sum;
        }
        return {input,h,response,feature};
    }
    return {project,pack,codes:lookup,bytes:lookup.byteLength+ranges.byteLength+src.byteLength};
}
function distance(unit,probe){
    if(unit.rails&&probe.rails)return railDistance(unit.rails,probe.rails);
    let d=0;
    for(let i=0;i<64;i++)d+=Math.abs(unit.w[i]-probe.feature[i]);
    return d;
}
export function summarize(lane,[id,a,b,c]){
    return [()=>(id<0?'Vind':'SMHI')+' · öst '+a/100+' m/s · nord '+b/100+' m/s',
        ()=>'Vatten · '+a+' K · '+b+' kPa · '+c+' g/kg',
        ()=>planets[id]+' · dag '+a+' från J2000 · '+b+' → '+c+' tusen km på 7 dygn',
        ()=>'Gaia DR3 · cell '+id+' / '+(id+1)+' · '+a+' / '+b+' källor',
        ()=>'DESI DR1 · cell '+id+' / '+(id+1)+' · '+a+' / '+b+' poster',
        ()=>a+' + '+b+' = '+(a+b)][lane]();
}
// Public addresses are one-based. The 2-bit pattern 11 is reserved in
// storage. Only the compiled arithmetic view uses the two-rail code.
// An independent mod-3 version of the marked-wire construction in
// https://zenodo.org/records/25530704 . A fresh trit b joins the support
// by (a,b) -> (a-b,b). Its two outputs sum to a. Disjoint pairs form one
// layer; inverting the layers with addition recovers the *entire* page.
// Fixed weights need not be random, so no distribution claim for them.
export function relatePage(page,inverse=false){
    if(!(page instanceof Uint8Array)||page.length!==512)throw RangeError('OMNI_PAGE');
    const words=new Uint8Array(2048),out=new Uint8Array(512);
    for(let i=0;i<2048;i++){
        const j=position(i,0),d=page[j>>2]>>((j&3)*2)&3;
        if(d>2)throw RangeError('OMNI_TRIT');
        words[i]=d;
    }
    for(let layer=0;layer<11;layer++){
        const step=1<<(inverse?10-layer:layer);
        for(let i=0;i<step;i++)
            words[i]=(words[i]+(inverse?1:2)*words[i+step])%3;
    }
    let sum=0;
    for(let i=0;i<2048;i++){
        const j=position(i,0);
        sum+=words[i];
        out[j>>2]|=words[i]<<((j&3)*2);
    }
    return {page:out,total:sum%3,first:words[0]};
}
export function addressPage(n){
    if(typeof n!=='bigint'||n<1n||n>3n**2048n)throw RangeError('Positionen ska vara 1–3^2048.');
    const trits=(n-1n).toString(3),bytes=new Uint8Array(512);
    for(let i=0;i<trits.length;i++){
        const j=position(i,0);
        bytes[j>>2]|=(trits.charCodeAt(trits.length-1-i)-48)<<((j&3)*2);
    }
    return bytes;
}
export function pageAddress(bytes){
    if(!(bytes instanceof Uint8Array)||bytes.length!==512)throw RangeError('Omni · 512 byte krävs.');
    let n=0n;
    for(let i=2047;i>=0;i--){
        const j=position(i,0),trit=bytes[j>>2]>>((j&3)*2)&3;
        if(trit===3)throw RangeError('Omni · ogiltig trit.');
        n=3n*n+BigInt(trit);
    }
    return n+1n;
}
export function createOmni(){
    const units=[],guards=[],queue=[],views=new Map();
    const precision=createPrecision(omniSamples,base,truth,phaseDiagram);
    const router=createRouter(omniSamples,encode,truth,base,topics);
    const replay=new Float64Array(6);
    const trials=new Float64Array(6),gains=new Uint32Array(6);
    let cursor=0,last=null,recent=null,playing=false,version=0,revision=0,clock=0;
    // The program index is rebuilt from the cursor. Only public exported
    // names and module names enter it, never file bodies or chat messages.
    const symbols=new Map(),alphabet='abcdefghijklmnopqrstuvwxyz0123456789._-',width=alphabet.length;
    const counts=new Uint16Array(width*width),best=new Int16Array(width).fill(-1);
    let transitions=0,hits=0,prior=null;
    // Session diagnostics stay outside the weights and the checkpoint.
    // Only the most recent training example, never a question or a guard.
    let activity=null,elapsed=0,reviewed=0,misses=0,lastReview=null;
    const reviews=[];
    function clearReviews(){
        reviews.length=0;lastReview=null;
    }
    function findProgram(term){
        const q=term.trim().toLowerCase().replace(/^relationcloud/,'');
        if(!q)return 'Skriv ett filnamn eller en funktion, till exempel /sök waterAt.';
        const detail=programInfo(q);
        if(detail)return detail;
        const matches=[];
        for(const row of programRows){
            const words=row.filter(word=>word.toLowerCase().includes(q));
            if(words.length)matches.push('RelationCloud'+row[0]+
                (words[0]===row[0]?'':' · '+words.slice(0,3).join(' · ')));
        }
        return [matches.length+' av '+programRows.length+' filer i programindexet',...matches.slice(0,10),
            ...(matches.length>10?['Precisera sökningen för fler träffar.']:[])].join('\n');
    }
    // The distributed graph contains public identifiers only. Distinguish
    // static named calls from dependencies; neither proves a runtime path.
    function programInfo(name){
        const q=name.trim().toLowerCase().replace(/^relationcloud/,'').replace(/\(\)$/,'');
        const id=programRows.findIndex(r=>r[0].toLowerCase()===q||r[0].toLowerCase()===q+'.js'||
            r.slice(1).some(symbol=>symbol.toLowerCase()===q));
        if(id<0)return null;
        const row=programRows[id],part=row.findIndex(v=>v.toLowerCase()===q);
        const module=i=>'RelationCloud'+programRows[i][0];
        const from=[],to=[];
        for(const [target,...calls] of programLinks[id]){
            const names=calls.map(i=>programRows[target][i]);
            to.push(module(target)+(names.length?' → '+names.slice(0,4).join(', '):''));
        }
        programLinks.forEach((edges,i)=>{
            if(edges.some(([target,...calls])=>target===id&&(part<=0||calls.includes(part))))from.push(module(i));
        });
        const purpose={
            waterat:'Beräknar vattnets tillstånd från temperatur i kelvin, tryck i pascal och salthalt i g/kg.',
            phasediagram:'Beräknar fasgränser för vatten vid valt tryck och vald salthalt.',
            createomni:'Kopplar tritvikter, mätvärden och kontrollprov till samma modell.',
            createprecision:'Lär in gränser från de första 64 exemplen per område och kontrollerar dem före aktivering.',
            tritanswer:'Slår upp räkneexempel i XYZ och provar sedan tritnätet.',
            trainstudent:'Bygger elevens regler från lokala övningar.',
            createlabstudio:'Fördelar övningar från Logiklabb och återupptar sparade träningspass.'
        }[q];
        return [module(id)+(part>0?' · '+row[part]:''),typeof purpose==='string'?purpose:'',
            'Exporterar · '+(row.slice(1,9).join(', ')||'inga indexerade namn'),
            'Modulens importer · '+(to.slice(0,5).join('\n')||'inga i indexet'),
            (part>0?'Möjliga direkta anrop':'Importeras av')+' ('+from.length+') · '+(from.slice(0,8).join(', ')||'inga i indexet')
        ].filter(Boolean).join('\n');
    }
    function studyFile(i){
        const index=i%programRows.length,row=programRows[index];
        if(i&&index===0){
            hits=transitions=0;
            if(!prior)prior={counts:counts.slice(),best:best.slice()};
            else{counts.set(prior.counts);best.set(prior.best);}
        }
        if(i<programRows.length)for(const word of row){
            const name=word.toLowerCase();
            if(!symbols.has(name))symbols.set(name,[]);
            symbols.get(name).push(index);
        }
        let a=-1;
        for(const c of row.join(' ').toLowerCase()){
            const b=alphabet.indexOf(c);
            if(a>=0&&b>=0){
                const k=a*width;
                if(best[a]===b)hits++;
                transitions++;
                if(counts[k+b]===65535)for(let j=0;j<width;j++)counts[k+j]>>=1;
                if(++counts[k+b]>(best[a]<0?0:counts[k+best[a]]))best[a]=b;
            }
            a=b;
        }
    }
    function fileAnswer(text){
        const name=text.trim().toLowerCase().replace(/^relationcloud/,'');
        const found=symbols.get(name);
        if(found)return found.slice(0,8).map(i=>'RelationCloud'+programRows[i][0]+' · '+
            (programRows[i].slice(1,7).join(' · ')||'filnamn')).join('\n');
        return 'Ingen inläst träff ännu · '+Math.min(cursor,programRows.length)+' av '+programRows.length+' filer';
    }
    let field=null,signal=null;
    function bind(g){
        if(!g||g.clouds!==9||g.pointsPerCloud<42||g.count!==g.pointsPerCloud*9)return null;
        if(!field||field.count!==g.count||field.size!==g.pointsPerCloud||field.centre!==g.centerCloud){
            field=pointField(g);
            if(field){
                indexWeights(units);
                if(signal)trace(signal.lane,signal.row);
            }
        }
        return field;
    }
    function indexWeights(list){
        if(!field)return;
        // Decoded views on the same trit pages used for inference, training,
        // inspection and saving. No separate set of display weights.
        for(let j=0;j<list.length;j++){
            const start=3072+j*64;
            field.trits.set(list[j].w,start);
            list[j].w=field.trits.subarray(start,start+64);
        }
    }
    function trace(lane,row,net){
        const result=evaluate(lane,row,net);
        signal={...result,revision};
        return result;
    }
    function links(visit){
        const w=field?.trits??fixed;
        for(let j=0;j<96;j++){
            const start=(j>>5)*1024;
            for(let k=0;k<16;k++){
                const a=start+k*32+(j&31),b=start+512+(j&31)*16+k;
                if(w[a])visit(k,16+j,w[a],a);
                if(w[b])visit(16+j,112+(j>>5)*16+k,w[b],b);
            }
        }
        for(let j=0;j<units.length;j++){
            const u=units[j];
            for(let k=0;k<64;k++)if(u.w[k])visit(k<16?k:96+k,160+j,u.w[k],3072+64*j+k);
            visit(160+j,352+u.label,1,-1);
        }
    }
    let rails=null,folded=false;
    // Keep the XYZ register and the displayed neurons. Only the expendable
    // packed distance operands sleep. A paused question uses scalar distance.
    function play(value){
        if(rails&&folded===!!value){
            if(value)checkVolume();
            for(const u of units)u.rails=value?rails.pack(u.w):null;
            for(const deck of guards)for(const g of deck)g.rails=value?rails.pack(g.feature):null;
            folded=!value;
        }
        playing=!!value;
    }
    function installRails(codes){
        if(rails)return;
        rails=railNetwork(codes,volume?unroll(checkedBytes()):fixed);
        router.installRails(rails.codes);
        for(const u of units)u.rails=rails.pack(u.w);
        for(const deck of guards)for(const g of deck)g.rails=rails.pack(g.feature);
    }
    function features(lane,row){
        const input=encode(lane,row);
        return rails?rails.project(input,field):fusion(input,field);
    }
    function evaluate(lane,row,net=features(lane,row),visual=true){
        const view=visual?field:null;
        if(rails&&!net.rails)net.rails=rails.pack(net.feature);
        const values=new Int16Array(units.length);
        const scores=new Int16Array(labels.length);
        let win=-1,best=0;
        for(let j=0;j<units.length;j++){
            const u=units[j],v=Math.max(0,129-distance(u,net));
            values[j]=view?(view.values[view.ids[160+j]]=v):v;
            // Each task admits only its own labels. All share the same features.
            if(u.lane!==lane)continue;
            const value=values[j];
            scores[u.label]=Math.max(scores[u.label],value);
            if(value>best){best=value;win=j;}
        }
        const raw=units[win]?.label,head=precision.predict(lane,row),pred=head??raw;
        // Scores and win always describe the underlying trit distances.
        if(view)for(let k=0;k<scores.length;k++)view.values[view.ids[352+k]]=scores[k];
        return {...net,values,scores,win,lane,row,raw,pred,calibrated:head!==null,ref:truth(lane,row)};
    }
    function candidate(lane,row,idx,net=features(lane,row)){
        if(rails)net.rails=rails.pack(net.feature);
        return {lane,label:truth(lane,row),w:net.feature,idx,rails:net.rails};
    }
    function guard(lane,row){
        const {feature,scores,raw,ref,win,rails:packed}=evaluate(lane,row);
        return {feature,scores,pred:raw,ref,win,rails:folded?null:packed};
    }
    for(let l=0;l<6;l++){
        const deck=omniSamples[l];
        for(let i=0;i<64;i++){
            const unit=candidate(l,deck[i],i);
            if(!units.some(u=>u.label===unit.label))units.push(unit);
        }
        guards[l]=deck.slice(64,80).map(row=>guard(l,row));
    }
    // 32 distance units per XYZ page, 64 ternary weights each. One
    // extra byte per neuron selects its output. The portable shell reads
    // the same layout without the desktop's floating point cloud store.
    let store=null,pages=null,volume=null;
    function packed(tail){
        const full=new Uint8Array(768+tail.length);
        full.set(teachers);full.set(tail,768);
        return full;
    }
    function installVolume(next){
        if(volume)return;
        const live=next.put(packed(pages));
        const source=unroll(live);
        if(!source.every((v,i)=>v===fixed[i]))throw Error('OMNI_FIXED');
        if(rails)rails=railNetwork(rails.codes,source);
        volume=next;
    }
    function checkedBytes(){
        const live=volume.read();
        if(live.length!==768+pages.length||live.some((v,i)=>v!==(i<768?teachers[i]:pages[i-768])))
            throw Error('Omni · Pbit och XYZ stämmer inte överens.');
        return live;
    }
    function checkVolume(){
        if(!volume)return null;
        checkedBytes();
        return {...volume.stats(),weightPages:2+Math.ceil(units.length/32)};
    }
    function weightPage(index){
        if(!volume)throw Error('Starta Omni för att läsa vikterna i Pbit.');
        const count=2+Math.ceil(units.length/32);
        if(!Number.isInteger(index)||index<0||index>=count)throw RangeError('Välj en sida från 0 till '+(count-1)+'.');
        const live=checkedBytes(),page=new Uint8Array(512);
        if(index===0)page.set(live.subarray(0,512));
        else if(index===1)page.set(live.subarray(512,768));
        else{
            const start=768+(index-2)*512;
            page.set(live.subarray(start,start+512));
        }
        const rank=pageAddress(page),decoded=addressPage(rank);
        if(!decoded.every((x,j)=>x===page[j]))throw Error('OMNI_ADDRESS');
        const name=index===0?'Qwen + DeepSeek · elev':index===1?'Phi-4 Mini · elev · 256 byte och nollutfyllnad':
            'Omni · inlärda vikter · grupp '+(index-1);
        return {name,rank,count,index,page};
    }
    function publish(list=units,bank=store){
        const count=list.length,offset=Math.ceil(count/32)*512;
        let bytes=new Uint8Array(offset+count);
        const address=(i,k)=>2048*(i>>5)+position((i&31)*64+k,2+(i>>5));
        list.forEach((unit,i)=>{
            bytes[offset+i]=unit.label;
            for(let k=0;k<64;k++){
                const at=address(i,k);
                bytes[at>>2]|=(unit.w[k]+1)<<((at&3)*2);
            }
        });
        function commit(candidate){
            if(!bank)return;
            bank.put(candidate);
            const observed=bank.read();
            if(observed.length!==candidate.length||observed.some((v,i)=>candidate[i]!==v))
                throw Error('Omni · fel vid återläsning av XYZ.');
        }
        // Decode the register read back from Pbit. The ordinary XYZ
        // checkpoint remains portable across installations and versions.
        const before=bank?.read();
        try{
            if(volume)bytes=volume.put(packed(bytes),full=>commit(full.subarray(768))).slice(768);
            else commit(bytes);
        }catch(error){
            if(before?.length)commit(before);
            throw error;
        }
        list.forEach((unit,i)=>{
            for(let k=0;k<64;k++){
                const at=address(i,k);
                unit.w[k]=((bytes[at>>2]>>((at&3)*2))&3)-1;
            }
            unit.label=bytes[offset+i];
            if(folded)unit.rails=null;
            else if(rails&&!unit.rails)unit.rails=rails.pack(unit.w);
        });
        indexWeights(list);
        pages=bytes;store=bank;
    }
    publish();
    function attach(memory,shared=false){
        if(!shared){publish(units,memory);return;}
        const prefix=memory.read().length;
        if(!prefix)throw Error('OMNI_EMPTY_TEACHER');
        publish(units,{
            put(bytes){
                const previous=memory.read().subarray(0,prefix);
                const next=new Uint8Array(prefix+bytes.length);
                next.set(previous);next.set(bytes,prefix);
                memory.put(next);
                const observed=memory.read();
                if(previous.some((v,i)=>observed[i]!==v))throw Error('OMNI_TEACHER_MISMATCH');
            },
            read:()=>memory.read().slice(prefix),
            stats:()=>memory.stats()
        });
    }
    const valid=()=>guards.flat().filter(g=>g.pred===g.ref).length;
    const initial=valid(),seeds=units.slice();
    // Compact the learned centres only. Source text, chat and observations
    // are never copied into this model section. Six counters can exceed 2^32.
    function checkpoint(){
        checkVolume();
        const raw=new Uint8Array((units.length-seeds.length)*17);
        units.slice(seeds.length).forEach(({label,w},i)=>{
            const k=i*17;raw[k]=label;
            for(let j=0;j<64;j++)raw[k+1+(j>>2)]|=(w[j]+1)<<((j&3)*2);
        });
        return {v:1,trials:[...trials],replay:[...replay],centres:btoa(String.fromCharCode(...raw))};
    }
    function restore(record){
        const raw=atob(record.centres),next=seeds.slice(),added=new Uint32Array(6);
        if(record.v!==1||raw.length%17||next.length+raw.length/17>192||
            ![record.trials,record.replay].every(list=>Array.isArray(list)&&list.length===6&&
                list.every(x=>Number.isSafeInteger(x)&&x>=0&&x<=1e14))||
            record.replay.some((v,i)=>v>record.trials[i]))throw Error('OMNI_STATE');
        for(let i=0;i<raw.length;i+=17){
            const label=raw.charCodeAt(i),lane=base.findLastIndex(start=>label>=start);
            const w=Int8Array.from({length:64},(_,k)=>(raw.charCodeAt(i+1+(k>>2))>>((k&3)*2)&3)-1);
            if(label>=labels.length||w.includes(2)||++added[lane]>record.trials[lane]||
               next.some(u=>u.lane===lane&&!distance(u,{feature:w})))throw Error('OMNI_STATE');
            next.push({lane,label,w,idx:-1});
        }
        publish(next);
        units.splice(0,units.length,...next);
        trials.set(record.trials);replay.set(record.replay);gains.set(added);
        precision.restore(replay);
        router.reset();
        cursor=trials.reduce((sum,n)=>sum+n,0);version=units.length-seeds.length;revision++;
        symbols.clear();prior=null;counts.fill(0);best.fill(-1);hits=transitions=0;
        // Recreate one full pass and the partial pass with bounded work.
        for(let i=0,n=cursor<=programRows.length?cursor:programRows.length+1+(cursor-1)%programRows.length;i<n;i++)studyFile(i);
        activity=null;elapsed=reviewed=misses=0;clearReviews();signal=last=recent=null;views.clear();queue.length=0;clock=0;playing=false;
        for(let i=0;i<6;i++)guards[i]=omniSamples[i].slice(64,80).map(r=>guard(i,r));
    }
    function learn(lane,idx,row,net){
        const unit=candidate(lane,row,idx,net);
        trials[lane]++;
        if(units.some(u=>u.lane===lane&&distance(u,{feature:unit.w,rails:unit.rails})===0))return 'duplicate';
        // A new centre must improve a validation error or the distance to
        // a correct neighbour without losing a single correct guard case.
        // At capacity recycle only a learned centre that wins no guard.
        // Ties are settled by array order, including for a replacement.
        const index=units.length<192?units.length:units.findIndex((u,j)=>
            j>=seeds.length&&u.lane===lane&&!guards[lane].some(g=>g.win===j));
        if(index<0)return 'capacity';
        let improves=false;
        for(const g of guards[lane]){
            const d=distance(unit,g);
            const best=129-g.scores[g.pred];
            if(d>best||d===best&&index>g.win)continue;
            if(g.pred===g.ref&&unit.label!==g.ref)return 'protected';
            if(unit.label===g.ref&&(d<best||g.pred!==g.ref))improves=true;
        }
        if(!improves)return 'unchanged';
        const next=units.slice();next[index]=unit;
        publish(next);
        const added=index===units.length;
        if(added){gains[lane]++;version++;}
        units[index]=unit;revision++;
        guards[lane]=omniSamples[lane].slice(64,80).map(r=>guard(lane,r));
        return added?'added':'replaced';
    }
    function step(){
        // Half of the slots are reserved for all six source decks.
        const begin=performance.now(),n=cursor++;
        const review=n%4===3?reviews.shift():null;
        const live=queue.length&&n%2,lane=review?.lane??(live?queue.shift():Math.floor(n/2)%6);
        let idx=-1;
        if(!review&&!live){
            try{idx=router.schedule(lane,replay[lane]);}
            catch(error){cursor--;throw error;}
            replay[lane]++;
        }
        const row=review?.row??(live?views.get(lane):omniSamples[lane][idx]);
        const net=rails?features(lane,row):undefined;
        let outcome;
        try{outcome=learn(lane,idx,row,net);}
        catch(error){
            cursor--;trials[lane]--;
            if(idx>=0)replay[lane]--;
            if(review)reviews.unshift(review);
            else if(live)queue.unshift(lane);
            throw error;
        }
        studyFile(n);
        if(idx>=0){
            router.record(lane,replay[lane],idx);
            precision.update(lane,replay[lane]);
        }
        // A published centre ran guard rows through the field. Restore
        // this row in that case, otherwise reuse the live projection.
        const changed=outcome==='added'||outcome==='replaced';
        const {pred,ref}=trace(lane,row,changed?undefined:net);
        if(review){
            reviewed++;
            if(review.pred!==ref)misses++;
            lastReview={lane,before:labels[review.pred],after:labels[pred],ref:labels[ref],outcome};
        }
        elapsed+=performance.now()-begin;
        activity={lane,row,outcome,pred:labels[pred],ref:labels[ref],
            file:'RelationCloud'+programRows[n%programRows.length][0]};
        return changed;
    }
    function admissible(lane,row){
        if(!Number.isInteger(lane)||lane<0||lane>=6||!Array.isArray(row)||
           row.length!==omniSamples[lane][0].length||!row.every(Number.isSafeInteger))return false;
        // Hold out physical samples even when their catalogue IDs differ.
        if(omniSamples[lane].some((r,i)=>i>=64&&r.every((v,k)=>!k||v===row[k])))return false;
        if(lane===0&&Math.abs(row[1])===Math.abs(row[2])||lane===1&&(row[0]<0||row[0]>2)||
           lane===2&&(row[0]<0||row[0]>=8||row[2]===row[3])||(lane===3||lane===4)&&row[1]===row[2])return false;
        return true;
    }
    function observe(lane,row){
        if(!admissible(lane,row))return false;
        views.set(lane,row.slice());recent=lane;
        if(!queue.includes(lane))queue.push(lane);
        return true;
    }
    function train(enabled,now=performance.now()){
        play(enabled);
        if(!playing||now<clock)return;
        clock=now+320;
        // The small shell can generate fresh phase and arithmetic examples
        // locally even without the full survey. Holdouts stay excluded.
        if(cursor%4===1){
            const i=(Math.floor(cursor/4)*7919)%(321*41*182);
            const t=150+i%321,s=Math.floor(i/321)%41,k=Math.floor(i/(321*41)),p=5+k+Math.floor(k/13);
            const state=waterAt(t,p*1000,s);
            observe(1,[state.ice?0:state.vapour?2:1,t,p,s]);
        }else if(cursor%4===3){
            const i=Math.floor(cursor/4)*37%9801,a=1+i%99,b=1+Math.floor(i/99);
            if((Math.min(a,b)*43+Math.max(a,b)*19)%23!==0)observe(5,[-1,a,b]);
        }
        step();
    }
    function bytes(){
        const g=guards[0][0],vectors=96*(g.feature.byteLength+g.scores.byteLength);
        return precision.bytes+(rails?rails.bytes+(folded?0:16*(units.length+96)):0)+(volume?.stats().bytes??0)+(field?.bytes??0)+(prior?2:1)*(counts.byteLength+best.byteLength)+(store?.stats().bytes??0)+teachers.byteLength+pages.byteLength+(field?0:units.length*64)+fixed.byteLength+vectors+
            gains.byteLength+trials.byteLength+replay.byteLength+router.stats().bytes;
    }
    function stats(){
        const domains=topics.map((name,i)=>({name,added:gains[i],trials:trials[i],
            correct:guards[i].reduce((n,g)=>n+Number(g.pred===g.ref),0),total:guards[i].length}));
        return {neurons:160+units.length+labels.length,trits:3072+units.length*64,
            qbit:!!rails,precision:precision.stats(),routing:router.stats(),foldedBytes:folded?16*(units.length+96):0,
            volume:volume?.stats()??null,xyzBytes:pages.byteLength,cloudBytes:store?.stats().bytes??0,
            files:Math.min(cursor,programRows.length),fileCount:programRows.length,fileHits:hits,transitions,
            version,revision,initial,correct:domains.reduce((n,d)=>n+d.correct,0),total:96,trials:cursor,playing,recent,
            domains,elapsed,reviewed,misses,lastReview,pendingAnswers:reviews.length};
    }
    function forecast(lane,row,description,feedback=false){
        last={lane,row};
        const g=trace(lane,row);
        // Keep only verified numeric inputs, never a free-text answer as a label.
        if(feedback&&admissible(lane,row)&&reviews.length<8&&
            !reviews.some(r=>r.lane===lane&&r.row.every((v,i)=>v===row[i])))
            reviews.push({lane,row:row.slice(),pred:g.pred});
        const source=['Komponentjämförelse','Vattenfysik','Avstånd','Gaia DR3','DESI DR1','Summa'][lane];
        return (description||summarize(lane,row))+'\n'+source+' · '+labels[g.ref]+'\n'+
            (g.pred===g.ref?'Omni · '+labels[g.pred]+' ✓':'Omnis uppskattning avvek · '+labels[g.pred]);
    }
    function query(text,feedback=false){
        const t=text.toLowerCase().trim().replace(/\s+/g,' ').replace(/[?]$/,'');
        if(t.startsWith('fil '))return fileAnswer(t.slice(4));
        const water=/^vatten (\d{3}) (\d{1,3}) (\d{1,2})$/.exec(t);
        if(water){
            const [temp,p,s]=water.slice(1).map(Number);
            if(temp<150||temp>470||p<5||p>200||s>40)throw RangeError('Välj 150–470 K, 5–200 kPa och 0–40 g/kg.');
            const phase=waterAt(temp,p*1000,s);
            return forecast(1,[phase.ice?0:phase.vapour?2:1,temp,p,s],null,feedback);
        }
        const wind=/^(?:vind|wind) (-?\d{1,3}(?:[.,]\d{1,2})?) (-?\d{1,3}(?:[.,]\d{1,2})?)$/.exec(t);
        if(wind){
            const [a,b]=wind.slice(1).map(s=>Math.round(Number(s.replace(',','.'))*100));
            if(Math.abs(a)===Math.abs(b))return 'Vind · komponenterna är lika stora.';
            return forecast(0,[-1,a,b],'Vind · öst '+a/100+' m/s · nord '+b/100+' m/s',feedback);
        }
        const ex=/^(smhi|vatten|banor|planet|gaia|desi|räkning)(?: prov)?(?: (\d{1,2}))?$/.exec(t);
        if(!ex)return null;
        const lane=['smhi','vatten','banor','gaia','desi','räkning'].indexOf(ex[1]==='planet'?'banor':ex[1]);
        const i=Number(ex[2]??0);
        if(i>=64)throw RangeError('Välj ett träningsprov från 0 till 63.');
        return forecast(lane,omniSamples[lane][i],null,feedback);
    }
    function qwen4(value=''){
        const q=value.trim().toLowerCase();
        if(!/^(?:vind|wind|vatten|smhi|banor|planet|gaia|desi|räkning)\b/.test(q))return router.report(q);
        const before=signal,result=query(q);
        if(!result||before===signal)return result??router.report(q);
        const {lane,row}=signal;
        const prediction=router.predict(topics.map((_,i)=>i===lane?[row]:[]))[lane][0];
        return result+'\nQwen4 · 40 projicerade lager · '+(labels[prediction]??'utan stöd');
    }
    function answer(text,feedback=false){
        if(typeof text!=='string'||text.length>220)return null;
        const t=text.trim().toLowerCase().replace(/\s+/g,' ').replace(/[?.!]$/,'');
        if(/^(?:vad gör |hur fungerar )?qwen4$/.test(t))return router.report();
        const fn=/^(?:vad gör|vilka (?:filer|moduler) (?:anropar|använder)|var finns|förklara funktionen) ([a-z_]\w*(?:\.js|\(\))?)$/.exec(t);
        if(fn)return programInfo(fn[1]);
        const w=/^(?:vilken vindkomponent är störst,? |vind(?:en)? (?:är )?)(-?\d{1,3}(?:[.,]\d{1,2})?) (?:m\/s )?öst(?:erut)?(?: eller | och |, )(-?\d{1,3}(?:[.,]\d{1,2})?) (?:m\/s )?nord(?:erut)?$/.exec(t);
        if(w)return query('vind '+w[1]+' '+w[2],feedback);
        const v=/^(?:vatten|är vattnet (?:flytande|fruset)|vilken fas har (?:vatten|vattnet)|vad händer med (?:vatten|vattnet)) (?:vid )?(-?\d{1,3}(?:[.,]\d{1,2})?)\s*(k|kelvin|°c|celsius)(?:(?: och |, | )(\d{1,3})\s*kpa)?(?:(?: och |, | )(\d{1,2})\s*g\/kg)?$/.exec(t);
        if(v){
            const temp=Number(v[1].replace(',','.'))+(/c/.test(v[2])?273.15:0);
            const p=Number(v[3]??101),s=Number(v[4]??0);
            if(temp<150||temp>470||p<5||p>200||s>40)throw RangeError('Välj 150–470 K, 5–200 kPa och 0–40 g/kg.');
            const state=waterAt(temp,p*1000,s);
            return forecast(1,[state.ice?0:state.vapour?2:1,temp,p,s],
                'Vatten · '+temp.toLocaleString('sv-SE')+' K · '+p+' kPa · '+s+' g/kg',feedback);
        }
        return /^(?:vind |wind |vatten \d{3} \d{1,3} \d{1,2}$|(?:smhi|vatten|banor|planet|gaia|desi|räkning) prov\b)/i.test(t)?query(t,feedback):null;
    }
    function audit(){
        // Explicit read-only evaluation. No trace, retry, training or
        // selection. Compare to the same centroids on precisely these rows.
        let raw=0,total=0,gained=0,lost=0,novel=0,hits=0;
        const results=omniSamples.map((rows,lane)=>{
            const encodeRow=row=>fusion(encode(lane,row));
            const known=new Set(rows.slice(0,64).map(row=>encodeRow(row).feature.join()));
            let a=0,b=0;
            for(const row of rows.slice(80)){
                const r=evaluate(lane,row,encodeRow(row),false);
                const before=r.raw===r.ref,after=r.pred===r.ref;
                a+=Number(before);b+=Number(after);
                gained+=Number(!before&&after);lost+=Number(before&&!after);
                if(!known.has(r.feature.join())){novel++;hits+=Number(after);}
            }
            raw+=a;total+=b;
            return topics[lane]+' · '+a+' → '+b+'/16';
        });
        return ['Separata prov · tritnät → Omni med precisionslager',
            raw+' → '+total+' rätt av 96 · '+gained+' vunna · '+lost+' tappade',...results,
            'Nya tritmönster jämfört med de 64 träningsraderna per område · '+hits+'/'+novel+' rätt'].join('\n');
    }
    function current(lane=last?.lane??recent??0){
        return evaluate(lane,last?.lane===lane?last.row:views.get(lane)??omniSamples[lane][0]);
    }
    function report(){
        const s=stats();
        return 'En hjärna · '+s.neurons+' neuroner · '+s.trits+' tritvikter\n'+
            'XYZ · '+s.xyzBytes+' byte för inlärda neuroner'+(s.cloudBytes?' · 3D-minne':' · tritsidor')+'\n'+
            'Tillväxt +'+version+' · '+cursor+' försök · kontroll '+initial+' → '+s.correct+'/96\n'+
            'Precision · '+s.precision.active+'/6 områden · /prov för separat mätning\n'+
            'Qwen4 · '+s.routing.served+' prioriterade repetitioner · /qwen4\n'+
            'Program · '+s.files+'/'+s.fileCount+' filer · nästa tecken '+hits+'/'+transitions+'\n'+
            s.domains.map(d=>d.name+' +'+d.added).join(' · ');
    }
    return {bind,links,router,qwen4,installRails,installVolume,weightPage,checkVolume,clearReviews,findProgram,audit,get activity(){return activity;},get revision(){return revision;},get signal(){return signal;},get field(){return field;},stats,step,play,bytes,answer,attach,checkpoint,restore,train,observe,evaluate,query,forecast,current,report,units,views,fixed,labels};
}
export const omni=createOmni();
