// The original lagoon occupies the +Y cap. Positions in its charts are
// projected metres at sea level. The moving tangent frame has no longitude
// seam or privileged pole. Store it with the pose for preview handoffs.
import {plantNamed} from './RelationCloudFlora.js';
import {legends,relic} from './RelationCloudLegends.js';
import {harbour,approach as berthDistance} from './RelationCloudFleet.js';
import {cities} from './RelationCloudCities.js';
import {approach,earthRadius} from './RelationCloudCosmos.js';
export const radius=earthRadius, divisions=96;
export const nearLagoon=up=>up[1]>0&&Math.hypot(up[0],up[2])*radius<82;
const capLimit=d=>Math.sqrt(1-(d/radius)**2);
export const oceanCap=capLimit(4400);
const outerCap=capLimit(8400),siteLimit=capLimit(2601);
const norm=a=>Math.hypot(...a);
const unit=a=>{const r=norm(a);return a.map(v=>v/r);};
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];

export function planetFrame(x,z,hemisphere=1){
    const up=[x/radius,hemisphere*Math.sqrt(Math.max(0,1-(x*x+z*z)/(radius*radius))),z/radius];
    const east=up[1]===0&&up[0]===0?[1,0,0]:unit([up[1],-up[0],0]);
    return [east,up,cross(east,up)];
}

export function travel(frame,dx,dz,altitude,bodyRadius=radius){
    const distance=Math.hypot(dx,dz);
    if(!distance)return frame;
    const [east,up,south]=frame;
    const angle=distance/(bodyRadius+Math.max(0,altitude));
    const s=Math.sin(angle),c=Math.cos(angle);
    const tangent=east.map((x,i)=>(dx*x+dz*south[i])/distance);
    const next=unit(up.map((x,i)=>c*x+s*tangent[i]));
    // Parallel transport along the great circle, then remove roundoff.
    const right=east.map((x,i)=>x+dx/distance*((c-1)*tangent[i]-s*up[i]));
    const back=unit(cross(right,next));
    return [cross(next,back),next,back];
}

export function pace(altitude,sprint){
    // Leave walking and low passes precise. At orbital distances a given
    // angular turn takes roughly the same time as the radius increases.
    // Stop accelerating in deep space so a held key cannot grow the
    // coordinates exponentially. Distance and altitude stay unrestricted.
    return (sprint?4:1)*(1+.12*Math.min(radius,Math.max(0,altitude-6)));
}

function hash(i,j,k){
    let h=Math.imul(i,374761393)^Math.imul(j,668265263)^Math.imul(k,1274126177);
    h=Math.imul(h^(h>>>13),1274126177);
    return ((h^(h>>>16))>>>0)/2147483648-1;
}
const smooth=x=>x*x*(3-2*x);
function noise(x,y,z){
    const a=Math.floor(x),b=Math.floor(y),c=Math.floor(z);
    const u=smooth(x-a),v=smooth(y-b),w=smooth(z-c);
    const line=(j,k)=>hash(a,j,k)*(1-u)+hash(a+1,j,k)*u;
    return ((1-v)*line(b,c)+v*line(b+1,c))*(1-w)+((1-v)*line(b,c+1)+v*line(b+1,c+1))*w;
}

