// Station assimilation and date selection shared by the scene, hydrology
// and the weather inspector. A forecast request never reads observations.
import {precipitationPhase,surfaceHistory} from './RelationCloudInterception.js';
import {readWindow,saveWindow} from './RelationCloudWeatherBoundary.js';
import {stations,periods,yearOf,distance,localReports,monthlyNeighbours,
    nationalRow,locateSite,cleanName} from './RelationCloudWeatherArchive.js';
import {profiles,nearby,backgroundTrack,atBackground,stationEstimate} from './RelationCloudWeatherFit.js';
import {weights,coastWeights,bareWeights} from './RelationCloudWeatherWeights.js';
import {epochHour,columnAt,detailed,selectForecast,selectWeather} from './RelationCloudForecastAtlas.js';
import {brightnessSeries,localBrightness,correctedCover} from './RelationCloudThermalSky.js';
import {weatherHistory} from './RelationCloudHistory.js';

export const utc=h=>new Date(Math.round(h*3600)*1000).toISOString().slice(0,16).replace('T',' ')+' UTC';
export const atHour=days=>epochHour+days*24;
const shifted=(lon,lat)=>stations.find(s=>distance(lon,lat,s.lon,s.lat)<.5);
const forecastIds=['smhi','ifs','icon','snow','gfs'];
function stationRun(hour,lon,lat,source){
    const s=shifted(lon,lat);
    if(!s)return null;
    const j=forecastIds.indexOf(source);
    if(j<1||j>3)return null;
    const p=periods.findIndex(([ref,n])=>hour>=ref&&hour<=ref+n-1);
    if(p<0)return null;
    const rows=s.runs[p].map((_,i)=>nationalRow(s,p,i,j)).filter(v=>v&&v.ref<=v.hour);
    if(!rows.length||hour<rows[0].hour||hour>rows.at(-1).hour)return null;
    return {tracks:backgroundTrack(rows),ref:rows[0].ref,model:rows[0].source};
}

async function gridWindow(lon,lat,hour,source){
    const select=t=>selectWeather(t,false,source);
    const selected=select(hour);
    if(!selected)return null;
    const rows=[],used=new Set();
    const day=Math.floor(hour/24)*24;
    // Each side needs the full 24 h, a neighbouring time for both end
    // derivatives, and two adjacent days for the gap predictors.
    for(let i=day-36;i<=day+60;i++){
        const pair=select(i);
        if(!pair||(!selected.analysis&&!pair.analysis&&pair.ref!==selected.ref))continue;
        for(const row of [pair.l,pair.r]){
            const t=row[0]+row[1];
            if(used.has(t))continue;
            rows.push(await columnAt(pair,row,lon,lat));
            used.add(t);
        }
    }
    const model=selected.analysis?'GFS-analys':selected.handover?'GFS-analys + prognos':'GFS';
    return {tracks:backgroundTrack(rows),ref:selected.ref,model,resolution:detailed(selected)?.25:360/selected.width,
        from:rows[0].hour,until:rows.at(-1).hour};
}
function options(grid,hour){
    const {rate,...data}=atBackground(grid.tracks,hour);
    if(!Object.keys(data).length)return null;
    return {...data,rate,ref:grid.ref,model:grid.model,resolution:grid.resolution,
        visLower:grid.model.startsWith('GFS')&&data.visibility>=23800};
}
export function localDate(hour){
    const y=yearOf(hour);
    return y>=1701&&y<=2026;
}
export async function weatherWindow(lon,lat,hour,{source='auto',label='',elevation=null}={}){
    if(!Number.isFinite(hour)||!(Math.abs(lat)<=90&&Math.abs(lon)<=180))throw Error('Weather coordinates');
    const day=Math.floor(hour/24);
    const forecast=source!=='auto'&&source!=='smhi'&&source!=='station';
    const monthly=source==='auto'&&yearOf(hour)<2024;
    const observation=forecast?Promise.resolve([]):monthly?monthlyNeighbours(lon,lat,hour):
        localReports(lon,lat,hour,{from:day*24-48,until:day*24+72,only:source==='smhi'?'SMHI':null});
    const g=forecast&&!source.startsWith('gfs')?stationRun(hour,lon,lat,source):
        source==='smhi'||source==='station'?null:gridWindow(lon,lat,hour,source);
    // The analysis uses observations on both sides. A predictor trained
    // against masked stations may only see a real, already-issued run.
    const addPrior=source==='auto'&&selectForecast(hour)&&selectWeather(hour)?.analysis;
    const [reports,grid,priorRun,infrared]=await Promise.all([observation,g,
        addPrior?gridWindow(lon,lat,hour,'gfs'):null,
        source==='auto'&&!monthly?brightnessSeries(hour,lon,lat):null]);
    const prior=(priorRun??(grid?.model==='GFS'?grid:null))?.tracks;
    const series=profiles(reports,monthly);
    return {lon,lat,label,elevation,day,series,infrared,near:nearby(series),prior,grid,
        forecast,source,monthly,requested:hour};
}

