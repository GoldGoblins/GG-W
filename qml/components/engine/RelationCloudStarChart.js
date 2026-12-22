// Transparent, metre-based inset and fullscreen observer on the existing
// projection. The WebGL layer carries the relief; annotation and distant
// tracers use the very same 3D orthographic camera in the two canvas layers.
import {drift,bodies,lookup,au,ly,horizon,current,relative} from './RelationCloudCosmos.js';
import {epochOf,today,ageLabel,epochIndex,historyTicks} from './RelationCloudCosmology.js';
import {coastPick,spacePick,surfaceTarget,panGround,sceneAt,pointOf,spanText,landmark,searchChart,chartStep,surfaceSample,cap,lo,hi,surfacePoint,
    cameraBasis,local,global,vmul,vadd,vdot,norm,unit,PI,turn,bound,ramp} from './RelationCloudChartSpace.js';
import {urbanCredit} from './RelationCloudBuiltAtlas.js';
import {cartography} from './RelationCloudChartRelief.js';
import {loadSurvey,survey} from './RelationCloudSurvey.js';
import {constellations,surveyItem} from './RelationCloudChartSky.js';
import {sampleOwner} from './RelationCloudPbit.js';
import {specimen,exampleName} from './RelationCloudChartSample.js';
import {envelope} from './RelationCloudSurface.js';
import {waterWindow,hydroRevision} from './RelationCloudHydroAtlas.js';

export function chartClock(state,now=performance.timeOrigin+performance.now()){
    const v=state.view,s=v.space??v,days=v.space?.days??v.orbitDays??0;
    const age=epochOf(s)?.age??today();
    const ticks=historyTicks(),k=epochIndex(age),b=ticks[k],c=ticks[k+1];
    const frac=!c?0:b>0?Math.log(age/b)/Math.log(c/b):age/c;
    const scene=state.frozen&&state.cursor!=null?state.cursor/60:
        (state.seconds??0)+((state.frozen?state.freezeTime:now)-state.epoch-(state.delay??0))/1000;
    return {scene,paused:!!state.frozen,days,fine:s.physics?.fine??0,age:ageLabel(age),
        epoch:bound((k+frac)/(ticks.length-1)),pace:v.pace??1,lens:v.photo?.zoom??1};
}

const same=(a,b)=>a===b||!!a&&!!b&&a.body?.index===b.body?.index&&
    (a.up&&b.up?norm(vadd(a.up,b.up,-1))*a.body.radius<.0005&&Math.abs((a.h??0)-(b.h??0))<.0005:
        !a.up&&!b.up);
