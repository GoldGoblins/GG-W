// The orbit controller owns event histories. Workers receive only plain
// records and the current snapshot, never a solver callback or a WASM heap.
import {attachOutlets,forceOutlets,plumeAt,waterMixture} from './RelationCloudEstuary.js';
import {destination} from './RelationCloudGeodesy.js';
import {earthLevel} from './RelationCloudSurface.js';
import {depthColumn,oceanPressure,seaNormal} from './RelationCloudOceanAtlas.js';
import {zeroHour} from './RelationCloudWeatherBoundary.js';
import {localGauge,forecastAt,priorSupply} from './RelationCloudHistory.js';
import {lakeTemperature} from './RelationCloudLakeTemperature.js';
import {basinOf,lakeKind,waterSite,findWater,gaugeFor} from './RelationCloudWaterways.js';
import {sectionOf,startCatchment,surfacePrior,adjustCatchment,routeCatchment,reachState} from './RelationCloudCatchment.js';
import {waterAt,zeroC,hydrostatic} from './RelationCloudThermodynamics.js';
import {makeFloodplain,advanceWater,waterCell,balance} from './RelationCloudHydraulics.js';
import {circulation,transport} from './RelationCloudMatter.js';

const clamp=(x,l,h)=>Math.max(l,Math.min(x,h)),day=86400;
const tickOf=space=>Math.round((space.days??0)*day);
const cache=new WeakMap();
// A daily boundary belongs to its catchment and UTC date. The display
// receives only 'now', not a copy of the meteorological archive. Choice
// of viewpoint or the order of visiting sites cannot change the inputs.
const forcingDays=new WeakMap();
const stamp=t=>Math.floor((t+zeroHour*3600)/day);
const begin=Date.UTC(2024,0,1)/86400000,end=Date.UTC(2026,11,20)/86400000;
export function missingWeather(space,t){
    const jobs=[];
    for(const run of space.physics?.water??[]){
        if(run.start>t||run.boundary)continue;
        const known=forcingDays.get(run);
        const first=Math.max(begin,stamp(run.start)),last=Math.min(end,stamp(t));
        for(let d=first;d<=last;d++)if(!known?.has(d))jobs.push({run,day:d});
    }
    return jobs;
}
export function supplyWeather(run,d,window){
    if(run.boundary||!Number.isInteger(d)||d<begin||d>end)return;
    const days=forcingDays.get(run)??new Map();
    if(days.has(d))return;
    days.set(d,window);forcingDays.set(run,days);
    if(!window)return;
    const time=d*day-zeroHour*3600,chain=cache.get(run);
    if(chain)while(chain.at(-1)?.time>=time)chain.pop();
    if(run.time!=null&&run.time>=time)run.time=null;
}