export function weatherBase(w,hour){
    return weatherHistory((hour-epochHour)/24,w.lon,w.lat);
}
export function analyse(field,hour=field.requested,lon=field.lon,lat=field.lat,height=field.elevation,keys){
    // This is the background only. An explicit station analysis is passed
    // into the physical model separately, never via a global mutable cache.
    const days=(hour-epochHour)/24;
    const base=weatherHistory(days,lon,lat);
    const data=field.grid&&options(field.grid,hour);
    if(field.forecast&&!data)return null;
    const ir=localBrightness(field.infrared,hour);
    if(ir&&data){
        data.brightness=ir.value;
        data.cover=correctedCover(data,ir.value,ir.weight);
        delete data.rate.cover;
    }
    const blended=field.forecast?data:{...base,...data};
    if(field.monthly)delete blended.station;
    const model=field.source==='smhi'?coastWeights:field.prior?weights:bareWeights;
    const out=stationEstimate(field,hour,lon,lat,blended,model,{height,monthly:field.monthly,keys});
    if((field.source==='smhi'||field.source==='station')&&!out.sites.length)return null;
    return {...out,lon,lat,hour,monthly:field.monthly,forecast:field.forecast,label:field.label,
        background:base.normal?'normal 1991–2020':'NCEP/NCAR',elevation:height,
        direct:Object.keys(out.support).filter(k=>out.support[k].direct)};
}

export function timeFromText(arg){
    const match=/^(\d{4})-(\d\d)-(\d\d)(?:(?:t| )(\d\d?):(\d\d)(?::(\d\d))?)?z?$/i.exec(arg);
    if(!match)return null;
    const [year,m,d,h=0,n=0,s=0]=match.slice(1).map(x=>x==null?undefined:Number(x));
    if(year<1000||year>9999||m<1||m>12||d<1||d>31||h>23||n>59||s>59)return null;
    const date=new Date(Date.UTC(year,m-1,d,h,n,s));
    if(date.getUTCDate()!==d)return null;
    return date.getTime()/3600000;
}
const defaultHour=Date.UTC(2026,11,20,12)/3600000;
export const weatherHelp='@väder Visby 2026-09-11 08:15 · @väder KJFK 2024-07-14 16:51 · @väder 59.33 18.06 2026-11-18 10:30 gfs · @väder jämför · @väder auto';
export async function weatherQuery(arg,here=null){
    const source=arg.match(/(?:^|\s)(smhi|ifs|icon|snow|gfs|gfs025|station)$/i)?.[1]?.toLowerCase()??'auto';
    if(source!=='auto')arg=arg.slice(0,-source.length).trim();
    const date=arg.match(/(?:^|\s)(\d{4}-\d\d-\d\d(?:[t ]\d\d?:\d\d(?::\d\d)?)?z?)$/i)?.[1];
    if(date)arg=arg.slice(0,-date.length).trim();
    const hour=date?timeFromText(date):here?.hour??defaultHour;
    if(hour==null)return {error:'Ogiltig UTC-tid. '+weatherHelp};
    const coords=arg.replaceAll(',','.').split(/\s+/).map(Number);
    let at;
    if(!arg&&here)at=here;
    else if(coords.length===2&&Math.abs(coords[0])<=90&&Math.abs(coords[1])<=180)
        at={lat:coords[0],lon:coords[1],label:coords.join(' ')};
    else at=await locateSite(arg||'Visby',hour);
    if(at?.ambiguous)return {error:'Flera stationer med samma namn. Välj '+at.ambiguous.map(r=>r.code).join(' · ')};
    if(!at)return {error:'Ingen station för plats och år. '+weatherHelp};
    return {at,hour,source,explicit:!!date};
}

