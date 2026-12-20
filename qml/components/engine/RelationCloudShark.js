// SMHI SHARK. Work from completed visits only. The archive is sparse:
// no profile is interpolated over time and the deep band never masquerades
// as a surface sample. SP is dimensionless practical salinity throughout.
import {sites} from './RelationCloudSharkData.js';
import {sameFjord} from './RelationCloudCoastalHistory.js';
import {gauge} from './RelationCloudHistory.js';

const visits=new WeakMap(),rad=Math.PI/180;
const year=365.2425,phase=2*Math.PI/year;
const clamp=(x,l,h)=>Math.max(l,Math.min(x,h));
function decode(site){
    if(visits.has(site))return visits.get(site);
    const a=site[3],b=Uint8Array.fromBase64?Uint8Array.fromBase64(a):
        Uint8Array.from(atob(a),c=>c.charCodeAt(0));
    const data=new DataView(b.buffer),rows=[];
    const read=i=>{
        const v=data.getInt16(i,true);
        return v===-32768?null:v/100;
    };
    for(let i=0;i<b.length;i+=11){
        rows.push({day:data.getInt16(i,true),flags:b[i+2],T:read(i+3),SP:read(i+5),
            deepT:read(i+7),deepSP:read(i+9)});
    }
    visits.set(site,rows);
    return rows;
}
export function localSamples(lon,lat,start,end,field='SP',cap=75,paired=false){
    if(lat<53||lat>68||lon<7||lon>28)return null;
    // Prefer a sufficiently populated series, but don't jump an entire
    // coastal district to gain one extra sample. Keep the chosen station
    // fixed over a curve, including missing visits and depth bands.
    const dx=Math.cos(rad*lat)*111.195;
    let score=Infinity,best=null;
    for(const site of sites){
        const [x,y,name]=site;
        if(Math.abs(y-lat)*111.195>cap||!sameFjord(lon,lat,x,y))continue;
        const km=Math.hypot(dx*(x-lon),(y-lat)*111.195);
        if(km>cap||km>=score)continue;
        const rows=decode(site).filter(r=>r.day>=start&&r.day<end&&r[field]!=null&&(!paired||r.deepSP!=null));
        if(!rows.length)continue;
        const cost=km+Math.max(0,20-rows.length)*.8;
        if(cost>=score)continue;
        best={km,x,y,name,rows};score=cost;
    }
    return best;
}
function seasonal(rows,field){
    const data=rows.filter(r=>r[field]!=null);
    if(!data.length)return null;
    // Periodic smoothing over the annual cycle. A sparse month shrinks
    // toward the same series mean, with weight equivalent to two visits.
    const mean=data.reduce((v,r)=>v+r[field],0)/data.length;
    return Array.from({length:12},(_,i)=>{
        let total=2*mean,w=2;
        for(const r of data){
            const h=Math.exp(5*(Math.cos(phase*(r.day-year*(i+.5)/12))-1));
            total+=h*r[field];w+=h;
        }
        return total/w;
    });
}
export function cycleAt(a,d){
    if(!a)return null;
    const k=12*(d/year-Math.floor(d/year))-.5,j=Math.floor(k),f=k-j;
    return (1-f)*a[(j+12)%12]+f*a[(j+1)%12];
}
function precedingFlow(key,d){
    let q=0;
    for(let j=1;j<=7;j++){
        const v=gauge(key,d-j)?.flow;
        if(!Number.isFinite(v))return null;
        q+=v;
    }
    return q/7;
}
// Knudsen salt balance for a steady upper box and fresh river. Fit an
// effective exchange in m³/s, not a velocity or a measured deep current.
// Validation is conditional on the deeper salinity and antecedent flow.
export function fitExchange(rows,key,share=1){
    const pairs=[];
    for(const r of rows){
        if(r.SP==null||!(r.deepSP>0)||r.flags!==3)continue;
        const q=precedingFlow(key,r.day);
        if(!(q>0))continue;
        pairs.push({d:r.day,x:q*share,upper:r.SP,deep:r.deepSP});
    }
    if(pairs.length<20||pairs.at(-1).d-pairs[0].d<year)return null;
    const pred=(r,e)=>r.deep*e/(e+r.x);
    function fit(set){
        const ref=set.reduce((v,r)=>v+r.x,0)/set.length;
        let best=Infinity,rate=0;
        for(let i=-48;i<=72;i++){
            const e=ref*2**(i/12);
            const error=set.reduce((v,r)=>v+Math.abs(pred(r,e)-r.upper),0);
            if(error<best){best=error;rate=e;}
        }
        return rate;
    }
    const cut=Math.floor(.8*pairs.length),train=pairs.slice(0,cut),test=pairs.slice(cut);
    const rate=fit(train),baseline=train.reduce((a,r)=>a+r.upper,0)/train.length;
    const mae=f=>test.reduce((a,r)=>a+Math.abs(f(r)-r.upper),0)/test.length;
    return {exchange:fit(pairs),train:cut,test:test.length,mae:mae(r=>pred(r,rate)),meanError:mae(()=>baseline),
        first:test[0].d,last:test.at(-1).d};
}
export function coastalPrior(x,y,d,key,share){
    const end=Math.floor(d+.5);
    const q=localSamples(x,y,-Infinity,end,'SP',32,true);
    if(!q||q.rows.length<8)return null;
    const checked=q.rows.filter(r=>r.flags===3);
    const rows=checked.length>=8?checked:q.rows;
    const fit=fitExchange(rows,key,share);
    const surface=seasonal(rows,'SP'),deep=seasonal(rows,'deepSP');
    const ratio=rows.reduce((a,r)=>a+clamp(r.SP/Math.max(.05,r.deepSP),0,1),0)/rows.length;
    return {name:q.name,km:q.km,n:rows.length,last:rows.at(-1).day,
        pending:rows.length-checked.length,fit,ratio,deep,surface,
        thermal:seasonal(rows,'T'),lower:seasonal(rows,'deepT')};
}

