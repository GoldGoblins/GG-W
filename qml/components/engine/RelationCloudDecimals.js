/* Decimal addresses are one-based after the decimal separator. A symbolic
 * address, a loaded page and a computed digit are distinct things. */
import {checkRange} from './RelationCloudDecimalCompute.js';
import {atlasBytes} from './RelationCloudAtlasIO.js';
import {createModel,editSymbol} from './RelationCloudMath.js';
import {crc32,runProgram,writePayload,readPayload} from './RelationCloudData.js';

export const WIDTH=977, PAGE=524, END=3n**2048n;
const HEADER=16;
const layerOf=key=>key==='pi'?'DecimalPi':'DecimalE';
const symbol=key=>key==='pi'?'π':'e';
const check=(ok,message)=>{if(!ok)throw Error(message);};
const fmt=n=>n.toLocaleString('sv-SE');

export const PERIOD=12288n;
// Preserve the winding number. A phase by itself identifies infinitely
// many positions. Recombine (turn,phase) as phase + 3*(turn<<12).
export function cycleAddress(position){
    check(typeof position==='bigint'&&position>0n,'Ogiltig adress.');
    const turn=position/PERIOD,phase=position%PERIOD;
    const length=Math.max(8,Math.ceil(position.toString(2).length/12)+1);
    const model=createModel({clouds:2,pointsPerCloud:length,phaseBits:12});
    let source=turn<<12n;
    for(let i=0;i<length;i++){
        editSymbol(model,i,Number(source&4095n),0);
        const v=i===0?Number(phase):0;
        editSymbol(model,i+length,v&4095,v>>12);
        source>>=12n;
    }
    const program=Array.from({length:3},()=>({operation:'ADD',source:0,target:1}));
    runProgram(model,program);
    let restored=0n;
    for(let i=2*length-1;i>=length;i--)
        restored=(restored<<12n)+BigInt(model.phaseSymbols[i]+4096*model.rateSymbols[i]);
    check(restored===position,'Varv och steg ger en annan adress.');
    runProgram(model,program,{inverse:true});
    for(let i=length;i<2*length;i++)
        check(model.phaseSymbols[i]+4096*model.rateSymbols[i]===(i===length?Number(phase):0),
            'Fel vid återgång till varvets början.');
    return {turn,phase,position:restored};
}

export const TARGET=57n*10n**42n;
// A one-based address is page*977+slot (zero-based page). The host
// divides for lookup. Reconstruct in the register using 977=1000-20-3,
// then undo the six instructions and check every original target lane.
export function locateDecimal(start){
    check(typeof start==='bigint'&&start>=1n&&start.toString().length<=1024,'Ogiltig adress.');
    const page=(start-1n)/977n,slot=Number((start-1n)%977n)+1;
    const length=Math.max(8,start.toString().length+2);
    const model=createModel({clouds:4,pointsPerCloud:length,phaseBits:12});
    for(const [cloud,value] of [page*1000n,page*10n,page,BigInt(slot)].entries()){
        const digits=value.toString().padStart(length,'0');
        for(let i=0;i<length;i++)editSymbol(model,cloud*length+i,Number(digits[length-1-i]),0);
    }
    const program=[0,1,1,2,2,2].map(source=>({operation:source?'SUB':'ADD',source,target:3}));
    runProgram(model,program);
    let pos=0n;
    for(let i=4*length-1;i>=3*length;i--){
        const lane=model.phaseSymbols[i]+4096*model.rateSymbols[i];
        pos=pos*10n+BigInt(lane>=8192?lane-16384:lane);
    }
    check(pos===start,'Adressen stämmer inte.');
    runProgram(model,program,{inverse:true});
    for(let i=0;i<length;i++){
        const expected=i<3?Math.floor(slot/10**i)%10:0;
        check(model.phaseSymbols[3*length+i]===expected&&model.rateSymbols[3*length+i]===0,
            'Adressen gick inte att återställa.');
    }
    return {page,slot,position:BigInt(observe(pos.toString()))};
}

