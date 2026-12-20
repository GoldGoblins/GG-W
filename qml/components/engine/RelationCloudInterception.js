// The same precipitation phase partition drives the catchment, optical
// response and near-field particles. The input is water equivalent, mm/h.
// Surface wet-bulb is a diagnostic. Inversions aloft need vertical profiles.
import {saturation} from './RelationCloudMatter.js';

const clamp=(x,a,b)=>Math.max(a,Math.min(x,b));
export function precipitationPhase(kelvin,rh=1,pressure=101325){
    const T=clamp(kelvin,180,330),p=clamp(pressure,30000,112000);
    const q=saturation(T,p)*clamp(rh,0,1);
    // Adiabatic saturation at fixed pressure with the cloud parcel's cp,L.
    let a=T-55,b=T;
    if(rh>=1)a=T;
    else for(let j=0;j<21;j++){
        const w=(a+b)*.5;
        if(1005*(T-w)>2.45e6*(saturation(w,p)-q))a=w;
        else b=w;
    }
    const wetBulb=(a+b)*.5-273.15;
    // Noah-MP OptRainSnowPartition 5 (Wang et al. 2019). Tw in Celsius.
    const snow=1/(1+6.99e-5*Math.exp(2*(wetBulb+3.97)));
    return {wetBulb,snow};
}

// Independent exposed test surfaces, per m². These diagnostics do not
// add three copies of the throughfall to the catchment. Store water in mm
// so a whole interval accounts for incident, drained and evaporated mass.
// Capacities and transfer multipliers are representative, not measurements.
const surfaces=[[.19,1.05],[.58,.81],[1.84,.58]];
export function wetStep(old,t,air){
    const dt=Math.max(0,t),temperature=air.air??283.15,rh=air.humidity??.76;
    const p=air.localPressure??air.pressure??101325;
    const {snow,wetBulb}=precipitationPhase(temperature,rh,p);
    const wind=Math.hypot(air.east??0,air.north??0);
    const light=Math.max(0,air.sun??0);
    const mm=dt*Math.max(0,air.rate??0);
    const frozen=(old?.frozen??0)+snow*mm;
    // Positive degree-hours and absorbed shortwave over snow. 1 mm water
    // equivalent needs about 334 kJ/m² to melt. Only available snow melts.
    const melt=Math.min(frozen,dt*(.125*Math.max(0,temperature-273.15)+.22*light*3600/334000));
    const input=mm*(1-snow)+melt;
    const q=saturation(clamp(temperature,180,330),clamp(p,30000,112000));
    const VPD=Math.max(0,1-rh)*q*clamp(p,30000,112000)/(287.05*clamp(temperature,180,330));
    const potential=.0013*(wind+.35)*VPD*3600+.22*light*3600/2.45e6;
    const water=[],film=[],runoff=[],evaporated=[];
    for(const [i,[cap,coefficient]] of surfaces.entries()){
        const start=old?.water[i]??0,x=potential*coefficient*dt/cap;
        // Exact solution of dW/dt = supply - kW up to first saturation.
        const free=x>1e-10?start*Math.exp(-x)+input*(-Math.expm1(-x))/x:start+input;
        let drain=0;
        if(free>cap){
            const after=x>1e-10?1+Math.log1p(-x*(cap-start)/(input-x*start))/x:
                1-(cap-start)/input;
            drain=Math.max(0,(input-x*cap)*clamp(after,0,1));
        }
        water.push(Math.min(cap,free));
        film.push(water[i]/cap);
        runoff.push(drain);
        evaporated.push(Math.max(0,start+input-water[i]-drain));
    }
    return {water,film,runoff,evaporated,frozen:frozen-melt,melt,snow,wetBulb};
}

// Begin each finite weather window dry. Evaluate at the knots once,
// including irregular observation minutes. Never integrate over camera dt.
export function surfaceHistory(points,lon,lat){
    const phi=lat*Math.PI/180;
    let stores=null;
    for(let i=0;i<points.length;i++){
        const b=points[i],a=points[Math.max(0,i-1)],dt=b.hour-a.hour;
        const mid=(b.hour+a.hour)*.5;
        const sunH=mid*Math.PI/12+lon*Math.PI/180-Math.PI;
        const dec=.4091*Math.cos((mid/24-172)*2*Math.PI/365.2422);
        const elevation=Math.sin(phi)*Math.sin(dec)+Math.cos(phi)*Math.cos(dec)*Math.cos(sunH);
        const sun=870*Math.max(0,elevation)*(1-.7*(b.cover??.5));
        stores=wetStep(stores,dt,{...b,rate:(b.rain??0)/24,sun});
        [b.leafFilm,b.woodFilm,b.soilFilm]=stores.film;
        b.snowWater=stores.frozen;
    }
}