export function prepareBoundary(field,sample=analyse(field)){
    if(!sample||!sample.sites.length&&!sample.model)return null;
    const {lon,lat,requested:t,monthly}=field;
    // Keep every nearby observation minute. A 15 minute grid resolves
    // the background between reports. Extra points beside the padding
    // keep the analyst's selection in the interior, even at midnight.
    const delta=monthly?24:1/4,span=monthly?36*24:24;
    const hours=new Set([Math.round(t*3600)]);
    for(let i=Math.ceil((t-span)/delta);i<=(t+span)/delta;i++)hours.add(Math.round(i*delta*3600));
    for(const s of field.series){
        if(distance(s.lon,s.lat,lon,lat)>120)continue;
        for(const track of Object.values(s.tracks)){
            for(const p of track.a)if(Math.abs(t-p.hour)<span)hours.add(Math.round(p.hour*3600));
        }
        for(const p of s.rain)for(const h of [p.left,p.hour])
            if(Math.abs(t-h)<span)hours.add(Math.round(h*3600));
    }
    const axis=Array.from(hours).sort((a,b)=>a-b),mid=axis.indexOf(Math.round(t*3600));
    const list=axis.map(second=>analyse(field,second/3600));
    // Keep the connected neighbourhood of the selected instant. Never
    // draw a line through an interval that has no supported samples.
    if(!list[mid])return null;
    let left=mid,right=mid;
    while(list[left-1])left--;
    while(list[right+1])right++;
    const points=list.slice(left,right+1);
    if(!monthly)surfaceHistory(points,lon,lat);
    const origin=sample.forecast?'Prognos '+sample.model:
        [...new Set(sample.sites.flatMap(s=>s.sources).concat(sample.model??[]))].join(' + ');
    return saveWindow(points,{lon,lat,label:sample.label||sample.sites[0]?.label||lon.toFixed(3)+'°',
        elevation:field.elevation??sample.support.localPressure?.elevation,monthly,
        origin,model:sample.model,ref:sample.ref,radius:monthly?160:60,fade:monthly?48:2,
        visLower:sample.visLower,focus:t,source:field.source,forecast:sample.forecast});
}
const fmt=(x,n=1)=>Number.isFinite(x)?x.toFixed(n):'–';
const signed=x=>Number.isFinite(x)?(x>=0?'+':'')+fmt(x,2):'–';
const names={air:'T',pressure:'p',humidity:'RH',east:'Ö',north:'N',visibility:'sikt',cover:'moln',rain:'regn',gust:'by'};
export function weatherLabel(s){
    const support=s.support??{},station=s.sites?.[0],temp=support.air;
    const lines=[(s.label||station?.label||'Jorden')+' · '+utc(s.hour)+' · '+(s.forecast?'prognos':s.monthly?'månadsanalys':'väderanalys')];
    const measure=Object.keys(names).filter(k=>support[k]?.direct&&!support[k].lower);
    if(measure.length)lines.push('Mätt här · '+measure.map(k=>names[k]+(support[k].checked?'':'*')).join(', ')+
        (measure.some(k=>!support[k].checked)?' · * begränsad kvalitetskontroll':''));
    if(station)lines.push(s.sites.length+' platser · närmast '+station.label+' '+fmt(station.km,2)+' km · '+
        [...new Set(s.sites.flatMap(r=>r.sources))].join(' + '));
    if(s.model)lines.push(s.model+(s.ref==null?' · var sjätte timme':' · start '+utc(s.ref))+(s.resolution?' · '+s.resolution+'°'+(s.resolution===.25&&s.ref==null?' + 1° för tryck, fukt, nederbörd och ytskikt':''):''));
    if(!s.forecast&&!s.model)lines.push('Bakgrund · '+s.background+(s.monthly?' · månadsmedel anger inget timväder':''));
    if(!s.forecast&&!measure.length&&!station&&!s.model)lines.push('Inga samtidiga närmätningar. Bara bakgrundsfält.');
    lines.push(fmt(s.air-273.15,2)+' °C · '+fmt(s.humidity*100,0)+' % RH · '+fmt(s.pressure/100)+' hPa vid havsnivå'+
        (s.localPressure!=null?' · '+fmt(s.localPressure/100)+' hPa vid stationen':''));
    const speed=Math.hypot(s.east,s.north);
    const wind=speed>.05?(Math.atan2(-s.east,-s.north)*180/Math.PI+360)%360:null;
    lines.push('Vind '+fmt(speed)+' m/s'+(wind!=null?' från '+Math.round(wind)+'°':'')+
        ' · Ö '+fmt(s.east)+' N '+fmt(s.north)+(s.gust==null?'':' · by '+fmt(s.gust)+' m/s'));
    lines.push('Moln '+fmt(s.cover*100,0)+' %'+(s.base!=null?' · bas '+fmt(s.base,0)+' m':'')+
        (s.visibility!=null?' · sikt '+(s.visLower?'≥ ':'')+fmt(s.visibility/1000,2)+' km':'')+
        (s.rain!=null?' · '+fmt(s.rain/24,2)+' mm/h'+(support.rain?' över '+support.rain.period+' min':' (modell)'):''));
    if(!s.monthly&&s.rain>0&&Number.isFinite(s.air)){
        const part=precipitationPhase(s.air,s.humidity,s.localPressure??s.pressure);
        lines.push('Beräknad våttemperatur '+fmt(part.wetBulb)+' °C · snöandel '+fmt(part.snow*100,0)+' % av vattenmängden');
    }
    if(s.brightness!=null)lines.push('NOAA GridSat-B1 · IR-ljusstyrketemperatur '+fmt(s.brightness)+' K'+
        (Number.isInteger(s.hour/3)?' · tre timmars upplösning':' · interpolerad mellan satellitpass'));
    if(support.rain?.conflict)lines.push('Överlappande regnmått är oförenliga. Kortare intervall har företräde.');
    if(temp&&!temp.measured&&temp.left!=null&&temp.right!=null)
        lines.push('Temperatur mellan '+utc(temp.left)+' och '+utc(temp.right));
    if(temp&&!temp.twoSided&&!temp.measured)lines.push('Temperatur stöds från en sida av tidsluckan.');
    if(s.rate)lines.push('Beräknad ändring/timme · '+signed(s.rate.air)+' °C · '+signed(s.rate.pressure/100)+
        ' hPa · Ö '+signed(s.rate.east)+' N '+signed(s.rate.north)+' m/s');
    if(temp&&s.sites.length>1)lines.push('Spridning mellan temperaturunderlag '+fmt(temp.spread,2)+' °C. Ingen felgräns.');
    return lines.join('\n');
}
export function weatherCurve(window,variable='air'){
    const [title,unit,scale,shift]=({
        air:['Lufttemperatur','°C',1,-273.15],pressure:['Lufttryck','hPa',.01,0],
        humidity:['Relativ fuktighet','%',100,0],east:['Vind österut','m/s',1,0],
        north:['Vind norrut','m/s',1,0],cover:['Molnandel','%',100,0],
        brightness:['GridSat-B1 · IR-ljusstyrketemperatur','K',1,0],
        change:['Temperaturändring','°C/h',1,0]
    })[variable];
    const times=Array.from(window.times);
    if(times.length<2)return null;
    const series=times.map(h=>readWindow(window,h));
    const values=series.map(record=>{
        const x=variable==='change'?record.rate.air:record[variable];
        return x==null?null:scale*x+shift;
    });
    if(!values.some(Number.isFinite))return null;
    const position=times.map(h=>(h-times[0])/(times.at(-1)-times[0]));
    const selected=times.reduce((i,x,j)=>Math.abs(x-window.focus)<Math.abs(times[i]-window.focus)?j:i,0);
    const labels=times.map(h=>utc(h).slice(window.monthly?0:5,16));
    return {title,unit,values,times,labels,position,selected,primary:title,jumpLabel:'Visa tidpunkt'};
}
export function forecastScores(){
    const out=[];
    const pairs=[['air',1],['pressure',.01],['wind',1],['cover',100]];
    for(let j=1;j<=3;j++){
        const tests=pairs.map(()=>[]),codes=['','ECMWF IFS','DWD ICON','SMHI SNOW'];
        for(const s of stations)for(let p=0;p<periods.length;p++){
            for(let i=0;i<periods[p][1];i++){
                const v=nationalRow(s,p,i),f=nationalRow(s,p,i,j);
                if(!v||!f||!(f.ref<=v.hour))continue;
                for(let z=0;z<pairs.length;z++){
                    const [k,unit]=pairs[z];
                    if(k==='wind'){
                        if([v.east,v.north,f.east,f.north].every(Number.isFinite)&&(v.mask&48)===48)
                            tests[z].push(Math.hypot(v.east-f.east,v.north-f.north));
                    }else if(Number.isFinite(v[k])&&Number.isFinite(f[k])&&(v.mask&({air:1,pressure:8,cover:1024})[k]))
                        tests[z].push(Math.abs(v[k]-f[k])*unit);
                }
            }
        }
        if(tests.some(a=>a.length))out.push({name:codes[j],scores:tests.map(a=>[a.length,a.length?a.reduce((s,x)=>s+x,0)/a.length:null])});
    }
    return out;
}
export function weatherComparison(){
    const lines=['Sex SMHI-stationer · godkända värden vid samma UTC · medelabsolutfel (antal)'];
    for(const {name,scores} of forecastScores()){
        const units=['°C','hPa','m/s vektorfel','procentenheter moln'];
        lines.push(name+' · '+scores.map(([n,x],j)=>n?fmt(x,2)+' '+units[j]+' ('+n+')':'').filter(Boolean).join(' · '));
    }
    lines.push('Blandade prognoslängder. Saknade värden utelämnas.');
    return lines.join('\n');
}

