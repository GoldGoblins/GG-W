// Paths are solutions in the laboratory's coordinate frame. A drawn point
// is a selectable catalogue entry, never a new address inferred from noise.
import {bodies,asteroids,comets,dwarfs,moons,drift,horizon,ly,pc,au,current,lookup,observed,
    surveyEye,relative,world} from './RelationCloudCosmos.js';
import {survey,loadSurvey} from './RelationCloudSurvey.js';
import {pins} from './RelationCloudAdventure.js';
import {mapPlaces} from './RelationCloudGeography.js';
import {bound,ramp,PI,turn,cap,spanText,norm,unit,vadd,vmul,vdot,local,global,
    chartTrack,parentOf,landmark,pointOf,earthPoint,surfaceSample} from './RelationCloudChartSpace.js';
import {cosmicField} from './RelationCloudCosmicWeb.js';
import {webLevels} from './RelationCloudWebData.js';
import {epochOf,expansion} from './RelationCloudCosmology.js';
import {nearbyClouds} from './RelationCloudChartDust.js';
import {starField} from './RelationCloudCurve.js';

const tint=['#f3d9a0','#ffd47d','#cfbea5','#ffd58b','#ff9773','#f4c394','#efda98',
    '#60e6db','#7cabff','#40dbff','#c6d6f8'];