export function decimalAddress(text){
    const value=text.toLowerCase().trim().replace(/\s/g,'');
    if(!value)return 1n;
    if(['3^2048','3²⁰⁴⁸'].includes(value))return END;
    if(value==='57septiljoner')return TARGET;
    check(/^[0-9]{1,1024}$/.test(value),'Ange ett decimalnummer från 1, eller skriv max, sista eller prov.');
    const n=BigInt(value);
    check(n>=1n,'Den första decimalen har position 1.');
    return n;
}

function checkPacket(bytes,key,size){
    check(bytes.length===size,'Fel sidlängd.');
    const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
    check(v.getUint32(0)===(key==='pi'?0x47475031:0x47474531),'Fel lager.');
    check(v.getUint32(size-4,true)===crc32(bytes.subarray(0,size-4)),'Kontrollfel i decimalsidan.');
    return v;
}

export async function decimalCount(key,read=atlasBytes){
    const chunk=await read(layerOf(key),0,HEADER);
    const v=checkPacket(new Uint8Array(await chunk.arrayBuffer()),key,HEADER);
    const n=v.getBigUint64(4,true);
    check(n>0n&&16n+524n*((n+976n)/977n)<=4294967296n,'Fel i decimalregistrets storlek.');
    return n;
}

export function unpackPage(bytes,key,id,width){
    const view=checkPacket(bytes,key,PAGE);
    check(view.getUint32(4,true)===id,'Sidnumret stämmer inte.');
    let n=0n;
    for(let i=519;i>=8;i--){
        const byte=bytes[i];
        for(let shift=6;shift>=0;shift-=2){
            const trit=(byte>>shift)&3;
            check(trit!==3,'Ogiltig trit.');
            n=n*3n+BigInt(trit);
        }
    }
    const digits=n.toString();
    check(digits.length<=width,'Fel antal siffror.');
    return digits.padStart(width,'0');
}

// Read the displayed text back from two geometric snapshots. No cache of
// the complete layer is kept by the workbench.
function observe(text){
    const data=new TextEncoder().encode(text);
    const model=createModel({clouds:1,pointsPerCloud:data.length+12,phaseBits:6});
    writePayload(model,0,data);
    const result=readPayload(model,0);
    check(result.status==='PASS','XYZ-avläsningen misslyckades.');
    const out=new TextDecoder().decode(result.bytes);
    check(out===text,'Geometrin återgav andra siffror.');
    return out;
}

export async function decimalWindow(key,position,read=atlasBytes){
    check(key==='pi'||key==='e','Okänd konstant.');
    const n=await decimalCount(key,read);
    const start=['sista','max','senaste'].includes(position)?(n>95n?n-95n:1n):decimalAddress(position);
    // Independent 96-digit run, checked against both directed MPFR bounds.
    // Keep the gap between the bundled prefix and this sample unpopulated.
    if(key==='pi'&&start>=56999905n&&start<=57000000n){
        const text='844961530558510125894437545111860997751508619760039623794079577432187116621050401772874717274779';
        return {start,count:n,last:57000000n,sample:true,digits:observe(text.slice(Number(start-56999905n)))};
    }
    if(start>n)return {start,count:n,digits:null};
    const last=start+95n>n?n:start+95n;
    const first=Number(start-1n),end=Number(last),size=Number(n);
    const lo=Math.floor(first/WIDTH),hi=Math.floor((end-1)/WIDTH);
    const pieces=[];
    for(let i=lo;i<=hi;i++){
        const offset=HEADER+i*PAGE;
        const b=await read(layerOf(key),offset,offset+PAGE);
        pieces.push(unpackPage(new Uint8Array(await b.arrayBuffer()),key,i,Math.min(WIDTH,size-i*WIDTH)));
    }
    return {start,count:n,last,digits:observe(pieces.join('').slice(first%WIDTH,first%WIDTH+end-first))};
}