const gilt='#f3d9a0',warm='#ffb957',sub='#cdc7bb';
function shadow(ctx,size=3){
    ctx.shadowColor=size?'#141414':'transparent';ctx.shadowBlur=size;
}
function makeLayer(parent,kind){
    const c=document.createElement('canvas');
    c.setAttribute('aria-hidden','true');
    c.className='navigation-'+kind;
    c.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none';
    parent.append(c);return c;
}
export function instrumentsFrame(sc,opts){
    const {full,W,H,w,pan,pitch,yaw}=opts,px=Math.min(W*.655,H*.805),axis=cameraBasis(yaw,pitch);
    // At the focal plane a chart unit still spans px pixels. Guides, picking
    // and the WebGL frustum share the same eye, including after a resize.
    const eye=full?Math.max(1.8,1.25*H/px,.64*W/px):Infinity;
    function project(p){
        const q=local(axis,vadd(p,pan));
        if(q[2]>=eye-.01)return [-1e6,-1e6,q[2]];
        const k=px/(1-q[2]/eye);
        return [W/2+q[0]*k,H/2-q[1]*k,q[2]];
    }
    function line(ctx,v,colour,alpha=1,weight=1){
        if(!v.length||alpha<=0)return;
        ctx.globalAlpha=Math.min(1,alpha);ctx.lineWidth=weight;
        ctx.strokeStyle=colour;ctx.beginPath();
        let start=true;
        for(const p of v){
            if(!p){start=true;continue;}
            if(start)ctx.moveTo(p[0],p[1]);else ctx.lineTo(p[0],p[1]);start=false;
        }
        ctx.stroke();ctx.globalAlpha=1;
    }
    const hits=[],labels=[];
    return {...opts,sc,px,axis,eye,project,line,hits,labels,pixels:p=>project(vmul(p,1/w)),
        spin:(x,y)=>global(axis,[x*W/px,-y*H/px,0]),
        dot:(ctx,p,r,colour,a=1)=>{
            if(r<=0||a<=0)return;
            ctx.globalAlpha=bound(a);ctx.fillStyle=colour;
            ctx.beginPath();ctx.arc(p[0],p[1],r,0,turn);ctx.fill();ctx.globalAlpha=1;
        },glow:(ctx,p,r,colour,a=.65)=>{
            if(!Number.isFinite(r)||r<=0||a<=0)return;
            const g=ctx.createRadialGradient(...p.slice(0,2),0,...p.slice(0,2),r);
            g.addColorStop(0,colour);g.addColorStop(.24,colour+'7a');g.addColorStop(1,colour+'00');
            ctx.globalAlpha=bound(a);ctx.fillStyle=g;ctx.fillRect(p[0]-r,p[1]-r,r*2,r*2);ctx.globalAlpha=1;
        }};
}
function lattice(f){
    const {full,back:ctx,W,H,side,w,line,project,px,style}=f;
    const ink=style===2?'#d5bb8a':'#b8ab94';
    const g=ctx.createRadialGradient(W/2,H*.49,0,W/2,H*.5,Math.min(W*.58,H*.72));
    g.addColorStop(0,full?'#353535':'#242424f2');
    g.addColorStop(.63,full?'#222222':'#1f1f1fcc');
    g.addColorStop(1,full?'#161616':'#16161600');
    ctx.fillStyle=g;ctx.fillRect(0,0,W,H);
    if(!f.axial)return;
    const y=f.relief?f.zero+f.relief.floor-.024:-.09;
    const planes=f.tile?0:ramp(.8,2,w/f.sc.body.radius);
    const s=chartStep(w,10),r=.62,n=Math.floor(r*w/s);
    for(let i=-n;i<=n;i++){
        const d=i*s/w;
        const alpha=!i?.56:i%5?.146:.29;
        line(ctx,[project([-r,y,d]),project([r,y,d])],ink,alpha,.8);
        line(ctx,[project([d,y,-r]),project([d,y,r])],ink,alpha,.8);
        if(planes&&full&&i%2===0&&f.axial){
            const q=f.axis[2][2]>=0?-r:r;
            line(ctx,[project([d,y,q]),project([d,.38,q])],ink,planes*.105,.7);
            line(ctx,[project([d*.74,.38,q]),project([d*.74,.38,-q])],ink,planes*.04,.7);
        }
    }
    for(const [x,z] of [[-1,-1],[-1,1],[1,-1],[1,1]]){
        const c=project([x*r,y,z*r]);
        line(ctx,[project([x*(r-.076),y,z*r]),c,project([x*r,y,z*(r-.076)])],gilt,.64,1);
        line(ctx,[c,project([x*r,y+.046,z*r])],gilt,.65,1);
        if(planes&&full&&f.axial)line(ctx,[c,project([x*r,.38,z*r])],ink,.14*planes);
    }
    if(!f.tile&&f.axial)for(const d of [.14,.27,.54]){
        const v=[];
        for(let i=0;i<=120;i++)v.push(project([d*Math.cos(i*turn/120),0,d*Math.sin(i*turn/120)]));
        ctx.setLineDash([2,4]);line(ctx,v,ink,.18);ctx.setLineDash([]);
    }
}
function drawTags(f){
    const {front:ctx,full,line,W,H,labels,hits}=f;
    const occupied=[[W,0,10],[W,0,29],[W,0,H-30]],seen=new Set();
    const planet=f.planet>.1&&!f.tile;
    const r=planet?f.px*f.sc.body.radius/f.w:0;
    const globe=planet&&f.project([0,-f.sc.dist/f.w,0]);
    const maximum=(full?(planet?8:f.volume?10:f.w/ly>30?12:17):3)+occupied.length;
    ctx.save();ctx.font=(full?'12':'10')+'px Georgia,serif';
    labels.sort((a,b)=>b.priority-a.priority||b.p[2]-a.p[2]);
    for(const {item,p,colour,priority} of labels){
        if(seen.has(item.name))continue;
        const width=Math.ceil(ctx.measureText(item.name).width)+12;
        if(!full&&priority<20||occupied.length>=maximum)break;
        const offsets=[[12,-28],[-width-11,-25],[15,11],[-width-12,9],[-width/2,-40]];
        if(full&&planet&&r<.37*W&&!item.player){
            // Arrange place names outboard, leaving the relief legible.
            const side=p[0]<globe[0]?-1:1;
            const x=globe[0]+side*(r+15)-p[0]-(side<0?width:0);
            offsets.unshift(...[-9,-33,15,-58,40].map(y=>[x,y]));
        }
        for(const [x,y] of offsets){
            const u=Math.round(p[0]+x),v=Math.round(p[1]+y),h=full?19:15;
            if(u<5||u+width>W-7||v<14||v>H-42)continue;
            if(occupied.some(([a,b,c])=>a+4>u&&b<u+width+4&&Math.abs(v-c)<h+4))continue;
            occupied.push([u+width,u,v]);seen.add(item.name);
            const end=[bound(p[0],u,u+width),bound(p[1],v,v+h)];
            line(ctx,[p,end],colour,Math.abs(x)>100?.48:.78,.85);
            ctx.fillStyle='#191919e3';ctx.fillRect(u,v,width,h);
            ctx.fillStyle=colour;ctx.fillRect(u,v,1,h);
            ctx.fillText(item.name,u+6,v+h-5);
            hits.push({p,item,rect:[u,v,width,h]});break;
        }
    }
    ctx.restore();
}