const colour=o=>tint[o.index]??('#'+(o.colour??0xcceeee).toString(16).padStart(6,'0').slice(-6));
const solar=[...bodies.slice(1,10),...dwarfs,...comets];
const visible=(p,W,H,s=0)=>p[0]>=-s&&p[1]>=-s&&p[0]<=W+s&&p[1]<=H+s;
const itemOf=o=>({body:o,name:cap(o.label||o.name),travel:o.index<0?'post '+o.name:o.index?o.name:'öar'});
function tag(f,item,p,clr,priority){
    if(!visible(p,f.W,f.H))return;
    if(priority>0)f.labels.push({item,p,colour:clr,priority});
    f.hits.push({item,p});
}
function mapPlaces3d(f){
    const {w,sc,front:ctx,pixels,dot,tile,planet,axis,W,H,relief}=f;
    const o=sc.body,earth=o.name==='jorden';
    if(!(tile||planet&&w/o.radius<8)||!earth&&o.index!==0)return;
    const centre=tile?sc.up:global(sc.localAxes,axis[2]);
    const latitude=Math.asin(bound(centre[1],-1,1))*180/PI;
    const longitude=Math.atan2(centre[2],-centre[0])*180/PI;
    const size=Math.min(180,w/o.radius*180/PI*1.5);
    const candidates=earth?mapPlaces(longitude,latitude,
        Math.min(360,size/Math.max(.01,Math.cos(latitude*PI/180))),size).slice(0,200).map(earthPoint):
        pins.map(p=>({name:p.title,body:o,up:p.up,travel:p.id,pin:true}));
    const bed=surfaceSample(sc);
    const cities=[];
    for(const [index,item] of candidates.entries()){
        const n=local(sc.localAxes,item.up);
        if(planet&&!tile&&vdot(n,axis[2])<0)continue;
        if(tile&&(n[1]<0||Math.max(Math.abs(n[0]),Math.abs(n[2]))*o.radius>w*.49))continue;
        item.h=bed(item.up,Math.max(1,w/120));
        const d=pointOf(sc,item);
        if(relief)d[1]=(item.h-relief.mid)*relief.amp+w*f.zero-(d[0]**2+d[2]**2)/(2*o.radius);
        const p=pixels(d);
        if(!visible(p,W,H))continue;
        if(planet&&!tile){
            // Cull symbols in screen space, not in the catalogue. Labels
            // share this spacing even when looking across a limb.
            if(cities.some(([u,v])=>(p[0]-u)**2+(p[1]-v)**2<(f.full?22:14)**2)){
                dot(ctx,p,.83,'#d7e6a8',.52);
                continue;
            }
            cities.push(p);
        }
        dot(ctx,p,2.7,'#1a1a1a');dot(ctx,p,1.9,'#ffd288');
        tag(f,item,p,'#ffe5b6',18-index*.045);
    }
}
function miniBody(f,o,p,r,c,selected){
    const {front:ctx,dot,glow,full}=f;
    if(o.type===1)glow(ctx,p,Math.min(f.W,Math.max(r*3.1,full?52:22)),c,.85);
    else if(r>2||selected)glow(ctx,p,r*1.35+6,c,.48);
    if(r>2.8){
        const [x,y]=p;
        const g=ctx.createRadialGradient(x-.32*r,y-.38*r,0,x,y,r);
        g.addColorStop(0,o.type===1?'#fffbd0':'#eef7fa');
        g.addColorStop(.58,c);g.addColorStop(1,o.type===1?'#ff9b37':'#0d2136');
        dot(ctx,p,r,g);
        if(o.type===4){
            ctx.beginPath();ctx.ellipse(x,y,r*1.86,.42*r,-.35,0,turn);
            ctx.strokeStyle=c;ctx.lineWidth=Math.max(.9,.19*r);ctx.stroke();ctx.lineWidth=1;
        }
    }else dot(ctx,p,Math.max(r,selected?2.9:1.55),c);
}
function paths(f,o,d,c,drawBig){
    const {back:ctx,w,px,moving,sc,axis,full,project,line,selected}=f,parent=parentOf(o);
    if(o.motion&&!parent&&!o.elements){
        const dp=local(sc.basis,o.motion),r=norm(dp);
        if(!r)return;
        // A straight proper-motion tangent is not an integrated orbit.
        const days=Math.min(36525,.08*w/r);
        line(ctx,[f.pixels(vadd(d,dp,-days)),f.pixels(vadd(d,dp,days))],c,.56);return;
    }
    if(!parent&&!(moving&&o.index===1))return;
    const separation=parent?norm(vadd(relative(o,sc.space),relative(parent,sc.space),-1)):0;
    if(parent&&separation*px/w<3||parent&&separation>6*w&&!drawBig)return;
    if(!moving&&o.index===1)return;
    const period=o.periodDays||o.period||365.25;
    const velocity=local(axis,local(sc.basis,drift({days:1})));
    const transverse=Math.hypot(velocity[0],velocity[1]);
    const interval=moving?(o.satellite?Math.min(period*12,366):
        bound(.99*w/Math.max(1,transverse),5,125*365.25)):
        o.comet?Math.min(36525,Math.max(620,w/(86400*9700))):period;
    const count=Math.floor(bound((full?69:33)*(moving?Math.max(1,interval/period):1),22,full?950:380));
    const key=[o.index,sc.space.days??0,moving,Math.round(interval*1e4),count].join(':');
    let trail=f.traces.get(key);
    if(!trail){
        trail=chartTrack(o,sc.space.days??0,moving,interval,count);
        if(f.traces.size>=96)f.traces.delete(f.traces.keys().next().value);
        f.traces.set(key,trail);
    }
    const p0=vmul(d,1/w),past=[],future=[];
    for(const k of trail){
        const q=project(vadd(p0,local(sc.basis,k),1/w));
        if(k[3]<=(sc.space.days??0))past.push(q);
        if(k[3]>=(sc.space.days??0))future.push(q);
    }
    const strength=drawBig?.91:full?.55:.58;
    const thick=drawBig?1.54:full?1.02:.87;
    line(ctx,past,c,strength,thick);
    if(moving)ctx.setLineDash([3.2,2.1]);
    line(ctx,future,c,strength*.83,thick);ctx.setLineDash([]);
    if(full&&drawBig)for(let i=11;i<past.length;i+=12)f.dot(ctx,past[i],1.6,c,.82);
}
function solarMap(f,host){
    const {sc,w,full,W,H,front:ctx,back:bg,pixels,px,dot,selected}=f;
    const toSun=relative(bodies[1],sc.space),r=norm(toSun);
    const sel=selected?.body;
    const actors=new Set(host?.index===1?solar:host?[host]:[]);
    if(r<3*w+100*au)for(const o of solar)actors.add(o);
    if(w<.04*ly)for(const o of moons){
        const parent=bodies[o.parentIndex];
        if(o===sel||o===sc.body||norm(relative(parent,sc.space))<w*1.1+4e10&&w<Math.max(2e10,parent.radius*650))actors.add(o);
    }
    for(const body of [sc.body,sel])if(body&&body.index!==0)actors.add(body);
    if(host&&host.index!==1)for(const o of bodies)if(o.host===host)actors.add(o);
    if(r<w*1.4+6*au&&w<480*au){
        const beltAlpha=ramp(480,95,w/au);
        for(const a of asteroids){
            const d=local(sc.basis,relative(a,sc.space));
            if(norm(d)>w*1.16)continue;
            const p=pixels(d);
            if(!visible(p,W,H))continue;
            const named=a===sel||a.index<asteroids[0].index+4;
            if(named&&full)paths(f,a,d,'#e9b786',a===sel);
            dot(bg,p,named?1.9:.84,'#face91',beltAlpha*(named?.94:.61));
            if(full)tag(f,itemOf(a),p,'#e7d4be',named?10:0);
        }
    }
    for(const o of actors){
        const d=local(sc.basis,relative(o,sc.space)),dis=norm(d);
        const size=o.radius/w*px,p=pixels(d),c=colour(o);
        const far=dis>1.45*w||!visible(p,W,H,size+8);
        const primary=o.index<10||o===sc.body||o===sel;
        const key=o===sel||o===sc.focus?.body||o===sc.body&&!sc.focus;
        if((!far||primary||o.comet)&&!(o===sc.body&&size>10&&f.planet))paths(f,o,d,c,key);
        if(far||size>W*.83||o.type>=6||o.index===0)continue;
        if(o===sc.body&&f.planet>.06)continue;
        if(o.satellite&&!key&&w>9e10&&o.index!==10)continue;
        if(o.index===10&&w>6*au&&!key)continue;
        if(o.satellite&&!key&&size<.02&&o.radius<2e5)continue;
        const displayRadius=Math.max(size,primary?(o.index===1?6.6:full?3.4:2.1):1.4);
        if(f.sphere&&size>2.8){
            f.sphere(vmul(d,1/w),o.radius/w,c);
            if(o.type===1)f.glow(ctx,p,displayRadius*2.7,c,.55);
        }else miniBody(f,o,p,displayRadius,c,key);
        tag(f,itemOf(o),p,c,key?44:o.index===1?39:primary?28-o.index*.3:o.comet?11:8);
    }
}