// Logiklabb's real ADD/SUB programs accumulate base-1000 lanes. The host
// supplies the small series terms, handles decimal carry and checks bounds.
export function decimalProof(key){
    const N=340,base=1000n,scale=10n**1004n;
    const model=createModel({clouds:2,pointsPerCloud:N,phaseBits:12});
    const add={operation:'ADD',source:0,target:1};
    const sub={operation:'SUB',source:0,target:1};
    const get=i=>model.phaseSymbols[i]+4096*model.rateSymbols[i];
    const set=(i,v)=>editSymbol(model,i,v&4095,v>>12);
    let operations=0;
    for(let i=0;i<2*N;i++)set(i,0);
    function transfer(v,steps){
        if(v!==null){
            const text=v.toString();
            for(let i=0;i<N;i++){
                const end=text.length-i*3;
                set(i,end>0?Number(text.slice(Math.max(0,end-3),end)):0);
            }
        }else for(let i=0;i<N;i++)set(i,get(N+i));
        runProgram(model,steps);
        operations+=steps.length;
        let carry=0;
        for(let i=N;i<2*N;i++){
            const sum=get(i);
            const signed=(sum>8191?sum-16384:sum)+carry;
            carry=Math.floor(signed/1000);
            set(i,signed-1000*carry);
        }
        check(carry===0,'Överflöde i decimalregistret.');
    }
    const value=()=>{
        let n=0n;
        for(let i=2*N-1;i>=N;i--)n=n*base+BigInt(get(i));
        return n;
    };
    set(N,1);
    for(let i=0;i<2048;i++)transfer(null,[add,add]);
    const capacity=value();
    check(capacity===END,'Fel vid tredubbling.');
    for(let i=N;i<2*N;i++)set(i,0);
    // Each floor costs <1 unit. A discarded alternating tail costs <1
    // unit, and the factorial tail <2. Include the two Machin factors.
    let bound=0n;
    if(key==='e'){
        for(let j=1n,f=1n;f<=scale;f*=j++){
            transfer(scale/f,[add]);bound++;
        }
        bound+=2n;
    }else{
        for(const [d,m,s] of [[5n,16n,1],[239n,4n,-1]]){
            let pow=d,sign=s;
            for(let k=1n;pow*k<=scale;k+=2n){
                transfer((scale/(pow*k))*m,[sign===1?add:sub]);
                bound+=m;pow*=d*d;sign=-sign;
            }
            bound+=m;
        }
    }
    const sum=value(),den=10n**27n;
    const high=(sum+bound)/den,low=(sum-bound)/den;
    check(high===low&&low/10n<END&&low>=END,'Decimalgränsen kunde inte verifieras.');
    return {capacity:observe(capacity.toString()),digits:observe(low.toString()).slice(1),operations};
}

// The absolute address is always BigInt. Only an offset in the visible
// window is converted to Number. The first sun is at noon, then clockwise.
export function drawRings(canvas,records,key,selected=0,size=96){
    const c=canvas.getContext('2d'),tau=2*Math.PI;
    const cx=490,cy=370;
    const names=['pi','e'],stars=[];
    const field=c.createRadialGradient(cx,cy,20,cx,cy,507);
    field.addColorStop(0,'#1c3038');field.addColorStop(.59,'#111b24');field.addColorStop(1,'#080c12');
    c.fillStyle=field;c.fillRect(0,0,980,740);
    function disk(x,y,r,fill,line,width=1){
        c.beginPath();c.arc(x,y,r,0,tau);
        if(fill){c.fillStyle=fill;c.fill();}
        if(line){c.lineWidth=width;c.strokeStyle=line;c.stroke();}
    }
    function text(x,y,value,font,color){
        c.font=font;c.fillStyle=color;c.textAlign='center';c.textBaseline='middle';
        c.fillText(value,x,y);
    }
    for(let i=0;i<960;i++){
        const x=(i*717.13+i*i*0.431)%980,y=(i*331.12+i*i*0.711)%740;
        c.fillStyle=i%13?'#8fabc944':'#ffe4a38c';c.fillRect(x,y,i%13?1.5:2,1.5);
    }
    for(const [j,id] of names.entries()){
        const col=j?'#ace0dc':'#ffe09b',r=j?204:310;
        const row=records[id];
        disk(cx,cy,r,null,col+'5a',1.8);
        text(72,52+j*51,symbol(id),'italic 42px Georgia',col);
        for(let i=0;i<size;i++){
            const angle=tau*i/size-Math.PI/2;
            const x=cx+Math.cos(angle)*r,y=cy+Math.sin(angle)*r;
            const value=row.digits?.[i],focus=selected===i&&key===id;
            const radius=Math.min(9,340/size);
            stars.push({x,y,key:id,index:i,position:row.start+BigInt(i),digit:value});
            if(value!==undefined){
                const shine=c.createRadialGradient(x,y,0,x,y,3.8*radius);
                shine.addColorStop(0,col);shine.addColorStop(.38,col+'84');shine.addColorStop(1,col+'00');
                disk(x,y,3.8*radius,shine);
                disk(x,y,radius,'#fffdf3');
            }else disk(x,y,radius,null,'#84909b',1.7);
            if(focus)disk(x,y,radius+6,null,col,2.5);
            if(size<=48||i%4===0){
                const n=r+(j?-29:30);
                text(cx+Math.cos(angle)*n,cy+Math.sin(angle)*n,value??'·',
                    (size<=24?'bold 25px':'20px')+' Consolas',value===undefined?'#73808b':col);
            }
        }
    }
    const address=records[key].start+BigInt(selected),v=records[key].digits?.[selected];
    const short=address===END?'3²⁰⁴⁸':address===TARGET?'57 × 10⁴²':address.toString().length>15?
        address.toString().slice(0,4)+'…'+address.toString().slice(-5):fmt(address);
    text(cx,cy-81,symbol(key),'italic 49px Georgia',key==='pi'?'#ffe09b':'#ace0dc');
    text(cx,cy+7,v??'—','bold 94px Georgia','#fff8e4');
    text(cx,cy+92,'# '+short,'24px Consolas','#d6dfe5');
    return stars;
}