// Spatial support for the seasonal surface field. Bins index the nearby
// series, not new measurements. Use a compact 32 km window, extended
// only in atlas gaps. Every interpolation carries its support and date.
const buckets=new Map(),profiles=new WeakMap();
for(const s of sites){
    const id=Math.floor(s[0])*100+Math.floor(s[1]);
    if(!buckets.has(id))buckets.set(id,[]);
    buckets.get(id).push(s);
}
function profile(site,end){
    const old=profiles.get(site);
    if(old&&old.end===end)return old.value;
    const rows=decode(site).filter(r=>r.day<end&&(r.flags&1)&&r.SP!=null&&r.T!=null);
    const value=rows.length>=8?{n:rows.length,last:rows.at(-1).day,T:seasonal(rows,'T'),
        SP:seasonal(rows,'SP')}:null;
    profiles.set(site,{end,value});
    return value;
}
const fields=new Map();
export function seasonalCoast(lon,lat,d,cutoff=d,cap=32){
    if(lat<53||lat>68||lon<7||lon>28||!Number.isFinite(d))return null;
    const end=Math.floor(Math.min(d,cutoff)+.5);
    const dx=Math.cos(rad*lat)*111.195;
    // A tile spans 0.5° × 0.25°. Cache the neighbouring series, so a
    // detailed map doesn't decode thousands of profiles per pixel.
    const i=Math.floor(lon*2),j=Math.floor(lat*4),id=[i,j,cap,d,end].join('/');
    let group=fields.get(id);
    if(!group){
        const xmin=Math.floor(i/2-cap/40),xmax=Math.floor((i+1)/2+cap/40);
        const ymin=Math.floor(j/4-cap/111),ymax=Math.floor((j+1)/4+cap/111);
        group=[];
        for(let x=xmin;x<=xmax;x++)for(let y=ymin;y<=ymax;y++){
            for(const s of buckets.get(x*100+y)??[]){
                const q=profile(s,end);
                if(q)group.push({x:s[0],y:s[1],name:s[2],n:q.n,last:q.last,
                    T:cycleAt(q.T,d),SP:cycleAt(q.SP,d)});
            }
        }
        if(fields.size>=64)fields.delete(fields.keys().next().value);
        fields.set(id,group);
    }
    let sum=0,T=0,SP=0,km=cap,nearest=null,count=0;
    for(const o of group){
        const v=111.195*(lat-o.y);
        if(Math.abs(v)>cap||!sameFjord(lon,lat,o.x,o.y))continue;
        const r2=v*v+((lon-o.x)*dx)**2;
        if(r2>=cap*cap)continue;
        const w=(1-r2/(cap*cap))**2/(4+r2);
        T+=w*o.T;SP+=w*o.SP;sum+=w;count++;
        if(r2<km*km){km=Math.sqrt(r2);nearest=o;}
    }
    if(!nearest)return null;
    const u=Math.min(1,2*(1-km/cap));
    return {km,name:nearest.name,n:nearest.n,last:nearest.last,count,T:T/sum,SP:SP/sum,weight:u*u*(3-2*u)};
}
