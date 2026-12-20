// Curves use the very same measurements and orbit evaluators as navigation.
// No station, gap, ephemeris or model result is labelled as a direct fix.
import {solarCurve,irradianceCurve} from './RelationCloudSolar.js';
import {cosmicCurve} from './RelationCloudCosmology.js';
import {dateOf,solarState,lunarState,cometState,cometInfo,forecastOrbit,centres} from './RelationCloudEphemeris.js';
import {monthSample,monthDay,gauge,stationDay,closestStation} from './RelationCloudHistory.js';
import {depthColumn,marineDensity,oceanPressure} from './RelationCloudOceanAtlas.js';
import {localSamples} from './RelationCloudShark.js';
import {closestCoastal,coastalDay} from './RelationCloudCoastalHistory.js';
import {gaugeFor} from './RelationCloudWaterways.js';
import {earthSea,earthWater,groundSite,current,lookup,relative,pc,au} from './RelationCloudCosmos.js';
import {lakeTemperatureCurve} from './RelationCloudLakeTemperature.js';
const norm=a=>Math.hypot(...a);
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const diff=(a,b)=>a.map((x,i)=>x-b[i]);
const unit=a=>a.map(x=>x/norm(a));
const cross=(a,b)=>a.map((_,i)=>a[(i+1)%3]*b[(i+2)%3]-b[(i+1)%3]*a[(i+2)%3]);
const fmt=n=>n==null?'lucka':n.toLocaleString('sv-SE',{maximumSignificantDigits:5});
const month=(y,m=0)=>12*(y-1948)+m;
const sum=v=>v.reduce((s,x)=>s+x,0);

// Freeze all parameters at the split. The last anomaly decays with the
// AR(1) identified on adjacent training months, never across missing data.
// No observation from the holdout is fed back to later predictions.
export function seasonalForecast(series,start,cut){
    const train=series.slice(0,cut);
    const means=Array.from({length:12},(_,m)=>{
        const v=train.filter((x,i)=>Number.isFinite(x)&&(start+i+12000)%12===m);
        return v.length>=2?sum(v)/v.length:null;
    });
    const base=i=>means[(start+i+12000)%12];
    const residual=train.map((x,i)=>x==null||base(i)==null?null:x-base(i));
    let covariance=0,variance=0;
    for(let i=1;i<cut;i++){
        const a=residual[i-1],b=residual[i];
        if(a!=null&&b!=null){covariance+=a*b;variance+=a*a;}
    }
    const ar=Math.max(-.99,Math.min(.99,variance?covariance/variance:0));
    const last=residual.findLastIndex(x=>x!=null);
    const fit=series.map((_,i)=>i<cut||base(i)==null||last<0?null:base(i)+residual[last]*ar**(i-last));
    let mae=0,mse=0,n=0,naive=0;
    for(let i=cut;i<fit.length;i++)if(fit[i]!=null&&series[i]!=null){
        const error=fit[i]-series[i];
        mae+=Math.abs(error);mse+=error*error;naive+=Math.abs(series[i]-base(i));n++;
    }
    return {fit,n,cut,mae:n?mae/n:null,rmse:n?Math.sqrt(mse/n):null,naive:n?naive/n:null,ar};
}