// The pole runs across the lagoon's sky. +Y remains the original equatorial
// beach. Locations are bearings on this invented world, not Earth coordinates.
const rad=Math.PI/180;
const polar=[.8682431421244593,0,-.49613893835683387];
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const ramp=(a,b,x)=>smooth(Math.min(1,Math.max(0,(x-a)/(b-a))));
const landmarks=[
    ['öken',23,30,'desert',14,57],['aggraba',19,68,'oasis',11,47],
    ['amazonas',-7,54,'jungle',12,48],['norden',62,38,'north',14,58],
    ['nordpolen',90,0,'ice',8,44],['sydpolen',-90,0,'ice',9,46],
    ['stäpp',-32,29,'steppe',5,34],['berg',-43,53,'alpine',26,82],
    ['grekland',37,54,'greek',10,49],['rom',45,27,'roman',12,58],
    ['vingård',37,23,'wine',6,42],['äng',48,47,'meadow',4,28],
    ['skog',52,69,'forest',3,20],['åker',43,64,'oats',5,34],
    ['fjord',66,56,'fjord',27,77]
];
function site([name,lat,lon,kind,lift,back],city){
    const a=lat*rad,b=lon*rad,s=Math.sin(b),c=Math.cos(b);
    const east=[polar[2]*c,-s,-polar[0]*c];
    const up=unit([polar[0]*Math.sin(a)+polar[2]*s*Math.cos(a),c*Math.cos(a),
        polar[2]*Math.sin(a)-polar[0]*s*Math.cos(a)]);
    return {name,kind,lift,back,east,up,south:cross(east,up),city};
}
export const places=landmarks.map(row=>site(row));
// Locations on this planet's land masses, in chart latitude and longitude.
const ports={
    kelter:[49.62,-54.58],goter:[39,-75],egypten:[26.76,40.32],turkar:[31.52,44.32],
    fenicier:[20.76,91.42],atlantis:[-14.86,-151.42],fariseer:[26.14,-9.52],nordbor:[61.34,-31],
    barbarer:[32.62,144.42],tatarer:[26.96,77.26],mongoler:[-30.62,91.58],azteker:[21,-134],
    pueblo:[34,-142],indien:[-17.1,101.26],inuiter:[74.2,-96.74],sändebud:[-49.72,-171.74],
    nürnberg:[42.86,-41.42],nördlingen:[45.38,-63.84],sumer:[-37.14,89.16],babylon:[22.76,20.84],
    lyshamn:[-57.72,75.32],agartha:[57,53]
};
export const settlements=cities.map(c=>site([c.key,...ports[c.key],'town',2.1,15],c));
// The long axis of each of the four relay temples aims along the great
// circle to Poseidon's vault, whose outgoing axis points back to Sais.
for(const r of legends){
    r.owner=places.concat(settlements).find(s=>s.name===r.site);
    r.angle=0;
}
for(const r of legends){
    if(!['janus','isis','athena','melqart','tidvatten'].includes(r.key))continue;
    const goal=relic(r.key==='tidvatten'?'isis':'tidvatten');
    const direction=siteOffset(goal.owner,goal.x,goal.z);
    const [east,,south]=travel([r.owner.east,r.owner.up,r.owner.south],r.x,r.z,0);
    r.angle=Math.atan2(dot(direction,east),dot(direction,south));
}
// [site, east, south, height above ground, scale, camera range, lift, pitch]
export const exhibits={
    'snäcka':['grekland',-6,19,.921,.41,.69,1.395,-.56,'shell'],
    'byst':['grekland',6,19,1.11,1.25,2.25,1.79,-.024,'demosthenes'],
    'växt':['rom',6.8,20,.18,1.6,2.42,1.28,-.11,'plant']
};
export const atlasText='@'+places.map(p=>p.name).join(' · @')+' · @1561 · @nördlingen · @grottan · @zeta · @städer · @stjärntecken · @porten · @agartha · @sommaräng · @passet · @barnen · @rödräv · @lodjur · @fennek · @jaguar · @stup · @glaciär · @savann · @djungel · @ravin · @krater · @vulkan · @öar · @camelot · @dee · @janus · @flotta · @morgan · @pirater · @skattkammarön · @båt · @spelare · @racer · @varg · @torget · @druvor · @delfin · @stim · @snäcka · @byst · @växt · @växter · @rymd · @moln · @molnkant · @åska · @tryck 1020 995 85 293 · @brasa · @gräv · @släpp · @regn · @dimma · @klart · R hem';
// One watchful animal by the forest trail. Other wolves follow the hunt.
export const lookout={x:0,z:25,yaw:.33};
export function visit(name){
    if(name.startsWith('växt ')){
        const form=plantNamed(name.slice(5));
        if(!form)return null;
        const wet=['pond','floating','water','bank','shallows'].includes(form.group);
        const floating=wet&&['pond','floating'].includes(form.group);
        const h=Math.max(.08,form.height),sea=form.group==='lagoon';
        const s=places.find(p=>p.name===(wet?'aggraba':'äng'));
        // The stock trail is centred 9 m south of the meadow. Use
        // the open verge beyond its grazing area for close inspection.
        const x=sea?-7.15:wet?-39:-.54,z=sea?-4.32:wet?25:21.5;
        const down=floating?1.12:h<.2?.75:.22;
        const distance=floating?Math.max(.15,h*1.65):Math.max(.115,1.52*h);
        const frame=sea?planetFrame(x,z+distance):travel([s.east,s.up,s.south],x,z+distance,0);
        const root=sea?0:remoteGround(siteOffset(s,x,z))-remoteGround(frame[1]);
        const lift=.51*h+distance*Math.tan(down)+root;
        return {frame,pitch:-down,lift,diving:sea,
            shoot:{id:form.id,site:sea?'lagun':s.name,x,z,yaw:1.55,distance:distance/Math.cos(down)}};
    }
    // A pin in the local chart travels to the same body-fixed normal.
    const locationMatch=/^yta hem ([+-]?[0-9.]+) ([+-]?[0-9.]+)$/.exec(name);
    if(locationMatch){
        const lat=+locationMatch[1],lon=+locationMatch[2];
        if(!(Math.abs(lat)<=90&&Math.abs(lon)<=180))return null;
        const a=lon*Math.PI/180,b=lat*Math.PI/180;
        const up=[-Math.cos(b)*Math.cos(a),Math.sin(b),Math.cos(b)*Math.sin(a)];
        const east=[Math.sin(a),0,Math.cos(a)];
        const south=[-Math.cos(a)*Math.sin(b),-Math.cos(b),Math.sin(a)*Math.sin(b)];
        const ashore=up[1]>0&&Math.hypot(up[0],up[2])*radius<93;
        return {frame:[east,up,south],ashore,lift:ashore?7:53,yaw:0,pitch:-1.22};
    }
    // Two bearings on the same coastal updraft, not a separate demo scene.
    if(name==='moln')return {frame:planetFrame(0,0),lift:1120,yaw:-1.08,pitch:.055};
    if(name==='molnkant')return {frame:planetFrame(-3630,324),lift:1340,yaw:-.514,pitch:.146};
    if(name==='porten'){
        const s=places.find(p=>p.name==='nordpolen');
        return {frame:travel([s.east,s.up,s.south],0,46,0),lift:8.45,pitch:-.43};
    }
    if(name==='grottan'){
        const s=places.find(p=>p.kind==='desert');
        return {frame:travel([s.east,s.up,s.south],-gorgeAxis(-180)+3,-176.43,0),lift:1.55,pitch:.015};
    }
    const aliases={sumerer:'sumer',sumerianer:'sumer',babylonier:'babylon',tartarer:'tatarer',ottomaner:'turkar',
        kyrkan:'nördlingen',kraterstad:'nördlingen',daniel:'nördlingen',nordlingen:'nördlingen',nurnberg:'nürnberg'};
    const town=settlements.find(p=>p.name===(Object.hasOwn(aliases,name)?aliases[name]:name));
    if(town){
        const church=name==='kyrkan',tower=town.name==='nördlingen'&&!church;
        const z=church?-16:name==='kraterstad'?710:tower?58:15;
        return {frame:travel([town.east,town.up,town.south],0,z,0),lift:name==='kraterstad'?579:1.64,
            pitch:name==='kraterstad'?-.61:tower?.32:-.04,inside:name==='agartha',nara:name==='lyshamn'};
    }
    const marker=relic(name);
    if(marker){
        const {owner:s,x,z,back,lift,pitch,angle}=marker;
        const c=Math.cos(angle),d=Math.sin(angle);
        const [e,u,b]=travel([s.east,s.up,s.south],x+d*back,z+c*back,0);
        const south=e.map((v,i)=>d*v+c*b[i]);
        return {frame:[cross(u,south),u,south],pitch,lift};
    }
    const port=harbour(name);
    if(port)return {frame:planetFrame(port.x,port.z+berthDistance(port)),lift:port.ashore?1.55:9.4,
        ashore:port.ashore,pitch:port.ashore?(port.key==='skattkammarön'?-.48:-.15):-.035};
    if(name==='båt')return {frame:planetFrame(-6.19,-4.58),lift:2.09,pitch:-.15};
    const trail=trails[name];
    if(Object.hasOwn(trails,name)){
        const [kind,x,z,lift,pitch]=trail,s=places.find(p=>p.kind===kind);
        return {frame:travel([s.east,s.up,s.south],x,z,0),lift,pitch};
    }
    if(name==='torget'){
        const s=places.find(p=>p.kind==='roman');
        return {frame:travel([s.east,s.up,s.south],0,15,0),lift:1.72,pitch:-.08};
    }
    if(name==='varg'){
        const s=places.find(p=>p.kind==='forest');
        const bearing=.90,range=1.57,dx=Math.sin(bearing),dz=-Math.cos(bearing);
        const [e,u,b]=travel([s.east,s.up,s.south],lookout.x+range*dx,lookout.z+range*dz,0);
        const back=e.map((v,i)=>dx*v+dz*b[i]);
        return {frame:[cross(u,back),u,back],lift:.80,pitch:-.175};
    }
    if(Object.hasOwn(exhibits,name)){
        const [site,x,z,,,range,lift,pitch]=exhibits[name],s=places.find(p=>p.name===site);
        return {frame:travel([s.east,s.up,s.south],x,z+range,0),pitch,lift};
    }
    if(name==='druvor'){
        const s=places.find(p=>p.kind==='wine');
        return {frame:travel([s.east,s.up,s.south],-.91,-.48,0),lift:.94,pitch:-.092};
    }
    if(name==='delfin')return {frame:planetFrame(-4.99,2.95),pitch:-.132,lift:1.32};
    if(name==='stim')return {frame:planetFrame(16,36.6),pitch:.145,lift:-2.06};
    const p=places.find(v=>v.name===name);
    if(!p)return approach(name);
    const frame=travel([p.east,p.up,p.south],0,p.back,0);
    return {frame,lift:p.lift,pitch:-Math.atan2(p.lift*.68,p.back)};
}