function marks(f,state,points,selected){
    const {front:ctx,project,pixels,glow,dot,full,line,W,H,axis,sc,w,tile,relief}=f;
    const here=sc.self.slice();
    if(tile&&sc.player===sc.space){
        here[1]=w*(f.zero+Math.min(.24,Math.max(0,sc.alt-relief.mid)/w));
    }
    const p=pixels(here);
    function edge(q){
        const x=q[0]-W/2,y=q[1]-H/2;
        const k=Math.max(1,Math.abs(x)/(.46*W),Math.abs(y)/(.405*H));
        return [W/2+x/k,H/2+y/k,q[2]];
    }
    const self=edge(p),inView=Math.hypot(self[0]-p[0],self[1]-p[1])<.001;
    if(w<.025)return;
    for(const item of points){
        const d=pointOf(sc,item),q=edge(pixels(d));
        ctx.setLineDash([6,5]);line(ctx,[self,q],warm,.72);ctx.setLineDash([]);
        glow(ctx,q,19,warm,.6);
        const [u,v]=q,r=6;
        line(ctx,[[u-r,v],[u,v-r],[u+r,v],[u,v+r],[u-r,v]],warm,1,1.8);
        f.labels.push({item,p:q,colour:warm,priority:72});f.hits.push({p:q,item});
    }
    if(selected&&!points.some(a=>same(a,selected))&&!(selected===sc.focus&&selected.body===sc.body&&f.planet)){
        const q=edge(pixels(pointOf(sc,selected)));
        ctx.strokeStyle=warm;ctx.lineWidth=1;
        ctx.beginPath();ctx.arc(q[0],q[1],11,0,turn);ctx.stroke();
        f.labels.push({item:selected,p:q,colour:warm,priority:57});
    }
    const [x,y]=self;
    const alt=full?19:11;
    const foot=[x,y-alt];
    glow(ctx,foot,19,gilt,.68);line(ctx,[self,foot],gilt,.98,1.8);
    dot(ctx,self,3,'#161616');dot(ctx,self,1.7,gilt);
    if(w>1&&state.view.frame&&inView){
        const v=state.view,b=v.frame,d=local(sc.basis,vadd(vmul(b[0],Math.sin(v.yaw||0)),b[2],-Math.cos(v.yaw||0)));
        const h=Math.atan2(-vdot(axis[1],d),vdot(axis[0],d));
        ctx.beginPath();ctx.moveTo(...foot);ctx.arc(...foot,full?26:18,h-.32,h+.32);
        ctx.fillStyle='#f5c46a6c';ctx.fill();
    }
    dot(ctx,foot,6.6,'#251e14');dot(ctx,foot,5.1,gilt);dot(ctx,foot,2.7,'#fcfff5');
    if(full||!inView)
        f.labels.push({item:{name:'Du',player:true},p:[x,foot[1],self[2]],priority:100,colour:gilt});
}
function furniture(f){
    const {full,W,H,px,w,line,front:ctx}=f;
    if(f.urban){
        ctx.save();ctx.fillStyle='#fff2ca';ctx.textAlign='center';
        const x=full?W*.61:W/2,y=full?H-6:H-4;
        ctx.font=(full?10:9)+'px Consolas, monospace';shadow(ctx);
        ctx.fillText(urbanCredit,x,y,full?W*.55:W*.98);ctx.restore();
    }
    if(!full)return;
    const d=chartStep(w,6),len=d/w*px,x=18,y=H-24;
    ctx.save();ctx.font='11px Consolas, monospace';ctx.fillStyle=gilt;
    line(ctx,[[x,y-4],[x,y],[x+len,y],[x+len,y-4]],gilt,.95,1.4);
    for(let i=1;i<4;i++)line(ctx,[[x+len*i/4,y],[x+len*i/4,y-3]],gilt,.8);
    ctx.fillText(spanText(d),x,y-10);
    if(f.relief&&!f.leafView)ctx.fillText('Ekvidistans '+spanText(f.relief.step)+'   Höjd ×'+Number(f.relief.amp.toFixed(1)),x+len+14,y);
    const pos=[W-50,H-53];
    for(const [k,clr] of [warm,gilt,'#ddd8d0'].entries()){
        const end=[pos[0]+f.axis[0][k]*27,pos[1]-f.axis[1][k]*27];
        line(ctx,[pos,end],clr,.85,1.4);
        ctx.fillStyle=clr;ctx.fillText('XYZ'[k],end[0]+3,end[1]+4);
    }
    ctx.restore();
}
export const levels=[['Prov',.001],['Plats',52],['Område',2300],['Planet',2.92*6371000],
    ['Bana',4.5*au],['Stoft',1470*ly],['Nätet',2.36*horizon]];
