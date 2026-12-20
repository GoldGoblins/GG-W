// Bidirectional reconstruction. A point report, a forecast and an
// accumulation have different time supports. Only point series go into
// the slope-limited cubic. Times in this module are UTC hours.
import {distance,quality} from './RelationCloudWeatherArchive.js';
export const elements=['air','humidity','east','north','pressure','localPressure',
    'gust','cover','visibility','base','ceiling','dew','low','mid','high','top',
    'path','rain','skin','ice','omega850','e850','n850','e500','n500','e300','n300'];
const clip=(x,l,h)=>Math.max(l,Math.min(h,x));
const perHour={air:18,humidity:12,pressure:24,localPressure:24,visibility:3,
    gust:4,cover:6,ceiling:4,base:4,dew:14};
const spatial={air:135,humidity:100,pressure:220,localPressure:20,visibility:43,
    cover:85,ceiling:55,base:55,dew:105,gust:60,rain:35};
const eps=1e-7;
function lower(a,x){
    let l=0,r=a.length;
    while(l<r){
        const m=(l+r)>>>1;
        if(a[m].hour<x-eps)l=m+1;else r=m;
    }
    return l;
}
// Weighted harmonic mean of the secants on the two sides. One shared
// derivative at a knot, no overshoot at a measured local extremum.
function tangent(p,q,r,limit){
    const l=q.hour-(p?.hour??-Infinity),h=(r?.hour??Infinity)-q.hour;
    const a=l>limit?null:(q.value-p.value)/l;
    const b=h>limit?null:(r.value-q.value)/h;
    if(a==null||b==null)return a??b??0;
    if(a*b<=0)return 0;
    return 3*(l+h)/((2*h+l)/a+(2*l+h)/b);
}
export function bridge(left,right,hour){
    const h=right.hour-left.hour;
    if(!(h>0))throw Error('Station time order');
    const t=(hour-left.hour)/h,delta=(right.value-left.value)/h;
    const a=left.slope,b=right.slope;
    const u=3*delta-2*a-b,v=a+b-2*delta;
    return {value:left.value+h*t*(a+t*(u+t*v)),rate:a+t*(2*u+3*t*v)};
}

const trust={SMHI:4,GHCNh:3,METAR:2,GHCNm:1};
function priority(row,k){
    const mask=quality(k);
    return (trust[row.source]??1)+(mask>0&&(row.mask&mask)===mask?6:0);
}
export function timeTrack(rows,k,limit=perHour[k]??10){
    const a=[];
    for(const r of rows){
        const value=r[k];
        if(!Number.isFinite(value))continue;
        const rank=priority(r,k);
        // Keep only one value per UTC timestamp and physical station.
        if(a.length&&Math.abs(a.at(-1).hour-r.hour)<eps){
            if(a.at(-1).rank>=rank)continue;
            a.pop();
        }
        a.push({hour:r.hour,value,source:r.source,rank,
            lower:k==='visibility'&&!!r.visLower,flags:r.flags});
    }
    for(let i=0;i<a.length;i++){
        const s=a[i];
        s.slope=tangent(a[i-1],s,a[i+1],limit);
        s.twoSided=i>0&&i<a.length-1&&s.hour-a[i-1].hour<=limit&&a[i+1].hour-s.hour<=limit;
    }
    return {a,limit,k};
}
function influence(t,radius){
    const x=Math.abs(t)/radius;
    return x>=1?[0,0]:[1-x*x*(3-2*x),-6*t*(1-x)/(radius*radius)];
}
export function evaluate({a,limit},hour){
    if(!a.length)return null;
    const i=lower(a,hour),p=a[i-1],q=a[i];
    if(q&&Math.abs(q.hour-hour)<eps)
        return {value:q.value,rate:q.slope,measured:q.source!=='GHCNm',twoSided:q.twoSided,
            left:q.hour,right:q.hour,weight:1,dw:0,rank:q.rank,lower:q.lower,source:q.source,flags:q.flags};
    if(p&&q&&q.hour-p.hour<=limit){
        const [l,dl]=influence(hour-p.hour,limit*.68);
        const [r,dr]=influence(hour-q.hour,limit*.68);
        const f=(hour-p.hour)/(q.hour-p.hour);
        const e=bridge(p,q,hour);
        return {...e,left:p.hour,right:q.hour,weight:l+r-l*r,dw:dl*(1-r)+dr*(1-l),
            rank:p.rank+(q.rank-p.rank)*f*f*(3-2*f),
            drank:6*f*(1-f)*(q.rank-p.rank)/(q.hour-p.hour),
            lower:p.lower||q.lower,twoSided:true,source:p.source===q.source?p.source:p.source+' + '+q.source};
    }
    // A finite one-sided continuation eases into the background. Its
    // horizon is shorter than half the long gap. Never bridge two years
    // worth of missing observations with an unbounded line.
    const n=!p?q:!q?p:hour-p.hour<=q.hour-hour?p:q;
    const dx=hour-n.hour,[weight,dw]=influence(dx,.34*limit);
    if(!weight)return null;
    const t=Math.tanh(dx/(.065*limit));
    return {value:n.value+.065*limit*t*n.slope,rate:n.slope*(1-t*t),left:dx>0?n.hour:null,
        right:dx<0?n.hour:null,weight,dw,rank:n.rank,lower:n.lower,twoSided:false,source:n.source};
}

