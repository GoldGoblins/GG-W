import {omni,topics,summarize} from './RelationCloudOmniBrain.js';
import {omniSamples} from './RelationCloudOmniSamples.js';
import {position,logical} from './RelationCloudTritMemory.js';
import {createPulseFlow} from './RelationCloudOmniLight.js';
import {createQwen4Language} from './RelationCloudQwen4Full.js';
import {student512} from './RelationCloudBrainData.js';

// Physical position is a bijection on the 16 x 16 x 8 page. A different
// offset denotes a different ternary network, never additional learned data.
const capacity=3n**2048n;
export function studentPage(encoded=student512){
    const raw=atob(encoded);
    if(raw.length!==512)throw RangeError('Elevfilen ska innehålla 512 byte.');
    const w=new Int8Array(2048);
    for(let i=0;i<2048;i++){
        const j=position(i,0);
        const t=(raw.charCodeAt(j>>2)>>(2*(j&3)))&3;
        if(t===3)throw Error('Ogiltig trit i elevfilen.');
        w[i]=t-1;
    }
    return w;
}
export function shiftPage(w,offset,sign=1){
    if(w.length!==2048||typeof offset!=='bigint'||offset<0n||offset>=capacity||Math.abs(sign)!==1)
        throw RangeError('Välj förskjutning 0 till 3²⁰⁴⁸ − 1.');
    const v=w.slice(),s=offset.toString(3);
    for(let i=0;i<s.length;i++){
        const k=logical(i,0);
        v[k]=(w[k]+4+sign*Number(s[s.length-1-i]))%3-1;
    }
    return v;
}
export function laneInfo(i){
    if(!Number.isInteger(i)||i<0||i>2047)throw RangeError('Välj vikt 0–2047.');
    const layer=i>>9,side=layer>>1,n=(layer&1)?16:32,at=position(i,0);
    const from=side*64+(layer&1)*16+Math.floor((i%512)/n);
    const to=side*64+((layer&1)?48:16)+i%n;
    return {from,to,side,at,xyz:[at&15,(at>>4)&15,at>>8]};
}
export function studentResponse(w,side,x){
    const out=new Int32Array(16),h=new Int32Array(32);
    let at=side*1024;
    for(let j=0;j<16;j++)for(let i=0;i<32;i++)h[i]+=x[j]*w[at++];
    for(let i=0;i<32;i++){
        h[i]=Math.max(-16,Math.min(16,h[i]));
        for(let j=0;j<16;j++)out[j]+=w[at++]*h[i];
    }
    return {out,h};
}
// Reversible coupling on three int32 registers. A reverse pass starts from
// the result only, reconstructs the input, then uncomputes the two deltas.
export function stepBrain(w,reg,sign=1){
    if(!(reg instanceof Int32Array)||reg.length!==48||Math.abs(sign)!==1)
        throw RangeError('Tre register med 16 heltal behövs.');
    const mix=d=>{for(let i=0;i<16;i++)reg[i]+=d*(reg[i+16]-reg[i+32]);};
    if(sign<0)mix(-1);
    for(let side=0;side<2;side++){
        const {out}=studentResponse(w,side,reg);
        for(let j=0;j<16;j++)reg[j+16+16*side]+=sign*out[j];
    }
    if(sign>0)mix(1);
}
function inputFromText(text){
    const x=new Int32Array(48);
    const values=Array.from(text||'Logiklabb',c=>c.codePointAt(0));
    for(let j=0;j<16;j++){
        let sum=0;
        for(let i=0;i<values.length;i++)sum+=Math.sin((j+1)*(i+1)*values[i]);
        x[j]=Math.round(3*Math.tanh(sum/Math.sqrt(values.length)));
    }
    return x;
}

// Each neuron has 16 coordinates in response space. Principal axes of
// the measured impulse responses determine its location within the group.
function coordinates(w,side){
    const units=Array.from({length:64},()=>new Float64Array(16));
    for(let i=0;i<16;i++){
        const x=new Int32Array(16);x[i]=3;
        const {h,out}=studentResponse(w,side,x);
        [...x,...h,...out].forEach((value,k)=>units[k][i]=value);
    }
    for(const u of units){
        const len=Math.hypot(...u)||1;
        for(let i=0;i<16;i++)u[i]/=len;
    }
    const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
    const pts=units.map(()=>[]);
    for(let a=0;a<3;a++){
        let axis=Float64Array.from({length:16},(_,i)=>Math.sin((i+1)*(a+1)));
        for(let round=0;round<28;round++){
            const result=new Float64Array(16);
            for(const u of units){
                const m=dot(u,axis);
                for(let i=0;i<16;i++)result[i]+=m*u[i];
            }
            const n=Math.hypot(...result)||1;
            axis=result.map(v=>v/n);
        }
        units.forEach((v,j)=>{
            const m=dot(v,axis);
            pts[j].push(m);
            for(let i=0;i<16;i++)v[i]-=axis[i]*m;
        });
    }
    return pts;
}