// Controlled local events on the GG planet. Store only regime changes.
// Droplet and film time come from the scene clock in both windows.
const climates={
    regn:{air:293,humidity:.88,rate:6,east:3,north:4,sun:95},
    snö:{air:268,humidity:.91,rate:2,east:1.6,north:1,sun:100},
    dimma:{air:286,humidity:.998,rate:0,east:.7,north:0,sun:22},
    klart:{air:295,humidity:.61,rate:0,east:2.4,north:.72,sun:560}
};
export function presetEvent(view,kind,time){
    if(!Object.hasOwn(climates,kind)||!Number.isFinite(time))throw RangeError('weather event');
    const events=(view.showers??[]).filter(a=>a.time<time);
    const previous=presetAt(events,time);
    events.push({time,kind,initial:previous?.film??null,east:previous?.driftE??0,north:previous?.driftN??0});
    view.showers=events;
}
export function presetAt(events,time){
    const event=events?.findLast(e=>e.time<=time);
    if(!event)return null;
    const a=climates[event.kind];
    const film=wetStep(event.initial,(time-event.time)/3600,a);
    return {kind:event.kind,film,air:a,
        driftE:(event.east??0)+a.east*(time-event.time),
        driftN:(event.north??0)+a.north*(time-event.time)};
}

// Rasterize static catch surfaces from the indexed scene, not from its
// lighting shadow. Height is above mean sea level in millimetres. RG is
// solid ground/roof, BA is permeable foliage. Neither hides the other.
export function rainShelter(points,colors,indices,count,kinds,sea,ground,side=768,span=144){
    const raster=new Uint8Array(4*side*side),scale=side/span,origin=.5*(side-1);
    const accept=new Uint8Array(32);
    for(const k of ['STRAW','CLOTH','WOOD','BOARD','MASONRY','ROCK','WICKER','BARK'])accept[kinds[k]]=255;
    accept[kinds.LEAF]=137;
    for(let j=0;j<side;j++)for(let i=0;i<side;i++){
        const point=4*(j*side+i);
        const h=Math.max(0,Math.round((ground((i-origin)/scale,(j-origin)/scale)-sea)*1000))||0;
        raster[point]=h>>8;raster[point+1]=h&255;
    }
    const px=k=>points[k]*(scale/500)+origin;
    for(let i=0;i<count;i+=3){
        const m=colors[4*indices[i]+3],power=accept[m];
        if(!power)continue;
        const a=3*indices[i],b=3*indices[i+1],c=3*indices[i+2];
        const ax=px(a),az=px(a+2),bx=px(b),bz=px(b+2),cx=px(c),cz=px(c+2);
        const x0=Math.max(0,Math.ceil(Math.min(ax,bx,cx))),x1=Math.min(side-1,Math.floor(Math.max(ax,bx,cx)));
        if(x0>x1)continue;
        const z0=Math.max(0,Math.ceil(Math.min(az,bz,cz))),z1=Math.min(side-1,Math.floor(Math.max(az,bz,cz)));
        if(z0>z1)continue;
        const u=bx-ax,v=bz-az,r=cx-ax,s=cz-az,d=u*s-v*r;
        if(Math.abs(d)<1e-10)continue;
        for(let z=z0;z<=z1;z++)for(let x=x0;x<=x1;x++){
            const l=((x-ax)*s-(z-az)*r)/d,h=(u*(z-az)-v*(x-ax))/d;
            if(l< -1e-7||h< -1e-7||l+h>1.0000001)continue;
            const y=Math.round(2*((1-l-h)*points[a+1]+l*points[b+1]+h*points[c+1])-1000*sea);
            const k=4*(z*side+x)+(power<255?2:0);
            if(y>256*raster[k]+raster[k+1]){
                raster[k]=y>>8;raster[k+1]=y&255;
            }
        }
    }
    return raster;
}

// The light atlas is warped toward the village. Project the catch field
// into the *same* texels before mip generation. On land compare against
// the bed, on water against mean sea level so a pier shields the surface
// even above a deep channel. Independent of sunlight and time of day.
export function exposedSurface(contact,metres,bed,lids,sea,side=768,span=144){
    const n=metres.length,cell=Int32Array.from(metres,x=>Math.min(side-1,Math.max(0,
        Math.floor(side*(x/span+.5)))));
    const exposed=new Uint8Array(side*side);
    for(let i=0;i<exposed.length;i++){
        const level=Math.max(0,1000*((bed[2*i]*256+bed[2*i+1])/4096-4-sea));
        const solid=lids[4*i]*256+lids[4*i+1],leaves=lids[4*i+2]*256+lids[4*i+3];
        exposed[i]=solid>level+310?0:leaves>level+260?116:255;
    }
    const rg=new Uint8Array(2*contact.length);
    for(let y=0,k=0;y<n;y++)for(let x=0;x<n;x++,k++){
        rg[2*k]=contact[k];rg[2*k+1]=exposed[cell[y]*side+cell[x]];
    }
    return rg;
}
