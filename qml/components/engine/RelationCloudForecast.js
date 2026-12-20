// Local ridge forecasts. At an issue time only COMPLETED archive intervals
// are eligible. Features at origin i see rows through i. Fit a separate
// conditional mean for each lead. Never feed an interpolated forecast into
// its successor, or learn hydrological targets across an archive gap.
import {gauge,gaugeSince,stationDay,closestStation,monthAt,monthDay,monthSample,airUnits} from './RelationCloudHistory.js';
import {dateOf} from './RelationCloudEphemeris.js';

const clamp=(x,a,b)=>Math.max(a,Math.min(x,b));
const valid=Number.isFinite;
const fields={
    air:[273,10,150,350],east:[0,5,-80,80],north:[0,5,-80,80],humidity:[.7,.2,0,1],
    rain:[1,5,0,800],pressure:[101300,1200,82000,110000],cover:[.6,.33,0,1],
    light:[140,120,0,600],skin:[10,12,-100,72],ice:[.25,.25,0,1],
    level:[0,.25,-500,8000],flow:[0,250,-1200,5000],water:[8,10,-3,40]
};
const dailyLeads=[1,3,7,14,30],monthlyLeads=[1,2,3,6,12];
const desc={
    nivå:['level','m'],flöde:['flow','m³/s'],vattentemperatur:['water','°C'],temperatur:['air','°C'],
    moln:['cover','%'],regn:['rain','mm/dygn'],tryck:['pressure','hPa'],
    vind:['speed','m/s'],öst:['east','m/s'],nord:['north','m/s'],
    fukt:['humidity','%'],yta:['skin','°C'],is:['ice','%'],värme:['light','W/m²']
};
const labels={vänern:44.33,vättern:88.51,mälaren:.86,hjälmaren:21.82,siljan:161.2,
    båven:21.3,storsjön:292.3,ringsjön:53.9};
