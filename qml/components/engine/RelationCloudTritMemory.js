import {trainCount,tritPages} from './RelationCloudTutorData.js';

// Each page is its own 16 × 16 × 8 XYZ lattice, with four lanes per byte.
// Only immutable packed weights and observations survive between requests.
export function position(i,page){
    let x=i&15,y=i>>4&15,z=i>>8;
    x=(x+3*y+page)&15;y=(y+5*z+x)&15;z=(z+x+3*y+page)&7;
    return x+16*y+256*z;
}
export function logical(at,page){
    let x=at&15,y=at>>4&15,z=at>>8;
    z=(z-x-3*y-page)&7;y=(y-5*z-x)&15;x=(x-3*y-page)&15;
    return x+16*y+256*z;
}
export function pageReader(page,source=tritPages[page]){
    if(!Number.isInteger(page)||page<0||typeof source!=='string')throw RangeError('Ogiltig XYZ-sida.');
    const bytes=atob(source);
    if(bytes.length!==512)throw RangeError('Fel sidstorlek.');
    return i=>{
        const at=position(i,page);
        return (bytes.charCodeAt(at>>2)>>((at&3)*2))&3;
    };
}
export function checkPage(page,source){
    const read=pageReader(page,source),checks=new Uint16Array(16);
    for(let i=0;i<2048;i++){
        const d=read(i);
        if(d>2)throw Error('Ogiltig trit.');
        checks[i&15]+=d;
    }
    if(!checks.every(v=>v%3===0))throw Error('Kontrolltritarna stämmer inte.');
}
if(tritPages.length!==1+Math.ceil(trainCount/52))throw Error('Fel antal XYZ-sidor.');
for(let page=0;page<tritPages.length;page++)checkPage(page);
export const tritBytes=512*tritPages.length;
function number(read,i,len){
    let n=0;
    while(len)n=n*3+read(i+ --len);
    return n;
}
export function teacherRow(i,read=null){
    if(!Number.isInteger(i)||i<0||i>=trainCount)throw RangeError('Ogiltig övning.');
    const page=1+Math.floor(i/52),k=i%52*39;
    read??=pageReader(page);
    const tag=number(read,k,3);
    return {op:Math.floor(tag/3),mask:1+tag%3,a:number(read,k+3,11),
        b:number(read,k+14,11),y:number(read,k+25,14)-65535};
}
export function eachTeacher(fn){
    for(let p=1;p<tritPages.length;p++){
        const read=pageReader(p);
        for(let i=(p-1)*52;i<Math.min(p*52,trainCount);i++)fn(teacherRow(i,read),i);
    }
}
function findTeacher(op,a,b){
    if((op===0||op===2)&&a>b)[a,b]=[b,a];
    let lo=0,hi=trainCount;
    while(lo<hi){
        const i=(lo+hi)>>1,row=teacherRow(i),cmp=row.op-op||row.a-a||row.b-b;
        if(!cmp)return {row,i};
        if(cmp<0)lo=i+1;else hi=i;
    }
    return null;
}
// A sparse associative layer. One joint digit/operation/carry unit fires per
// position. Its three trinary outputs and presence bit live in the first
// page. Add or subtract the output in a separate three-trit accumulator.
// The address (input) remains available for reversing the register update.
export function applyCell(read,cell,register,direction){
    if(!Number.isInteger(cell)||cell<0||cell>=400||![1,-1].includes(direction))throw RangeError('Ogiltig cell.');
    const k=4*cell;
    if(read(k)!==2)return false;
    for(let i=0;i<3;i++)register[i]=(register[i]+direction*(read(k+i+1)-1)+3)%3;
    return true;
}
export function predictDigits(a,op,b){
    if((op!==0&&op!==1)||!Number.isSafeInteger(a)||!Number.isSafeInteger(b)||a<0||b<0)return null;
    const neg=op===1&&b>a;
    if(neg)[a,b]=[b,a];
    const read=pageReader(0),reg=new Uint8Array(3);
    let factor=1,answer=0,carry=0;
    do{
        const cell=((op*2+carry)*10+a%10)*10+b%10;
        if(!applyCell(read,cell,reg,1))return null;
        const out=(reg[0]+1)%3+3*((reg[1]+1)%3)+9*((reg[2]+1)%3);
        applyCell(read,cell,reg,-1);
        answer+=(out%10)*factor;factor*=10;carry=Math.floor(out/10);
        a=Math.floor(a/10);b=Math.floor(b/10);
    }while(a||b);
    return (neg?-1:1)*(answer+factor*carry);
}
export function tritAnswer(prompt){
    const m=/^(?:vad (?:blir|är) |beräkna |räkna ut |räkna )?(\d{1,7})\s*([+*/×÷-])\s*(\d{1,7})\s*[?=]?$/i.exec(prompt.trim());
    if(!m)return null;
    const a=+m[1],b=+m[3],op='+-*/'.indexOf(({'×':'*','÷':'/'})[m[2]]??m[2]);
    const exact=findTeacher(op,a,b);
    if(exact){
        const {mask,y}=exact.row;
        const source=['','DeepSeek R1','Qwen3-235B','Qwen3 + DeepSeek'][mask];
        return {answer:String(y),source:'Snabbsvar · XYZ · '+source,group:'arithmetic',page:1+Math.floor(exact.i/52)};
    }
    const y=predictDigits(a,op,b);
    return y===null?null:{answer:String(y),source:'Snabbsvar · tritnät',group:'arithmetic',page:0};
}