// Use the same physical station once. Some US airport reports lose the
// leading K in the IEM archive. The codes alone are unsafe globally.
function sameStation(p,q){
    const d=distance(p.lon,p.lat,q.lon,q.lat);
    if(d>8)return false;
    const matches=(a,b)=>a.icao&&(a.icao===b.icao||a.icao===b.code||a.icao==='K'+b.code);
    return d<.32||d<=8&&(matches(p,q)||matches(q,p))||
        d<2&&[p.source,q.source].includes('SMHI')&&[p.source,q.source].includes('METAR');
}
export function mergeSites(all){
    const unique=[];
    const sorted=all.slice().sort((a,b)=>trust[b.source]-trust[a.source]||a.code.localeCompare(b.code));
    for(const s of sorted){
        const match=unique.find(q=>sameStation(s,q));
        if(match){
            match.rows.push(...s.rows);
            if(!match.icao&&s.icao)match.icao=s.icao;
            match.elevation??=s.elevation;
            match.sources.add(s.source);
            match.codes.push(s.code);
        }else unique.push({...s,rows:s.rows.slice(),sources:new Set([s.source]),codes:[s.code]});
    }
    for(const u of unique)u.rows.sort((a,b)=>a.hour-b.hour);
    return unique;
}
export function profiles(all,monthly=false){
    return mergeSites(all).map(({rows,...s})=>{
        const tracks={};
        for(const k of monthly?['air']:elements){
            const tr=timeTrack(rows,k,monthly?1600:undefined);
            if(tr.a.length)tracks[k]=tr;
        }
        return {...s,tracks,rain:rainTrack(rows)};
    });
}
export function backgroundTrack(rows){
    const tracks={};
    for(const k of elements){
        const tr=timeTrack(rows,k,6);
        if(tr.a.length)tracks[k]=tr;
    }
    return tracks;
}
export function atBackground(tracks,hour){
    const out={},rate={};
    for(const k in tracks){
        const v=evaluate(tracks[k],hour);
        if(v&&v.left!=null&&v.right!=null){out[k]=v.value;rate[k]=v.rate;}
    }
    return {...out,rate};
}

