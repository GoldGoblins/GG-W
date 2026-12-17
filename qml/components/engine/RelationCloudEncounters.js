// Nearby population uses the same metre charts as terrain and the player.
// Adapted from game_engine_life.routine_state, WorldPopulation and
// game_engine_npc profiles. All state below is a function of one clock and
// the current command. No callbacks to the legacy renderer or simulation.
import {readRelic} from './RelationCloudLegends.js';
import {hail} from './RelationCloudFleet.js';
import {tale} from './RelationCloudCities.js';
import {radius,localSite,localXZ,lookout,gorgeAxis,remoteGround,siteOffset} from './RelationCloudPlanet.js';

export const interactionRadius=3.5;
const names=['Livia','Felix','Aelia','Severus','Cassia','Titus'];
const directions=[
    'Ställ dig med templet framför dig. Badhuset ligger till vänster.',
    'Gå rakt fram mellan marknadsstånden. Trappan leder upp till templet.',
    'Följ gränden till höger om templet så ser du arenan.',
    'Det finns försäljare på båda sidor om torget.',
    'Följ pelarna bort från templet om du vill ut i trädgården.',
    'Från torget syns akvedukten bortom husen.'
];
const approach=(a,b,f)=>a+(b-a)*f;
const clamp=x=>Math.min(1,Math.max(0,x));
const turn=(a,b,f)=>a+Math.atan2(Math.sin(b-a),Math.cos(b-a))*f;

// Six walkers on separated market lanes. A stop at each end, a continuous
// turn and a distance-driven gait, including when a region has unloaded.
function schedule(i,t){
    const side=i%2?1:-1,lane=i>>1,speed=1.25+.15*lane;
    // The market greeter patrols a short stretch by the arrival point.
    const x=side*(1.15+1.47*lane),start=i===1?12.36:4+.7*lane,end=i===1?13.92:24-1.6*lane;
    const travel=(end-start)/speed,half=travel+3;
    const phase=((t+4.1*i)%(2*half)+2*half)%(2*half),back=phase>=half,u=phase%half;
    const moving=u<travel,sign=back?-1:1,dist=Math.min(u,travel)*speed;
    return {id:i,name:names[i],x,z:back?end-dist:start+dist,
        yaw:-sign*Math.PI*.5+Math.PI*clamp((u-travel)/1.8),
        gait:dist*5.12,speed:moving?speed:0,activity:moving?'går':'vilar'};
}
export function resident(i,t,event){
    const age=t-event?.start;
    const time=t-(event?.delays?.[i]??0);
    if(event?.kind!=='roman'||event.id!==i||age<0)return schedule(i,time);
    const hold=6,p=schedule(i,time-Math.min(age,hold));
    if(age>=hold)return p;
    const f=clamp(Math.min(age,hold-age)*2.5);
    p.yaw=turn(p.yaw,Math.atan2(p.z-event.z,event.x-p.x),f);
    p.activity='pratar';p.speed=0;p.wave=f;
    return p;
}

// One guide at the clearing. Each excursion has the same initial and
// terminal pose. Evaluate either branch at the same tick, even backwards.
export function guide(t,event){
    const age=t-event?.start;
    if(event?.kind!=='forest'||!(age>=0&&age<14))return {...lookout,gait:-1};
    const side=event.side;
    const phase=Math.min(age,14-age);
    const u=clamp((phase-.65)/5.7),d=u*u*(3-2*u);
    const x=side*1.72*Math.sin(d*Math.PI),z=lookout.z-8*d;
    const heading=Math.atan2(8,side*1.72*Math.PI*Math.cos(d*Math.PI));
    const yaw=turn(lookout.yaw,heading+Math.PI*clamp((age-6.35)/1.3),clamp(phase/.65));
    return {x,z,yaw,gait:u>0&&u<1?d*54:-1};
}