let serialWorker=null;
function streamTools(element,key,goal){
    const area=document.createElement('details'),label=document.createElement('summary');
    label.textContent='Räkna från början · reversibelt';
    const info=document.createElement('p'),value=document.createElement('code');
    const target=document.createElement('code');
    target.textContent='Mål · '+symbol(key)+' · '+goal.toString();
    area.append(label,target,info,value);
    element.append(area);
    let worker=null,count=0,pending=false,running=false,remaining=0;
    const buttons=[];
    const control=(name,action)=>{
        const btn=document.createElement('button');
        btn.type='button';btn.textContent=name;btn.onclick=action;
        buttons.push(btn);area.append(btn);return btn;
    };
    const back=control('‹ 96',()=>step(-96));
    const next=control('96 ›',()=>step(96));
    const play=control('Kör',()=>{
        running=!running;
        if(running){remaining=96*10;if(!pending)step(96);}
        sync();
    });
    function sync(){
        back.disabled=pending||running||!count;
        next.disabled=pending||running||BigInt(count)>=goal;
        play.textContent=running?'Pausa':'Kör 10 sidor';
        play.disabled=!running&&BigInt(count)>=goal;
    }
    function step(by){
        if(pending)return;
        if(!worker){
            worker=new Worker(new URL('./RelationCloudDecimalStream.js',import.meta.url),{type:'module'});
            serialWorker=worker;
            worker.onerror=()=>{info.textContent='Beräkningen avbröts.';buttons.forEach(b=>b.disabled=true);};
            worker.onmessage=({data})=>{
                if(serialWorker!==worker)return;
                if(data.error){
                    info.textContent=data.error;
                    buttons.forEach(b=>b.disabled=true);
                    return;
                }
                count=data.count;
                pending=false;
                const end=BigInt(count)===goal;
                info.textContent=fmt(count)+' decimaler klara · '+fmt(data.operations)+' ADD/SUB · '+
                    (end?'Målsiffra '+data.digits.at(-1):'Målet är inte nått.');
                value.textContent=count?'Plats '+fmt(count-data.digits.length+1)+'–'+fmt(count)+' · '+observe(data.digits):'';
                if(end||remaining<=0)running=false;
                sync();
                if(running)step(96);
            };
        }
        const left=goal-BigInt(count);
        if(by>0&&left<BigInt(by))by=Number(left);
        if(by>0)remaining-=by;
        pending=true;
        sync();
        worker.postMessage({key,by});
    }
    info.textContent='0 decimaler beräknade i den här körningen. Varje steg sparar information för återgång.';
    sync();
}