export function brainView(w,signal,offset=0n,imported=false){
    const reg=inputFromText(signal),start=reg.slice();
    const nodes=[],links=[];
    for(let side=0;side<2;side++){
        const {out,h}=studentResponse(w,side,reg);
        const activations=[...reg.subarray(0,16),...h,...out];
        coordinates(w,side).forEach(([x,y,z],i)=>{
            const layer=i<16?0:i<48?1:2;
            nodes.push({x,y,z,side,layer,value:activations[i],i:nodes.length});
        });
    }
    for(let i=0;i<w.length;i++)if(w[i]){
        const {from,to}=laneInfo(i);
        links.push({i,from,to,sign:w[i],strength:Math.abs(nodes[from].value)});
    }
    links.sort((a,b)=>b.strength-a.strength);
    let selected=links[0]?.i??0;
    const modal=document.createElement('dialog');
    modal.className='brain-xyz';
    function el(parent,tag,text='',cls=''){
        const e=document.createElement(tag);e.className=cls;e.textContent=text;parent.append(e);return e;
    }
    const header=el(modal,'header');
    el(header,'strong','LOGIKLABB   /   NEURONER');
    el(header,'span',offset?'Ändrad kombination · ej tränad':imported?'Elevfil · 512 byte':'Tränad elev · 512 byte');
    const reset=el(header,'button','Återställ vy'),exit=el(header,'button','Stäng ×');
    const viewport=el(modal,'div','','brain-sky');
    const canvas=el(viewport,'canvas'),ctx=canvas.getContext('2d');
    canvas.setAttribute('aria-label','Roterbar projektion av elevens 128 neuroner');
    const foot=el(modal,'footer'),data=el(foot,'div'),register=el(foot,'div','','brain-reg');
    const detail=el(data,'strong'),info=el(data,'span');
    const back=el(register,'button','‹ Bakåt'),forward=el(register,'button','Framåt ›'),report=el(register,'span');
    const prev=el(data,'button','‹ Föregående'),next=el(data,'button','Nästa vikt ›');
    const locate=el(data,'input');
    locate.type='number';locate.min='0';locate.max='2047';locate.step='1';
    locate.setAttribute('aria-label','Direkt till vikt 0–2047');
    locate.onchange=()=>{if(locate.value&&locate.checkValidity())pick(Number(locate.value));else locate.value=selected;};
    locate.onkeydown=e=>{if(e.key==='Enter')locate.blur();};
    el(modal,'small','Dra för att vrida · Rulla för att zooma · Välj en neuron för att följa en koppling · Esc stänger');
    const palette=['#80d4f4','#ffe2a1','#bfa4ff'];
    let yaw=0,pitch=0,zoom=1,drag=null,level=0;
    function advance(dir){
        // Recreate the input for the last displayed step from the current
        // registers. No trace of intermediate states is needed to step back.
        const t=performance.now();
        stepBrain(w,reg,dir);
        const elapsed=performance.now()-t;
        level+=dir;
        report.textContent='Steg '+level+' · '+elapsed.toFixed(3)+' ms'+
            (level===0&&reg.every((v,i)=>v===start[i])?' · 48/48 återställda':' · R₀ = '+reg[0]);
        const active=reg.slice();
        if(level)stepBrain(w,active,-1);
        for(let side=0;side<2;side++){
            const {h,out}=studentResponse(w,side,active);
            [...active.subarray(0,16),...h,...out].forEach((value,i)=>{
                nodes[side*64+i].value=level||i<16?value:0;
            });
        }
        for(const link of links)link.strength=Math.abs(nodes[link.from].value);
        links.sort((a,b)=>b.strength-a.strength);
        back.disabled=!level;
        draw();
    }
    function draw(){
        const width=viewport.clientWidth,height=viewport.clientHeight;
        if(!width||!height)return;
        const d=Math.min(2,window.devicePixelRatio||1);
        if(canvas.width!==Math.round(width*d)||canvas.height!==Math.round(height*d)){
            canvas.width=Math.round(width*d);canvas.height=Math.round(height*d);
        }
        ctx.setTransform(d,0,0,d,0,0);ctx.clearRect(0,0,width,height);
        const narrow=width<height*.98;
        const size=Math.min(narrow?width*.53:width*.265,narrow?height*.235:height*.50);
        const cy=Math.cos(yaw),sy=Math.sin(yaw),cp=Math.cos(pitch),sp=Math.sin(pitch);
        for(const n of nodes){
            const x=n.x*cy+n.z*sy,z=n.z*cy-n.x*sy;
            const y=n.y*cp-z*sp;
            n.depth=n.y*sp+z*cp;
            const s=size*zoom*3.1/(3.1-n.depth);
            n.X=width*(narrow ? .5:.26+.48*n.side)+s*x;
            n.Y=height*(narrow ? .27+.48*n.side:.515)-s*y;
            n.r=Math.max(2.2,Math.min(8,2+Math.log2(1+Math.abs(n.value))))*Math.min(1.7,Math.sqrt(zoom));
        }
        const {from,to,xyz,side}=laneInfo(selected);

        ctx.save();
        ctx.globalCompositeOperation='lighter';
        for(const l of links){
            const a=nodes[l.from],b=nodes[l.to],lit=from===l.from||to===l.to;
            ctx.globalAlpha=lit ? .32 : .025+Math.min(1,l.strength/5)*.045;
            ctx.strokeStyle=l.sign<0?'#9c7eec':'#68c4dc';
            ctx.lineWidth=lit?1:.7;
            ctx.beginPath();ctx.moveTo(a.X,a.Y);ctx.lineTo(b.X,b.Y);ctx.stroke();
        }
        const a=nodes[from],b=nodes[to];
        ctx.globalAlpha=1;
        if(w[selected]){
            ctx.strokeStyle='#ffda8d';ctx.lineWidth=1.6;
            ctx.beginPath();ctx.moveTo(a.X,a.Y);ctx.lineTo(b.X,b.Y);ctx.stroke();
        }
        for(const n of [...nodes].sort((a,b)=>a.depth-b.depth)){
            const glow=ctx.createRadialGradient(n.X,n.Y,0,n.X,n.Y,n.r*5);
            const c=palette[n.layer];
            glow.addColorStop(0,c+'bb');glow.addColorStop(.24,c+'37');glow.addColorStop(1,c+'00');
            ctx.globalAlpha=n.value ? .85 : .30;ctx.fillStyle=glow;
            ctx.fillRect(n.X-n.r*5,n.Y-n.r*5,n.r*10,n.r*10);
            ctx.fillStyle=c;ctx.beginPath();ctx.arc(n.X,n.Y,n.r,0,Math.PI*2);ctx.fill();
            if(n===a||n===b){
                ctx.globalAlpha=1;ctx.beginPath();ctx.arc(n.X,n.Y,n.r+5,0,Math.PI*2);ctx.strokeStyle='#ffd682';ctx.lineWidth=1.5;ctx.stroke();
            }
        }
        ctx.restore();
        ctx.textAlign='center';ctx.font='bold 12px Consolas, monospace';
        for(let i=0;i<2;i++){
            ctx.font='bold 12px Consolas, monospace';
            const x=width*(narrow ? .5:.26+.48*i),y=narrow?height*.48*i+22:27;
            ctx.fillStyle='#ffdea6';ctx.fillText(i?'DEEPSEEK   /   ELEV':'QWEN   /   ELEV',x,y);
            ctx.font='12px Consolas, monospace';ctx.fillStyle='#acbecf';
            ctx.fillText('16  →  32  →  16     ·     '+links.filter(l=>nodes[l.from].side===i).length+' länkar',x,y+18);
        }
        if(!narrow){
            ctx.font='12px Consolas, monospace';
            ['Indata','Dolt lager','Utdata'].forEach((t,i)=>{ctx.fillStyle=palette[i];ctx.fillText('● '+t,width/2+(i-1)*106,height-18);});
        }
        detail.textContent='Vikt '+selected+'   ·   XYZ ('+xyz.join(', ')+')   ·   '+(w[selected]>0?'+1':w[selected]);
        info.textContent=(side?'DeepSeek':'Qwen')+'   ·   N'+from+' → N'+to+'   ·   bidrag '+a.value*w[selected];
    }
    locate.value=selected;
    function pick(i){selected=(i+2048)%2048;locate.value=selected;draw();}
    next.onclick=()=>pick(selected+1);prev.onclick=()=>pick(selected-1);
    forward.onclick=()=>advance(1);back.onclick=()=>advance(-1);
    reset.onclick=()=>{yaw=pitch=0;zoom=1;draw();};
    exit.onclick=()=>modal.close();
    canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.4,Math.min(6,zoom*Math.exp(-e.deltaY*.001)));draw();};
    canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,yaw,pitch];};
    canvas.onpointermove=e=>{if(drag){yaw=drag[2]+(e.clientX-drag[0])*.009;pitch=drag[3]+(e.clientY-drag[1])*.009;draw();}};
    canvas.onpointercancel=()=>{drag=null;};
    canvas.onpointerup=e=>{
        if(!drag)return;
        const click=Math.hypot(e.clientX-drag[0],e.clientY-drag[1])<5;drag=null;
        if(!click)return;
        const rect=canvas.getBoundingClientRect();
        const dist=n=>Math.hypot(n.X-e.clientX+rect.left,n.Y-e.clientY+rect.top);
        const n=[...nodes].sort((a,b)=>dist(a)-dist(b))[0];
        const link=links.find(l=>l.to===n.i||l.from===n.i);
        if(link&&dist(n)<25)pick(link.i);
    };
    const observer=new ResizeObserver(draw);
    modal.onkeydown=e=>e.stopPropagation();
    modal.onclose=()=>{observer.disconnect();modal.remove();};
    document.body.append(modal);modal.showModal();observer.observe(viewport);
    advance(1);
}
// Use the very same arrays as inference. IDs of learned centres are stable
// while the model grows. Negative IDs denote the fixed output classes.
function omniView(){
    const modal=document.createElement('dialog');
    modal.className='brain-xyz';
    function el(parent,tag,text='',cls=''){
        const e=document.createElement(tag);e.className=cls;e.textContent=text;parent.append(e);return e;
    }
    const bar=el(modal,'header');
    el(bar,'strong','LOGIKLABB   /   OMNI');
    const meter=el(bar,'span'),switchView=el(bar,'button','Lager'),reset=el(bar,'button','Återställ vy'),exit=el(bar,'button','Stäng ×');
    let spatial=!!omni.field?.positions;
    switchView.hidden=!spatial;
    const clouds=['#63bdff','#48e7db','#bc91ff','#ff997d','#ffd17a','#65efbb','#ffe493','#ff8dd3'];
    const box=el(modal,'div','','brain-sky'),canvas=el(box,'canvas'),ctx=canvas.getContext('2d');
    canvas.setAttribute('aria-label','Gemensamt nät i tre dimensioner med aktiveringar för valt prov');
    const foot=el(modal,'footer'),data=el(foot,'div'),reg=el(foot,'div','','brain-reg');
    const input=el(data,'strong'),prediction=el(data,'span'),switches=el(data,'div');
    const next=el(reg,'button','Nästa prov ›'),live=el(reg,'button','Följ vyn'),score=el(reg,'span');
    el(modal,'small','Dra för att vrida · Rulla för att zooma · Välj en neuron för att se kopplingarna · Esc stänger');
    let yaw=0,pitch=0,zoom=1,selected=null,drag=null,example=0;
    let lane=omni.current().lane,follow=true,probe=null,rev=-1,previous=null;
    const buttons=topics.map((name,i)=>{
        const b=el(switches,'button',name);
        b.onclick=()=>{lane=i;follow=false;example=0;probe=null;selected=null;update(true);};
        return b;
    });
    const colours=['#69e7ff','#f2c989','#ceadff','#96f1ca','#ff9984'];
    const names=['Indata','Dolt lager','Projektion','Inlärt','Svar'];
    const nodes=new Map(),edges=[],flow=createPulseFlow();
    // Keep the 6,624 points and labels on their existing canvas. Repaint only
    // short luminous wakes in the transparent layer underneath.
    const film=el(box,'canvas'),ink=film.getContext('2d');
    film.style.pointerEvents='none';film.setAttribute('aria-hidden','true');canvas.style.zIndex='1';
    const reduce=window.matchMedia?.('(prefers-reduced-motion: reduce)');
    const motion=document.getElementById('work-motion');
    let raf=0,lastPaint=-1;
    // A small fixed palette, reused for every projected neuron on every drag.
    const halos=colours.map(col=>{
        const tile=document.createElement('canvas');tile.width=tile.height=96;
        const c=tile.getContext('2d'),g=c.createRadialGradient(48,48,0,48,48,48);
        g.addColorStop(0,col+'ba');g.addColorStop(1,col+'00');
        c.fillStyle=g;c.fillRect(0,0,96,96);return tile;
    });
    const sprites=['95,245,236','186,158,255'].map(col=>{
        const tile=document.createElement('canvas');tile.width=tile.height=48;
        const c=tile.getContext('2d'),g=c.createRadialGradient(24,24,0,24,24,24);
        g.addColorStop(0,'white');g.addColorStop(.14,'rgb('+col+')');
        g.addColorStop(.38,'rgba('+col+',.32)');g.addColorStop(1,'rgba('+col+',0)');
        c.fillStyle=g;c.fillRect(0,0,48,48);return tile;
    });
    function beam(a,b,t,bend,power){
        const u=nodes.get(a),v=nodes.get(b);
        if(!u||!v||!power)return;
        const dx=v.X-u.X,dy=v.Y-u.Y,span=Math.hypot(dx,dy);
        if(span<2)return;
        const tile=sprites[power>0?0:1],k=4*bend*Math.min(1,330/span);
        for(let i=0;i<15;i++){
            const q=t-i*1.85/span;
            if(q<0)break;
            const y=k*q*(1-q),r=i?4.7-i*.2:7.5;
            ink.globalAlpha=Math.abs(power)*Math.min(1,q*14,(1-q)*14)*(i ? .51*(1-i/15):1);
            ink.drawImage(tile,u.X+dx*q-dy*y-r,u.Y+dy*q+dx*y-r,2*r,2*r);
        }
    }
    function animate(stamp=performance.now(),force=false){
        if(!modal.open||document.hidden){flow.hold();return;}
        const move=previous?.running&&!reduce?.matches&&(motion?.checked??true);
        if(force||stamp-lastPaint>=1000/60-.5||!move){
            lastPaint=stamp;
            ink.clearRect(0,0,film.width,film.height);
            ink.globalCompositeOperation='lighter';
            flow.frame(stamp,!!move,beam);
        }
        if(move&&!raf)raf=requestAnimationFrame(now=>{raf=0;animate(now);});
    }
    function visibility(){animate(performance.now(),true);}
    document.addEventListener('visibilitychange',visibility);
    reduce?.addEventListener?.('change',visibility);

    function point(i,t,k,count,value){
        // Spherical shells in a common coordinate system. Keep previously
        // learned neurons still by using a fixed golden-angle sequence.
        const lat=t===3?((k*.754877666+0.29)%1)*2-1:2*(k+.5)/count-1;
        const theta=k*2.399963+t*.8,r=[.17,.46,.66,.85,1.05][t];
        const radius=r*Math.sqrt(1-lat*lat);
        nodes.set(i,{i,t,x:radius*Math.cos(theta),y:r*lat,z:radius*Math.sin(theta),value});
    }
    function link(a,b,w){if(w)edges.push({a:nodes.get(a),b:nodes.get(b),w});}
    function layout(g){
        nodes.clear();edges.length=0;
        g.input.forEach((v,j)=>point(j,0,j,16,v));
        g.h.forEach((v,j)=>point(16+j,1,j,96,v));
        g.response.forEach((v,j)=>point(112+j,2,j,48,v));
        g.values.forEach((v,j)=>point(160+j,3,j,g.values.length,v));
        g.scores.forEach((v,j)=>point(-1-j,4,j,g.scores.length,v));
        omni.links((a,b,w)=>link(a,b>=352?351-b:b,w));
    }
    function draw(){
        const width=canvas.clientWidth,height=canvas.clientHeight;
        if(!width||!height||!nodes.size)return;
        const d=Math.min(2,window.devicePixelRatio||1);
        if(canvas.width!==Math.round(width*d)||canvas.height!==Math.round(height*d)){
            canvas.width=Math.round(width*d);canvas.height=Math.round(height*d);
        }
        ctx.setTransform(d,0,0,d,0,0);ctx.clearRect(0,0,width,height);
        const field=spatial&&omni.field?.positions?omni.field:null;
        const scale=field?zoom*Math.max(1,Math.min(width-40,height-88))*.103:
            zoom*Math.max(1,Math.min(width*.315,(height-60)*.425));
        const a=Math.cos(yaw),b=Math.sin(yaw),c=Math.cos(pitch),s=Math.sin(pitch);
        if(field){
            const xz=Math.cos(yaw-.51),zx=Math.sin(yaw-.51);
            const yc=Math.cos(pitch-.135),ys=Math.sin(pitch-.135);
            const pos=field.positions;
            for(let i=0;i<field.count;i++){
                if(i%field.size===0){
                    const cloud=i/field.size;
                    ctx.fillStyle=cloud===field.centre?'#cff3ff':clouds[(cloud+8-field.centre)%9];
                }
                const j=3*i,z=pos[j+2]*xz-pos[j]*zx,y=pos[j+1];
                const k=scale/(1-(z*yc-y*ys)/14);
                const x=width*.5+k*(pos[j]*xz+pos[j+2]*zx),h=height*.5-k*(y*yc+z*ys);
                ctx.globalAlpha=field.trits[field.slot(i)] ? .54 : .27;
                ctx.fillRect(x-1,h-1,2,2);
            }
            ctx.globalAlpha=1;
            for(const n of nodes.values()){
                n.point=field.ids[n.i<0?351-n.i:n.i];
                const j=3*n.point,z=pos[j+2]*xz-pos[j]*zx,y=pos[j+1];
                const k=scale/(1-(z*yc-y*ys)/14);
                n.depth=(z*yc-y*ys)*.22;
                n.X=width*.5+k*(pos[j]*xz+pos[j+2]*zx);
                n.Y=height*.5-k*(y*yc+z*ys);
            }
        }else for(const n of nodes.values()){
            const z=n.z*a-n.x*b;
            n.depth=n.y*s+z*c;
            const r=scale/(1-.18*n.depth);
            n.X=width*.5+1.42*r*(n.x*a+n.z*b);
            n.Y=height*.5+r*(n.y*c-z*s);
        }
        const focus=selected??160+previous.win,seen=new Set([focus]);
        for(const l of edges)if(l.a.i===focus||l.b.i===focus)seen.add(l.a.i===focus?l.b.i:l.a.i);
        if(film.width!==canvas.width||film.height!==canvas.height){
            film.width=canvas.width;film.height=canvas.height;
        }
        ink.setTransform(d,0,0,d,0,0);
        flow.begin();
        for(const l of edges){
            if(l.a.i!==focus&&l.b.i!==focus)continue;
            const strength=Math.min(1,Math.abs(l.a.value)/[3,16,48,129][l.a.t]);
            flow.add(l.a.i,l.b.i,l.w,strength ? .51+.49*Math.sqrt(strength) : 0);
        }
        flow.finish();
        animate(performance.now(),true);
        // Only the schematic layer view retains the full wiring diagram.
        if(!field)for(const sign of [-1,1]){
            ctx.beginPath();
            for(const l of edges){
                if(l.w!==sign||l.a.i===focus||l.b.i===focus)continue;
                ctx.moveTo(l.a.X,l.a.Y);ctx.lineTo(l.b.X,l.b.Y);
            }
            ctx.lineWidth=.6;ctx.strokeStyle=sign>0?'#92dbff0c':'#b09afe0b';ctx.stroke();
        }
        for(const n of [...nodes.values()].sort((u,v)=>u.depth-v.depth)){
            const x=n.X,y=n.Y,col=colours[n.t],lit=seen.has(n.i),picked=n.i===focus;
            const v=Math.min(1,Math.abs(n.value)/[3,12,35,129,129][n.t]);
            const r=(2.3+2*v+1.15*n.depth+(lit?1.8:0))*(picked?1.5:1)*(field ? .73 : 1);
            ctx.globalAlpha=lit?1:.45+.35*v;
            ctx.drawImage(halos[n.t],x-5*r,y-5*r,r*10,r*10);
            ctx.fillStyle=col;ctx.beginPath();ctx.arc(x,y,r,0,7);ctx.fill();
            if(lit){ctx.fillStyle='#fffeef';ctx.beginPath();ctx.arc(x,y,.62*r,0,7);ctx.fill();}
            if(picked){ctx.lineWidth=1.6;ctx.strokeStyle='#fff3c8';ctx.beginPath();ctx.arc(x,y,r+5,0,7);ctx.stroke();}
        }
        ctx.globalAlpha=1;ctx.font='12px Consolas, monospace';ctx.textAlign='center';
        const n=nodes.get(focus);
        const label=n.i<0?omni.labels[-1-n.i]:'N'+n.i+' · '+names[n.t];
        ctx.fillStyle='#f9e3bc';ctx.fillText(label+(field?' · P'+n.point:'')+' · värde '+n.value+' · '+(seen.size-1)+' länkar',width/2,24);
        if(width>=560)names.forEach((text,i)=>{
            ctx.fillStyle=colours[i];ctx.fillText('● '+text,width/2+(i-2)*106,height-15);
        });
    }
    function update(force=false){
        const st=omni.stats();
        const liveRow=follow?omni.signal:null;
        if(liveRow){lane=liveRow.lane;probe=null;}
        const row=liveRow?.row??probe??omni.views.get(lane)??omni.current(lane).row;
        if(selected>=160+omni.units.length)selected=null;
        if(!force&&rev===st.revision&&previous?.row===row&&previous?.lane===lane&&previous?.running===st.playing)return;
        rev=st.revision;
        previous={...(liveRow??omni.evaluate(lane,row)),running:st.playing};
        layout(previous);
        meter.textContent=(spatial&&omni.field?omni.field.count.toLocaleString('sv-SE')+' punkter · ':'')+
            st.neurons+' neuroner · '+st.trits+' tritvikter';
        score.textContent=(st.playing?'Tränar':'Vilar')+' · tritnät '+st.initial+' → '+st.correct+'/96';
        input.textContent=summarize(lane,row);
        prediction.textContent=(previous.calibrated?'Omni + precision · ':'Omni · ')+omni.labels[previous.pred]+'   /   Facit · '+omni.labels[previous.ref];
        buttons.forEach((b,i)=>{b.style.borderColor=i===lane?'#f2c989':'';b.setAttribute('aria-pressed',String(i===lane));});
        live.style.borderColor=follow?'#96f1ca':'';
        draw();
    }
    next.onclick=()=>{follow=false;probe=omniSamples[lane][++example%64];selected=null;update(true);};
    live.onclick=()=>{follow=!follow;probe=null;selected=null;update(true);};
    switchView.onclick=()=>{
        flow.reset();spatial=!spatial;switchView.textContent=spatial?'Lager':'Moln';
        yaw=pitch=0;zoom=1;update(true);
    };
    reset.onclick=()=>{yaw=pitch=0;zoom=1;selected=null;draw();};
    exit.onclick=()=>modal.close();
    canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.4,Math.min(6,zoom*Math.exp(-e.deltaY*.001)));draw();};
    canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,yaw,pitch];};
    canvas.onpointermove=e=>{if(drag){yaw=drag[2]+(e.clientX-drag[0])*.009;pitch=drag[3]+(e.clientY-drag[1])*.009;draw();}};
    canvas.onpointercancel=()=>{drag=null;};
    canvas.onpointerup=e=>{
        if(!drag)return;
        const click=Math.hypot(e.clientX-drag[0],e.clientY-drag[1])<5;drag=null;
        if(!click)return;
        const rect=canvas.getBoundingClientRect();
        const dist=n=>Math.hypot(n.X-e.clientX+rect.left,n.Y-e.clientY+rect.top);
        const n=[...nodes.values()].sort((a,b)=>dist(a)-dist(b))[0];
        flow.reset();selected=n&&dist(n)<22&&selected!==n.i?n.i:null;draw();
    };
    const observer=new ResizeObserver(draw),timer=setInterval(()=>update(),400);
    modal.onkeydown=e=>e.stopPropagation();
    modal.onclose=()=>{
        clearInterval(timer);cancelAnimationFrame(raf);observer.disconnect();
        document.removeEventListener('visibilitychange',visibility);
        reduce?.removeEventListener?.('change',visibility);modal.remove();
    };
    document.body.append(modal);modal.showModal();observer.observe(box);update(true);
}
// Observe the existing clock. Never re-run a trial for the transcript.
function createWorkLog(){
    const el=id=>document.getElementById(id);
    const panel=el('stream-work'),log=el('work-log'),toggle=el('work-toggle'),follow=el('work-follow');
    const count=el('work-count'),fmt=n=>n.toLocaleString('sv-SE');
    const decisions={
        duplicate:'Det mönstret fanns redan. Jag behöll vikterna.',
        capacity:'Jag hittade ingen ledig neuron som kunde ersättas säkert.',
        protected:'Jag förkastade ändringen. Ett tidigare rätt kontrollsvar skulle bli fel.',
        unchanged:'Jag behöll vikterna. Förslaget gav ingen förbättring på kontrollproven.',
        added:'Jag lade till en neuron. Den förbättrade ett svar eller avståndet till rätt mönster.',
        replaced:'Jag ersatte en inlärd neuron efter en förbättring på kontrollproven.'
    };
    const reasons={DOMAIN_REGRESSION:'ett delprov försämrades',ANCHOR_REGRESSION:'ett äldre delprov försämrades',
        NO_TRAIN_GAIN:'träningsfelet minskade inte',VALIDATION_REGRESSION:'kontrollfelet ökade',
        ACCEPTED:'förbättring sparad',SAVING:'väntar på sparning',SAVE_FAILED:'sparning ej bekräftad'};
    let beat=0,first=null,last=null,batch=null,report=null,lastBeat=0,lastReport=0,pinned=true;
    function bottom(){
        log.scrollTop=log.scrollHeight;pinned=true;follow.hidden=true;
    }
    log.addEventListener('scroll',()=>{
        if(log.hidden)return;
        pinned=log.scrollHeight-log.scrollTop-log.clientHeight<16;
        follow.hidden=pinned;
    });
    follow.onclick=bottom;
    const resize=new ResizeObserver(()=>{if(pinned&&!log.hidden)bottom();});
    resize.observe(log);
    window.addEventListener('pagehide',()=>resize.disconnect(),{once:true});
    function expand(open){
        log.hidden=!open;follow.hidden=true;
        toggle.setAttribute('aria-expanded',String(open));
        toggle.textContent=open?'▾ Arbete':'▸ Arbete';
        if(open)bottom();
    }
    toggle.onclick=()=>expand(log.hidden);
    el('scene-composer').addEventListener('lab-clear',()=>{
        omni.clearReviews();log.replaceChildren();panel.hidden=true;pinned=true;follow.hidden=true;
    });
    function entry(title,text,kind='',extra='',source=''){
        const row=document.createElement('div'),time=document.createElement('time'),b=document.createElement('b');
        row.className=kind;
        time.textContent=new Date().toTimeString().slice(0,8);b.textContent=title;
        row.append(time,b,document.createTextNode('\n'+text));
        if(source){
            const name=document.createElement('small');name.textContent=source;row.append(name);
        }
        if(extra){
            const details=document.createElement('details'),head=document.createElement('summary');
            head.textContent='Visa underlag';
            details.append(head,document.createTextNode(extra));row.append(details);
        }
        panel.hidden=false;
        if(log.childElementCount>=64)log.firstElementChild.remove();
        log.append(row);
        if(pinned&&!log.hidden)bottom();
    }
    function storage(s){
        if(!('writes' in s))return 'Portabel träning i arbetsminnet. Passet försvinner när du stänger.';
        if(s.uncertain)return 'Sparningen är osäker. Kontrollera modellfilen.';
        if(s.writing)return 'Väntar på svar från modellagringen.';
        return 'Modellfil · '+fmt(s.savedTrials)+' bekräftade försök · '+fmt(Math.max(0,s.trials-s.savedTrials))+' nya i minnet.';
    }
    const tasks=['Vind · starkaste axel','Vatten · fas','Banor · ändrat solavstånd','Gaia · flest källor',
        'DESI · flest poster','Summa · minst 100'];
    const tracks=['Flock','Fåglar','Fiskar','Insekter','Delfin','Rocka','Båt','Vågor','Vind','Gång','Simning','Flyg','Bana','Invånare','Varg'];
    const pictures=['Harmoni','Kaotiska former','Scen','WeedsJS','Stad och vatten','Skepp'];
    const number=x=>x.toLocaleString('sv-SE',{maximumSignificantDigits:5});
    function pair(p){
        const near=p.answer&&number(p.a)===number(p.b);
        const value=x=>near?String(x).replace('.',','):number(x);
        return p.name+' · '+p.field+'\n'+value(p.a)+' '+(p.answer<0?'<':p.answer>0?'>':'=')+' '+value(p.b);
    }
    function areas(s){
        const groups=s.domains.map((d,i)=>tasks[i]+' · '+d.correct+'/'+d.total+' rätt');
        if(s.coverage?.length)groups.push('Parövningar sedan inläsning · antal och senaste facit',
            ...s.coverage.map(p=>fmt(p.count)+' × '+pair(p)));
        groups.push(...measurements(s,{}));
        return groups.join('\n');
    }
    function measurements(s,from){
        const rows=[];
        const c=s.coastline;
        if(c?.attempts&&(c.name!==from.coastline?.name||c.attempts!==from.coastline?.attempts))
            rows.push(c.name+' · fel för höjd och lutning '+number(c.start)+' → '+number(c.loss)+' · '+c.accepted+'/'+c.attempts+' ändringar.');
        s.motion?.forEach((m,i)=>{
            if(m&&m!==from.motion?.[i])rows.push(tracks[i]+' · rörelsefel² relativt fart² · '+number(m.before)+' → '+number(m.after)+' på '+m.count+' intervall.');
        });
        const f=s.frameStats;
        if(f&&f!==from.frameStats){
            rows.push('Scen · '+f.size+' · '+number(f.fps)+' bilder/s'+(f.gpu>0?' · GPU '+number(f.gpu)+' ms':''));
            if(f.paint)rows.push('Fordonslack · RGB-fel (RMSE) '+f.paint);
        }
        s.art?.forEach(([n,k,a,b],i)=>{
            if(n&&n!==from.art?.[i]?.[0]&&Number.isFinite(a)&&Number.isFinite(b))
                rows.push(pictures[i]+' · bildfel '+number(a)+' → '+number(b)+' · '+k+'/'+n+' godkända.');
        });
        const t=s.skyTrial;
        if(t&&t!==from.skyTrial)rows.push('Gaia · fel på '+fmt(t.count)+' träningsceller · '+number(t.before)+' → '+number(t.after)+' dex.');
        return rows;
    }
    function describe(s,from){
        const groups=s.domains.flatMap((d,i)=>{
            const n=d.trials-from.domains[i].trials;
            return n>0?[tasks[i]+' · '+from.domains[i].correct+' → '+d.correct+'/'+d.total+' · '+fmt(n)+' försök']:[];
        });
        const n=s.trials-from.trials,changed=s.revision-from.revision;
        const changes=changed?'Godkända ändringar · '+fmt(changed)+' ('+fmt(s.neurons-from.neurons)+' nya neuroner).':'Jag behöll alla tidigare vikter i Omni.';
        const words=[n?'Jag gjorde '+fmt(n)+' försök. '+changes:'Inga nya avslutade försök.',
            'Tritnätets kontroll · '+from.correct+' → '+s.correct+' rätt av '+s.total+'.',
            groups.join('\n'),'Programindex · '+s.files+'/'+s.fileCount+' filer.'];
        if(n>0)words.push('Omni · '+number((s.elapsed-from.elapsed)/n)+' ms/försök i snitt · inlärda tritvikter med etiketter '+fmt(from.xyzBytes)+' → '+fmt(s.xyzBytes)+' byte.');
        if(s.reviewed>from.reviewed)words.push('Jag kontrollerade '+fmt(s.reviewed-from.reviewed)+' egna provsvar. '+fmt(s.misses-from.misses)+' avvek från facit.');
        if(s.precision){
            const p=s.precision;
            words.push('Precision · '+p.active+'/6 områden · '+p.accepted+' godkända försök · '+p.rejected+' stoppade.'+
                (p.water>=2?' Vattnets fasgränser följer tryck och salthalt.':'')+' /prov visar separata resultat.');
            if(p.comparison)words.push('Vattnets fasgränser · medelfel på 22 kontroller mot simulatorn · '+
                number(p.comparison.before)+' → '+number(p.comparison.after)+' K · '+(p.water===3?'godkänt':'tidigare värden kvar'));
        }
        if(s.foldedBytes)words.push('Paus · '+fmt(s.foldedBytes)+' byte för jämförelser frigjorda.');
        if(s.pendingAnswers)words.push('Provsvar i kö · '+s.pendingAnswers);
        if(s.paired!=null)words.push('Övningar · '+fmt(s.paired-from.paired)+' datapar och '+fmt(s.fileRows-from.fileRows)+' filövningar.');
        if(s.passes)words.push('Grundmodell · '+fmt(s.accepted)+' godkända av '+fmt(s.passes)+' pass sedan start.');
        if(s.rsiAttempts)words.push('Snabbsvar · '+s.rsiAccepted+' av '+s.rsiAttempts+' förslag godkända.');
        if(s.rehearsed>from.rehearsed)words.push('Fel som gick tillbaka till språkmodellen med facit · '+fmt(s.rehearsed-from.rehearsed)+'.');
        if(s.lesson?.attempts)words.push('Språkövning · '+s.lesson.last+' · '+s.lesson.saved+'/'+s.lesson.attempts+' pass sparade totalt.');
        if(Number.isFinite(s.loss))words.push('Grundmodell · senaste valideringsfel '+number(s.loss)+'.');
        if(s.accepted>from.accepted&&s.comparison)words.push(...s.comparison);
        if(s.quick?.total)words.push('Snabbsvar · '+s.quick.initialCorrect+' → '+s.quick.correct+' rätt av '+s.quick.total+'.');
        if(s.pairSample&&s.paired>from.paired)words.push('Senaste jämförelse · '+pair(s.pairSample));
        if(s.qbit)words.push('Qbit · tvåbitars tritkodning för '+s.neurons+' neuroner i Omni.');
        if(s.routing?.served)words.push('Qwen4 · '+fmt(s.routing.ranked)+' av '+fmt(s.routing.served)+' repetitioner fick ny plats i träningsordningen.');
        if(s.volume)words.push('Softspace · '+s.volume.length+' byte i '+s.volume.words+' Hilbertceller · '+s.volume.writes+' verifierade skrivningar.');
        words.push(...measurements(s,from),storage(s));
        return words.filter(Boolean).join('\n');
    }
    function example(s){
        const a=omni.activity;
        if(!a||s.trials===batch.trials)return;
        const d=s.domains[a.lane],old=first.domains[a.lane];
        const text=summarize(a.lane,a.row)+'\n'+a.pred+(a.pred===a.ref?' ✓':' · facit '+a.ref)+' · '+old.correct+' → '+d.correct+'/'+d.total+' rätt\n'+decisions[a.outcome];
        const facts=['Svar efter provet · '+a.pred+' / facit · '+a.ref,
            'Filer · '+s.files+'/'+s.fileCount+' · /sök visar exporter och beroenden'];
        if(s.accepted>batch.accepted&&s.comparison)facts.push(...s.comparison);
        if(s.passes&&reasons[s.reason])facts.push('Grundmodell · '+reasons[s.reason]+
            (s.protectedAreas.length?' ('+s.protectedAreas.join(', ')+')':''));
        if(s.rehearsed)facts.push('Repetitioner · '+fmt(s.rehearsed));
        const delta=s.revision-batch.revision;
        facts.push('Sedan förra raden · '+fmt(s.trials-batch.trials)+' försök, '+delta+' ändringar.');
        const rows=[[tasks[a.lane]+' · '+fmt(s.trials),text,
            a.outcome==='added'||a.outcome==='replaced'?'ok':'',facts.join('\n'),'Index · '+a.file]];
        if(s.paired>batch.paired&&s.pairSample)
            rows.push(['Jag jämför värden · par '+fmt(s.paired),pair(s.pairSample),'','Jag tränar på att avgöra om det första värdet är större, mindre eller lika stort.']);
        const changes=measurements(s,batch);
        if(changes.length){
            const [lead]=changes.splice(beat%changes.length,1);
            rows.push(['Mätningar · senaste prov',lead,'',changes.join('\n')]);
        }
        // Rotate which part remains visible even in the compact chat.
        const lead=rows.splice(beat++%rows.length,1)[0];
        for(const row of rows)entry(...row);
        entry(...lead);
        batch=s;
    }
    function observe(s,now,force=false){
        const began=s.playing&&!last?.playing,stopped=!s.playing&&last?.playing;
        // A restored checkpoint is a baseline, never a new improvement.
        if(last&&s.savedTrials>last.savedTrials&&s.writes===last.writes)last=first=report=batch=s;
        if(began||!first||s.trials<last.trials){
            first=report=batch=began&&last&&s.trials>=last.trials?last:s;
            lastBeat=lastReport=now;beat=0;
            if(began)entry('Start · Omni',s.savedTrials?'Jag fortsätter från den inlästa modellen.':'Jag prövar mönster mot '+s.total+' kontrollfall.');
        }
        if(s.qbit&&!last?.qbit)
            entry('Qbit · Omni','Grindarna gav rätt kod för alla tre tritvärden. Omni använder tabellen i hela nätet.','ok');
        if(s.volume&&!last?.volume)
            entry('Softspace · Pbit','Jag läste tillbaka Omnis '+s.volume.length+' byte i XYZ. Alla värden stämde.','ok');
        if(s.routing?.served&&!last?.routing?.served)
            entry('Qwen4 · Omni','Jag prioriterar nu svåra exempel i de sex områdena. Följ expertvalen med /qwen4.','ok');
        if(s.precision&&last?.precision&&s.precision.accepted>last.precision.accepted){
            const p=s.precision;
            entry('Precision · '+p.active+'/6 områden',p.water===3&&last.precision.water!==3?
                'Jag förfinade vattnets fasgränser från 24 till 48 referenstillstånd på samma 384 byte. Medelfel på 22 kontroller · '+
                number(p.comparison.before)+' → '+number(p.comparison.after)+' K.':
                'Jag behåller små skillnader som tritnätet avrundar. /prov jämför svaren på separata frågor.','ok');
        }
        if(last&&s.writes>last.writes)
            entry('Sparat · modellfil','Bekräftat av GG · '+fmt(s.savedTrials)+' försök · '+(s.writeBytes/1024).toFixed(1)+' KiB.','ok');
        if(last&&(s.writeErrors>last.writeErrors||s.uncertain&&!last.uncertain))
            entry('Sparning','Jag fick ingen bekräftelse på att modellfilen sparades.','note');
        if(s.lastReview&&last&&s.reviewed>last.reviewed){
            if(s.playing)example(s);
            lastBeat=now;
            const r=s.lastReview;
            entry('Eget svar · '+tasks[r.lane],r.before+' → '+r.after+' · facit '+r.ref+'\n'+decisions[r.outcome],
                r.after===r.ref?'ok':'note','Jag använder det kontrollerade facit som träningsmål.');
        }
        if(s.playing||stopped){
            if(force||stopped||began||now-lastBeat>=3000){
                example(s);lastBeat=now;
            }
            if(stopped||now-lastReport>=30000&&s.trials!==report.trials){
                const from=stopped?first:report;
                const change=s.domains.find((d,i)=>d.correct!==from.domains[i].correct);
                const i=s.domains.indexOf(change);
                const note=change?tasks[i]+' · '+from.domains[i].correct+' → '+change.correct+'/'+change.total:
                    'Kontrollen ligger kvar på '+s.correct+'/'+s.total+' rätt.';
                entry(stopped?'Paus · sedan start':'Summering · sedan sist',
                    fmt(s.trials-from.trials)+' försök · '+fmt(s.revision-from.revision)+' ändringar.\n'+note,'note',describe(s,from));
                report=s;lastReport=now;lastBeat=now+3500;
            }
        }
        if(!panel.hidden){
            const label=(s.playing?'':'Paus · ')+fmt(s.trials)+' · '+s.correct+'/'+s.total;
            if(count.textContent!==label)count.textContent=label;
        }
        last=s;
    }
    return {observe,areas:()=>areas(last),summary:()=>first?describe(last,first):'Väntar på modellen.'};
}