// Keep the outlet record and the measurements on the tributary and
// lower reaches separate, even when they share the same running basin.
function stationsAt(key,day,boundary){
    const obs=localGauge(key,day,boundary);
    if(key!=='Vänern')return obs;
    const inlet=localGauge('Klarälven',day,boundary);
    const river=localGauge('Göta älv',day,boundary);
    const south=localGauge('Göteborgsgrenen',day,boundary);
    return inlet||river||south?{...obs,inlet,river,south}:obs;
}
function snapshot(run,t,weather,deadline=Infinity){
    if(t<run.start){if(deadline===Infinity){run.now=null;run.time=t;}return t;}
    // Keep an integral-hour checkpoint. A fractional query must not
    // change the mesh of any later integration, even across a rewind.
    let chain=cache.get(run);
    if(!chain){chain=[];cache.set(run,chain);}
    const start=run.start;
    const days=run.boundary?null:forcingDays.get(run);
    const forcing=(t,duration=0)=>weather(run.site,t,run.boundary??null,duration/day,days?.get(stamp(t)));
    const weatherEvents=weather.events;
    let w=weatherEvents?.findIndex(e=>e.t>(chain.findLast(x=>x.time<=t)?.time??start))??-1;
    let saved=chain.findLast(x=>x.time<=t);
    if(!saved){
        const air=forcing(start).air;
        const obs=stationsAt(run.key,start/day,run.boundary),history=priorSupply(run.key,start/day,run.boundary);
        const st=startCatchment(run.site,air,obs,history);
        if(st.g.estuary){
            const estuary=run.key==='Mälaren'?{lon:19.1,lat:59.3}:run.key==='Vänern'?{lon:11.7,lat:57.8}:run.site;
            const source=seaNormal(estuary.lon,estuary.lat,start/day);
            if(source)st.g.estuary={S:source.S,T:source.T};
        }
        attachOutlets(st,start/day,run.boundary);
        saved={time:start,st,next:0};
    }
    function retain(time,next,st){
        while(chain.at(-1)?.time>=time)chain.pop();
        if(chain.length>1&&(chain.at(-1).time-start)%86400!==0)chain.pop();
        chain.push({time,next,st:structuredClone(st)});
        // Preserve a second tier of sparse snapshots for long jumps.
        if(chain.length>360){
            const old=chain.findIndex(x=>(x.time-start)%(365*day)!==0);
            chain.splice(old<0?0:old,1);
        }
    }
    const st=structuredClone(saved.st);
    let at=saved.time,index=saved.next;
    while(true){
        while(index<run.events.length&&run.events[index].time===at){
            const event=run.events[index++];
            adjustCatchment(st,event.zone,event.set,forcing(at).air);
        }
        const nextHour=start+3600*(Math.floor((at-start)/3600)+1);
        const midnight=(Math.floor((at+day/2)/day)+.5)*day;
        const limit=Math.min(midnight,nextHour,run.events[index]?.time??Infinity,weatherEvents?.[w]?.t??Infinity);
        if(t<limit){
            retain(at,index,st);
            if(t>at){
                const {air,tide}=forcing(at,t-at);
                forceOutlets(st,(at+.5*(t-at))/day,run.boundary);
                routeCatchment(st,t-at,air,tide);
            }
            break;
        }
        const {air,tide}=forcing(at,limit-at);
        forceOutlets(st,(at+.5*(limit-at))/day,run.boundary);
        routeCatchment(st,limit-at,air,tide);
        at=limit;
        if(weatherEvents?.[w]?.t===at)w++;
        if((at-start)%86400===0){
            retain(at,index,st);
            if(deadline!==Infinity&&performance.now()>=deadline)return at;
        }
    }
    if(deadline===Infinity){run.now=st;run.time=t;}
    return t;
}
// Only shared checkpoints are warmed during a seek. Partial trajectories
// must not leak into the displayed physical state, even on cancellation.
export function precomputeWater(space,t,weather,deadline){
    for(const run of space.physics?.water??[]){
        if(run.time===t||run.start>t)continue;
        const at=snapshot(run,t,weather,deadline);
        if(at<t)return (at-run.start)/(t-run.start);
    }
    return 1;
}
// A forcing change only invalidates checkpoints after the intervention.
// Every active watershed shares the same clock, including while off-camera.
export function weatherChanged(space,t){
    for(const run of space.physics?.water??[]){
        const chain=cache.get(run);
        if(chain)while(chain.at(-1)?.time>=t)chain.pop();
        run.time=null;
    }
}
export function evolveAll(space,weather){
    const t=tickOf(space);
    for(const run of space.physics?.water??[])if(run.time!==t)snapshot(run,t,weather);
}
export function localRun(space,site){
    return site&&space.physics?.water?.find(item=>item.key===basinOf(site));
}
// A frozen forecast cannot see future positions on a historical run.
// Only this small launch record is kept with the experiment, never the
// series. Replaying a run therefore survives tile and archive eviction.
export function lakeReference(site,days,projection){
    if(!site?.hylak||!lakeKind(site))return null;
    if(projection&&forecastAt(projection,days,projection.basin===basinOf(site)?null:site.lon,site.lat))return null;
    return lakeTemperature(site,days);
}
export function evolveWater(space,site,weather){
    const run=localRun(space,site);
    if(run&&run.time!==tickOf(space))snapshot(run,tickOf(space),weather);
}
export function setWater(space,site,weather,set){
    const physics=space.physics??={},runs=physics.water??=[];
    const key=basinOf(site),now=tickOf(space);
    let run=localRun(space,site);
    if(set?.auto){
        if(run)runs.splice(runs.indexOf(run),1);
        if(physics.wave?.key===key)delete physics.wave;
        delete space.water;
        return;
    }
    if(!run){
        let ref=site;
        if(typeof key==='string'){
            const lake=findWater(key);
            if(lake)ref=waterSite(lake.lon,lake.lat)??site;
        }
        const q=physics.projection;
        const boundary=(q?.basin===key||q?.basin===gaugeFor(site)||q?.basin===gaugeFor(site,'water')||forecastAt(q,now/day,ref.lon,ref.lat))&&forecastAt(q,now/day)?q:null;
        // Hold the launch forcing with the experiment, including on replay
        // after changing the active atmospheric forecast elsewhere.
        const thermal=lakeReference(ref,now/day,boundary);
        run={key,start:now,site:{...ref,thermal},boundary,events:[]};runs.push(run);
    }
    if(set){
        const zone=sectionOf(site);
        // A new intervention following a rewind branches this watershed.
        if(now<run.start){
            run.start=now;
            run.site.thermal=lakeReference(run.site,now/day,run.boundary);
        }
        run.events=run.events.filter(event=>event.time<=now);
        run.events.push({time:now,zone,set});
        if(set.T!=null)delete space.water;
        cache.delete(run);
    }
    snapshot(run,now,weather);
}
export function hydraulicState(space,site,air,sea){
    if(!site)return null;
    const run=localRun(space,site),ocean=site.kind==='ocean';
    const lake=lakeKind(site);
    const ref=surfacePrior(site,air),key=basinOf(site),zone=sectionOf(site);
    let thermal=site.thermal;
    const all=stationsAt(key,space.days??0,space.physics?.projection);
    const obs=key==='Vänern'&&zone!=='lake'?all?.[zone]??(zone==='river'?all:null):all;
    const p=air.pressure,S=space.water?.[1]??site.salinity;
    let r;
    if(run?.now&&run.time===tickOf(space)&&run.now.boxes[sectionOf(site)]){
        r=reachState(run.now,site,air);
        thermal=run.site.thermal;
    }else if(all||typeof key==='string'){
        const source=site.name===key?null:findWater(key);
        const refSite=source&&waterSite(source.lon,source.lat);
        const st=startCatchment(refSite??site,air,all);
        if(st.boxes[zone])r=reachState(st,site,air);
    }
    if(!r){
        const T=space.water?sea.liquid.T+zeroC:
            ocean&&!site.normal&&ref>zeroC?sea.liquid.T+zeroC:ref;
        const material=waterAt(T,p,S);
        const d=site.depth,w=site.width;
        const speed=site.source==='RiverATLAS'&&w&&site.meanDepth?site.throughput/(w*site.meanDepth):
            w?Math.min(3.5,(w*d/(w+2*d))**(2/3)*Math.sqrt(Math.max(0,site.slope))/.035):0;
        r={stage:0,depth:d,material,speed,flow:site.endorheic?0:site.throughput??w*speed*d,ice:material.ice*Math.min(.2,d),
            rain:air.rain??0,heat:0,time:0,evaporated:0,ground:0,soil:0,snow:0,outlet:0};
    }
    const plume=ocean&&!run?.now&&!space.water?plumeAt(space,site.lon,site.lat):null;
    if(plume){
        r.material=waterMixture(plume,p,r.material.T,S);
        r.ice=r.material.ice*Math.min(.2,site.depth);
    }
    const material=r.material;
    const moving=site.width&&site.depth>.2?
        material.liquid+(1-material.liquid)*material.ice*(1-.2/site.depth)*.6:material.liquid;
    const stage=r.stage+(ocean?sea.height:0);
    const depth=Math.max(0,site.depth+stage);
    const liquid=transport(material);
    const v=ocean?sea.velocity[0]:lake?sea.velocity[0]*Math.min(1,depth/12):r.speed;
    const transverse=ocean?sea.cross[0]:lake?sea.cross[0]*Math.min(1,depth/12):0;
    const east=depth?moving*((site.width?site.east*v:v)+(plume?plume.weight*plume.east:0)):0;
    const north=depth?moving*((site.width?site.north*v:transverse)+(plume?plume.weight*plume.north:0)):0;
    // Closed local eddy embedded in the horizontal flow. The meridional
    // circulation exchanges upper and lower water with zero net addition.
    const H=Math.max(.005,Math.min(depth*.5,4)),R=H*1.6;
    const U=moving*Math.min(.4,.016*Math.hypot(air.wind,air.cross)+.025*Math.abs(v));
    const turn=circulation(liquid,R,H,U);
    const vertical=ocean&&site.normal&&depth<=12000?oceanPressure(depthColumn(site.lon,site.lat),depth,
        {p:material.diagram.p,T:material.T-zeroC,S:material.diagram.S}):null;
    const bottomPressure=vertical?.pressure??hydrostatic(material.diagram.p,liquid.density,depth);
    return {...r,site,thermal:lake?thermal:null,observation:obs,liquid,east,north,depth,bottomPressure,vertical,ocean,lake,
        stage,plume,moving:depth?moving:0,eddy:{R,H,U,period:turn.period,
            flux:turn.flux,minimum:turn.minimum,split:turn.split}};
}