// For a missing interval compare the curvature of this site's trajectory
// to independently supported changes nearby, on adjacent days and in a
// forecast issued before the gap. A linear offset or sensor bias cancels.
// The window and its derivative vanish at both ends of the interval.
export function nearby(series){
    const bins=new Map(),cell=3;
    for(const s of series){
        const stripe=Math.floor(s.lat/cell);
        if(!bins.has(stripe))bins.set(stripe,[]);
        bins.get(stripe).push(s);
    }
    return series.map(s=>{
        const stripe=Math.floor(s.lat/cell),list=[];
        for(let j=stripe-1;j<=stripe+1;j++){
            for(const other of bins.get(j)??[]){
                if(s===other)continue;
                const km=distance(s.lon,s.lat,other.lon,other.lat);
                // Exclude close duplicates and co-located instruments
                // when estimating a station's missing curvature.
                if(km>5&&km<=220)list.push({km,tracks:other.tracks});
            }
        }
        return list.sort((a,b)=>a.km-b.km).slice(0,8);
    });
}
function anomaly(tr,t,a,b){
    if(!tr)return null;
    const l=evaluate(tr,a),r=evaluate(tr,b);
    if(!l||!r)return null;
    const m=evaluate(tr,t);
    if(!m)return null;
    const change=(r.value-l.value)/(b-a);
    const q=l.weight*r.weight;
    return {value:m.value-l.value-(t-a)*change,rate:m.rate-change,
        weight:q*m.weight,dw:q*m.dw};
}
function weightedMean(s,total=1){
    const factor=s.w/(s.w+total);
    if(!(factor>0))return [0,0];
    const value=s.v/(s.w+total);
    return [value,(s.d-value*s.dw)/(s.w+total)];
}
function include(s,x,w=1){
    if(!x)return;
    s.w+=w*x.weight;s.dw+=w*x.dw;
    s.v+=w*x.value*x.weight;
    s.d+=w*(x.rate*x.weight+x.value*x.dw);
}
export function curvature(k,v,hour,series,neighbours,prior){
    const tr=series[k];
    const l=v.left,r=v.right,duration=r-l;
    const a=tr.a[lower(tr.a,l)],b=tr.a[lower(tr.a,r)];
    const t=(hour-l)/duration,slope=(b.value-a.value)/duration;
    const spatialMean={w:0,dw:0,v:0,d:0},diurnal={...spatialMean};
    for(const {km,tracks} of neighbours){
        const radius=spatial[k]??100;
        if(km>=radius)break;
        const w=(1-km/radius)**2/(.12+(3*km/radius)**2);
        include(spatialMean,anomaly(tracks[k],hour,l,r),w);
    }
    for(const offset of [-24,24])include(diurnal,anomaly(tr,hour+offset,l+offset,r+offset));
    const bg=prior?.[k];
    const pr=bg&&bg.a[0].hour<=l&&bg.a.at(-1).hour>=r?anomaly(bg,hour,l,r):null;
    const curve=[
        [a.value+(hour-l)*slope-v.value,slope-v.rate],
        weightedMean(spatialMean,.36),weightedMean(diurnal,.2),
        pr?[pr.value*pr.weight,pr.rate*pr.weight+pr.value*pr.dw]:[0,0]
    ];
    const phi=16*t*t*(1-t)*(1-t),dphi=32*t*(1-t)*(1-2*t)/duration;
    return curve.map(([value,rate])=>[phi*value,phi*rate+dphi*value]);
}
export const group=k=>k==='east'||k==='north'?'wind':k;
export const widths=[2,4,7,13];
export function gapValue(v,features,model){
    if(!model||!features)return v;
    const d=v.right-v.left;
    let j=0;
    while(j<widths.length-2&&d>widths[j+1])j++;
    const blend=clip((d-widths[j])/(widths[j+1]-widths[j]),0,1);
    let value=v.value,rate=v.rate;
    for(let i=0;i<features.length;i++){
        const w=model[j][i]*(1-blend)+model[j+1][i]*blend;
        value+=w*features[i][0];rate+=w*features[i][1];
    }
    return {...v,value,rate};
}

// Accumulations refer to (end - duration, end]. Partition the union
// into non-overlapping intervals. A longer gauge only supplies the
// residual not already accounted for by short observations. For equal
// durations use alternating projections when rolling windows overlap.
export function rainTrack(rows){
    const cuts=new Set(),runs=[];
    for(const period of [5,15,60]){
        const byEnd=new Map();
        for(const row of rows){
            const key='mm'+period,mm=row[key];
            if(!(mm>=0&&Number.isFinite(mm)))continue;
            const b=Math.round(row.hour*3600),a=b-60*period;
            const rank=priority(row,key);
            if((byEnd.get(b)?.rank??-1)>=rank)continue;
            byEnd.set(b,{a,b,mm,period,rank,row});
            cuts.add(a);cuts.add(b);
        }
        runs.push([...byEnd.values()].sort((a,b)=>a.b-b.b));
    }
    const stamps=[...cuts].sort((a,b)=>a-b);
    const index=new Map(stamps.map((second,i)=>[second,i]));
    const cells=stamps.slice(1).map((b,i)=>({left:stamps[i]/3600,hour:b/3600,
        seconds:b-stamps[i],mm:0,owner:null}));
    for(const group of runs){
        const open=new Set(),targets=[];
        let rolling=false;
        for(const report of group){
            const bins=cells.slice(index.get(report.a),index.get(report.b));
            const free=bins.filter(c=>!c.owner);
            const given=bins.reduce((sum,c)=>sum+(c.owner?c.mm:0),0);
            const span=free.reduce((x,c)=>x+c.seconds,0);
            const target=Math.max(0,report.mm-given);
            if(free.length)targets.push({free,target,span});
            report.bins=bins;
            for(const c of free){
                if(open.has(c))rolling=true;
                open.add(c);
                c.mm+=target*c.seconds/span;c.n=(c.n??0)+1;
                if(!c.best||report.rank>c.best.rank)c.best=report;
            }
        }
        for(const c of open){
            c.mm/=c.n;
            c.owner=c.best;
        }
        // Never introduce negative rain to satisfy conflicting reports.
        // Leave the discrepancy visible rather than masking it as a fit.
        if(rolling)for(let it=0;it<64;it++){
            let largest=0;
            for(let i=0;i<targets.length;i++){
                const {free,target,span}=targets[it%2?targets.length-1-i:i];
                const error=target-free.reduce((x,c)=>x+c.mm,0);
                largest=Math.max(largest,Math.abs(error));
                if(Math.abs(error)<1.e-10)continue;
                for(const c of free)c.mm=Math.max(0,c.mm+error*c.seconds/span);
            }
            if(largest<1.e-8)break;
        }
        for(const report of group){
            const diff=report.mm-report.bins.reduce((x,c)=>x+c.mm,0);
            if(Math.abs(diff)>.011)for(const c of report.bins)c.conflict=true;
        }
    }
    return cells.filter(c=>c.owner).map(({left,hour,mm,seconds,owner,conflict})=>({
        left,hour,value:mm*86400/seconds,period:owner.period,rank:owner.rank,
        source:owner.row.source,flags:owner.row.flags,conflict:!!conflict,
        observed:seconds===60*owner.period&&Math.abs(mm-owner.mm)<.011
    }));
}

