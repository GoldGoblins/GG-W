import {gates} from './RelationCloudGateData.js';
import {weights} from './RelationCloudWeightPages.js';
import {checkPage,pageReader,drawLattice} from './RelationCloudTritMemory.js';

// The directory addresses all stored tensor bytes. Network access is separate
// from this display. Only sampled XYZ pages ship with the program.
export function locateBlock(model,shard,block){
    const row=weights[model]?.rows?.[shard-1];
    if(!row||!Number.isInteger(shard))throw RangeError('Okänd modelldel.');
    const [total,begin]=row;
    if(!Number.isSafeInteger(block)||block<0||block>=Math.ceil((total-begin)/400))
        throw RangeError('Block utanför modelldelen.');
    const offset=begin+400*block;
    return {offset,length:Math.min(400,total-offset)};
}
export function unpackWeightPage(encoded,shard){
    checkPage(shard,encoded);
    const read=pageReader(shard,encoded);
    let count=0,x=0n;
    for(let i=5;i>=0;i--)count=count*3+read(i);
    if(!count||count>400)throw Error('Fel antal viktbyte.');
    for(let i=2031;i>=6;i--)x=3n*x+BigInt(read(i));
    const data=new Uint8Array(count);
    for(let i=0;i<count;i++){data[i]=Number(x&255n);x>>=8n;}
    if(x)throw Error('Vikten ryms inte i posten.');
    return data;
}
// A reversible accumulator on a signed register. Keep the input and the
// immutable weight page for the inverse. The fitted weights themselves
// are approximate and the inverse cannot recover discarded precision.
export function runProjection(row,shard,input,accumulator,direction){
    if(!(input instanceof Int8Array)||input.length!==2032||!Number.isSafeInteger(accumulator)||
        Math.abs(accumulator)>Number.MAX_SAFE_INTEGER-2032||![1,-1].includes(direction))
        throw RangeError('Felaktigt inregister.');
    const read=pageReader(shard,row[6]);
    for(let i=0;i<2032;i++){
        if(Math.abs(input[i])>1)throw Error('Indata måste vara ternär.');
        accumulator+=direction*(read(i)-1)*input[i];
    }
    return accumulator;
}
export function showWeights(arg,turn){
    const match=/^(qwen|deepseek)(?:\s+(\d+)(?:\s+(exakt|\d+))?)?$/i.exec(arg.trim());
    if(!match){
        turn.reply(Object.entries(weights).map(([m,{rows}])=>m+' · '+rows.length+' delar · '+
            (rows.reduce((n,r)=>n+r[0],0)/2**30).toFixed(2)+' GiB').join('\n')+
            '\n/vikter qwen 1 · ternärt prov\n/vikter deepseek 1 exakt · 400 ursprungliga byte\n'+
            '/vikter qwen 1 800 · adress till fjärrblock\nLokalt finns två provposter per del.','VIKTKARTA');
        return;
    }
    const model=match[1].toLowerCase(),shard=Number(match[2]??1),mode=match[3]?.toLowerCase();
    const rows=weights[model].rows;
    if(shard<1||shard>rows.length)throw Error('Välj en del i intervallet 1–'+rows.length+'.');
    const [total,begin,start,name,dtype,original,fit,scale,err]=rows[shard-1];
    const title=model.toUpperCase()+' · '+shard+'/'+rows.length;
    if(mode&&mode!=='exakt'){
        const {offset,length}=locateBlock(model,shard,Number(mode));
        turn.reply('Adress i källfilen · byte '+offset+'–'+(offset+length-1)+'\n'+
            'Fjärrblock · läses separat med verktyget weight_pages.',title);
        return;
    }
    const exact=mode==='exakt',packed=exact?original:fit;
    let summary;
    if(exact){
        const bytes=unpackWeightPage(original,shard);
        const first=Array.from(bytes.subarray(0,8),u=>u.toString(16).padStart(2,'0')).join(' ');
        summary=bytes.length+' återlästa byte · prov börjar vid '+(begin+start)+'\n'+first+' …';
    }else{
        checkPage(shard,fit);
        const input=Int8Array.from({length:2032},(_,i)=>(i%3)-1);
        const value=runProjection(rows[shard-1],shard,input,0,1);
        const back=runProjection(rows[shard-1],shard,input,value,-1);
        summary='Provregister · 0 → '+value+' → '+back+'\n2 032 vikter i lagrade enheter · skala '+scale+'\nRelativt L2-fel '+(err*100).toFixed(2)+' %';
    }
    turn.reply(name+' · '+dtype+'\n'+summary+'\nDra för att vrida · '+Math.ceil((total-begin)/400).toLocaleString('sv-SE')+' fjärrblock',title);
    drawLattice(turn,pageReader(shard,packed),shard);
}