// The catchment solver advances on fixed hourly checkpoints. The input
// series remains in UTC even for a run launched between checkpoints.
// Precipitation uses its own finer interval grid for exact partial steps.
const solverKeys=['air','humidity','east','north','cover','gust','visibility','pressure','localPressure','rain','skin','ice'];
export async function weatherDay(site,day){
    const from=day*24;
    const field=await weatherWindow(site.lon,site.lat,from+12,{elevation:site.level??null});
    if(field.monthly||(!field.grid&&!field.series.length))return null;
    const sample=(h,keys)=>analyse(field,h,site.lon,site.lat,site.level,keys);
    const points=Array.from({length:25},(_,i)=>sample(from+i,solverKeys));
    const nodes=new Set(points.map(p=>Math.round(p.hour*3600)));
    for(const s of field.series){
        if(distance(s.lon,s.lat,site.lon,site.lat)>=35)continue;
        for(const p of s.rain)for(const h of [p.hour,p.left])
            if(h>from&&h<from+24)nodes.add(Math.round(h*3600));
    }
    const precipitation=Float64Array.from([...nodes].sort((a,b)=>a-b),k=>k/3600);
    const rates=precipitation.map((h,i)=>{
        if(i===0)return points[0].rain;
        const mid=(precipitation[i-1]+h)*.5;
        return sample(mid,['rain']).rain;
    });
    const first=points.find(p=>p.sites.length||p.model);
    if(!first)return null;
    return saveWindow(points,{lon:site.lon,lat:site.lat,elevation:site.level,radius:60,
        model:first.model,label:site.name,origin:'Dygnsanalys',complete:true,focus:from+12,precipitation,rates});
}