export function startWave(space,r,shape,amplitude,air={}){
    if(!r||!r.moving||!r.depth||r.material.liquid<1)return 'Välj öppet vatten först.';
    if(!(shape?.length===12&&shape.every(Number.isFinite)))return 'Våglägena saknas.';
    if(!(amplitude>0&&amplitude<=Math.min(2,r.depth*.25)))return 'Våghöjden behöver vara positiv och högst en fjärdedel av djupet, max 2 m.';
    const site=r.site;
    const dx=clamp(site.width?site.width/12:r.depth,1,25);
    const depth=Math.min(30,r.depth),speed=site.width?r.speed:Math.hypot(r.east,r.north);
    const east=site.width?site.east:speed?r.east/speed:1;
    const north=site.width?site.north:speed?r.north/speed:0;
    // Rotate the grid along the channel/incident current. Resolve the
    // same water footprint and cross section as the camera. The local
    // reference surface omits the background along-stream head gradient.
    const bottom=[],weights=[],sample={},key=basinOf(site);
    let sum=0,total=0;
    for(let i=0;i<288;i++){
        const x=i%24-11.5,y=Math.floor(i/24)-5.5;
        const a=destination(site,Math.atan2(x*east-y*north,x*north+y*east)*180/Math.PI,dx*Math.hypot(x,y));
        earthLevel(a.lon,a.lat,space,0,sample);
        const wet=sample.key===site.key&&sample.depth>0;
        const bed=wet?depth-Math.min(30,sample.depth):depth+clamp(sample.z-site.level-r.stage,0,2);
        const weight=clamp((depth-bed)/(4*amplitude),0,1)*Math.cos(Math.PI*y/12);
        bottom.push(bed);weights.push(weight);
        total+=weight;sum+=weight*shape[(i%24)>>1];
    }
    if(!total)return 'Ingen sammanhängande vattenyta i rutnätet.';
    // Remove the weighted displacement including dry bank cells.
    // Normalize separately so a prescribed crest never drains a cell.
    const mean=sum/total,peak=Math.max(1,...shape.map(x=>Math.abs(x-mean)));
    const disturbance=weights.map((w,i)=>w*amplitude*(shape[(i%24)>>1]-mean)/peak);
    const forcing={windX:(air.wind??0)*east+(air.cross??0)*north,
        windY:(air.cross??0)*east-(air.wind??0)*north,coriolis:1.458423e-4*Math.sin(site.lat*Math.PI/180),
        rain:r.rain??0,rainT:air.temperature??283.15,heat:r.heat??0};
    space.days??=0;
    (space.physics??={}).wave={key,lon:site.lon,lat:site.lat,dx,time:tickOf(space),amplitude,shape,
        speed,depth,p:r.material.diagram.p,T:r.material.T,S:r.material.diagram.S,east,north,
        bottom,disturbance,forcing};
    return 'Våg · Aquarius · 12 höjder, 288 celler · @tid +2 s · @tid -2 s';
}
// Dispersive short ripples remain on the spectral grid. A deliberate
// long-wave disturbance travels through a finite volume patch. Playback
// reconstructs a past step from initial conditions, never negative drag.
let lastWave;
export function wavePatch(config,seconds){
    if(!config)return null;
    const t=seconds-config.time;
    if(t<0||t>120)return null;
    const {T,p,S,dx,shape,speed,depth,amplitude}=config;
    const stamp=JSON.stringify(config);
    const tick=Math.floor(t*24+.000001);
    if(lastWave?.stamp===stamp&&lastWave.tick===tick)return lastWave.result;
    let s=lastWave?.stamp===stamp&&tick>=lastWave.tick?lastWave.grid:null;
    const base=shape.reduce((a,b)=>a+b)/12;
    function cell(x,y,launch){
        const i=x+y*24,bed=config.bottom?.[i]??0;
        const h=Math.max(0,depth-bed);
        const z=config.disturbance?.[i]??amplitude*(shape[x>>1]-base)*Math.sin(Math.PI*(y+.5)/12);
        return {bed,depth:h+(launch?z:0),u:h?speed:0,T,S,erodible:.04};
    }
    if(!s)s=makeFloodplain({nx:24,ny:12,dx,pressure:p,cell:(x,y)=>cell(x,y,true)});
    const edge=x=>Array.from({length:12},(_,y)=>cell(x,y,false));
    const forcing={...config.forcing,west:edge(0),east:edge(23),settling:.003,erosion:.00003};
    // Step to identical frame boundaries on every playback path.
    for(let i=s.sample??0;i<tick;i++)advanceWater(s,1/24,forcing);
    s.sample=tick;
    const pixel=new Float32Array(24*12*4);
    for(let i=0;i<s.n;i++){
        const c=waterCell(s,i);
        pixel.set([c.depth>1e-8?c.level-depth:0,c.depth>1e-8?c.u-speed:0,c.v,c.sediment],4*i);
    }
    const result={pixel,dx,depth,error:balance(s),centre:waterCell(s,6*24+12)};
    lastWave={stamp,tick,grid:s,result};
    return result;
}