export const timeDial=scale=>scale>22.675?5:scale>14?4:scale>10?3:scale>5.5?2:scale< -13?6:scale< -7?7:0;
export function initialScale(sc){
    if(sc.space.span)return bound(Math.log10(sc.space.span),lo,hi);
    if(sc.surface)return bound(Math.log10(Math.max(54,4*Math.max(0,sc.alt))),lo,hi);
    return bound(Math.log10(Math.max(50,sc.dist*3.1,sc.body.radius*3)),lo,hi);
}
// Exact critically damped tracking in decimal log metres. A wheel step
// has a stationary goal. A moving goal has a linear particular solution
// goal(t) - 2*speed/k. Position and velocity survive stops and reversals.
export function chartZoomStep(scale,velocity,goal,speed,dt){
    const limit=bound(goal+speed*dt,lo,hi);
    const run=speed?bound((limit-goal)/speed,0,dt):0;
    const k=25;
    function trace(t,rate,end){
        const d=scale-goal+2*rate/k,b=velocity-rate+k*d,e=Math.exp(-k*t);
        scale=bound(end-2*rate/k+(d+b*t)*e,lo,hi);
        velocity=rate+(velocity-rate-b*k*t)*e;
        goal=end;
    }
    if(run>0)trace(run,speed,limit);
    if(run<dt)trace(dt-run,0,limit);
    if(speed<0&&goal===lo||speed>0&&goal===hi)speed=0;
    const rest=!speed&&Math.abs(goal-scale)<=.0001&&Math.abs(velocity)<=.005;
    return {scale:rest?goal:scale,velocity:rest?0:velocity,goal,speed,rest};
}

