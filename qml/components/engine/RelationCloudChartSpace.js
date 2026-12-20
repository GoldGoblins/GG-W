// A chart is a second observer. Its centre has a body-local displacement,
// never one absolute position. This keeps local detail while the carrier
// moves across units ranging from metres to cosmological distances.
import {bodies,bodyFrame,current,drift,relative,positionAt,planetOffset,ly,pc,au,horizon,
    world,surfaceRadius,screenRay,groundRadius,lookup,observed} from './RelationCloudCosmos.js';
import {planckLength,widthText} from './RelationCloudScale.js';
import {pins} from './RelationCloudAdventure.js';
import {radius,localSite,localXZ,terrain as homeTerrain,siteOffset,seaFloor,oceanCap} from './RelationCloudPlanet.js';
import {terrain,envelope} from './RelationCloudSurface.js';
import {beaconPoint,beacon,eaves,pier,cottages,islandHeight,berth,sloop} from './RelationCloudSceneCamera.js';
import {townPlan,urban} from './RelationCloudCities.js';
import {sampleBed,surfaceEdit} from './RelationCloudSediment.js';
import {findPlace} from './RelationCloudGeography.js';
import {survey} from './RelationCloudSurvey.js';

export const PI=Math.PI, turn=PI*2, lo=Math.log10(planckLength), hi=Math.log10(horizon*2.85);
export const bound=(x,min=0,max=1)=>Math.max(min,Math.min(x,max));
export const ease=x=>bound(x)**2*(3-2*bound(x));
export const ramp=(a,b,x)=>ease((x-a)/(b-a));
export const vadd=(p,q,k=1)=>[p[0]+q[0]*k,p[1]+q[1]*k,p[2]+q[2]*k];
export const vmul=(p,k)=>[p[0]*k,p[1]*k,p[2]*k];
export const norm=p=>Math.hypot(...p);
export const vdot=(p,q)=>p[0]*q[0]+p[1]*q[1]+p[2]*q[2];
export const vcross=(p,q)=>[p[1]*q[2]-p[2]*q[1],p[2]*q[0]-p[0]*q[2],p[0]*q[1]-p[1]*q[0]];
export const unit=p=>vmul(p,1/(norm(p)||1));
export const local=(basis,p)=>basis.map(a=>vdot(p,a));
export const global=(basis,p)=>vadd(vadd(vmul(basis[0],p[0]),basis[1],p[1]),basis[2],p[2]);
export const xyz=[[1,0,0],[0,1,0],[0,0,1]];
export const cap=s=>(s?s[0].toLocaleUpperCase('sv')+s.slice(1):'');
export function spanText(w){
    if(w<1e5)return widthText(w);
    const [u,s]=w>1e8*ly?[ly*1e9,'md ljusår']:w>1e5*ly?[ly*1e6,'mn ljusår']:
        w>ly*.05?[ly,'ljusår']:w>au*.05?[au,'AU']:[1e3,'km'];
    return Number((w/u).toPrecision(3)).toString().replace('.',',')+' '+s;
}
export function chartFrame(up,hint=xyz[0]){
    const axis=Math.abs(vdot(up,hint))<.998?hint:Math.abs(up[2])<.998?xyz[2]:xyz[1];
    const back=unit(vcross(axis,up));
    return [vcross(up,back),up,back];
}
// Basis in which the map surface is stationary while the stars move.
export function observer(view,coast){
    if(view.space)return view.space;
    return {days:view.orbitDays,physics:view.physics,anchor:0,delta:vmul(view.frame[1],radius+(view.y??0)-(coast?.[17]??0))};
}
export function surfaceFrame(body,space){return body.index===0?xyz:bodyFrame(body,space)??xyz;}
export function landmark(key){
    const pin=pins.find(t=>t.id===key);
    if(pin)return {name:pin.title,body:bodies[0],up:pin.up,travel:key,pin:true};
    const body=lookup(key);
    return body&&{name:cap(body.label??body.name),body,travel:body.index===0?'öar':key};
}
// The opaque colour buffer encodes one of these material classes. A
// mineral or polymer below the asset's resolution is a reference example.
const classes=[
    null,['timber','Trä'],['leaf','Blad'],['quartz','Berg · kvartsprov'],
    ['leaf','Strå'],['unknown','Lampa'],['timber','Båtskrov · trä'],['timber','Tyg · fiberprov'],
    ['timber','Bark'],['timber','Bräda'],['timber','Flätverk'],['timber','Rep · fiberprov'],
    ['timber','Segel · fiberprov'],['timber','Rigg · fiberprov'],['leaf','Blomblad'],['leaf','Gräs'],
    ['copper','Mässing · kopparprov'],['unknown','Glöd'],['lime','Murverk · kalkprov'],
    ['quartz','Optiskt glas · kiseloxidprov'],['unknown','Rörligt objekt'],
    ['water','Havsvatten'],['quartz','Sand · kvartsprov'],['quartz','Klipphäll · kvartsprov'],
    ['leaf','Markvegetation'],[null,'Mark']
];
export function surfaceTarget(body,u){
    // Use the spherical address of this sample, including planetary rotation,
    // when the user turns a hit into a flight destination.
    const lat=Math.atan2(u[1],Math.hypot(u[0],u[2]))*360/turn;
    const lon=Math.atan2(u[2],-u[0])*360/turn;
    return 'yta '+body.name+' '+lat.toFixed(10)+' '+lon.toFixed(10);
}
export function coastPick(view,pick){
    if(!pick||view.visitId!==pick.visit||view.space||!classes[pick.id]||
       !Number.isFinite(pick.h)||!Array.isArray(pick.up)||Math.abs(norm(pick.up)-1)>1e-6)return null;
    const [kind,source]=classes[pick.id];
    return {name:source,body:bodies[0],up:pick.up,h:pick.h,
        travel:surfaceTarget(bodies[0],pick.up),extract:kind?{kind,source}:null};
}