export function showTrits(arg,turn){
    const hit=arg?tritAnswer(arg):null;
    const page=hit?.page??(arg?Number(arg):0);
    if(!Number.isInteger(page)||page<0||page>=tritPages.length)
        throw Error('Välj sida 0–'+(tritPages.length-1)+' eller skriv ett räkneexempel.');
    const read=pageReader(page);
    const first=(page-1)*52;
    const row=page?teacherRow(first):null;
    const hint=row?'Övningar '+(first+1)+'–'+Math.min(first+52,trainCount)+' · '+row.a+'+-*/'[row.op]+row.b+' = '+row.y:
        'Viktlager · '+Array.from({length:400},(_,i)=>read(i*4)===2?1:0).reduce((a,b)=>a+b)+'/400 aktiva celler';
    turn.reply((hit?arg+' = '+hit.answer+' · '+hit.source+'\n':'')+
        trainCount.toLocaleString('sv-SE')+' räkneexempel · '+tritPages.length+' × 512 byte\n'+hint+
        '\nDra för att vrida · −1 rosa · 0 grå · +1 grön','XYZ · SIDA '+page);
    drawLattice(turn,read,page);
}
export function drawLattice(turn,read,page){
    const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');
    canvas.width=600;canvas.height=302;
    canvas.style.cssText='width:100%;display:block;touch-action:none;cursor:grab';
    canvas.setAttribute('aria-label','XYZ-sida '+page+' med 2 048 tritar');
    const points=[];
    for(let i=0;i<2048;i++){
        const j=position(i,page);
        points.push({x:(j&15)-7.5,y:(j>>4&15)-7.5,z:(j>>8)-3.5,d:read(i)});
    }
    let yaw=.56,tilt=.42;
    function draw(){
        ctx.clearRect(0,0,600,302);
        for(const p of points){
            p.u=p.x*Math.cos(yaw)-p.y*Math.sin(yaw);
            const q=p.y*Math.cos(yaw)+p.x*Math.sin(yaw);
            p.v=q*Math.sin(tilt)-p.z*Math.cos(tilt);
            p.depth=q*Math.cos(tilt)+p.z*Math.sin(tilt);
        }
        points.sort((a,b)=>a.depth-b.depth);
        for(const p of points){
            const r=2.2+.08*p.depth;
            ctx.fillStyle=['#fb9bc3','#9eabc955','#9bea98'][p.d];
            ctx.fillRect(300+19*p.u-r,151+13*p.v-r,2*r,2*r);
        }
    }
    canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);e.stopPropagation();};
    canvas.onpointermove=e=>{
        if(!canvas.hasPointerCapture(e.pointerId))return;
        yaw+=e.movementX*.014;tilt+=e.movementY*.014;draw();
    };
    draw();turn.attach(canvas);
}