let calculation=null;
export function stopDecimalCalculation(){
    serialWorker?.terminate();
    serialWorker=null;
    calculation?.terminate();
    calculation=null;
}
function compareTools(element,key,isCurrent){
    const button=document.createElement('button'),status=document.createElement('p');
    element.append(button,status);
    button.type='button';
    button.textContent='Jämför vid decimal 100 000';
    button.onclick=()=>{
        if(calculation||!isCurrent())return;
        const worker=new Worker(new URL('./RelationCloudDecimalCompute.js',import.meta.url),{type:'module'});
        calculation=worker;button.disabled=true;
        const finish=text=>{
            if(calculation!==worker)return;
            worker.terminate();calculation=null;button.disabled=false;
            if(isCurrent())status.textContent=text;
        };
        status.textContent='Kör samma serie med två metoder …';
        worker.onerror=()=>finish('Kunde inte köra jämförelsen.');
        worker.onmessage=async({data})=>{
            try{
                if(data.error)throw Error(data.error);
                const page=await decimalWindow(key,String(data.start));
                check(page.digits===data.digits,'Fil och beräkning gav olika siffror.');
                finish(symbol(key)+' · 96 av 96 lika · median av 5 beräkningar · Logiklabb '+
                    data.geometric.toFixed(2)+' ms · BigInt '+data.ordinary.toFixed(2)+' ms. Samma serie och precision. Filkontrollen är separat.');
            }catch(error){finish(error.message);}
        };
        worker.postMessage({key,compare:true});
    };
}

function computeTools(element,rows,selectedKey,render,isCurrent){
    const button=document.createElement('button'),cancel=document.createElement('button');
    const status=document.createElement('p'),number=document.createElement('code');
    element.append(button,cancel,status,number);
    button.type=cancel.type='button';
    button.textContent='Beräkna 96 siffror i vald ring';
    cancel.textContent='Avbryt';
    cancel.hidden=true;
    const finish=message=>{
        calculation?.terminate();
        calculation=null;
        status.textContent=message;
        cancel.hidden=true;
        button.disabled=false;
    };
    cancel.onclick=()=>finish('Avbruten.');
    button.onclick=()=>{
        if(calculation||!isCurrent())return;
        const key=selectedKey(),row=rows[key];
        try{
            checkRange(row.start);
            const started=performance.now();
            const worker=new Worker(new URL('./RelationCloudDecimalCompute.js',import.meta.url),{type:'module'});
            calculation=worker;
            cancel.hidden=false;
            button.disabled=true;
            const label=symbol(key)+' · från '+fmt(row.start);
            status.textContent=label+' · räknar …';
            number.textContent='';
            worker.onerror=()=>{if(calculation===worker)finish('Kunde inte slutföra beräkningen.');};
            worker.onmessage=({data})=>{
                if(calculation!==worker)return;
                if(!isCurrent()){stopDecimalCalculation();return;}
                if(data.terms){
                    status.textContent=label+' · '+fmt(data.terms)+' termer …';
                    return;
                }
                try{
                    if(data.error)throw Error(data.error);
                    check(/^[0-9]{96}$/.test(data.digits),'Ogiltigt siffersvar.');
                    check(!row.digits||data.digits.startsWith(row.digits),'Serien avviker från registret.');
                    row.digits=observe(data.digits);
                    render();
                    number.textContent=symbol(key)+' · '+row.digits;
                    finish(label+' · '+fmt(data.adds)+' ADD · '+fmt(data.subs)+' SUB · '+
                        ((performance.now()-started)/1000).toFixed(2)+' s · återläst från XYZ.');
                }catch(error){finish(error.message);}
            };
            worker.postMessage({key,start:Number(row.start)});
        }catch(error){finish(error.message);}
    };
    const info=document.createElement('small');
    try{
        checkRange(rows.pi.start);
        info.textContent='Ny beräkning från början med Logiklabb och BigInt. Höga positioner kan ta flera minuter och kräva mer än 1 GiB arbetsminne. Resultatet gäller denna vy.';
    }catch(error){
        button.disabled=true;
        info.textContent='För den här adressen kan du räkna stegvis från början. '+error.message;
    }
    element.append(info);
}