export function rainRate(track,t){
    const c=track[lower(track,t)];
    if(!c||t<=c.left+eps)return null;
    return {...c,weight:1,dw:0,rate:0,right:c.hour,
        measured:c.observed&&Math.abs(t-c.hour)<eps};
}

export function constrain(key,v){
    let x=v.value;
    if(['humidity','low','mid','high','cover'].includes(key))x=clip(x,0,1);
    if(['air','dew','visibility','gust','path','rain','base','ceiling','top'].includes(key))x=Math.max(0,x);
    return x===v.value?v:{...v,value:x,rate:0};
}
export function localValue(k,site,hour,neighbours,prior,model){
    if(k==='rain')return rainRate(site.rain,hour);
    const tr=site.tracks[k];
    if(!tr)return null;
    const v=evaluate(tr,hour);
    if(!v)return null;
    const coefs=model?.[group(k)];
    if(!coefs||!v.twoSided||v.right-v.left<.15||v.right-v.left>16)return constrain(k,v);
    return constrain(k,gapValue(v,curvature(k,v,hour,site.tracks,neighbours,prior),coefs));
}
export function stationEstimate(field,hour,lon,lat,background,model,{height=null,monthly=false,keys=monthly?['air']:elements}={}){
    const {series,near,prior}=field;
    const out={...background},rate={...background.rate},support={},sites=[];
    const points=series.map(s=>distance(lon,lat,s.lon,s.lat));
    const used=new Set();
    for(const k of keys){
        const radius=monthly?360:spatial[k]??100;
        let w=Number.isFinite(out[k])?1:0,s=out[k]??0,ds=rate[k]??0,dw=0,top=-1;
        let best,anchor;
        const values=[];
        for(let i=0;i<series.length;i++){
            const km=points[i],site=series[i];
            if(km>=radius)continue;
            const v=localValue(k,site,hour,near[i],prior,model);
            if(!v||!(v.weight>0))continue;
            let x=v.value;
            // Temperature correction between known elevations only.
            // Never reduce a station pressure to sea level a second time.
            if(height!=null&&site.elevation!=null){
                const dh=height-site.elevation;
                if(k==='air'&&km>.01)x-=.0065*dh;
                if(k==='localPressure'&&Math.abs(dh)>10)continue;
            }else if(k==='localPressure'&&km>.01)continue;
            const r=km/radius,q=v.weight;
            const quality=.45+.055*v.rank,fall=(1-r*r)**2;
            const denom=1e-10+(2.6*r)**2+(1-q)**2;
            const influence=fall*q*q/denom;
            const strength=influence*quality;
            const change=influence*.055*(v.drank??0)+
                fall*quality*2*q*v.dw*(denom+q*(1-q))/(denom*denom);
            used.add(i);
            values.push([x,strength]);
            s+=strength*x;ds+=strength*v.rate+change*x;w+=strength;dw+=change;
            if(strength>top){
                top=strength;
                best={...v,km,code:site.code,label:site.label,elevation:site.elevation,
                    direct:km<.001&&v.measured===true,checked:v.rank>=7};
                if(r<1.e-9&&v.measured)anchor={x,rate:v.rate};
            }
        }
        if(!best||!w)continue;
        out[k]=anchor?.x??s/w;
        rate[k]=k==='rain'?null:anchor?.rate??(ds-out[k]*dw)/w;
        support[k]={...best,share:top/w,spread:Math.sqrt(values.reduce((a,[x,u])=>a+u*(x-out[k])**2,0)/w)};
    }
    for(const i of used){
        const s=series[i];
        sites.push({code:s.code,label:s.label,km:points[i],sources:Array.from(s.sources)});
    }
    sites.sort((a,b)=>a.km-b.km);
    out.visLower=support.visibility?.lower??out.visLower??false;
    return {...out,rate,support,sites};
}