const fields={
    nivå:['level','m'],vattenstånd:['level','m'],flöde:['flow','m³/s'],vattentemperatur:['water','°C'],
    luft:['air','°C'],temperatur:['air','°C'],moln:['cover','%'],vind:['wind','m/s'],
    regn:['rain','mm/dygn'],nederbörd:['rain','mm/dygn'],tryck:['pressure','hPa'],
    värme:['light','W/m²'],is:['ice','%'],yta:['skin','°C']
};
function reading(x,k,station){
    if(k==='wind')return x.east==null||x.north==null?null:Math.hypot(x.east,x.north);
    if(x[k]==null)return null;
    if(k==='air')return x.air-273.15;
    if(k==='cover'&&station||k==='ice')return 100*x[k];
    return x[k];
}
const marine={
    havsnivå:[6,'Havsvattenstånd','m RH 2000'],havstemperatur:[5,'Havstemperatur','°C'],
    våghöjd:[1,'Signifikant våghöjd','m'],kustsalt:[4,'Praktisk salthalt','SP'],
    djupsalt:[4,'Praktisk salthalt','SP'],salthalt:[0,'Praktisk salthalt','SP'],
    salt:[0,'Praktisk salthalt','SP'],kustprov:[0,'Provtemperatur','°C']
};
function coastalCurve(space,name,years){
    if(current(space)?.name!=='jorden'||!space.skimming)return {message:'Välj en plats vid svenska kusten först.'};
    const {lon,lat}=groundSite(space),[p,kind,unit]=marine[name];
    const [y0,y1]=years??(p===6?[1888,2026]:p?[1990,2026]:[1991,2025]);
    const start=month(y0),end=month(y1+1);
    const lo=Math.ceil(monthDay(start)),hi=Math.ceil(monthDay(end));
    if(!p){
        const field=name==='kustprov'?'T':'SP',bottom=field==='T'?'deepT':'deepSP';
        const q=localSamples(lon,lat,lo,hi,field);
        if(!q)return {message:'SMHI SHARK saknar ytprov inom 75 km för de valda åren.'};
        const {rows}=q,times=rows.map(r=>r.day),labels=times.map(t=>dateOf(t).slice(0,10));
        const values=rows.map(r=>r[field]),compare=rows.map(r=>r[bottom]);
        const position=times.map(t=>times.length===1?.5:(t-times[0])/(times.at(-1)-times[0]));
        const title=kind+' · '+unit+' · SMHI SHARK '+q.name+' · '+q.km.toFixed(1)+' km';
        const pending=rows.filter(r=>!(r.flags&1)||r[bottom]!=null&&!(r.flags&2)).length;
        return {title,unit,values,times,labels,primary:'0–2 m',compare,compareName:'10–20 m',position,samples:true,
            message:title+'\n'+rows.length+' provdagar med ytprov · '+compare.filter(Number.isFinite).length+
                ' med djupare prov · '+pending+' ej slutkontrollerade provdagar. Punkter visar provdagens medel.'};
    }
    const q=closestCoastal(lon,lat,p,lo,hi,name==='djupsalt');
    if(!q)return {message:'SMHI saknar den här kustserien inom 95 km under perioden. För salthalt, prova @kurva salthalt.'};
    const {s,km}=q,values=[],times=[],labels=[];
    let used=0,pending=0;
    for(let i=start;i<end;i++){
        const a=Math.ceil(monthDay(i)),b=Math.ceil(monthDay(i+1));
        let n=0,total=0,provisional=0;
        for(let day=a;day<b;day++){
            const item=coastalDay(s,day);
            if(!item)continue;
            total+=item.value;n++;
            if(!item.good)provisional++;
        }
        times.push(a+Math.floor((b-a)/2));labels.push(dateOf(a).slice(0,7));
        if(n>=Math.ceil(.8*(b-a))){values.push(total/n);used+=n;pending+=provisional;}
        else values.push(null);
    }
    const valid=values.map((v,i)=>v==null?-1:i).filter(i=>i>=0);
    if(!valid.length)return {message:'Inga månader med minst 80 % täckning vid '+s.name+'.'};
    const cut=valid[Math.floor(.8*valid.length)],test=seasonalForecast(values,start,cut);
    const title=kind+' · '+unit+' · SMHI '+s.name+' · '+km.toFixed(1)+' km'+([4,5].includes(p)?' · '+s.z+' m djup':'');
    const message=[title,valid.length+' månadsmedel · '+used+' dygn, varav '+pending+
        ' ej slutkontrollerade · '+(values.length-valid.length)+' luckor · minst 80 % täckning'];
    if(test.n)message.push('Fryst prognos från '+labels[cut]+' · '+test.n+' kontrollmånader · medelfel |Δ| '+
        fmt(test.mae)+' '+unit+' · säsongsmedel |Δ| '+fmt(test.naive));
    return {title,unit,values,times,labels,primary:'Månadsmedel',message:message.join('\n'),cut,test,compare:test.fit,compareName:'Prognos'};
}
function waterClimate(space,arg,years){
    const site=earthWater(space),body=current(space);
    if(body.name!=='jorden')return {message:'Välj en plats på jorden, till exempel @vatten Vänern.'};
    const [k,unit]=fields[arg],hydro=['level','flow','water'].includes(k);
    const {lon,lat}=groundSite(space),key=site&&gaugeFor(site,k);
    if(site?.kind==='ocean'&&(k==='level'||k==='water'))return coastalCurve(space,k==='level'?'havsnivå':'havstemperatur',years);
    if(hydro&&typeof key!=='string')return {message:'Här saknas kopplad vattenstation. Prova nivå vid Vänern eller flöde vid Emån.'};
    const station=hydro||['light','ice','skin'].includes(k)?null:closestStation(lon,lat);
    const fallback=k==='water'?[1976,1997]:hydro?[key==='Mälaren'?2014:1960,2026]:
        station?[1995,2025]:[1948,2025];
    const [y0,y1]=years??fallback,a=month(y0),b=month(y1+1);
    const values=[],labels=[],times=[];
    let used=0,src='';
    for(let m=a;m<b;m++){
        const lo=Math.ceil(monthDay(m)),hi=Math.ceil(monthDay(m+1));
        labels.push(dateOf(lo).slice(0,7));times.push(lo+Math.floor((hi-lo)/2));
        if(!station&&!hydro){
            const r=monthSample(m,lon,lat);
            values.push(r.normal?null:reading(r,k,false));
            if(!r.normal)used++;
            continue;
        }
        let total=0,n=0;
        for(let d=lo;d<hi;d++){
            const item=station?stationDay(station,d):gauge(key,d);
            const x=item&&reading(item,k,true);
            if(x==null)continue;
            if(hydro)src=item[k+'Source'].station;
            n++;total+=x;
        }
        // Never fill a missing month with a zero or another station.
        if(n>=Math.ceil(.8*(hi-lo))){values.push(total/n);used+=n;}
        else values.push(null);
    }
    const n=values.filter(Number.isFinite).length;
    if(!n)return {message:'Inga giltiga månadsmedel i den här serien och perioden. Prova andra år eller en annan station.'};
    const source=station?'SMHI '+station.name+' · '+Math.round(station.km)+' km':hydro?'SMHI '+src:'NOAA NCEP/NCAR · återanalys';
    const title=arg[0].toUpperCase()+arg.slice(1)+' · '+unit+' · '+source;
    const message=[title,n+' månadsmedel · '+(station||hydro?used+' dygn, minst 80 % täckning per månad':'7,5° i longitud')+
        ' · '+(values.length-n)+' luckor'];
    const valid=values.map((v,i)=>v==null?-1:i).filter(i=>i>=0);
    const cut=valid[Math.floor(.8*n)],test=seasonalForecast(values,a,cut);
    if(test.n>0)message.push('Fryst prognos från '+labels[cut]+' · '+test.n+' kontrollmånader · medelfel |Δ| '+
        fmt(test.mae)+' '+unit+' · RMSE '+fmt(test.rmse)+' · säsongsmedel |Δ| '+fmt(test.naive));
    else message.push('För få tidigare månader för ett separat prognosprov.');
    return {message:message.join('\n'),title,unit,values,times,labels,primary:station||hydro?'Månadsmedel':'Återanalys',compare:test.fit,compareName:'Prognos',test,cut};
}