export function siteOffset(site,x,z){
    return unit(site.up.map((v,k)=>v*radius+site.east[k]*x+site.south[k]*z));
}
export function localSite(up){
    for(const site of places)if(dot(site.up,up)>siteLimit)return site;
    for(const site of settlements)if(dot(site.up,up)>siteLimit)return site;
    return null;
}
export function localXZ(site,up){
    const scale=radius/dot(site.up,up);
    return [dot(site.east,up)*scale,dot(site.south,up)*scale];
}

// Elevation is signed down to the deep seafloor. Four optional channels
// carry sand, tropical canopy, conifer and snow coverage into the shaders.
const trails={
    barnen:['desert',7,-148,1.44,-.16],
    rödräv:['north',5,-118,.69,-.12],lodjur:['forest',5,-118,.91,-.14],
    fennek:['desert',5,-118,.54,-.14],jaguar:['jungle',5,-118,1.05,-.14],
    sommaräng:['meadow',-29,-63,1.42,-.036],passet:['desert',7,-128,1.94,.035],stup:['alpine',7,-126,2.1,.09],
    glaciär:['ice',6,-136,2.1,.04],savann:['steppe',5,-114,2,.07],
    djungel:['jungle',7,-131,1.95,.02],ravin:['forest',7,-129,2,.035],
    krater:['steppe',373,-178,44,-.38],vulkan:['greek',-535,-316,176,-.49],
    öar:['greek',-491,275,111,-.22]
};
export const passes=['desert','alpine','ice','steppe','forest','jungle','fjord','north','oasis'];
export function gorgeAxis(v){
    return Math.sin(v*.016)*Math.min(67,Math.abs(v)*.075);
}
export function terrain(up,weights){
    const [x,y,z]=up;
    if(y>oceanCap){if(weights)weights.fill(0);return -32;}
    const lat=Math.abs(dot(polar,up));
    const n=f=>noise(x*f,y*f,z*f);
    const humid=noise(6*x+8,6*y,6*z+9);
    const band=lat+.048*humid;
    let desert=ramp(.21,.33,band)*(1-ramp(.47,.59,band))*ramp(-.64,.18,humid);
    let rain=1-ramp(.17,.32,band),pine=ramp(.62,.79,band)*(1-ramp(.88,.96,band));
    let ice=ramp(.931,.98,band);
    const base=noise(3.2*x+.37,3.2*y,3.2*z+.17)+.54*n(7);
    const ridge=n(15),hill=n(31),rock=n(79),fine=n(198);
    const shelf=base+.34*ridge+.15*hill+.065*rock+.028*fine-.21;
    const high=Math.max(0,shelf-.18);
    // Continental relief, then foothills and local ridges specified in
    // metres. Avoid stretching the metre-scale detail by the globe radius.
    const km=n(radius/1600),knoll=n(radius/226),crag=n(radius/54);
    const relief=.34+Math.min(1,high*2);
    let h=1480*shelf+high*high*1630+(.8+high*5)*n(413)+.36*n(1050);
    h+=relief*(118*km+21*knoll+6*crag+1.65*n(radius/13))+.19*n(radius/3);
    h+=desert*6*Math.sin(.056*radius*z+.033*radius*x+3*crag)*ramp(0,12,h);
    h+=ice*(520+340*ridge);
    // Broken escarpments form on one flank of folded mountain belts.
    // The same relief drives collision, water and vegetation placement.
    const fault=ramp(.16,.53,high)*ramp(-.04,.38,ridge+.42*rock);
    if(fault>0){
        const cut=knoll+.45*km+.135*crag;
        h+=fault*((113+73*rock)*ramp(.02,.105,cut)+39*ramp(.28,.36,cut));
    }
    // Scandinavian inlets run down submerged valleys to the sea.
    const inlet=ramp(.73,.88,lat)*(1-ramp(.90,.97,lat));
    h+=inlet*(1150*Math.abs(ridge)-940*Math.exp(-32*hill*hill));
    // A continuous moisture proxy differentiates rain forest, dry
    // tropical woodland, steppe and cooler uplands between named stops.
    let moisture=ramp(-.63,.65,humid+.34*hill-.21*ridge);
    rain*=.26+.74*moisture;
    desert*=1.-.56*moisture;
    const site=localSite(up);
    if(site){
        const [u,v]=localXZ(site,up),r=Math.hypot(u,v);
        const t=1-ramp(site.city?1720:1280,2600,r),k=site.kind;
        // Keep streets, habitats and trails in metres. Only the surrounding
        // valley grows. Noise uses the original site's own local chart.
        const local=f=>noise((site.up[0]+(site.east[0]*u+site.south[0]*v)/4096)*f,
            (site.up[1]+(site.east[1]*u+site.south[1]*v)/4096)*f,
            (site.up[2]+(site.east[2]*u+site.south[2]*v)/4096)*f);
        const rock=local(79),fine=local(198),hill=local(31);
        const dry=k==='desert'||k==='oasis',cold=k==='ice';
        const moistureTarget=k==='jungle'?.94:dry?.09:k==='steppe'?.13:cold?.33:.63;
        moisture+=t*(moistureTarget-moisture);
        desert+=t*(Number(dry)-desert);rain+=t*(Number(k==='jungle')-rain);
        pine+=t*(Number(['forest','north','fjord','alpine'].includes(k))-pine);
        ice+=t*(Number(cold)-ice);
        const rolling=5*rock+2*fine+.46*local(501)+.18*local(1396);
        const hills=15+rolling+22*hill;
        const pad=k==='roman'?1-ramp(50,90,r):1-ramp(33,82,r);
        let rise=11+rolling*.52+5*hill;
        if(dry)rise=12+4.8*Math.sin(.11*u+.047*v+rock)+1.4*rock+.6*fine;
        if(cold){
            const ridge=Math.max(0,rock+.32*fine-.08);
            rise=6.4+rolling*.31+17*ridge+28*ramp(18,70,-v)*Math.abs(fine+.57*rock);
        }
        if(k==='steppe')desert+=t*(.39-desert);
        if(k==='fjord'||k==='north'||k==='alpine'){
            const valley=Math.abs(u+14*Math.sin(v*.032)+7*fine+17*rock);
            const fjord=k==='fjord'?-10:k==='north'?4:12;
            rise=fjord+rolling*.62+ramp(18,96,valley)*(73+35*hill+24*rock+23*Math.abs(fine));
            if(k==='alpine')rise+=Math.max(0,-v-40)*.47;
        }else if(['wine','oats','meadow','steppe'].includes(k)){
            rise=12+rolling*.19+2.7*Math.sin(.044*u+.027*v);
            if(k==='meadow'){
                const verge=ramp(75,220,r);
                rise+=verge*(8.4*hill+3.1*rock+6.6*Math.sin(.014*u-.033*v));
                moisture+=t*(.56+.21*hill+.12*rock-moisture);
            }
        }else if(!cold){
            if(k==='greek')rise-=ramp(23,69,-u)*36;
            if(k==='oasis')rise-=ramp(28,38,-u)*(1-ramp(41,57,-u))*ramp(14,32,v)*26;
            if(k==='jungle')rise-=ramp(20,30,u+6*rock)*(1-ramp(35,47,u+6*rock))*26;
            rise+=(10+hills)*ramp(47,120,r);
        }
        if(['oasis','greek','roman','jungle','desert'].includes(k)){
            const protect=k==='jungle'?1-ramp(16,23,u):k==='oasis'?1-ramp(23,38,-u):1;
            // The forum and the approach sit on one level foundation.
            // Prevent the small terrain octave penetrating distant paving.
            const stone=k==='roman'&&Math.abs(u)<17.5&&v>-28&&v<56;
            rise+=pad*protect*(11+(stone?0:.035*fine)-rise);
        }
        // Keep the approach clear. Each valley has a winding channel,
        // erosion benches, near-vertical faces and isolated remnants.
        if(r>56){
            const gorge=passes.includes(k);
            const relief=gorge?1:k==='meadow'?.066:.34;
            const channel=u+gorgeAxis(v)+4*rock;
            const width=(k==='fjord'?47:dry?23:cold?36:31)+9*hill+6*rock;
            const bank=Math.abs(channel)-width+2.7*fine+1.5*crag;
            const top=(dry?64:cold?86:k==='jungle'?95:k==='steppe'?44:k==='fjord'?212:149);
            const escarpment=top*relief*(1+.44*rock+.17*fine+.27*knoll);
            const erosion=ramp(-.49,-.05,hill+.31*rock+(channel>0?.09:-.07));
            const shelf=ramp(-12,10,bank)*.13+ramp(4,12,bank)*.56+ramp(15,35,bank)*.17+
                .14*ramp(35,40,bank+6*rock);
            const tower=Math.hypot((u-36+6*rock)*.88,v+165)-12+1.6*fine;
            const spur=1-ramp(-5,3,tower);
            const approach=ramp(gorge?56:101,gorge?112:211,r);
            if(gorge&&v< -55&&k!=='fjord'){
                const flat=(1-ramp(-9,6,bank))*ramp(55,102,-v);
                const floor=12+.27*rolling+3.1*hill+.026*(-v-80);
                rise+=flat*(floor-rise);
            }
            rise+=approach*(escarpment*shelf*(.37+.63*erosion)+spur*top*.67*relief);
            if(gorge&&k!=='fjord')rise-=approach*3.2*(1-ramp(-15,3,bank));
        }
        const wild=ramp(95,720,r);
        rise+=wild*(26*knoll+5*crag+17*km);
        if(k==='north'||k==='fjord'||k==='alpine')
            rise+=wild*ramp(64,640,Math.abs(u))*(240+180*km+65*knoll);
        if(k==='town'||k==='roman'){
            const block=Math.max(Math.abs(u),Math.abs(v));
            const apron=1-ramp(1510,1660,r);
            const plaza=k==='town'?1:ramp(60,102,block);
            // Preserve a level foundation under contiguous city blocks.
            rise+=apron*plaza*(11-rise);
            if(k==='town'){
                const style=site.city.style;
                desert=style==='terrace'||style==='step'||style==='dome'?.73:.09;
                if(site.name==='nördlingen'){
                    const rim=r+26*hill+14*rock;
                    rise+=ramp(1190,1510,rim)*(395+61*knoll+57*crag)*(1-ramp(1560,2030,rim));
                }
                rain=0;pine=0;ice=site.name==='inuiter'?1:0;
            }
        }
        if(site.name==='nordpolen'){
            const opening=Math.hypot(u,v-27);
            rise+= (1-ramp(15,28,opening))*(9.6+.4*fine-rise);
        }
        if(k==='steppe'){
            const q=Math.hypot(u-373,v+326)+3.6*rock+1.3*fine;
            const bowl=-17+27*ramp(18,108,q)+46*ramp(91,127,q)-39*ramp(124,196,q);
            rise+=(1-ramp(162,248,q))*(bowl+rolling+.37*Math.abs(fine)*rock-rise);
        }
        if(k==='greek'&&u< -98){
            // A breached caldera with a submerged shelf and satellite islands.
            const a=u+535,b=v+526,q=Math.hypot(a,b)+9*rock+3*fine;
            const cone=256*(1-ramp(53,344,q))-137*(1-ramp(33,79,q));
            const breach=1-ramp(6,42,Math.abs(a-.47*b+7*hill));
            const stack=(x,z,r)=>1-ramp(r*.65,r,Math.hypot(u-x,v-z)+6*rock);
            const isles=89*stack(-420,-75,68)+63*stack(-622,53,82)+46*stack(-367,126,56)+
                79*stack(-715,-188,66)+52*stack(-285,-203,57)+38*stack(-465,172,53);
            const rim=cone*(1-.46*breach*ramp(17,70,b))+isles+rolling*1.76+7*knoll;
            const mask=(1-ramp(451,570,Math.abs(v+266)))*(1-ramp(297,426,Math.abs(a)));
            rise+=mask*(rim-18-rise);
        }
        if(cold&&v< -64){
            const split=Math.abs(u+gorgeAxis(v)+23+6*rock);
            rise-=ramp(69,140,-v)*(1-ramp(.39,3.8,split))*(20+9*hill);
        }
        // A small sheltered shelf on the existing oasis, in the same
        // elevation field used for collision, rendering and plant roots.
        if(k==='oasis'){
            const q=Math.hypot((u+39)*.84,v-26.5);
            const flat=1-ramp(3.43,6.17,q);
            rise+=flat*(-.061+.005*Math.cos(u*1.7+v*.63)-rise);
            moisture+=flat*(1-moisture);
        }
        h+=t*(rise-h);
    }
    if(weights){
        weights[0]=desert;weights[1]=rain;weights[2]=pine;weights[3]=ice;
        if(weights.length>4)weights[4]=moisture;
    }
    // Preserve the signed elevation across a wide coastal cell. Clamping
    // every negative vertex to the local shelf made even a narrow cape
    // occupy a whole cell when seen from orbit.
    return Math.max(-5400,h-(h+32)*ramp(outerCap,oceanCap,y));
}