// Use the flight ephemeris and ray with the same time and point of view.
// Refine the near root against the body's own terrain and ellipsoid.
export function spacePick(view,x,y){
    const space=view.space;
    if(!space||!view.frame||space.span||space.band||!Number.isFinite(x+y))return null;
    const ray=screenRay(view,2*x-1,1-2*y);
    let best=Infinity,item;
    const candidates=[current(space),...bodies.slice(1).filter(o=>o.type>0&&o.type<6)];
    for(const body of candidates){
        if(!body.radius)continue;
        const p=relative(body,space),along=vdot(ray,p);
        if(along<=0||along-body.radius*1.5>=best)continue;
        const axis=vadd(vmul(ray,along),p,-1),b=norm(axis);
        if(b>body.radius*1.5)continue;
        let r=body.radius,dir;
        for(let i=0;i<8;i++){
            const dz=Math.sqrt(Math.max(0,(r-b)*(r+b)));
            dir=unit(vadd(axis,ray,-dz));
            const h=groundRadius(body,dir,space);
            if(Math.abs(r-h)<1e-4)break;
            r=h;
        }
        if(b>=r)continue;
        const dist=along-Math.sqrt((r-b)*(r+b));
        if(dist<0||dist>=best)continue;
        const up=unit(local(surfaceFrame(body,space),dir));
        item={body,up,travel:surfaceTarget(body,up),h:r-surfaceRadius(body,dir,space),name:cap(body.label??body.name)};
        best=dist;
    }
    return item;
}