async function starMap(element,primary,key,isCurrent,navigate){
    const other=key==='pi'?'e':'pi';
    const rows={[key]:primary,[other]:await decimalWindow(other,primary.start.toString())};
    if(!isCurrent())return;
    const canvas=document.createElement('canvas'),readout=document.createElement('div');
    canvas.width=980;canvas.height=740;canvas.tabIndex=0;
    canvas.setAttribute('aria-label','Decimaler medurs. Piltangenter byter sol och ring. Rulla för att zooma.');
    readout.className='decimal-pick';
    const tools=document.createElement('div');
    element.append(tools,canvas,readout);
    let active=key,selected=0,size=96,stars=[];
    function render(){
        stars=drawRings(canvas,rows,active,selected,size);
        const row=rows[active],position=row.start+BigInt(selected);
        const result=row.digits?.[selected]??'ej beräknad';
        const {page,slot}=locateDecimal(position);
        readout.replaceChildren();
        const text=document.createElement(position.toString().length>18?'details':'span');
        if(text.tagName==='DETAILS'){
            const headline=document.createElement('summary');
            headline.textContent=symbol(active)+' · '+(position===END?'3²⁰⁴⁸':position.toString().length+' siffror i adressen')+' · '+result;
            text.append(headline,position.toString());
        }else text.textContent=symbol(active)+' · decimal '+fmt(position)+' · '+result;
        readout.append(text);
        const info=document.createElement('small');
        info.textContent='Plats '+slot+' av 977 · adress återställd med ADD/SUB';
        const cycle=cycleAddress(position);
        const details=document.createElement('details'),headline=document.createElement('summary');
        headline.textContent='Varv '+(cycle.turn.toString().length>12?'…':fmt(cycle.turn))+
            ' · steg '+fmt(cycle.phase)+' · exakt återgång';
        details.append(headline,'Varv '+cycle.turn.toString()+' × 12 288 + '+cycle.phase+' = '+cycle.position);
        readout.append(document.createElement('br'),info,details);
        previous.disabled=position<=PERIOD;
        if(position===TARGET)text.querySelector('summary').textContent=symbol(active)+' · 57 septiljoner · '+result;
        readout.title='Sida '+(page+1n).toString();
    }
    const control=(name,fn)=>{
        const btn=document.createElement('button');
        btn.type='button';btn.textContent=name;btn.onclick=fn;tools.append(btn);
    };
    function zoom(closer){
        size=closer?Math.max(12,size/2):Math.min(96,size*2);
        selected=Math.min(selected,size-1);render();
    }
    control('π',()=>{active='pi';render();});
    control('e',()=>{active='e';render();});
    control('−',()=>zoom(false));control('+',()=>zoom(true));
    control('Förstora',event=>{
        const wide=element.classList.toggle('decimal-wide');
        event.target.textContent=wide?'Minska':'Förstora';
    });
    const move=delta=>{
        const position=rows[active].start+BigInt(selected);
        if(position+delta>0n&&String(position+delta).length<=1024)navigate('@'+active+' '+String(position+delta));
    };
    control('‹ Varv',()=>move(-PERIOD));
    const previous=tools.lastChild;
    control('Varv ›',()=>move(PERIOD));
    canvas.addEventListener('wheel',event=>{event.preventDefault();zoom(event.deltaY<0);},{passive:false});
    canvas.addEventListener('keydown',event=>{
        if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key))return;
        event.preventDefault();event.stopPropagation();
        if(event.key==='ArrowLeft')selected=(selected+size-1)%size;
        if(event.key==='ArrowRight')selected=(selected+1)%size;
        if(event.key==='ArrowUp')active='pi';
        if(event.key==='ArrowDown')active='e';
        render();
    });
    canvas.onclick=event=>{
        const rect=canvas.getBoundingClientRect();
        const x=(event.clientX-rect.left)*980/rect.width,y=(event.clientY-rect.top)*740/rect.height;
        let best=29;
        for(const s of stars){
            const dist=Math.hypot(s.x-x,s.y-y);
            if(dist<best){best=dist;selected=s.index;active=s.key;}
        }
        render();
    };
    render();
    return ()=>computeTools(element,rows,()=>active,render,isCurrent);
}