export function parallax(o,d){
    const earth=lookup('jorden'),sun=lookup('sol');
    const ray=a=>relative(o,{anchor:a.index,days:d,delta:[0,0,0]});
    const p=ray(sun),distance=norm(p),centre=unit(p);
    const u=unit(cross(Math.abs(centre[2])>.94?[0,1,0]:[0,0,1],centre)),v=cross(centre,u);
    const offset=diff(ray(earth),p);
    const radToMas=1000*648000/Math.PI;
    const q=axis=>Math.atan2(dot(offset,axis),distance+dot(offset,centre))*radToMas;
    return {x:q(u),y:q(v),annual:1000*pc/distance,pc:distance/pc};
}
function orbitCurve(space,name,target,years){
    const o=target?lookup(target):current(space);
    if(!o)return {message:'Okänt mål. Prova @kurva bana halley 1985 1987.'};
    const par=name==='parallax',lunar=o.name==='månen';
    if(par&&(o.type!==1||o.name==='sol'))return {message:'Prova @parallax proxima för en årlig rörelse sedd från jorden.'};
    if(!par&&!o.comet&&(!Object.hasOwn(centres,o.name)||o.name==='sol'))
        return {message:'Prova @kurva bana jorden, @kurva bana månen eller @kurva bana halley.'};
    const centre=space.days??0;
    const first=years?Math.max(-73048,monthDay(month(years[0]))):Math.min(18262-366,Math.max(-73048,Math.floor(centre)-183));
    const last=years?Math.min(18262,monthDay(month(years[1]+1))):first+365.25;
    const samples=Math.min(1000,Math.max(180,Math.ceil(last-first))),times=[],labels=[],values=[],compare=[];
    const state=d=>o.comet?cometState(o.comet,d):lunar?lunarState(d):solarState(o.name,d);
    const unit=par?'mas':lunar?'km':'AU';
    const title=(par?'Årlig parallax · ':'Avstånd till '+(lunar?'jorden':'solen')+' · ')+o.name+' · '+unit;
    const message=[title];
    for(let i=0;i<=samples;i++){
        const d=first+(last-first)*i/samples;
        times.push(d);labels.push(dateOf(d).slice(0,10));
        if(par){
            const p=parallax(o,d);
            values.push(p.x);compare.push(p.y);
        }else values.push(norm(state(d).slice(0,3))/(lunar?1000:au));
    }
    if(par){
        const p=parallax(o,centre);
        message.push(fmt(p.pc)+' pc · 1 AU motsvarar '+fmt(p.annual)+' mas · två tangentaxlar · '+(o.motion?'HYG med egenrörelse':'katalogavstånd'));
    }else{
        const info=o.comet&&cometInfo(o.comet);
        message.push(info?'JPL Horizons · observationsbåge '+info.arc+' · maxfel vid kontrollpunkter '+fmt(info.maxKm)+' km':
            'JPL DE440 · '+(lunar?'geocentrisk':'heliocentrisk')+' modellbana i TDB');
        const t=Math.min(years?first:centre,18262-30),gm=lunar?4.035032355e14:1.3271244004127942e20;
        const pred=forecastOrbit(state(t),gm,30,lunar?.005:.0625);
        const error=norm(diff(pred.slice(0,3),state(t+30).slice(0,3)))/1000;
        message.push('Tvåkroppsprognos från '+dateOf(t).slice(0,10)+' · avvikelse efter 30 dygn '+fmt(error)+' km mot JPL');
    }
    return {message:message.join('\n'),title,unit,values,labels,times,primary:par?'Tangent X':'JPL',compare:par?compare:null,compareName:'Tangent Y'};
}