export function planetVertex(axis,sign,i,j,weights){
    const p=[0,0,0];
    p[axis]=sign;p[(axis+1)%3]=i*2/divisions-1;p[(axis+2)%3]=j*2/divisions-1;
    const up=unit(p),h=terrain(up,weights),r=radius+h;
    return [up[0]*r,up[1]*r,up[2]*r,r/norm(p)];
}
// Keep the maximum sample interval below 51 cm at full Earth radius.
export const finest=262144;
export function seaFloor(up){
    if(up[1]>oceanCap)return -3-29*ramp(95,235,radius*Math.hypot(up[0],up[2]));
    let a=Math.abs(up[0])>Math.abs(up[1])?0:1;
    if(Math.abs(up[2])>Math.abs(up[a]))a=2;
    const factor=Math.abs(up[a]),sign=Math.sign(up[a]);
    const cell=k=>(up[(a+k)%3]/factor+1)*divisions*.5*finest;
    const x=cell(1),y=cell(2),i=Math.min(divisions*finest-1,Math.floor(x)),j=Math.min(divisions*finest-1,Math.floor(y));
    const u=x-i,v=y-j;
    const inv=(s,t)=>1/planetVertex(a,sign,(i+s)/finest,(j+t)/finest)[3];
    const reciprocal=(1-Math.max(u,v))*inv(0,0)+Math.min(u,v)*inv(1,1)+
        (u>v?(u-v)*inv(1,0):(v-u)*inv(0,1));
    return 1/(factor*reciprocal)-radius;
}
export function remoteGround(up){
    return Math.max(0,seaFloor(up));
}