export async function showDecimals(output,key,arg,navigate,isCurrent,dismiss){
    stopDecimalCalculation();
    const t=performance.now(),letter=symbol(key),query='@'+key;
    const proof=arg==='prov';
    const result=await decimalWindow(key,proof?'1':arg);
    if(!isCurrent())return;
    const {count,start,last,digits}=result;
    const content=document.createElement('section');
    content.className='decimal-view';
    const row=(tag,text)=>{
        const child=document.createElement(tag);
        child.textContent=text;
        content.append(child);
        return child;
    };
    const nav=document.createElement('div');
    const go=(title,command)=>{
        if(String(command).length>1024)return;
        const button=document.createElement('button');
        button.type='button';button.textContent=title;
        button.onclick=()=>navigate(query+' '+command);
        nav.append(button);
    };
    const title=proof?letter+' · beräkningsprov':digits?
        letter+' · decimal '+fmt(start)+'–'+fmt(last):letter+' · adress utanför lagret';
    const close=row('button','×');
    close.className='dismiss';
    close.setAttribute('aria-label','Stäng decimalregistret');
    close.type='button';close.onclick=dismiss;
    row('strong',title);
    let compute;
    if(!proof){
        compute=await starMap(content,result,key,isCurrent,navigate);
        if(!isCurrent())return;
        row('small','π ytterst · e innerst · medurs från toppen. Tom ring = siffra saknas.');
    }
    if(proof){
        const p=decimalProof(key);
        check(p.digits.startsWith(digits),'Serien avviker från registret.');
        row('p','Logiklabb · '+fmt(p.operations)+' ADD/SUB-steg. Värddatorn beräknar serietermer och hanterar minnessiffror.');
        row('code',(key==='pi'?'3,':'2,')+p.digits);
        row('p','977 verifierade decimaler. Hela talet med 976 decimaler ryms i en post med 2 048 tritar. För nästa decimal krävs mer plats.');
        const expandable=document.createElement('details');
        const summary=document.createElement('summary');
        summary.textContent='Exakt värde av 3²⁰⁴⁸ · 978 siffror';
        const number=document.createElement('code');
        number.textContent=p.capacity;
        expandable.append(summary,number);
        content.append(expandable);
    }else if(digits){
        row('code',(start===1n?(key==='pi'?'3,':'2,'):'')+digits+'…');
        if(result.sample)row('small','Separat kontrollprov · 96 decimaler fram till plats 57 000 000.');
        row('small','Återläst från två XYZ-bilder · '+(performance.now()-t).toFixed(1)+' ms');
    }else{
        const prefix=await decimalWindow(key,'1');
        row('code','Från början · '+(key==='pi'?'3,':'2,')+prefix.digits.slice(0,40)+'…');
        row('strong',letter+' · vald decimal saknas i atlasfilen');
        const more=row('details','');
        const summary=document.createElement('summary');
        summary.textContent=start===END?'Position 3²⁰⁴⁸ · visa adress':start.toString().length>48?'Position med '+start.toString().length+' siffror':start.toString();
        const code=document.createElement('code');
        code.textContent=start.toString();
        more.append(summary,code);
        more.open=true;
        row('p','Siffran på plats n är ⌊'+letter+' × 10ⁿ⌋ mod 10. Adressen är exakt. Atlasfilen saknar siffran på den här platsen.');
    }
    row('p','Senast beräknad i atlasen · '+fmt(count)+'. '+letter+' har ingen sista decimal.');
    content.append(nav);
    if(start>1n||proof)go('Första','1');
    if(start>1n)go('‹ Föregående',start>96n?start-96n:1n);
    if(!proof&&String(start+191n).length<=1024)go('Nästa ›',start+96n);
    if(last!==count)go('Senaste','sista');
    if(!proof)go('Räkneprov','prov');
    if(key==='pi'&&!result.sample)go('Prov vid 57 miljoner','56999905');
    if(start!==TARGET)go('57 septiljoner','57 septiljoner');
    if(start!==END)go('3²⁰⁴⁸','3^2048');
    row('small','Skriv '+query+' följt av en position, t.ex. '+query+' 2048.');
    if(!proof)streamTools(content,key,start);
    compute?.();
    if(!proof)compareTools(content,key,isCurrent);
    if(isCurrent()){
        output.hidden=false;
        output.replaceChildren(content);
        output.scrollTop=0;
    }
    return title;
}
