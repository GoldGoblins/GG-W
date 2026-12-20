// SMHI OCobs in UTC. Heights are RH2000 metres, surface temperature °C,
// salinity is practical (PSS-78). Do not apply a deep sample at the surface.
// Observations and climatological estimates remain distinct in the reader.
import {stations} from './RelationCloudCoastalStations.js';
import {solarState,lunarState} from './RelationCloudEphemeris.js';
import {tide} from './RelationCloudMatter.js';

const rad=Math.PI/180;
const byParam=new Map(),buffers=new WeakMap();
function bytes(text){
    if(Uint8Array.fromBase64)return Uint8Array.fromBase64(text);
    const raw=atob(text),a=new Uint8Array(raw.length);
    for(let i=0;i<raw.length;i++)a[i]=raw.charCodeAt(i);
    return a;
}
function decode(s){
    if(!buffers.has(s))buffers.set(s,{
        daily:new DataView(bytes(s.series[2]).buffer),
        mask:bytes(s.series[3]),hours:s.hours&&new DataView(bytes(s.hours[1]).buffer)
    });
    return buffers.get(s);
}
for(const s of stations){
    if(!byParam.has(s.p))byParam.set(s.p,[]);
    byParam.get(s.p).push(s);
}
const dailyScale=s=>s.series[1]*(s.p===6?100:1);
function scalar(view,i,scale){
    if(!view||i<0||i*2>=view.byteLength)return null;
    const value=view.getInt16(i*2,true);
    return value===-32768?null:value/scale;
}
export function coastalDay(s,d){
    const i=d-s.series[0],{daily,mask}=decode(s);
    const value=scalar(daily,i,dailyScale(s));
    if(value==null)return null;
    return {value,good:!!(mask[i>>3]&(128>>(i&7))),hourly:false};
}
function at(s,d){
    if(s.hours){
        // Day zero is the *noon* of 2000-01-01. The first hourly
        // time stamp is an integral number of hours after midnight.
        const h=(d+.5)*24-s.hours[0],base=Math.floor(h),t=h-base;
        const values=decode(s).hours,scale=dailyScale(s);
        const a=scalar(values,base,scale),b=scalar(values,base+1,scale);
        if(t<1e-8&&a!=null)return {value:a,hourly:true,good:true};
        if(t>1-1e-8&&b!=null)return {value:b,hourly:true,good:true};
        if(a!=null&&b!=null)return {value:a+t*(b-a),hourly:true,good:true};
    }
    const n=Math.floor(d+.5),a=coastalDay(s,n);
    if(!a||n===d)return a;
    const b=coastalDay(s,n+Math.sign(d-n));
    if(b){a.value+=Math.abs(d-n)*(b.value-a.value);a.good=a.good&&b.good;}
    return a;
}
function distance(s,x,y){
    return 111.195*Math.hypot(s.lat-y,(s.lon-x)*Math.cos(.5*(s.lat+y)*rad));
}
// Keep observations south of the estuary divide out of the Nordre
// channel. This bound is a geographic approximation, not a tide model.
export function sameFjord(lon,lat,x,y){
    return !(lon>11.5&&lon<12&&lat>=57.765&&lat<=57.92&&x>11.55&&x<12&&y<57.75);
}
export function closestCoastal(lon,lat,p=6,lo=-Infinity,hi=Infinity,deep=false){
    let best=null,km=95;
    for(const s of byParam.get(p)??[]){
        if((s.z>2)!==deep||!sameFjord(lon,lat,s.lon,s.lat))continue;
        const d=distance(s,lon,lat);
        if(d>km||s.series[0]>=hi||s.series[0]+decode(s).daily.byteLength/2<=lo)continue;
        best=s;km=d;
    }
    return best?{s:best,km}:null;
}
let lastTime,active;
function present(d){
    if(d===lastTime&&active)return active;
    lastTime=d;active=new Map();
    for(const [p,group] of byParam){
        const valid=[];
        for(const s of group){
            const q=at(s,d);
            if(q)valid.push({s,...q});
        }
        active.set(p,valid);
    }
    return active;
}
export function coastReading(lon,lat,d,p=6,deep=false,projection=null){
    if(projection&&d>=projection.from&&d<=projection.dates.at(-1))return null;
    if(lat<54||lat>67||lon<9||lon>26||!Number.isFinite(d))return null;
    const limit=p===6?45:p===1?80:p===5?25:20;
    let best=null,km=limit,score=Infinity;
    const dx=Math.cos(rad*lat)*111.195;
    for(const q of present(d).get(p)??[]){
        const s=q.s;
        if((s.z>2)!==deep||Math.abs(lat-s.lat)*111.195>limit||!sameFjord(lon,lat,s.lon,s.lat))continue;
        const r2=((lon-s.lon)*dx)**2+((lat-s.lat)*111.195)**2;
        if(r2>limit*limit)continue;
        const r=Math.sqrt(r2),cost=r+(q.good?0:4)+(q.hourly?0:3);
        if(cost>=score)continue;
        score=cost;km=r;best=q;
    }
    if(!best)return null;
    const u=Math.min(1,2*(1-km/limit));
    return {km,name:best.s.name,value:best.value,z:best.s.z,hourly:best.hourly,good:best.good,
        weight:u*u*(3-2*u)};
}
export function sourceText(q){
    return 'SMHI '+q.name+' · '+q.km.toFixed(1)+' km · '+(q.hourly?'timserie':'dygnsmedel')+
        (q.good?'':' · inkluderar ej slutkontrollerade värden');
}

// Rotate the two DE440 geocentric directions into the Earth frame once
// per date. This is the equilibrium tide, not harbour hydrodynamics.
let phaseDay,bodies;
function quadrupole(position,gm,d){
    const a=rad*(280.46061837+360.98564736629*d),[x,y,z]=position;
    const r=Math.hypot(x,y,z),c=Math.cos(a),s=Math.sin(a);
    return {x:(c*x+s*y)/r,y:(c*y-s*x)/r,z:z/r,k:-tide(gm,6371000,r,0)};
}
export function tideHeight(lon,lat,d){
    if(phaseDay!==d){
        phaseDay=d;
        const earth=solarState('jorden',d),moon=lunarState(d);
        // The quadrupole is unchanged by reversing the solar vector.
        bodies=earth&&moon?[quadrupole(earth,1.3271244004127942e20,d),quadrupole(moon,4902.800118e9,d)]:null;
    }
    if(!bodies)return 0;
    const cl=Math.cos(lat*rad),x=cl*Math.cos(lon*rad),y=cl*Math.sin(lon*rad),z=Math.sin(lat*rad);
    let value=0;
    for(const b of bodies)value+=b.k*(3*(b.x*x+b.y*y+b.z*z)**2-1);
    return value;
}
export function seaLevel(lon,lat,d,projection,fallback,meter=coastReading(lon,lat,d,6,false,projection)){
    if(meter?.weight===1)return meter.value;
    const tide=fallback??tideHeight(lon,lat,d);
    return meter?tide+meter.weight*(meter.value-tide):tide;
}