export function trajectory(space,arg){
    const sky=cosmicCurve(arg.trim());
    if(sky)return sky;
    const help='@kurva universum · @kurva nivå 2015 2025 · @kurva vind · @kurva moln · @kurva regn · @kurva bana halley 1985 1987 · @parallax proxima';
    if(!space)return {message:'Välj ett resmål först. '+help};
    const m=/^(.*?)(?:\s+(\d{4})(?:[ –-]+(\d{4}))?)?$/.exec(arg.trim());
    const words=m[1].split(/\s+/),name=words.shift()||(current(space).name==='jorden'?'temperatur':'bana');
    const years=m[2]?[+m[2],+(m[3]??m[2])]:null;
    if(years&&(years[0]<1800||years[0]>years[1]||years[1]>2049))return {message:'Ange år mellan 1800 och 2049 i tidsordning.'};
    if(!words.length&&['sjötemperatur','glast'].includes(name))return lakeTemperatureCurve(earthWater(space),years,space.days??0);
    if(!words.length&&['solinstrålning','jordsol'].includes(name))return irradianceCurve(space.days??0,name,years);
    if(!words.length&&['solprofil','solljud','soldensitet','solfusion'].includes(name))return solarCurve(name);
    if(['bana','parallax'].includes(name))return orbitCurve(space,name,words.join(' '),years);
    if(Object.hasOwn(marine,name)&&!words.length)return coastalCurve(space,name,years);
    if(Object.hasOwn(fields,name)&&!words.length)return waterClimate(space,name,years);
    return {message:help};
}