// Stream one local weight page at a time. The signed sums are integers.
// Applying the same kernel with direction -1 exactly restores the registers.
// Scales are applied only for reading scores, outside the reversible update.
export function applyGate(gate,input,out,direction){
    if(!(input instanceof Int8Array)||input.length!==gate.width||
        !(out instanceof Int32Array)||out.length!==gate.height||out.buffer===input.buffer||
        ![1,-1].includes(direction)||!input.every(x=>Math.abs(x)<=1)||
        !out.every(x=>Math.abs(x)<=2147483647-gate.width))
        throw RangeError('Felaktigt gate-register.');
    let row=0,col=0,sum=0;
    for(let page=0;page<gate.pages.length;page++){
        const read=pageReader(page,gate.pages[page]);
        for(let i=0;i<2032&&row<gate.height;i++){
            sum+=input[col++]*(read(i)-1);
            if(col===gate.width){
                out[row++]+=direction*sum;
                sum=0;col=0;
            }
        }
    }
    if(row!==gate.height)throw Error('Ofullständig matris.');
}
// Process the file a line at a time. A line holds at most 262144 weights.
// Keep only the best row, one display page and error sums between chunks.
export async function inspectMatrix(blob){
    const reader=blob.stream().getReader(),decoder=new TextDecoder('utf-8',{fatal:true});
    let head=null,buffer='',rows=0,energy=0,error=0,preview=null,top=-1,best=-Infinity;
    function parse(line){
        if(!line||line.length>180000)throw Error('Fel radstorlek i tritfilen.');
        const part=JSON.parse(line),{width:w,height:h,first}=part;
        if(!Number.isSafeInteger(w)||w<1||w>32768||!Number.isSafeInteger(h)||h<1||
            !Number.isSafeInteger(first)||first<0||!Number.isSafeInteger(first+h))
            throw Error('Ogiltiga dimensioner.');
        if(!head){
            if(part.format!=='gg.xyz.rows.1'||!['qwen','deepseek'].includes(part.model)||
                typeof part.name!=='string'||!/^[A-Za-z0-9_.]{1,192}$/.test(part.name))
                throw Error('Välj en tritfil från Logiklabb.');
            head=part;return;
        }
        if(first!==head.first+rows||w!==head.width||rows+h>head.height||w*h>262144||h>1024||
            !Array.isArray(part.pages)||part.pages.length!==Math.ceil(w*h/2032)||
            !Array.isArray(part.scales)||part.scales.length!==h||!part.scales.every(x=>Number.isFinite(x)&&x>=0&&x<1e40)||
            !Number.isFinite(part.error)||!Number.isFinite(part.energy)||part.error<0||part.energy<0)
            throw Error('Felaktigt radblock.');
        part.pages.forEach((s,i)=>checkPage(i,s));
        preview??=part.pages[0];
        const input=Int8Array.from({length:w},(_,i)=>(i%3)-1),out=new Int32Array(h);
        applyGate(part,input,out,1);
        for(let i=0;i<h;i++){
            const score=out[i]*part.scales[i];
            if(score>best){best=score;top=first+i;}
        }
        applyGate(part,input,out,-1);
        if(out.some(v=>v!==0))throw Error('Registerfel.');
        error+=part.error;energy+=part.energy;rows+=h;
    }
    try{
        for(;;){
            const result=await reader.read();
            if(result.done)break;
            buffer+=decoder.decode(result.value,{stream:true});
            let cut;
            while((cut=buffer.indexOf('\n'))>=0){
                parse(buffer.slice(0,cut));buffer=buffer.slice(cut+1);
                await new Promise(resolve=>setTimeout(resolve,0));
            }
            if(buffer.length>180000)throw Error('För lång rad.');
        }
        if(buffer+decoder.decode()||!head||rows!==head.height)throw Error('Ofullständig tritfil.');
        return {name:head.name,rows,width:head.width,top,preview,relative:energy?Math.sqrt(error/energy):0};
    }finally{await reader.cancel();reader.releaseLock();}
}
function chooseMatrix(turn){
    const field=document.createElement('input');
    field.type='file';field.accept='.ggxyz';
    field.onchange=async()=>{
        const file=field.files[0];if(!file)return;
        turn.reply('Läser radblock …','TRITFIL');
        try{
            const r=await inspectMatrix(file);
            turn.reply(r.name+'\n'+r.rows+' × '+r.width+' · provsignal · topprad '+r.top+
                '\nRegister återställt · viktfel enligt filen '+(100*r.relative).toFixed(1)+' %','TRITFIL');
            drawLattice(turn,pageReader(0,r.preview),0);
        }catch(e){turn.reply(e.message,'FEL');}
    };
    turn.reply('Välj en .ggxyz-fil med ternära vikter.','TRITFIL');
    turn.attach(field);
    field.click();
}
export function runGate(arg,turn){
    if(arg.trim().toLowerCase()==='fil')return chooseMatrix(turn);
    const match=/^(qwen|deepseek)(?:\s+(\d+))?$/i.exec(arg.trim());
    if(!match)throw Error('Skriv /matris qwen, /matris deepseek eller /matris fil.');
    const model=match[1].toLowerCase(),gate=gates[model],page=Number(match[2]??0);
    if(page>=gate.pages.length)throw Error('Sidan ska vara 0–'+(gate.pages.length-1)+'.');
    const input=Int8Array.from({length:gate.width},(_,i)=>(i%3)-1);
    const out=new Int32Array(gate.height),t=performance.now();
    applyGate(gate,input,out,1);
    let top=0;
    for(let i=1;i<gate.height;i++)if(out[i]*gate.scales[i]>out[top]*gate.scales[top])top=i;
    const value=out[top];
    applyGate(gate,input,out,-1);
    const elapsed=performance.now()-t;
    if(out.some(v=>v!==0))throw Error('Registerfel.');
    const s=gate.stats;
    turn.reply(gate.name+'\n'+gate.height+' × '+gate.width+' · '+gate.pages.length+' sidor · 512 byte per sida\n'+
        'Ternär provsignal · rad '+top+' · 0 → '+value+' → 0 · '+elapsed.toFixed(1)+' ms\n'+
        'Samma topprad som BF16 i '+s.top+'/'+s.count+' vektorprov · relativt projektionsfel '+(100*s.projectionError).toFixed(1)+' %',
        model.toUpperCase()+' · MATRIS · SIDA '+page);
    drawLattice(turn,pageReader(page,gate.pages[page]),page);
}