// Preserve angular selection effects. The volume is independent of the
// catalogue markers and is explicitly labelled as a density model.
function webCloud(f,cache,eye){
    const q=epochOf(f.sc.space)??expansion(),m=cosmicField(),{back:ctx,w,W,H,pixels,px}=f;
    if(q.growth==null||q.z>1090)return;
    const span=w/ly,s=16,a=m.at(q.a),alpha=ramp(5e6,50e6,span);
    ctx.save();ctx.globalCompositeOperation='lighter';
    for(let j=webLevels.length-1;j>=0;j--){
        const {extent:e,width:n,sigma}=webLevels[j];
        const weight=alpha*ramp(.028,.22,span/e)*ramp(11,2.32,span/e);
        if(!weight)continue;
        let cells=cache[j];
        if(!cells){
            cells=[];
            for(let k=0;k<n**3;k++){
                const index=4*(j*n**3+k),D=(m.texture[index]-128)/23;
                if(D<.76)continue;
                const x=k%n,y=Math.floor(k/n)%n,z=Math.floor(k/(n*n));
                const addr=j*s**3+Math.floor(x/5)+s*(Math.floor(y/5)+s*Math.floor(z/5));
                cells.push([x,y,z,D,m.texture[index+2],addr]);
            }
            cache[j]=cells;
        }
        const radius=bound(px*(2*e/n)/span,.61,7.5);
        const stride=Math.max(1,Math.floor(cells.length/(f.full?46000:12000)));
        const centre=eye.map(x=>(x/e+1)*n/2-.5),scale=2*e/n/span;
        for(let i=0;i<cells.length;i+=stride){
            const [x,y,z,d,t,k]=cells[i],v=(x-centre[0])*scale,b=(y-centre[1])*scale,c=(z-centre[2])*scale;
            if(v*v+b*b+c*c>.69)continue;
            const rho=(q.growth*d+.45*(a[k]-128)/48)/Math.max(.24,q.growth);
            const intensity=bound((rho-.4)*.64)*weight;
            if(intensity<.019)continue;
            const p=f.project(local(f.sc.basis,world([v,b,c])));
            if(!visible(p,W,H))continue;
            // Density is integrated over the ray. Compensate spatial
            // subsampling and limit the contribution of the broad kernels.
            ctx.globalAlpha=bound(.095*Math.sqrt(stride)*intensity**2/(1+.095*radius));
            ctx.fillStyle=t>=80?'#94defc':f.style===2?'#eea149':'#598ec2';
            const r=radius*(.19+.44*intensity);
            ctx.beginPath();ctx.arc(p[0],p[1],r,0,turn);ctx.fill();
        }
    }
    ctx.restore();
}
function archive(f,eye){
    if(!survey)return;
    const {full,W,H}=f,span=f.w/ly,ctx=f.volume?f.front:f.back;
    const stride=Math.max(1,Math.round(survey.n/(full?67500:20500)));
    const big=span>1e6;
    const alpha=big?.49-.45*ramp(.75e9,57e9,span):.58-.36*ramp(330,3200,span);
    const skip=Math.max(1,Math.floor(survey.baseCount/(full?43200:8200)));
    const a=survey.f;
    ctx.save();ctx.globalCompositeOperation='lighter';ctx.globalAlpha=alpha;
    for(let i=0;i<(big?survey.n:survey.baseCount);i+=i<survey.baseCount?skip:stride){
        const k=i*7,x=(a[k]-eye[0])/span,y=(a[k+1]-eye[1])/span,z=(a[k+2]-eye[2])/span;
        const r2=x*x+y*y+z*z;
        if(r2>1.17||r2<.00000008)continue;
        const p=f.project(local(f.sc.basis,world([x,y,z])));
        if(!visible(p,W,H))continue;
        const type=survey.words[k+5]&255;
        const bright=type>6&&type!==24&&i<survey.baseCount;
        const radius=bright?1.19:full?.81:.68;
        ctx.fillStyle=type===1?'#91dddd':bright?'#ffd27d':'#acb8f3';
        ctx.fillRect(p[0],p[1],radius,radius);
        if(full&&i<survey.baseCount&&bright&&f.labels.length<80&&r2>.006){
            const item=itemOf(observed(i));
            tag(f,item,p,'#ded8cd',5);
        }else if(full)f.hits.push({p,index:i});
    }
    ctx.restore();
}
export const surveyItem=index=>survey&&Number.isSafeInteger(index)&&index>=0&&index<survey.n?itemOf(observed(index)):null;
export const curveStart=1.6*horizon;
// Keep mathematical stars in the same inertial frame as the survey.
// Brightness and tint are display choices. Neither affects position.
export function projectStars(f,curve,repaint,render){
    if(f.w<=curveStart)return;
    // The main view ray-marches the web at full resolution. Batch more
    // stars into each pass so a field does not require 40+ full redraws.
    if(curve.extend(f.primary?384:96))repaint();
    const centre=vadd(relative(bodies[1],f.sc.space),drift(f.sc.space),-1);
    if(f.primary){
        // The native overlay uses the same orthographic camera as the stars.
        // Send just the projected origin and two basis vectors, in viewport units.
        const origin=f.project(vmul(local(f.sc.basis,centre),1/f.w));
        function axis(d){
            const end=f.project(vmul(local(f.sc.basis,vadd(centre,d,horizon)),1/f.w));
            return [(end[0]-origin[0])/f.W,(end[1]-origin[1])/f.H];
        }
        f.orbit=[origin[0]/f.W,origin[1]/f.H,...axis([1,0,0]),...axis([0,1,0])];
    }
    const fade=f.skyMode==='curve'?1:ramp(curveStart,2.05*horizon,f.w);
    for(let i=0;i<curve.points.length;i++){
        const s=curve.points[i],p=vmul(local(f.sc.basis,vadd(centre,s.p,horizon)),1/f.w);
        const q=f.project(p);
        const light=.42+.55*Math.pow(Math.sin(s.p[0]*171+s.p[1]*259+s.p[2]*431),8);
        const colour=s.p[2]>.033?'#ffe0ab':s.p[2]<-.033?'#d8caff':'#fff9e9';
        render(p,q,i,colour,fade*light*(q[2]<0?.69:1));
    }
}
export function constellations(repaint){
    const traces=new Map(),web=[],dust=nearbyClouds(repaint);
    let load=false,curve,field=0n;
    const stars=bodies.filter(o=>o.type===1||o.type>=6);
    return {setField(n){
        if(n===field)return;
        field=n;curve=null;repaint();
    },draw(f){
        const {sc,w,px,full,front:ctx,pixels,dot,W,H}=f;
        const o=sc.body,span=w/ly,host=o.host??(o.type===1?o:parentOf(o));
        f.traces=traces;
        const home=o.index===0?'Hemvärlden':cap(o.name);
        f.info=home;
        if(f.tile||f.planet)mapPlaces3d(f);
        if(f.tile>.99||sc.surface&&w<.3*o.radius)return;
        if(w<2e4*au){
            f.info=w>8e10?(f.moving?'Galaktisk rörelse · lokal tangent':'Banor kring moderkroppen'):home;
            if(w>Math.min(3.2e7,o.radius*.18)||sc.dist>o.radius*7||!sc.surface)solarMap(f,host);
            if(w>360*au)f.description='Yttre solsystemet · endast kända katalogobjekt och beräknade banor';
            if(f.moving)f.description='Streckat spår visar framtid. Solens lokala rörelse är linjärt approximerad.';
            return;
        }
        const eye=surveyEye(sc.space);
        const q=epochOf(sc.space);
        if(span>5e6){
            f.info='Kosmiska nätet';
            f.description='Modellerad täthet · lokal kontrast. Guld visar katalogstöd, punkter är katalogposter.';
            if(!f.volume)webCloud(f,web,eye);
            if(!f.primary&&w>curveStart){
                projectStars(f,curve??=starField(field),repaint,(_,q,i,c,a)=>{
                    if(visible(q,W,H))dot(ctx,q,(full?.58:.34)*(1+a),c,a);
                });
                f.description='Kurvans stjärnor · '+curve.points.length+' matematiska provpunkter utanför nätet';
            }
            if(q?.z>1090||q?.edge){f.description='Före frikopplingen · inga samtida katalogpositioner';return;}
        }else f.info=span<1.6e4?'Stjärnomgivning':span<3e5?'Galaktisk skala':'Lokala galaxer';
        if(!load&&span>12&&!survey){load=true;loadSurvey().then(()=>repaint());}
        if(span>.05&&span<2e4)dust.draw(f,eye);
        if(span>12)archive(f,eye);
        let strokes=0;
        for(const a of stars){
            const v=local(sc.basis,relative(a,sc.space)),d=norm(v);
            if(d>w*1.14)continue;
            if(d<w*.00055&&a!==o&&a!==f.selected?.body&&a.index>20)continue;
            const p=pixels(v);
            if(!visible(p,W,H))continue;
            const t=colour(a),priority=a===f.selected?.body?53:a===o?36:a.index<26?22:0;
            if(a.motion&&(a===f.selected?.body||f.moving&&strokes++<48))paths(f,a,v,t,true);
            if(priority&&d>w*.001||priority>30)f.glow(ctx,p,a.index===1?27:13,t,.54);
            const r=priority&&d>w*.001||priority>30?2.45:full?.95:.67;
            dot(ctx,p,r,t,priority?1:.79);
            tag(f,itemOf(a),p,t,priority);
        }
        if(span>1.45e10){
            const middle=pixels(local(sc.basis,vmul(world(eye),-ly)));
            ctx.beginPath();ctx.arc(middle[0],middle[1],horizon*px/w,0,turn);
            ctx.lineWidth=1;ctx.strokeStyle='#ceba9580';ctx.stroke();
        }
    }};
}