export function centre(space,focus){
    if(!focus)return space;
    const o=focus.body;
    let delta=[0,0,0];
    if(focus.up){
        const u=global(surfaceFrame(o,space),focus.up);
        delta=vmul(u,surfaceRadius(o,u,space)+(focus.h??0));
    }
    return {anchor:o.index,deep:o.index<0?o:null,days:space.days,delta,physics:space.physics};
}
const obliquity=23.43929111*PI/180,cb=Math.cos(obliquity),sb=Math.sin(obliquity);
const ecliptic=[[1,0,0],[0,-sb,cb],[0,-cb,-sb]].map(world);
export function sceneAt(view,coast,focus){
    const player=observer(view,coast),s=centre(player,focus),o=current(s);
    const axes=surfaceFrame(o,s),dist=norm(s.delta);
    const up=dist?unit(local(axes,s.delta)):[0,1,0];
    const localAxes=chartFrame(up,focus?.eastHint);
    // Keep an unanchored solar-system chart in the J2000 ecliptic frame.
    // The local horizon of a land observer remains body-fixed.
    const basis=!dist&&o.index===1?ecliptic:localAxes.map(a=>global(axes,a));
    const surface=dist>0&&dist<o.radius*7&&o.type<=5&&!envelope(o);
    const offset=focus?vadd(relative(current(player),s),player.delta):[0,0,0];
    const soil=o===current(player)?(view.space?view.space.soil:view.soil):null;
    return {player,space:s,body:o,coast,axes,up,basis,localAxes,dist,surface,focus,soil,
        self:local(basis,offset),alt:dist-surfaceRadius(o,s.delta,s)};
}
// Keep the centre on the carrier's surface when the chart is translated.
// The exponential map has a well-defined tangent limit at distance zero.
export function surfacePoint(scene,x,z){
    const r=Math.hypot(x,z),a=r/scene.body.radius,k=r?Math.sin(a)/r:0;
    return global(scene.localAxes,[x*k,Math.cos(a),z*k]);
}
// Translate the centre on the sphere and parallel-transport the horizontal
// axis. This also handles a drag across a pole or the date line. Project
// vertical screen motion onto the ground, limiting magnification edge-on.
export function panGround(sc,axis,dx,dy,w){
    const sine=axis[2][1],k=dy*(sine<0?-1:1)/Math.max(.22,Math.abs(sine));
    const x=-w*(axis[0][0]*dx+axis[0][2]*k),z=-w*(axis[0][2]*dx-axis[0][0]*k);
    const up=unit(surfacePoint(sc,x,z));
    const east=sc.localAxes[0];
    const eastHint=unit(vadd(east,vadd(sc.up,up),-vdot(east,up)/(1+vdot(sc.up,up))));
    const h=surfaceSample(sc)(up,Math.max(.0001,w/128));
    return {body:sc.body,up,h,eastHint,name:'Kartcentrum',travel:surfaceTarget(sc.body,up)};
}

export function surfaceSample(scene){
    const {coast:g,body:o,space:s}=scene;
    if(o.index===0)return (u,d,info)=>{
        const lagoon=g&&u[1]>0&&Math.hypot(u[0],u[2])*radius<95;
        let h;
        if(lagoon)h=islandHeight(g,u[0]*radius,u[2]*radius)-g[17]+
            (scene.soil?sampleBed(scene.soil,u[0]*radius,u[2]*radius):0);
        else h=u[1]>oceanCap?seaFloor(u):homeTerrain(u);
        if(info){info.base=h;info.water=h<0?-1:0;info.home=true;info.lagoon=!!lagoon;}
        return h;
    };
    const f=terrain(o,s,scene.urban);
    return (u,d,info={})=>{
        const h=f(u[0],u[1],u[2],info,d);
        const change=scene.soil?.body===o.name?surfaceEdit(scene.soil,...u):0;
        return h+change+(info.water?Math.min(0,info.base):0);
    };
}
export function reliefPoint(scene,u,h){
    const r=surfaceRadius(scene.body,global(scene.axes,u),scene.space);
    return local(scene.localAxes,vadd(vmul(u,r+h),vmul(scene.up,scene.dist),-1));
}