// The same reversible path drives both silhouettes and the E target.
export function lanterns(t,event){
    const age=event?.kind==='lanterns'?Math.max(0,t-event.start):0;
    const d=Math.min(27.1,Math.max(0,age-1)*1.72),z=-150.6-d;
    const x=7+(3-gorgeAxis(-180)-7)*(d/27.1)+.57*Math.sin(d*Math.PI/13.55);
    const walking=d>0&&d<27.1;
    return {x,z,walking,gait:d*6.8,yaw:walking?Math.atan2(1,-.008+.132*Math.cos(d*Math.PI/13.55)):-Math.PI/2};
}

export function nearby(view,sea,t,event,alternative=false){
    if(!view?.frame||view.space||view.diving)return null;
    const up=view.frame[1],site=localSite(up);
    if(up[1]>0){
        const port=hail(up[0]*radius,up[2]*radius,view.y-sea);
        if(port)return {kind:'fleet',id:port.id,start:t};
    }
    if(!site)return null;
    const [u,v]=localXZ(site,up);
    const marker=readRelic(site.name,u,v);
    if(marker&&Math.abs(view.y-sea-remoteGround(up))<Math.max(4,marker.lift+1))
        return {kind:'legend',id:marker.key,start:t};
    if(Math.abs(view.y-sea-remoteGround(up))<4){
        const clue=site.name==='nördlingen'&&Math.hypot(u,v+19)<4.4?'kyrkan':
            site.kind==='desert'&&Math.hypot(u+gorgeAxis(-180)-3,v+180)<4.4?'grottan':
            site.name==='nürnberg'&&Math.hypot(u,v-12)<4.4?'nürnberg':'';
        if(clue)return {kind:'inscription',id:clue,clue,start:t,x:u,z:v};
        if(site.kind==='desert'){
            const q=lanterns(t,event);
            if(Math.hypot(u-q.x,v-q.z)<3.5)return {kind:'lanterns',id:0,start:event?.kind==='lanterns'?event.start:t};
        }
        if(site.city){
            const who=tale(site,u,v,t,event);
            if(who&&(view.inside||view.nara)&&who.id===0)who.clue=site.name;
            return who;
        }
    }
    if(!site||!['forest','roman'].includes(site.kind))return null;
    const [x,z]=localXZ(site,up),y=view.y-sea;
    let best=null,range=interactionRadius;
    for(let i=0;i<(site.kind==='forest'?1:names.length);i++){
        const p=site.kind==='forest'?guide(t,event):resident(i,t,event);
        const h=remoteGround(siteOffset(site,p.x,p.z))+(p.name?1.52:.74);
        const r=Math.hypot(x-p.x,z-p.z,y-h);
        if(!(r<=range))continue;
        // Reject lines of sight crossing the terrain. Roman lanes and
        // the forest guide path are clear of buildings, trees and rocks.
        let visible=true;
        for(let j=1;j<5;j++){
            const f=j/5;
            if(remoteGround(siteOffset(site,approach(x,p.x,f),approach(z,p.z,f)))>approach(y,h,f)){
                visible=false;break;
            }
        }
        if(!visible)continue;
        range=r;
        const side=alternative?-1:1;
        const text=p.name?p.name+' · '+directions[i]:
            'Vargen visar '+(side===1?'höger':'vänster')+' väg mot flocken.';
        // Carry only the six walk-clock offsets when replacing a command.
        // Dropping a completed conversation must not teleport its walker.
        const delays=event?.delays?.slice()??new Array(names.length).fill(0);
        if(event?.kind==='roman')delays[event.id]+=Math.max(0,Math.min(6,t-event.start));
        best={kind:site.kind,start:t,id:i,x,z,side,text,delays};
    }
    return best;
}

// Discrete 60 Hz transport. A branch is a different command evaluated at
// the same clock, not a clone of geometry, textures, or the simulation.
export function shiftTick(tick,steps){
    if(!Number.isSafeInteger(tick)||!Number.isSafeInteger(steps)||!Number.isSafeInteger(tick+steps)||tick<0||tick+steps<0)
        throw Error('SCENE_TICK_RANGE');
    return tick+steps;
}