export function depthCurve(space,measure='temperatur'){
    const kinds={temperatur:['Temperatur','°C'],salt:['Referenssalthalt','g/kg'],
        salthalt:['Referenssalthalt','g/kg'],tryck:['Tryck','kPa'],densitet:['Densitet','kg/m³']};
    if(!Object.hasOwn(kinds,measure))return {message:'@djupkurva temperatur · salt · tryck · densitet'};
    if(earthWater(space)?.kind!=='ocean')return {message:'Välj ett hav först. Prova @vatten hav.'};
    const r=earthSea(space).reach,site=r.site;
    if(!site.normal)return {message:'WOA23 saknar profil i den här rutan.'};
    const {T,diagram:{p,S}}=r.material;
    const top={T:T-273.15,p,S},column=depthColumn(site.lon,site.lat);
    const [primary,unit]=kinds[measure];
    const end=Math.min(r.depth,5500);
    const values=[],times=[],labels=[];
    for(let i=0;i<=200;i++){
        const d=i*end/200;
        const q=oceanPressure(column,d,top),reading=q.sample;
        times.push(d);
        labels.push(d.toLocaleString('sv-SE',{maximumFractionDigits:1})+' m');
        values.push(!reading?null:measure==='temperatur'?reading.T:measure==='tryck'?q.pressure*.001:
            measure==='densitet'?marineDensity(reading.T,reading.SP,q.pressure-p):reading.S);
    }
    const last=times[values.findLastIndex(Number.isFinite)]??0;
    return {title:primary+' mot djup',unit,times,labels,values,primary,jumpLabel:'Visa skikt',
        message:primary+' mot djup · '+site.name+' · botten ≈ '+r.depth.toFixed(0)+' m\n'+
            'Aktuell yta och WOA23 årsmedel 1991–2020. Interpolation mellan giltiga skikt.'+
            (last<r.depth-.1?' Profilen slutar vid cirka '+last.toFixed(0)+' m.':'')+
            '\n@djupkurva temperatur · salt · tryck · densitet'};
}