// Architectural footprints come from the same lots, harbour and lighthouse
// constants as the rendered settlement. Heights of block miniatures are
// schematic. Roads follow the actual junction paths in the town plan.
export function miniatures(sc,w,add,road){
    if(sc.body.index!==0||w>15000)return;
    const g=sc.coast,site=localSite(sc.up),city=urban(site),bed=surfaceSample(sc);
    const anchor=(up)=>reliefPoint(sc,up,bed(up,1));
    if(g&&sc.up[1]>0&&Math.hypot(sc.up[0],sc.up[2])*radius<100+w&&w<1500){
        const position=(x,z)=>[x/radius,Math.sqrt(1-(x*x+z*z)/radius**2),z/radius];
        const turn=local(sc.localAxes,xyz[0]),bearing=-Math.atan2(turn[2],turn[0]);
        for(const [x,z,r,a] of cottages)add(anchor(position(x,z)),2*r,2*r,eaves,bearing-a,'hydda');
        if(g.length===42)for(let i=0;i<2;i++){
            const [x,z]=beaconPoint(g,i);
            add(anchor(position(x,z)),beacon.foot*2,beacon.foot*2,beacon.top,0,'fyr',beacon);
        }
        const u=position((pier.start+pier.end)/2,pier.z);
        add(reliefPoint(sc,u,pier.height-.18),pier.end-pier.start,2*pier.half,.18,bearing,'brygga');
        const t=sc.scenery;
        for(let i=0;i<t?.length;i+=8){
            const x=t[i+1],z=t[i+3];
            if(Math.hypot(x-radius*sc.up[0],z-radius*sc.up[2])>.75*w+6)continue;
            const p=reliefPoint(sc,position(x,z),t[i+2]),a=t[i+4],h=t[i+5],b=t[i+6],d=t[i+7];
            if(t[i]===1){
                const crown=local(sc.localAxes,[a-x,h-t[i+2],b-z]);
                add(p,d,d,crown[1],x+z,'palm',crown);
            }else if(t[i]===2)add(p,a*2,b*2,h*2,bearing-d,'sten');
            else add(p,a*2,b*2,h,0,'parasoll');
        }
    }
    const boat=sc.boat??berth;
    const u=boat.frame?.[1]??[boat.x/radius,Math.sqrt(Math.max(0,1-(boat.x**2+boat.z**2)/radius**2)),boat.z/radius];
    if(norm(vadd(u,sc.up,-1))*radius<w*.75+5){
        const e=local(sc.localAxes,boat.frame?.[0]??xyz[0]);
        add(reliefPoint(sc,u,sloop.waterline),sloop.length,sloop.beam,sloop.scale*2.95,
            -Math.atan2(e[2],e[0])-boat.yaw-PI/2,'båt',sloop);
    }
    if(!city)return;
    const {lots,gardens,links}=townPlan(city);
    const [cx,cz]=localXZ(site,sc.up);
    const east=local(sc.localAxes,site.east),angle=-Math.atan2(east[2],east[0]);
    const point=(x,z)=>anchor(siteOffset(site,x,z));
    const near=(x,z)=>Math.abs(x-cx)<w*.78+21&&Math.abs(z-cz)<w*.78+21;
    for(const l of lots)if(near(l.x,l.z))
        add(point(l.x,l.z),l.size*23,l.size*19,l.size*(3.25*l.height+2.6),angle+l.angle,'hus');
    for(const [x,z] of gardens)if(near(x,z))add(point(x,z),14,14,4,angle,'lund');
    if(near(0,-23))add(point(0,-23),20,22,18,angle,'hall');
    for(const {a,b,main} of links??[])if(near(...a)||near(...b))
        road(point(...a),point(...b),main?9:5);
}
export function parentOf(o){
    return o.host??(o.satellite?bodies[o.parentIndex]:
        o.elements||o.spk||o.comet||o.periodDays?bodies[1]:null);
}
const years=365.25;
// The moving frame uses the same local Galactic velocity as the flight
// solver. Subtract the primary at each time in the corotating view only.
// Emit a past and a future half, sharing the exact current state.
export function chartTrack(o,days,moving=false,span=years,count=100){
    const parent=parentOf(o);
    const driftSun=moving&&(parent===bodies[1]||parent?.elements||o.index===1);
    const here={days},start=positionAt(o,here),base=drift(here);
    const relative0=o.host?planetOffset(o,here):parent?vadd(start,positionAt(parent,here),-1):[0,0,0];
    const duration=moving?span:o.comet?Math.min(span*3,80*years):
        o.periodDays||o.period||span;
    const points=[];
    for(let i=-count;i<=count;i++){
        const d=days+i*duration/(2*count);
        if(!i){points.push([0,0,0,days]);continue;}
        if(!o.host&&!o.satellite&&!o.spk&&(d< -73048.5||d>18262.5))continue;
        const t={days:d};
        let off;
        if(o.host)off=vadd(planetOffset(o,t),relative0,-1);
        else if(parent&&!moving)off=vadd(vadd(positionAt(o,t),positionAt(parent,t),-1),relative0,-1);
        else off=vadd(positionAt(o,t),start,-1);
        if(driftSun)off=vadd(off,vadd(drift(t),base,-1));
        points.push([...off,d]);
    }
    return points;
}
export function cameraBasis(yaw,pitch){
    const sx=Math.sin(yaw),cx=Math.cos(yaw),sy=Math.sin(pitch),cy=Math.cos(pitch);
    return [[cx,0,-sx],[-sx*sy,cy,-cx*sy],[sx*cy,sy,cx*cy]];
}
export function chartStep(w,n=8){
    const e=10**Math.floor(Math.log10(w/n)),k=w/n/e;
    return (k<1.6?1:k<3.6?2:5)*e;
}
export function pointOf(scene,item){
    // Do not turn floating point cancellation into a phantom displacement
    // of the point being inspected, especially on the way below a nanometre.
    if(item===scene.focus)return [0,0,0];
    const d=relative(item.body,scene.space);
    if(!item.up)return local(scene.basis,d);
    if(item.body.index===scene.body.index&&item.body.index>=0){
        const dir=global(scene.axes,item.up);
        const deltaH=surfaceRadius(scene.body,dir,scene.space)+(item.h??0)-scene.dist;
        const chord=vadd(item.up,scene.up,-1);
        return local(scene.localAxes,vadd(vmul(chord,scene.dist),item.up,deltaH));
    }
    const dir=global(surfaceFrame(item.body,scene.space),item.up);
    return local(scene.basis,vadd(d,dir,surfaceRadius(item.body,dir,scene.space)+(item.h??0)));
}
export function earthPoint({lon,lat,name}){
    const c=Math.cos(lat*PI/180);
    const up=[-c*Math.cos(lon*PI/180),Math.sin(lat*PI/180),c*Math.sin(lon*PI/180)];
    return {name,body:bodies[9],up,district:true,travel:'jorden '+lat.toFixed(7)+' '+lon.toFixed(7)};
}
export function searchChart(query){
    const text=query.trim().toLowerCase();
    if(!text)return [];
    const ll=/^(?:jorden\s+)?([+-]?\d+(?:\.\d+)?)°?(?:\s*[,;]\s*|\s+)([+-]?\d+(?:\.\d+)?)°?$/.exec(text);
    if(ll&&Math.abs(+ll[1])<=90&&Math.abs(+ll[2])<=180)
        return [earthPoint({name:ll[1]+'°  '+ll[2]+'°',lat:+ll[1],lon:+ll[2]})];
    const exact=landmark(text);
    const list=exact?[exact]:[];
    // Bookmarks for a comparable flight across three land-cover classes.
    // Searching still returns the gazetteer hits, including towns with
    // these names. Samples are tied to the coordinate, never to the label.
    const sites=[
        ['Białowieża · skog','bialowieza|białowieża|bialowieża',52.75,23.88],
        ['Anderna · högfjäll','anderna|andes',-32.677,-70.028],
        ['Bali · hav','bali',-8.798,115.106]
    ];
    for(const [name,alias,lat,lon] of sites)if(text.length>=3&&alias.split('|').some(a=>a.startsWith(text)))
        list.push(earthPoint({name,lon,lat}));
    const city=text.length>=3&&findPlace(text.replace(/^jorden +/,''));
    if(city){
        const town=earthPoint(city);
        if(town.name===exact?.name)town.name+=' · ort';
        list.push(town);
    }
    const add=t=>{
        if(!list.some(o=>o.travel===t.travel))list.push(t);
        return list.length>=8;
    };
    for(const p of pins)if((p.title+' '+p.id).toLowerCase().includes(text)&&add(landmark(p.id)))return list;
    for(const body of bodies)if((body.name+' '+(body.label??'')).toLowerCase().includes(text)&&
        add({name:cap(body.label??body.name),body,travel:body.name}))return list;
    if(survey&&text.length>=3)for(const item of survey.find(text,8,false)){
        const body=observed(-item.index-1);
        if(add({name:body.name,body,travel:'post '+body.name}))break;
    }
    return list;
}