export function starChart(state,send,bookRequest,host=document.body){
    const root=document.createElement('div');
    root.id='navigation-chart';root.setAttribute('aria-label','Tredimensionell karta');
    root.style.cssText='position:absolute;pointer-events:none;overflow:hidden';
    host.append(root);
    const back=makeLayer(root,'grid').getContext('2d');
    const gl=makeLayer(root,'terrain');
    const front=makeLayer(root,'legend').getContext('2d');
    const sky=constellations(invalidate);
    let relief,glError=false,style=0,moving=false,axial=true,panel='',open=false,manual=false;
    let frame,selected,chosen,focus,scale=null,goal,velocity=0,pan=[0,0,0],pitch=.658,yaw=.59,vis='',prior=0;
    let active=false,raf=0,timer,closed=false,key='',waterTimer,loading='',lastReply='';
    let speed=0,rate=.8,swing=false,savedAngle=null,previousPose='';
    let waypoints=[],matches=[],matchText='',prevTime=performance.now(),paused=false;
    let nearby=[],destChanged=false;
    // A book of material examples stays in the simulation session. Store
    // addresses in the body frame so neither time nor orbit moves a sample.
    let book=false,bookError='',records=[],page=0,labels=[],allSamples=0,lastPage=true,writes=0;
    function samplePage(result){
        if(closed||!result)return;
        bookError=result.error;
        if(!result.rows){invalidate();return;}
        book=true;
        records=result.rows;
        writes=result.writes;
        page=result.page;lastPage=result.last;allSamples=result.all;
        labels=records.map((a,i)=>
            (result.first+i)+' · '+exampleName(a.medium)+' '+(a.element||'')+' · '+cap(bodies[a.body]?.name??'okänd'));
        invalidate();
    }
    if(!bookRequest){
        const owner=sampleOwner(state);
        bookRequest=request=>owner(request).then(samplePage);
    }
    bookRequest({op:'page'});
    function saveSample(undo){
        if(!frame||!book)return;
        if(undo){bookRequest({op:'undo'});return;}
        const {sc,medium,scale,element}=frame;
        if(!medium||!sc.surface||sc.body.index<0)return;
        bookRequest({op:'save',page,record:{medium,scale,element,index:frame.site,body:sc.body.index,up:sc.up,
            h:sc.focus?.up?sc.focus.h??0:surfaceSample(sc)(sc.up,.0002,{})}});
    }
    function loadSample(i){
        const rec=records[i];
        if(!rec)return;
        const {body:n,h,up,medium:kind,scale,element}=rec,body=bodies[n];
        const name=exampleName(kind);
        target({body,up,h,name,extract:{kind,source:'Provbok · '+name},travel:surfaceTarget(body,up)},true,true);
        chosen=element?{atom:element,index:rec.index,material:kind}:null;
        goal=bound(scale,lo,hi);
    }
    const savePoints=()=>{
        destChanged=true;
        send({waypoints:waypoints.map(({body,name,travel,pin,up,eastHint,h,extract,building,heightSource,district})=>
            ({bodyIndex:body.index,name,travel,pin,up,eastHint,h,extract,building,heightSource,district}))});
    };
    if(state.waypoints?.length){
        const restore=()=>{
            if(closed||destChanged)return;
            waypoints=state.waypoints.slice(0,8).flatMap(({bodyIndex:i,...p})=>{
                const body=i<0?surveyItem(-i-1)?.body:bodies[i];
                if(!body||typeof p.name!=='string'||p.up&&(!Array.isArray(p.up)||p.up.length!==3||
                    !(Math.abs(norm(p.up)-1)<1e-6)))return [];
                return [{...p,body}];
            });
            invalidate();
        };
        restore();
        if(!survey&&state.waypoints.some(p=>p.bodyIndex<0))loadSurvey().then(restore);
    }
    const status=()=>{
        if(!frame)return;
        const item=selected,points=waypoints.map(p=>p.name);
        const mark=item&&pointOf(frame.sc,item);
        const distance=item&&spanText(norm(vadd(frame.sc.self,mark,-1)));
        if(frame.full){
            const seen=new Set();
            nearby=[];
            for(const {item} of frame.labels){
                if(!item?.body||!item.travel||seen.has(item.travel)||item.player)continue;
                seen.add(item.travel);nearby.push(item);
                if(nearby.length===26)break;
            }
        }
        const suggested=timeDial(scale);
        const home=initialScale(sceneAt(state.view,state.coast));
        const payload={suggested,speed,rate,homeScale:(home-lo)/(hi-lo),homeRange:spanText(10**home),
            library:labels,allSamples,page,lastPage,bookError,
            canSave:!!book&&!!frame.medium&&frame.sc.surface&&frame.sc.body.index>=0,canUndo:writes>0,nearby:nearby.map(o=>o.name),range:spanText(frame.w),logMetres:scale,scale:(scale-lo)/(hi-lo),info:frame.info||'',
            moving,axial,style,selected:item?.name??'',distance,pinned:!!item&&waypoints.some(a=>same(a,item)),points,
            travel:item?.travel??'',pin:item?.pin,focus:focus?.name??'',material:frame.material??frame.coverLabel??'',
            description:frame.urbanError?'Lokala kartdata saknas delvis.':frame.urban&&item?.heightSource?'Byggnad · '+item.heightSource:frame.urban?'Byggnadskonturer · höjder delvis skattade. Klicka på ett hus.':frame.description??'',results:matches.map(t=>t.name),query:matchText,
            leaf:frame.leaf===true,cover:frame.coverLabel,error:glError?'Relief kräver WebGL 2':'',samples:frame.samples,element:frame.element,region:frame.region};
        const line=JSON.stringify(payload);
        if(line!==lastReply){send(payload);lastReply=line;}
    };
    function invalidate(){
        if(!raf&&!closed)raf=requestAnimationFrame(draw);
    }
    function moreWater(sc,w){
        if(!sc.surface||sc.body.name!=='jorden'||w>255000)return;
        const lon=180/PI*Math.atan2(sc.up[2],-sc.up[0]),lat=180/PI*Math.asin(bound(sc.up[1],-1,1));
        const kw=Math.min(348,Math.max(4,2*w/1000));
        const id=[lon.toFixed(2),lat.toFixed(2),Math.ceil(kw)].join('/');
        if(id===loading)return;
        loading=id;clearTimeout(waterTimer);
        waterTimer=setTimeout(()=>waterWindow(lon,lat,kw,kw,'chart').then(ok=>{
            if(ok&&loading===id)invalidate();
        }).catch(()=>{loading='';}),180);
    }
    function clock(){
        if(closed)return;
        if(active)send({clock:chartClock(state)});
    }
    function reset(){
        focus=null;selected=null;pan=[0,0,0];pitch=.658;yaw=.59;manual=false;
        swing=false;moving=false;savedAngle=null;chosen=null;
        speed=0;velocity=0;scale=goal=initialScale(sceneAt(state.view,state.coast));
    }
    function layout(){
        const v=state.view;
        const next=panel==='m'?'map':panel?'none':v.actor||v.space||open?'mini':'none';
        if(vis===next)return;
        vis=next;active=next!=='none';root.hidden=!active;
        // Kept in sync with the input surfaces in RelationCloudFlightDeck.qml.
        const full=next==='map';
        root.style.maskImage=full?'none':'radial-gradient(ellipse 66% 64% at 50% 49%, #000 61%, transparent 90%)';
        Object.assign(root.style,full?{left:'0',top:'0',width:'100%',height:'100%',background:'#161616'}:
            {left:'74%',top:'59%',width:'26%',height:'40%',background:'transparent'});
        for(const c of root.children)Object.assign(c.style,full&&host===document.body?
            {left:'5%',top:'8%',width:'72%',height:'80%'}:{left:'0',top:'0',width:'100%',height:'100%'});
        if(active)clock();
    }
    function draw(now){
        raf=0;if(closed||!state.view?.frame)return;
        layout();if(!active)return;
        const full=vis==='map',v=state.view;
        if(scale===null||key!==v.visitId){
            reset();key=v.visitId;
        }
        let sc=sceneAt(v,state.coast,focus);
        if(!manual&&!focus)goal=initialScale(sc);
        const dt=bound((now-prevTime)/1000,0,.2);prevTime=now;
        const step=chartZoomStep(scale,velocity,goal,speed,dt);
        ({scale,velocity,goal,speed}=step);
        if(!step.rest)invalidate();
        const w=10**scale;
        // Zoom from a centred sphere into the surface under the central
        // ray. Preserve the screen basis exactly at the change of chart.
        const relativeWidth=w/sc.body.radius;
        if(focus&&!focus.up&&relativeWidth<2.1&&!envelope(sc.body)&&sc.body.type<=5&&sc.body.type!==1){
            const axis=cameraBasis(yaw,pitch);
            const up=global(sc.localAxes,axis[2]);
            const h=surfaceSample(sc)(up,1);
            const before=focus;
            const eastern=vadd(vmul(axis[0],Math.cos(.59)),axis[1],-Math.sin(.59));
            focus={...focus,up,h,travel:surfaceTarget(sc.body,up),eastHint:global(sc.localAxes,eastern)};
            if(before===selected)selected=focus;
            sc=sceneAt(v,state.coast,focus);
            yaw=.59;pitch=.65;swing=true;
        }
        const dip=ramp(.78,2.1,relativeWidth);
        const orbit=swing?pitch+(PI/2-pitch)*dip:pitch;
        const angle=full&&sc.surface&&relativeWidth<.83?Math.max(orbit,.69):orbit;
        const viewPan=pan.slice();
        if(sc.surface&&dip>0)viewPan[1]+=dip*sc.dist/w;
        sc.scenery=state.scenery;sc.boat=v.boat;
        moreWater(sc,w);
        const W=Math.max(2,Math.round(front.canvas.clientWidth)),H=Math.max(2,Math.round(front.canvas.clientHeight));
        const f=instrumentsFrame(sc,{full,W,H,style,moving,axial,w,pitch:angle,yaw,pan:viewPan,back,front,
            selected,focus,chosen,revision:hydroRevision(),instant:chartClock(state),scale,zero:0});
        for(const ctx of [back,front]){
            const ratio=bound(window.devicePixelRatio||1,1,1.8);
            const c=ctx.canvas,x=Math.round(W*ratio),y=Math.round(H*ratio);
            if(c.width!==x||c.height!==y){c.width=x;c.height=y;ctx.setTransform(ratio,0,0,ratio,0,0);}
            ctx.clearRect(0,0,W,H);
        }
        if(!glError&&(relief||w/ly>5e6||w/sc.body.radius<100&&sc.body.type<=5)){
            try{(relief??=cartography(gl,invalidate)).draw(f);}
            catch(error){console.warn('Relief',error);glError=true;gl.hidden=true;}
        }
        lattice(f);
        sky.draw(f);
        if(w<.0018||f.tile>.5||f.leafView)specimen(f,state);
        marks(f,state,waypoints,selected);drawTags(f);furniture(f);
        frame=f;status();prior=now;
    }
    function target(item,lock=false,keepScale=false){
        if(!item)return;
        if(item.player){reset();return;}
        if(item.atom){
            chosen=item;
            if(lock){manual=true;goal=-9.85;pan=[0,0,0];}
            return;
        }
        if(!same(item,selected))chosen=null;
        selected=item;
        if(lock){
            if(focus!==item){swing=false;moving=false;savedAngle=null;}
            focus=item;pan=[0,0,0];manual=true;
            const o=item.body;
            if(!keepScale)goal=bound(Math.log10(item.up?(item.district?1350:item.pin?320:Math.min(8000,Math.max(3,frame?.w*.32||52))):
                Math.max(.001,3.8*o.radius)),lo,hi);
        }
    }
    function nearest(x,y){
        if(!frame)return;
        const {hits,W,H,full}=frame;
        const u=x*W,v=y*H;
        let best=full?10:7,item;
        for(const hit of hits){
            if(hit.item?.atom&&Math.hypot(u-hit.p[0],v-hit.p[1])<=hit.r)return hit.item;
            if(hit.rect){
                const [a,b,w,h]=hit.rect;
                if(u>=a&&u<=a+w&&v>=b&&v<=b+h)return hit.item;
            }
            const d=Math.hypot(u-hit.p[0],v-hit.p[1]);
            if(d<best){best=d;item=hit.item??surveyItem(hit.index);}
        }
        if(item)return item;
        if(!glError&&relief)return relief.pick(frame,x,y);
    }
    function input({key:cmd,x=0,y=0}){
        if(closed||!Number.isFinite(x+y)||typeof cmd!=='string')return;
        if((scale===null||key!==state.view.visitId)&&state.view.frame){reset();key=state.view.visitId;}
        if(speed&&(!['dive','diveRate','turn','grid','style','element','saveSample','pin'].includes(cmd))){
            speed=0;goal=scale;
        }
        if(cmd==='dive'){
            if(x<0&&selected?.up&&selected!==focus)target(selected,true,true);
            open=manual=true;
            const direction=Math.sign(x);
            speed=Math.sign(speed)===direction?0:direction*rate;
            goal=scale;prevTime=performance.now();
            if(speed)pan=[0,0,0];
        }else if(cmd==='diveRate'){
            rate=rate===.8?2.4:rate===2.4?.8/3:.8;
            speed=Math.sign(speed)*rate;
        }
        else if(cmd.startsWith('panel:')){panel=cmd.slice(6);layout();}
        else if(cmd.startsWith('search:')||cmd.startsWith('go:')){
            const jump=cmd.startsWith('go:');
            matchText=cmd.slice(jump?3:7,80);matches=searchChart(matchText);
            if(!survey&&matchText.trim().length>=3){
                const query=matchText;
                loadSurvey().then(()=>{
                    if(!closed&&survey&&matchText===query){
                        const go=jump&&!matches.length;
                        matches=searchChart(query);
                        if(go&&matches.length)target(matches[0],true);
                        invalidate();
                    }
                });
            }
            if(jump&&matches.length)target(matches[0],true);
        }else if(cmd.startsWith('find:'))target(landmark(cmd.slice(5)),true);
        else if(cmd==='saveSample'||cmd==='undoSample')saveSample(cmd==='undoSample');
        else if(cmd==='loadSample')loadSample(x);
        else if(cmd==='bookPage'&&book)bookRequest({op:'page',page:page+Math.sign(x)});
        else if(cmd==='mini')open=!!x;
        else if(cmd==='reset')reset();
        else if(cmd==='metres'&&x>=lo&&x<=hi){
            if(selected?.up&&selected!==focus)target(selected,true,true);
            manual=true;goal=x;open=true;pan=[0,0,0];
        }
        else if(cmd==='element'&&frame?.samples?.[x]){
            chosen={atom:frame.samples[x],material:frame.medium};
        }
        else if(cmd==='focus')target(selected,true);
        else if(cmd==='result')target(matches[x],true);
        else if(cmd==='nearby')target(nearby[x],true);
        else if(cmd==='nextPin')target(waypoints[x],true);
        else if(cmd==='pin'&&selected){
            const at=waypoints.findIndex(a=>same(a,selected));
            if(at>=0)waypoints.splice(at,1);
            else {waypoints.unshift(selected);if(waypoints.length>8)waypoints.pop();}
            savePoints();
        }else if(cmd==='clear'){waypoints=[];selected=null;savePoints();}
        else if(cmd==='moving'){
            if(moving&&savedAngle){
                ({focus,goal,pitch,yaw,manual,swing,pan,selected}=savedAngle);
                moving=false;savedAngle=null;
            }else{
                // The apparent pitch of the helix is from the projection
                // of the physical Galactic drift. Do not rescale velocity.
                savedAngle={focus,goal,pitch,yaw,manual,swing,pan,selected};
                focus=landmark('sol');selected=null;swing=false;manual=true;
                pan=[0,0,0];moving=true;goal=Math.log10(13*au);
                const d=unit(local(sceneAt(state.view,state.coast,focus).basis,drift({days:1})));
                yaw=Math.atan2(d[0],d[2])+.055;pitch=Math.asin(d[1])+.026;
            }
        }
        else if(cmd==='grid')axial=!axial;
        else if(cmd==='style')style=bound(Math.round(x),0,2);
        else if(cmd==='turn'){
            if(swing)pitch=frame?.pitch??pitch;
            swing=false;yaw-=x*4.2;pitch=bound(pitch+y*3.1,-PI*.4999,PI*.4999);
        }
        else if(cmd==='move'&&frame){
            const {W,H,px,w,axis}=frame;
            if(frame.tile>.5&&w>.04&&frame.sc.surface){
                // Use the last centre even when several pointer events
                // arrive between frames. The camera in the world stays put.
                const sc=sceneAt(state.view,state.coast,focus);
                focus=panGround(sc,axis,x*W/px,y*H/px,w);
                pan=[0,0,0];
            }else pan=vadd(pan,frame.spin(x,y)).map(v=>bound(v,-2.5,2.5));
            manual=true;
        }else if(cmd==='tap'||cmd==='centre'){
            const item=nearest(x,y);
            if(item)target(item,cmd==='centre');
            else selected=null;
        }else if(cmd==='zoom'||cmd==='scale'||cmd==='level'){
            manual=true;open=true;
            if(cmd==='zoom')goal=bound((goal??scale??1.7)-bound(x,-5,5)*.165,lo,hi);
            if(cmd==='scale')goal=lo+bound(x)*(hi-lo);
            if(cmd==='level'&&levels[x]){
                const r=frame?.sc.body.radius??6371000;
                moving=false;savedAngle=null;
                goal=Math.log10(x===3?Math.max(.001,r*2.9):levels[x][1]);
                if(x>=4){
                    if(x===4){pitch=.46;yaw=.59;}
                    swing=false;
                    focus=landmark('sol');
                    selected=null;
                }else {
                    if(selected?.up)focus=selected;
                    if(!selected&&focus?.body.index===1&&x<3){focus=null;swing=false;}
                    if(x===3&&focus?.body?.index===1&&!selected){
                        focus=null;goal=Math.log10(sceneAt(state.view,state.coast).body.radius*2.9);
                    }
                }
                if(x===2){
                    const place=sceneAt(state.view,state.coast,focus);
                    if(place.body.index===0&&place.up[1]>0&&Math.hypot(place.up[0],place.up[2])*place.body.radius<100)
                        goal=Math.log10(310);
                }
                pan=[0,0,0];
            }
        }
        invalidate();
    }
    // Redraw local moving maps at a bounded cadence. A stationary map
    // needs no redraw except while the user is turning or zooming.
    const update=()=>{
        if(closed)return;
        layout();
        if(!active)return;
        const v=state.view,s=v.space,physics=(s??v).physics;
        const pose=[v.visitId,v.yaw,v.y,v.frame?.[1],s?.anchor,s?.delta,s?.days??v.orbitDays,s?.span,
            physics?.fine,physics?.epoch?.age,physics?.time,physics?.web,state.scenery?.length,
            v.boat?.x,v.boat?.z,v.boat?.yaw,state.frozen,state.cursor].join('|');
        if(frame&&previousPose===pose&&(frame.w>.002||frame.sc.body.type!==1))return;
        previousPose=pose;
        const interval=frame?.w>ly?220:96,remaining=interval-(performance.now()-prior);
        if(!frame||remaining<=0)invalidate();
        else if(!timer)timer=setTimeout(()=>{timer=0;invalidate();},remaining);
    };
    addEventListener('resize',invalidate);
    const ticker=setInterval(()=>{
        clock();
        if(active&&frame&&frame.w<1.5e-6&&!state.frozen&&
            frame.sc.space.physics?.fine==null&&(state.view.space?.days??state.view.orbitDays)==null)invalidate();
    },246);
    invalidate();
    function selectSample(item){
        if(!item){send({probe:'miss'});return;}
        if(key!==state.view.visitId||scale==null){reset();key=state.view.visitId;}
        target(item,true,true);
        speed=0;open=true;goal=-3;pan=[0,0,0];
        invalidate();send({probe:'hit'});
    }
    function inspect({x,y},viewer){
        if(state.view.space)selectSample(spacePick(state.view,x,y));
        else viewer.inspect(x,y);
    }
    function applyFocus(viewer){
        const item=focus??(selected?.up?selected:null);
        const mark=item&&{index:item.body.index,up:item.up,h:item.h,extract:item.extract,building:item.building};
        viewer.world({key:'world:focus',x:goal??scale,y:0,mark,chosen});
    }
    return {input,update,inspect,applyFocus,samplePage,setField:sky.setField,sample:p=>selectSample(coastPick(state.view,p)),close(){
        closed=true;cancelAnimationFrame(raf);clearTimeout(timer);clearTimeout(waterTimer);
        clearInterval(ticker);removeEventListener('resize',invalidate);
        relief?.close();root.remove();
    }};
}
