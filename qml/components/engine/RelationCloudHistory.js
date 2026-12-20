// Daily station constraints, monthly NCEP/NCAR fields and explicitly
// labelled normals outside the archive. Never use a missing value as zero.
import {basins} from './RelationCloudGaugeData.js';
import {stations} from './RelationCloudStationData.js';
import {latitudes,grids} from './RelationCloudReanalysis.js';
import {assimilate} from './RelationCloudWeatherBoundary.js';
import {saturation} from './RelationCloudMatter.js';

const epoch=Date.UTC(2000,0,1,12),ms=86400000,rad=Math.PI/180;
const clip=(x,l,h)=>Math.max(l,Math.min(h,x));
const data=new WeakMap();
function bytes(text){
    if(Uint8Array.fromBase64)return Uint8Array.fromBase64(text);
    const raw=atob(text),a=new Uint8Array(raw.length);
    for(let i=0;i<raw.length;i++)a[i]=raw.charCodeAt(i);
    return a;
}
function decode(row){
    let a=data.get(row);
    if(!a){
        a={values:new DataView(bytes(row[2]).buffer),flags:row[3]?bytes(row[3]):null};
        data.set(row,a);
    }
    return a;
}
function number(row,day,count=1,index=0){
    const i=day-row[0],at=2*(count*i+index);
    if(at<0)return null;
    const {values}=decode(row);
    if(at>=values.byteLength)return null;
    const n=values.getInt16(at,true);
    return n===-32768?null:n/row[1];
}
// The issued curve is plain data so the display worker sees exactly the
// same boundary condition. No archive is consulted inside the predicted
// interval for a variable supplied by that curve.
export function forecastAt(q,day,lon,lat){
    if(!q||day<q.from||day>q.dates.at(-1))return null;
    if(lon!=null){
        const dlon=((lon-q.lon+540)%360)-180;
        if(Math.hypot((lat-q.lat),dlon*Math.cos((lat+q.lat)*rad/2))>(q.period==='dygn'?1.1:3.75))return null;
    }
    let i=0;
    while(i+2<q.dates.length&&day>q.dates[i+1])i++;
    const f=(day-q.dates[i])/(q.dates[i+1]-q.dates[i]);
    const a=q.values[i],b=q.values[i+1],v={prediction:q.source};
    for(const k of Object.keys(a))v[k]=a[k]+f*(b[k]-a[k]);
    return v;
}
// The archive and forecast training see the published day labels. During a
// replay use the centres of consecutive days as anchors for state variables.
// A missing day is a gap and never an invitation to interpolate across it.
function dailyAnchor(days,at){
    const d=Math.floor(days+.5),a=at(d);
    if(a==null||days===d)return a;
    const b=at(d+Math.sign(days-d));
    return b==null?a:a+(b-a)*Math.abs(days-d);
}
// Precipitation is a total, not a point sample. Differentiate a monotone
// cubic interpolant of the cumulative volume. Adjacent days share the same
// boundary rate and the polynomial integrates to the reported daily amount.
export function rainRate(previous,total,next,t,h=0){
    if(!(total>0))return total;
    const edge=x=>x>0?2*total*x/(total+x):0;
    const a=edge(previous),b=edge(next);
    const rate=u=>6*u*(1-u)*total+(1-u)*(1-3*u)*a+u*(3*u-2)*b;
    return Math.max(0,h?(rate(t)+4*rate(t+h*.5)+rate(t+h))/6:rate(t));
}
export function localGauge(key,day,q){
    if(q&&q.basin===key&&(q.stats.level||q.stats.flow||q.stats.water)){
        const v=forecastAt(q,day);
        if(v)return {prediction:v.prediction,level:v.level,flow:v.flow,water:v.water};
    }
    const a=gauge(key,day);
    if(!a||day===a.day)return a;
    const b=gauge(key,a.day+Math.sign(day-a.day));
    if(!b)return a;
    for(const k of ['level','flow','water']){
        if(a[k]==null||b[k]==null)continue;
        a[k]+=Math.abs(day-a.day)*(b[k]-a[k]);
        const source=a[k+'Source'];
        source.interpolated=true;
        source.checked=source.checked&&b[k+'Source'].checked;
    }
    return a;
}
export function gaugeLevel(key,day,q){
    if(q&&q.basin===key&&q.stats.level){
        const v=forecastAt(q,day);
        if(v)return v.level;
    }
    const row=basins[String(key).toLowerCase()]?.level?.[3];
    return row?dailyAnchor(day,d=>number(row,d)):null;
}
export function gaugeSince(key){
    const t=basins[String(key).toLowerCase()];
    return !t?Infinity:(t.level??t.flow??t.water)[3][0];
}
export function hasGauge(key,field){
    const t=basins[String(key).toLowerCase()];
    return !!(field?t?.[field]:t);
}
export function gauge(key,day){
    const table=basins[String(key).toLowerCase()];
    if(!table)return null;
    // HydroObs dates are civil day labels. Use each published label once.
    // The local lab treats the label as a full day, ignoring sub-day offsets.
    const d=Math.floor(day+.5);
    const obs={day:d};
    let used=0;
    for(const [field,[station,lon,lat,row]] of Object.entries(table)){
        const value=number(row,d);
        if(value==null)continue;
        const i=d-row[0],flags=decode(row).flags;
        const checked=!!(flags[i>>3]&(128>>(i&7)));
        obs[field]=value;
        obs[field+'Source']={station,lon,lat,checked};
        used++;
    }
    return used?obs:null;
}
// Antecedent water balance, using completed days only. This estimates
// net supply including direct rainfall and evaporation over the lake.
// A gap in the 14-day window disables this initialisation.
export function priorSupply(key,days,q){
    if(typeof key!=='string')return null;
    const end=Math.floor(Math.min(days,q?.from??days)+.5)-1;
    const levels=hasGauge(key,'level');
    const level=gauge(key,end-14)?.level,last=gauge(key,end)?.level;
    if(levels&&(level==null||last==null))return null;
    let flow=0;
    for(let i=0;i<14;i++){
        const f=gauge(key,end-i)?.flow;
        if(f==null)return null;
        flow+=f;
    }
    if(!levels){
        const row=basins[key.toLowerCase()].flow[3];
        let count=0,total=0;
        for(let i=0;i<365;i++){
            const v=number(row,end-i);
            if(v!=null){total+=v;count++;}
        }
        return {flow:flow/14,rate:0,end,mean:count>290?total/count:flow/14};
    }
    return {flow:flow/14,rate:(last-level)/(86400*14),end};
}
export function closestStation(lon,lat){
    if(lat<55||lat>61||lon<8||lon>21)return null;
    let dist=115,near;
    for(const [name,x,y,row] of stations){
        const km=111.195*Math.hypot((lon-x)*Math.cos(.5*(lat+y)*rad),lat-y);
        if(km<dist){dist=km;near={name,km,lon:x,lat:y,row};}
    }
    return near;
}
export function stationDay(station,days,replay=false,duration=0){
    if(!station)return null;
    const {name,km,row}=station,day=Math.floor(days+.5);
    const [t,east,north,rh,pr,slp,cover]=Array.from({length:7},(_,i)=>{
        const at=d=>number(row,d,7,i);
        if(!replay)return at(day);
        return i===4?rainRate(at(day-1),at(day),at(day+1),days-day+.5,duration):dailyAnchor(days,at);
    });
    if([t,east,north,rh,pr,slp,cover].every(x=>x==null))return null;
    return {name,km,day,air:t==null?null:273.15+t,east,north,
        humidity:rh==null?null:rh/100,rain:pr,pressure:slp==null?null:1000+slp,
        cover:cover==null?null:cover/100};
}
const nx=48,ny=24,plane=nx*ny;
const decodeField=(t,x)=>t[0]+t[1]*x;
// Monthly means, subsampled every four Gaussian grid points. The end
// parallels and the 0/360 seam have no missing neighbours.
function stencil(lon,lat){
    const x=(lon/360%1+1)%1*nx,i=Math.floor(x)%nx;
    let j=0;
    while(j<ny-2&&lat<latitudes[j+1])j++;
    const fy=clip((latitudes[j]-lat)/(latitudes[j]-latitudes[j+1]),0,1);
    return [i+nx*j,(i+1)%nx+nx*j,x-i,fy];
}
const cache=new Map();
const normals=new Map();
function readGrid(key,m,q){
    const t=grids[key];
    let a=cache.get(key);
    if(!a){a=bytes(t[2]);cache.set(key,a);}
    const [i,j,x,y]=q,k=m*plane;
    const sample=p=>decodeField(t,a[p]);
    const v=p=>key==='rain'?sample(p)**2:sample(p);
    if(m<0||m>=936){
        // Commuting the mean with linear spatial interpolation keeps
        // the normals identical on maps and in a single weather column.
        const month=(m%12+12)%12,id=key+month;
        let grid=normals.get(id);
        if(!grid){
            grid=new Float64Array(plane);
            for(let yy=1991;yy<=2020;yy++){
                const at=((yy-1948)*12+month)*plane;
                for(let l=0;l<plane;l++)grid[l]+=v(at+l)/30;
            }
            normals.set(id,grid);
        }
        return ((1-x)*grid[i]+x*grid[j])*(1-y)+((1-x)*grid[i+nx]+x*grid[j+nx])*y;
    }
    return ((1-x)*v(k+i)+x*v(k+j))*(1-y)+((1-x)*v(k+i+nx)+x*v(k+j+nx))*y;
}
const monthly=new Map();
function field(m,q){
    const id=[m,...q].join('/');
    if(monthly.has(id))return monthly.get(id);
    const record={};
    for(const name of Object.keys(grids))record[name]=readGrid(name,m,q);
    if(monthly.size>=512)monthly.delete(monthly.keys().next().value);
    monthly.set(id,record);
    return record;
}
// Body-fixed weather pixels for both optical passes. Keep fields in
// instrument coordinates and reuse the brackets throughout the month.
export function weatherPixels(days,target,climateOnly=false){
    const m=monthAt(days),mid=i=>(monthDay(i)+monthDay(i+1))/2;
    const j=days<mid(m)?m-1:m+1;
    const t=(days-mid(m))/(mid(j)-mid(m));
    const q=[0,0,0,0];
    const outside=climateOnly||m<0||m>=936;
    const sample=(name,i)=>readGrid(name,outside?(i%12+12)%12-12:clip(i,0,935),q);
    for(let i=0;i<plane;i++){
        q[0]=i;q[1]=i;
        if(i>=plane-nx){q[0]=q[1]=i-nx;q[3]=1;}
        let k=4*i;
        for(const name of ['cover','rain','east','north']){
            const value=sample(name,m)*(1-t)+sample(name,j)*t;
            target[k++]=clip(Math.round(name==='cover'?value*2.55:name==='rain'?Math.sqrt(value)*36:128+value*8),0,255);
        }
    }
}
export function monthAt(days){
    const d=new Date(epoch+days*ms);
    return 12*(d.getUTCFullYear()-1948)+d.getUTCMonth();
}
export const monthDay=m=>(Date.UTC(1948,m,1)-epoch)/ms;
export function monthSample(m,lon,lat){
    const x=field(m,stencil(lon,lat));
    return {...x,normal:m<0||m>=936};
}
export function airUnits(record){
    const out={...record,cover:record.cover/100,pressure:record.pressure*100};
    // Specific humidity in g/kg moist air -> kg/kg dry air.
    const ratio=out.humidity/(1000-out.humidity);
    out.humidity=clip(ratio/saturation(out.air,out.pressure),0,1);
    return out;
}
export function weatherHistory(days,lon,lat,projection=null,duration=0,window=null,automatic=null){
    const predicted=forecastAt(projection,days,lon,lat);
    if(predicted?.light!=null){
        return {...predicted,month:monthAt(days),normal:false};
    }
    const q=stencil(lon,lat),m=monthAt(days),mid=i=>(monthDay(i)+monthDay(i+1))/2;
    const locked=window?.forecast||projection&&days>=projection.from;
    const normal=!!locked||m<0||m>=936;
    const neighbour=days<mid(m)?m-1:m+1;
    const t=clip((days-mid(m))/(mid(neighbour)-mid(m)),0,1);
    const reference=i=>field(locked?(i%12+12)%12-12:i,q);
    const a=reference(m),b=locked||normal===(neighbour<0||neighbour>=936)?reference(neighbour):a;
    const out={normal,month:m};
    for(const k of Object.keys(a))out[k]=a[k]+(b[k]-a[k])*t;
    Object.assign(out,airUnits(out));
    out.referenceCover=out.cover;
    const st=!locked&&stationDay(closestStation(lon,lat),days,true,duration);
    if(st){
        const f=clip((115-st.km)/85,0,1);
        for(const k of ['air','east','north','cover','rain','pressure','humidity']){
            if(st[k]!=null)out[k]+=((k==='pressure'?st[k]*100:st[k])-out[k])*f;
        }
        out.station=st;out.stationWeight=f;
    }
    if(predicted){
        // Early gauges can predate any co-located air observations.
        // Leave the background normal clearly marked in this case.
        for(const k of Object.keys(predicted))if(k in out)out[k]=predicted[k];
        if(predicted.air!=null)out.prediction=predicted.prediction;
    }
    // A prepared reconstruction can contain observations from both sides
    // of a gap. It is never a permissible input for a cut-off forecast.
    if(!projection&&automatic&&(!window?.forecast||automatic.forecast&&automatic.source===window.source))
        assimilate(out,automatic,days,lon,lat,duration);
    return !projection&&window?assimilate(out,window,days,lon,lat,duration):out;
}
// Boundary conditions are imposed before computing pressure, density,
// evaporation or cloud water. Return a new air parcel for each query.
export function datedAir(base,days,lon,lat,height=0,lightRatio=1,projection=null,duration=0,window=null,automatic=null){
    const w=weatherHistory(days,lon,lat,projection,duration,window,automatic),T=w.air*Math.pow(lightRatio,.25);
    const H=287.05*T/9.81;
    const reduced=w.pressure*Math.exp(-height/H);
    const sameHeight=w.observed?.elevation!=null&&Math.abs(w.observed.elevation-height)<=10;
    const p=sameHeight&&w.localPressure!=null?reduced+(w.localPressure-reduced)*w.observed.weight:reduced;
    const temperature=clip(T,120,400);
    const humidity=clip(w.humidity,0,1);
    return {...base,temperature,H,pressure:p,density:p/(287.05*temperature),
        daily:w.light*lightRatio,direct:base.direct*(1-.63*w.cover),
        humidity,wind:w.east,cross:w.north,cloudFraction:w.cover,
        gust:w.gust,visibility:w.visibility,cloudBase:w.base??w.ceiling,
        skin:w.skin,seaIce:w.ice,rain:w.rain/24,history:w};
}
export function historyLabel(air,obs){
    const w=air.history,lines=[];
    if(w){
        lines.push(w.prediction?'Prognos · '+w.prediction:(w.normal?'Månadsnormal 1991–2020':'Månadsfält 1948–2025')+' · NOAA NCEP/NCAR'+
            (w.station?' + SMHI '+w.station.name+' ('+Math.round(w.station.km)+' km, interpolerade dygnsvärden)':''));
        if(w.observed)lines.push(w.observed.source+' · '+w.observed.label+
            ' · '+w.observed.km.toFixed(1)+' km · lokal vikt '+Math.round(w.observed.weight*100)+' %');
        lines.push((air.temperature-273.15).toFixed(1)+' °C · '+(air.pressure/100).toFixed(1)+' hPa · vind Ö '+
            air.wind.toFixed(1)+' N '+air.cross.toFixed(1)+' m/s · moln '+Math.round(w.cover*100)+
            ' % · nederbörd '+w.rain.toFixed(1)+' mm/dygn');
    }
    if(obs){
        for(const [key,what,u,digits] of [['level','nivå','m',2],['flow','flöde','m³/s',1],['water','vattentemperatur','°C',2]]){
            if(obs[key]==null)continue;
            if(obs.prediction){
                lines.push('Prognos · '+what+' '+obs[key].toFixed(digits)+' '+u);
                continue;
            }
            const source=obs[key+'Source'];
            lines.push('SMHI '+source.station+' · '+what+' '+obs[key].toFixed(digits)+' '+u+
                (source.interpolated?' · mellan dygnsvärden':'')+(source.checked?'':' · ej grön kvalitetskod'));
        }
    }
    return lines.join('\n');
}