function sample(row,name){
    if(name==='speed')return valid(row.east)&&valid(row.north)?Math.hypot(row.east,row.north):null;
    const value=row[name];
    if(!valid(value))return null;
    return name==='air'?value-273.15:name==='pressure'?value*.01:
        ['humidity','cover','ice'].includes(name)?value*100:value;
}
function daily(station,basin,d){
    const met=stationDay(station,d),obs=basin&&gauge(basin,d);
    return {air:met?.air,east:met?.east,north:met?.north,pressure:met?.pressure==null?null:met.pressure*100,
        humidity:met?.humidity,rain:met?.rain,cover:met?.cover,level:obs?.level,flow:obs?.flow,water:obs?.water};
}
function monthly(lon,lat,m){
    const q=monthSample(m,lon,lat);
    return q.normal?{}:airUnits(q);
}
function features(rows,keys,period,first,basin){
    const level=labels[basin?.toLowerCase()]??0;
    const longs=period===12?3:14;
    const length=5+4*keys.length;
    const out=new Float64Array(rows.length*length);
    // Physical normalizers are fixed, independent of the dates in the fit.
    for(let i=0;i<rows.length;i++){
        const w=2*Math.PI*(i+first)/period;
        let j=i*length;
        out[j++]=1;out[j++]=Math.cos(w);out[j++]=Math.sin(w);
        out[j++]=Math.cos(2*w);out[j++]=Math.sin(2*w);
        for(const k of keys){
            const [zero,scale]=fields[k],m=k==='level'?level:zero;
            const x=rows[i][k],last=rows[i-1]?.[k];
            let total=0,n=0;
            for(let u=Math.max(i-longs+1,0);u<=i;u++){
                if(valid(rows[u][k])){total+=rows[u][k];n++;}
            }
            const mean=n?total/n:m;
            // A missing feature gets the trailing mean and a missingness
            // flag. Never substitute zero for missing rain or discharge.
            out[j++]=valid(x)?(x-m)/scale:(mean-m)/scale;
            out[j++]=(mean-m)/scale;
            out[j++]=valid(x)&&valid(last)?(x-last)/scale:0;
            out[j++]=valid(x)?0:1;
        }
    }
    return {rows,length,out};
}
// Solve the regularised normal equations by Cholesky factorisation. The
// intercept is unpenalised. Diagonal units match the normalised predictors.
function solve(K,b,n,count){
    const penalty=Math.max(2,.008*count);
    for(let j=0;j<n;j++){
        for(let l=0;l<=j;l++){
            let v=K[j*n+l]+(j&&j===l?penalty:0);
            for(let k=0;k<l;k++)v-=K[j*n+k]*K[l*n+k];
            if(j===l&&!(v>0))throw Error('prognos · ej positiv matris');
            K[j*n+l]=j===l?Math.sqrt(v):v/K[l*n+l];
        }
        for(let l=0;l<j;l++)b[j]-=K[j*n+l]*b[l];
        b[j]/=K[j*n+j];
    }
    for(let j=n-1;j>=0;j--){
        for(let l=j+1;l<n;l++)b[j]-=K[l*n+j]*b[l];
        b[j]/=K[j*n+j];
    }
    return b;
}
function estimates(matrix,name,h,warm,cut,minimum){
    const {rows,length:n,out}=matrix;
    const drift=name==='level'||name==='flow';
    const X=new Float64Array(n*n),Y=new Float64Array(n);
    const [,,low,high]=fields[name];
    let used=0,from=0;
    // Accumulate once in chronological order. Each fitted state has a
    // horizon-specific embargo so its last target strictly precedes cut.
    function through(limit){
        for(;from+h<limit;from++){
            const a=rows[from][name],b=rows[from+h][name];
            if(!valid(a)||!valid(b))continue;
            const y=drift?b-a:b,p=n*from;
            for(let j=0;j<n;j++){
                const v=out[p+j];if(!v)continue;
                for(let l=0;l<=j;l++)X[n*j+l]+=v*out[p+l];
                Y[j]+=v*y;
            }
            used++;
        }
        if(used<minimum)return null;
        const coeff=solve(X.slice(),Y.slice(),n,used);
        return {used,predict(i){
            const a=rows[i][name];
            let s=drift?a:0;
            for(let j=0;j<n;j++)s+=coeff[j]*out[n*i+j];
            return clamp(s,low,high);
        }};
    }
    const predictor=through(warm);
    const test=through(cut);
    if(!test)return null;
    // Earlier validation block chooses the convex blend with persistence.
    // The test tail participates in neither fitting nor weight selection.
    let vv=0,vy=0;
    const errors=[];
    if(predictor)for(let i=warm-1;i+h<cut;i++){
        const a=rows[i][name],b=rows[i+h][name];
        if(!valid(a)||!valid(b))continue;
        const v=predictor.predict(i)-a,y=b-a;
        vv+=v*v;vy+=v*y;
        errors.push([v,y]);
    }
    const weight=errors.length>=15&&vv>1e-20?clamp(vy/vv,0,1):1;
    const bound=(row,v)=>clamp(row+weight*(v-row),low,high);
    // Retrospective error envelope. Overlapping lead windows and changing
    // weather do not justify an independent-sample confidence guarantee.
    const delta=errors.map(([v,y])=>Math.abs(y-weight*v)).sort((a,b)=>a-b);
    const width=delta.length>=30?delta[Math.ceil(.8*delta.length)-1]:null;
    let mae=0,persist=0,bias=0,mse=0,count=0,inside=0;
    for(let i=cut-1;i+h<rows.length;i++){
        const a=rows[i][name],b=rows[i+h][name];
        if(!valid(a)||!valid(b))continue;
        const error=bound(a,test.predict(i))-b;
        mae+=Math.abs(error);bias+=error;mse+=error*error;persist+=Math.abs(a-b);count++;
        if(width!=null&&Math.abs(error)<=width)inside++;
    }
    if(!count)return null;
    const all=through(rows.length);
    const predicted=bound(rows.at(-1)[name],all.predict(rows.length-1));
    return {h,predicted,weight,calibrated:errors.length,width,coverage:width==null?null:inside/count,
        used:test.used,n:count,mae:mae/count,bias:bias/count,rmse:Math.sqrt(mse/count),
        persistence:persist/count,total:all.used};
}
export function identify(rows,keys,first,basin,isDaily){
    const leads=isDaily?dailyLeads:monthlyLeads,n=rows.length;
    const matrix=features(rows,keys,isDaily?365.2425:12,first,basin);
    const warm=Math.floor(.6*n),cut=Math.floor(.8*n),minimum=isDaily?365:60;
    const stats={},values=Array.from({length:leads.length+1},()=>({}));
    for(const k of keys){
        // No guessed first observation. A missing station measurement
        // leaves this field available to a coarser certified data source.
        if(!valid(rows.at(-1)?.[k]))continue;
        const tests=leads.map(h=>estimates(matrix,k,h,warm,cut,minimum));
        if(tests.some(m=>!m))continue;
        values[0][k]=rows[n-1][k];
        tests.forEach((m,j)=>values[j+1][k]=m.predicted);
        stats[k]={...tests[2],cut:first+cut,leads:tests};
    }
    return {stats,values,leads:[0,...leads],first};
}
const interpolate=(result,t)=>{
    let j=0;
    while(j+2<result.leads.length&&result.leads[j+1]<t)j++;
    const v=result.values[j],w=result.values[j+1];
    const f=clamp((t-result.leads[j])/(result.leads[j+1]-result.leads[j]),0,1);
    return Object.fromEntries(Object.keys(v).map(k=>[k,v[k]+f*(w[k]-v[k])]));
};
export function forecast(lon,lat,basin,from){
    if(!Number.isFinite(from+lon+lat))return null;
    const station=closestStation(lon,lat);
    const m=monthAt(from),d=Math.floor(from+.5);
    // Issue after the last complete month/day. The final 20% measures
    // hindcast skill. The operational fit then uses the whole past window.
    const last=Math.min(936,m),lag=m-last,first=Math.max(0,last-50*12);
    let global=null,local=null;
    if(m>90&&lag<12){
        const archive=Array.from({length:last-first},(_,i)=>monthly(lon,lat,first+i));
        global=identify(archive,Object.keys(archive[0]).filter(k=>fields[k]),first,null,false);
    }
    const key=typeof basin==='string'?basin:null;
    if((station||key)&&d<=10000){
        // Fit over at most 30 years to limit drift in regulated outlets.
        // Never start the split many years before a station is installed.
        const firstGauge=gaugeSince(key);
        const firstSource=firstGauge<d?firstGauge:station?.row[0]??d;
        const start=Math.max(d-10958,firstSource);
        if(d>start+500){
            const archive=Array.from({length:d-start},(_,i)=>daily(station,key,start+i));
            const keys=Object.keys(archive[0]).filter(k=>archive.some(row=>valid(row[k])));
            const result=identify(archive,keys,start,key,true);
            if(Object.keys(result.stats).length)local=result;
        }
    }
    if(global&&!Object.keys(global.stats).length)global=null;
    if(!local&&!global)return null;
    const span=local?30:12-lag,series=[];
    const lastData=local?d-1:monthDay(last)-1;
    const dates=[];
    for(let i=0;i<=span;i++){
        const day=local?from+i:from+monthDay(m+i)-monthDay(m);
        const values=global?interpolate(global,lag+(local?i/(monthDay(m+1)-monthDay(m)):i)):{};
        if(local)Object.assign(values,interpolate(local,i));
        dates.push(day);series.push(values);
    }
    const period=local?'dygn':'månader';
    return {from,lon,lat,basin:key,period,dates,values:series,day:d,month:last,lastData,lag,
        source:local?[(local.stats.flow||local.stats.level||local.stats.water)?key:'',
            Object.keys(local.stats).some(k=>!['level','flow','water'].includes(k))?station?.name:'',
            global?'NOAA':''].filter(Boolean).join(' · '):'NOAA NCEP/NCAR',
        stats:local?.stats??global.stats,monthly:global?.stats??{}};
}
const fmt=x=>x.toLocaleString('sv-SE',{maximumSignificantDigits:4});
function envelope(q,k){
    const s=q.stats[k]??q.monthly[k];
    if(!s||s.leads.some(a=>a.width==null))return null;
    const daily=q.period==='dygn'&&q.stats[k];
    const [,,lo,hi]=fields[k];
    const width=t=>{
        let x=0,y=0;
        for(const m of s.leads){
            if(t<=m.h)return y+(t-x)/(m.h-x)*(m.width-y);
            x=m.h;y=m.width;
        }
        return y;
    };
    const limits=q.values.map((row,i)=>{
        const h=daily?i:q.lag+(q.period==='dygn'?i/(monthDay(q.month+q.lag+1)-monthDay(q.month+q.lag)):i);
        const delta=width(h);
        return [sample({[k]:Math.max(lo,row[k]-delta)},k),sample({[k]:Math.min(hi,row[k]+delta)},k)];
    });
    return {lower:limits.map(v=>v[0]),upper:limits.map(v=>v[1])};
}
function score(q,k){
    const s=q.stats[k]??q.monthly[k];
    if(!s)return null;
    const daily=q.period==='dygn'&&q.stats[k],scale=k==='pressure'?.01:
        ['cover','humidity','ice'].includes(k)?100:1;
    const start=daily?s.cut:monthDay(s.cut);
    const period=daily?' dygn':' månader';
    const comparison=s.leads.map(m=>m.h+' · '+fmt(m.mae*scale)+' / '+fmt(m.persistence*scale)).join('    ');
    return 'Kontroll från '+dateOf(start).slice(0,10)+' · '+s.h+period+
        ' framåt · '+s.used+' träningspar · '+s.n+' kontrollpar\nMedelfel |Δ| '+fmt(scale*s.mae)+
        ' · RMSE '+fmt(scale*s.rmse)+' · oförändrat värde |Δ| '+fmt(scale*s.persistence)+
        (s.coverage==null?'':'\nFelband ±'+fmt(s.width*scale)+' · '+fmt(100*s.coverage)+' % av kontrollvärdena inom bandet')+
        '\nFel per prognoslängd i'+period+' · modell / oförändrat värde\n'+comparison;
}
export function forecastCurve(q,name){
    const help='@prognos temperatur · @prognos nivå · @prognos flöde · @prognos vind · @prognos moln · @prognos regn · @prognos av';
    if(!q)return {message:'Ingen tillräckligt lång tidigare serie här vid valt datum. '+help};
    const what=name||(q.stats.level?'nivå':q.stats.flow?'flöde':'temperatur');
    if(!Object.hasOwn(desc,what))return {message:help};
    const [key,unit]=desc[what];
    const values=q.values.map(row=>sample(row,key));
    if(!values.every(valid))return {message:'För få giltiga värden för '+what+' på platsen. '+help};
    const title='Prognos · '+what+' · '+unit,band=envelope(q,key);
    const message=[title+' · '+q.source,dateOf(q.from)+' · '+(q.dates.length-1)+' '+q.period+
        ' · senaste avslutade period till '+dateOf(q.lastData).slice(0,10)];
    if(q.monthly[key]&&(!q.stats[key]||q.period==='månader'))
        message.push('Månadsdata till '+dateOf(monthDay(q.month)-1).slice(0,10)+' · NOAA');
    if(key==='speed'){
        for(const [k,d] of [['east','Öst'],['north','Nord']]){
            const s=score(q,k);
            if(s)message.push(d+' · '+s);
        }
    }else{
        const s=score(q,key);
        if(s)message.push(s);
    }
    message.push('Sista femtedelen testas med frysta vikter. Prognosen anpassas sedan till hela historiken fram till start.');
    if(band)message.push('Skuggat område bygger på 80:e percentilen av tidigare absoluta fel. Överlappande prov, ingen garanti.');
    message.push('Flytta tiden med @tid eller välj datum. @prognos av återgår till arkivet.');
    return {title,unit,values,band,times:q.dates,labels:q.dates.map(x=>dateOf(x).slice(0,10)),
        message:message.join('\n'),primary:'Modell',jumpLabel:'Visa prognos'};
}