export function attachOmni(running,catalogue=null,progress=null,colony=null){
    const language=createQwen4Language(colony);
    document.getElementById('scene-composer').addEventListener('lab-clear',language.close);
    const button=document.createElement('button');
    button.title='Öppna Omni i 3D · /hjärna';button.onclick=omniView;
    document.getElementById('stream-help').before(button);
    // GG owns the training clock. The portable shell follows its own
    // Run/Pause state even when WebView2 throttles a minimised window.
    const active=()=>running()&&(!progress||!document.hidden);
    const work=createWorkLog();
    work.observe(progress?progress():omni.stats(),performance.now());
    function refresh(force=false){
        const enabled=active();
        if(enabled)colony?.start(omni);
        let s;
        if(progress){
            omni.play(enabled);
            document.dispatchEvent(new Event('omni-signal'));
            const p=s=progress(),format=n=>n.toLocaleString('sv-SE');
            const display=(id,text)=>{const el=document.getElementById(id);if(el&&el.textContent!==text)el.textContent=text;};
            display('omni-course',format(p.course)+' · '+p.correct+'/96');
            display('omni-sources',format(p.paired)+' par · '+p.files+'/'+p.fileCount);
            display('omni-saved',p.savedVersion+' / +'+(p.version-p.savedVersion));
        }else omni.train(enabled);
        s??=omni.stats();
        s.art=window.visualLab?.stats;
        work.observe(s,performance.now(),force);
        const name='Omni · '+s.neurons;
        if(button.textContent!==name)button.textContent=name;
        button.style.color=s.playing?'#ace0b7':'#deb978';
    }
    const timer=setInterval(refresh,400);
    window.addEventListener('pagehide',()=>{clearInterval(timer);omni.train(false);},{once:true});
    refresh();
    function summary(){
        if(!progress)return omni.report();
        const p=progress();
        return omni.report()+'\nHyperspace · '+p.course.toLocaleString('sv-SE')+' omgångar · '+p.paired+' par · '+p.fileRows+' filövningar\nOmni → språkmodell · '+p.rehearsed+' repetitionsuppgifter i passet'+
            (p.lastSource?'\nSenast · '+p.lastSource:'')+'\nI modellfilen · +'+p.savedVersion+' neuroner · '+p.savedTrials+' försök';
    }
    function manual(value,turn){
        if(!active())throw Error('Starta modellen för att träna.');
        for(let i=0;i<48;i++)omni.step();
        refresh(true);turn.reply(summary(),'OMNI');
    }
    const commands={
        hjärna:['Omni i 3D · #0 öppnar elevvikterna',showBrain],
        qwen4:['XYZ · öppna · fråga · stopp · spara · läs · prov · licens',(value,turn)=>{
            if(!language.handle(value,turn))turn.reply(omni.qwen4(value)+
                (value.trim()?'':'\nSpråkmodell · /qwen4 öppna · /qwen4 fråga Hej · /qwen4 stopp'),'OMNI');
        }],
        omni:['Modellstatus · vind 4 -2 · gaia 3 · här',(value,turn)=>{
            const q=value.trim().toLowerCase();
            if(q==='träna')return manual('',turn);
            if(q==='här'){
                const lane=omni.stats().recent;
                return turn.reply(lane==null?'Väntar på en observation.':omni.forecast(lane,omni.views.get(lane),null,active()),'OMNI');
            }
            const result=omni.query(q,active())??catalogue?.(q);
            turn.reply(result??summary()+'\n/omni vatten 293 101 0 · vind 4 -2 · fil waterAt\n/omni smhi · vatten · banor · gaia · desi · räkning (0–63) · /hjärna'+
                (catalogue?'\n/omni gaia cell 123 · desi cell 85 · bana 2 100':''),'OMNI');
        }],
        områden:['Kontroller, datakällor och senaste mätningar',(_,turn)=>turn.reply(work.areas(),'ARBETE')],
        sammanfatta:['Summera det senaste arbetspasset',(_,turn)=>turn.reply(work.summary(),'ARBETE')],
        sök:['Sök i filnamn, exporter och beroenden · /sök waterAt',(value,turn)=>turn.reply(omni.findProgram(value),'PROGRAMINDEX')],
        prov:['Jämför tritnätet med Omnis precisionslager på 96 separata prov',(_,turn)=>turn.reply(omni.audit(),'OMNI')],
        '/selfdev':['48 lokala träningsförsök',manual]
    };
    function ask(fallback){
        return (q,t)=>{
            const s=q.trim().toLowerCase().replace(/\s+/g,' ').replace(/[?.!]$/,'');
            const cell=/^(?:jämför |visa )?(gaia(?: dr3)?|desi(?: dr1)?)[- ]cell (\d{1,8})$/.exec(s);
            const orbit=/^(?:visa )?bana ([0-7]) (\d{1,4})$/.exec(s);
            const request=cell?cell[1].slice(0,4)+' cell '+cell[2]:orbit?'bana '+orbit[1]+' '+orbit[2]:null;
            const a=request&&catalogue?catalogue(request):omni.answer(q,active());
            if(a)return t.reply(a,'OMNI');
            if(language.ready)return language.handle('fråga '+q,t);
            return fallback(q,t);
        };
    }
    return {commands,ask};
}
export function showBrain(arg,turn){
    if(!arg.trim()){
        turn.reply(omni.report(),'OMNI');
        const b=document.createElement('button');b.textContent='Öppna hjärnan ↗';b.onclick=omniView;
        turn.attach(b);omniView();return;
    }
    if(arg.trim().toLowerCase()==='fil'){
        const field=document.createElement('input');
        field.type='file';field.accept='.ggbrain';
        field.onchange=async()=>{
            const file=field.files[0];if(!file)return;
            try{
                if(file.size!==512)throw Error('Elevfilen ska innehålla exakt 512 byte.');
                const w=studentPage(btoa(String.fromCharCode(...new Uint8Array(await file.arrayBuffer()))));
                turn.reply('Elevfil · 2 048 tritar · endast detta prov','HJÄRNA');
                brainView(w,'',0n,true);
            }catch(e){turn.reply(e.message,'FEL');}
        };
        turn.reply('Välj en .ggbrain-fil. Den inbyggda eleven behålls.','HJÄRNA');
        turn.attach(field);field.click();return;
    }
    const text=arg.trim(),parts=/^#(\d+|max)(?:\s+([\s\S]*))?$/.exec(text);
    if(text.startsWith('#')&&!parts)throw Error('Ange #0 till #max, eventuellt följt av en provtext.');
    if(parts&&parts[1].length>978)throw Error('För stor förskjutning.');
    const shift=parts?(parts[1]==='max'?capacity-1n:BigInt(parts[1])):0n;
    const signal=parts?(parts[2]||''):text;
    const original=studentPage(),t=performance.now(),w=shiftPage(original,shift);
    const restore=shiftPage(w,shift,-1),ms=performance.now()-t;
    if(!original.every((v,i)=>v===restore[i]))throw Error('XYZ-fel.');
    const open=()=>brainView(w,signal,shift);
    turn.reply((shift?'Alternativt tillstånd':'Tränad elev')+' · 2 048 tritar · fram och tillbaka '+ms.toFixed(3)+
        ' ms\nTexten styr en provsignal med 16 värden.','HJÄRNA');
    const again=document.createElement('button');again.textContent='Visa neuroner ↗';again.onclick=open;
    turn.attach(again);open();
}