// Chart and keyboard reader share one selection. Looking along a series
// must never drive an expensive watershed integration until explicitly set.
export function showCurve(node,curve,jump){
    const {values,compare,times,labels,cut,unit,title,band}=curve;
    if(!values?.length)return;
    const add=(parent,tag,text)=>{
        const child=document.createElement(tag);
        if(text!=null)child.textContent=text;
        parent.append(child);
        return child;
    };
    const section=document.createElement('section');
    section.className='geom-series';
    node.prepend(section);node.scrollTop=0;
    const chart=add(section,'canvas');
    const readout=add(section,'div');
    const controls=add(section,'div');
    const cursor=add(controls,'input');
    if(curve.swatch){
        const swatch=add(controls,'canvas');swatch.width=33;swatch.height=17;
        swatch.style.cssText='flex:none;width:33px;height:17px;cursor:default';
        const paint=swatch.getContext('2d');
        paint.fillStyle='rgb('+curve.swatch.join(',')+')';paint.fillRect(0,0,33,17);
        swatch.setAttribute('role','img');swatch.setAttribute('aria-label','sRGB '+curve.swatch.join(' '));
    }
    const end=values.length-1;
    cursor.type='range';cursor.min='0';cursor.max=String(end);
    cursor.value=String(curve.selected??Math.max(0,values.findLastIndex(Number.isFinite)));
    cursor.setAttribute('aria-label',title);
    chart.setAttribute('role','img');chart.setAttribute('aria-label',title);
    const button=add(controls,'button',curve.jumpLabel??'Visa datum');
    button.type='button';
    const all=[...values,...(compare??[]),...(band?.lower??[]),...(band?.upper??[])].filter(Number.isFinite);
    const min=Math.min(...all),max=Math.max(...all);
    const pad=(max-min)*.09||Math.max(.1,Math.abs(min)*.05);
    const low=min-pad,high=max+pad;
    const W=Math.max(270,Math.round(section.clientWidth)),H=124,X=57,R=W-9;
    const ctx=chart.getContext('2d');
    const scale=Math.min(3,globalThis.devicePixelRatio||1);
    chart.width=Math.round(W*scale);chart.height=Math.round(H*scale);
    ctx.scale(scale,scale);
    const x=i=>X+(R-X)*(curve.position?curve.position[i]:i/Math.max(end,1));
    const y=v=>9+(H-36)*(high-v)/(high-low);
    const cyan='#88dcff',warm='#ffca75';
    function line(x1,y1,x2,y2,c){
        ctx.beginPath();ctx.moveTo(x1,y1);ctx.lineTo(x2,y2);ctx.strokeStyle=c;ctx.stroke();
    }
    function plot(a,c){
        if(curve.samples){
            ctx.fillStyle=c;
            for(let i=0;i<a.length;i++)if(Number.isFinite(a[i])){
                ctx.beginPath();ctx.arc(x(i),y(a[i]),1.75,0,2*Math.PI);ctx.fill();
            }
            return;
        }
        ctx.beginPath();ctx.lineWidth=1.35;ctx.strokeStyle=c;
        let last=false;
        for(let i=0;i<a.length;i++){
            const valid=Number.isFinite(a[i]);
            if(valid){
                if(last)ctx.lineTo(x(i),y(a[i]));
                else{
                    ctx.moveTo(x(i),y(a[i]));
                    // Preserve isolated observations between gaps.
                    if(!Number.isFinite(a[i+1]))ctx.lineTo(x(i)+1.5,y(a[i]));
                }
            }
            last=valid;
        }
        ctx.stroke();
    }
    function paint(){
        const k=+cursor.value;
        const text=labels[k]+' · '+(curve.primary??'Serie')+' '+fmt(values[k])+' '+unit+
            (Number.isFinite(compare?.[k])?' · '+curve.compareName+' '+fmt(compare[k])+' '+unit:'')+
            (band?' · '+fmt(band.lower[k])+'–'+fmt(band.upper[k])+' '+unit:'');
        readout.textContent=text;cursor.setAttribute('aria-valuetext',text);
        button.disabled=!Number.isFinite(times[k]);
        ctx.clearRect(0,0,W,H);ctx.font='11px sans-serif';ctx.lineWidth=1;
        if(cut!=null&&curve.test?.n){
            ctx.fillStyle='#ffca7515';ctx.fillRect(x(cut),8,R-x(cut),H-34);
        }
        ctx.fillStyle='#b9ccdc';ctx.textAlign='right';
        for(const v of [low,(low+high)/2,high]){
            line(X,y(v),R,y(v),'#8facc540');
            ctx.fillText(fmt(v),X-5,y(v)+4,X-6);
        }
        ctx.fillText(labels[end],R,H-7);
        ctx.textAlign='left';ctx.fillText(labels[0],X,H-7);
        if(band){
            ctx.beginPath();
            for(let i=0;i<=end;i++)ctx.lineTo(x(i),y(band.upper[i]));
            for(let i=end;i>=0;i--)ctx.lineTo(x(i),y(band.lower[i]));
            ctx.closePath();ctx.fillStyle='#88dcff30';ctx.fill();
        }
        plot(values,cyan);
        if(compare)plot(compare,warm);
        if(curve.wavelengths){
            for(let i=0;i<values.length;i++){
                ctx.fillStyle=curve.wavelengths[i];
                ctx.fillRect(x(i),H-26,1+Math.ceil((R-X)/end),4);
            }
        }
        line(x(k),7,x(k),H-26,'#d7efff98');
        for(const [a,c] of [[values,cyan],[compare,warm]])if(Number.isFinite(a?.[k])){
            ctx.fillStyle=c;ctx.beginPath();ctx.arc(x(k),y(a[k]),3,0,2*Math.PI);ctx.fill();
        }
    }
    cursor.addEventListener('input',paint);
    chart.addEventListener('pointerdown',e=>{
        const w=chart.getBoundingClientRect();
        const pos=((e.clientX-w.left)*W/w.width-X)/(R-X);
        let i=Math.round(pos*end);
        if(curve.position){
            i=curve.position.reduce((k,v,j)=>Math.abs(v-pos)<Math.abs(curve.position[k]-pos)?j:k,0);
        }
        cursor.value=String(Math.max(0,Math.min(end,i)));paint();
    });
    button.addEventListener('click',()=>jump(times[+cursor.value]));
    paint();
}

