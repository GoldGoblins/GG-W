// NOAA WOA23 climatological means. Practical salinity is dimensionless.
// The phase model takes g/kg. Approximate it by reference-composition
// salinity and report its range limit separately from the original atlas.
import {depths,salinity,temperature} from './RelationCloudOceanData.js';
import {monthAt,monthDay,monthSample} from './RelationCloudHistory.js';

import {coastReading,sourceText} from './RelationCloudCoastalHistory.js';
import {seasonalCoast} from './RelationCloudShark.js';

const sRef=35.16504/35, grids=new Map();
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
function layer(i){
    if(!grids.has(i)){
        const decode=data=>{
            if(Uint8Array.fromBase64)return new DataView(Uint8Array.fromBase64(data).buffer);
            const bytes=atob(data),values=new Uint8Array(bytes.length);
            for(let k=0;k<bytes.length;k++)values[k]=bytes.charCodeAt(k);
            return new DataView(values.buffer);
        };
        grids.set(i,[decode(temperature[i]),decode(salinity[i])]);
    }
    return grids.get(i);
}
// Geographic coordinates are cell centres. Never mix a fill code into
// a valid sample, and never search arbitrarily far to extend the ocean.
function stencil(lon,lat){
    const u=lon+179.5,v=clamp(lat+89.5,0,179);
    const x=Math.floor(u),y=Math.floor(v),a=u-x,b=v-y;
    const i=x-360*Math.floor(x/360),next=(i+1)%360,row=360*y,other=360*Math.min(179,y+1);
    return [[row+i,(1-a)*(1-b)],[row+next,a*(1-b)],[other+i,(1-a)*b],[other+next,a*b]];
}
function point(loc,i){
    const [ts,ss]=layer(i);
    let w=0,t=0,s=0;
    for(const [k,q] of loc){
        if(!q)continue;
        const T=ts.getInt16(k*2,true),P=ss.getInt16(k*2,true);
        if(T===-32768||P===-32768)continue;
        w+=q;t+=T*q;s+=P*q;
    }
    if(w<1e-8)return null;
    const SP=s/(100*w);
    return {T:t/(100*w),SP,S:Math.min(40,SP*sRef),limited:SP*sRef>40,weight:w};
}
const mix=(a,b,q)=>a+(b-a)*q;
function blend(a,b,t){
    const SP=mix(a.SP,b.SP,t);
    return {T:mix(a.T,b.T,t),SP,S:Math.min(40,SP*sRef),limited:SP*sRef>40,
        weight:mix(a.weight,b.weight,t)};
}
export function seaNormal(lon,lat,days=0){
    const i=monthAt(days),mid=j=>(monthDay(j)+monthDay(j+1))/2;
    if(!Number.isFinite(i+lon+lat)||Math.abs(lat)>90)return null;
    const k=days<mid(i)?i-1:i;
    const t=clamp((days-mid(k))/(mid(k+1)-mid(k)),0,1);
    const loc=stencil(lon,lat),index=j=>(j%12+12)%12;
    const a=point(loc,depths.length+index(k)),b=point(loc,depths.length+index(k+1));
    if(!a||!b){
        const annual=point(loc,0);
        return annual?{...annual,annual:true}:null;
    }
    return blend(a,b,t);
}
// Use only the historical departure from the NCEP skin climatology.
// Counting the full seasonal temperature twice would swamp the WOA signal.
export function seaSurface(lon,lat,days,skin,projection=null){
    const base=seaNormal(lon,lat,days);
    const samples=seasonalCoast(lon,lat,days,projection?.from??days,base?32:75);
    const salt=coastReading(lon,lat,days,4,false,projection);
    const measured=coastReading(lon,lat,days,5,false,projection);
    const wave=coastReading(lon,lat,days,1,false,projection);
    if(!base&&!samples&&!measured&&!salt)return null;
    const q=base??{T:samples?.T??measured?.value??skin??8,SP:samples?.SP??salt?.value??null,missing:true};
    const i=monthAt(days),mid=j=>(monthDay(j)+monthDay(j+1))/2;
    const k=days<mid(i)?i-1:i;
    const normal=j=>monthSample(936+(j%12+12)%12,lon,lat).skin;
    const average=mix(normal(k),normal(k+1),(days-mid(k))/(mid(k+1)-mid(k)));
    const anomaly=skin==null?0:skin-average;
    const anomalyHere=base||samples?anomaly:0;
    let actual=(samples?mix(q.T,samples.T,samples.weight):q.T)+anomalyHere;
    let SP=samples?mix(q.SP,samples.SP,samples.weight):q.SP;
    if(measured)actual=mix(actual,measured.value,measured.weight);
    if(salt)SP=mix(SP,salt.value,salt.weight);
    return {...q,anomaly:anomalyHere,actual,samples,salt,measured,wave,
        surfaceSP:SP,S:SP==null?null:clamp(SP*sRef,0,40),limited:SP*sRef>40};
}
const columns=new Map();
export function depthColumn(lon,lat){
    const key=lon+'/'+lat;
    let column=columns.get(key);
    if(!column){
        const loc=stencil(lon,lat);
        column=depths.map((depth,i)=>{
            const q=point(loc,i);
            return q?{...q,depth}:null;
        });
        if(columns.size>=64)columns.delete(columns.keys().next().value);
        columns.set(key,column);
    }
    return column;
}
// Interpolate only between adjacent valid horizons. The caller decides
// how to bound continuation below the last reported sample.
export function atDepth(column,d){
    if(!(d>=0&&d<=depths.at(-1)))return null;
    const i=depths.findIndex(z=>z>=d);
    if(d===depths[i])return column[i];
    const a=column[i-1],b=column[i];
    return a&&b?{...blend(a,b,(d-a.depth)/(b.depth-a.depth)),depth:d}:null;
}
export function seaSource(q){
    if(!q)return 'WOA23 · ingen täckning här · antagen salthalt';
    const parts=[q.missing?'WOA23 · ingen täckning här':
        'WOA23 · '+(q.annual?'årsmedel':'månadsnormal')+' 1991–2020 · '+q.T.toFixed(2)+
        ' °C · praktisk salthalt '+q.SP.toFixed(2)+(q.weight<.999?' · ofullständig ruta':'')];
    if(q.samples)parts.push('SMHI SHARK · säsongsmodell 0–2 m · '+q.samples.count+' serier · närmast '+
        q.samples.name+' '+q.samples.km.toFixed(1)+' km');
    if(q.measured)parts.push(sourceText(q.measured)+' · '+q.measured.value.toFixed(2)+' °C');
    if(q.salt)parts.push(sourceText(q.salt)+' · praktisk salthalt '+q.salt.value.toFixed(2));
    if(q.wave)parts.push(sourceText(q.wave)+' · signifikant våghöjd '+q.wave.value.toFixed(2)+' m');
    if(q.S==null)parts.push('Antagen salthalt');
    if(q.limited)parts.push('Fasmodell begränsad till 40 g/kg');
    return parts.join('\n');
}

// UNESCO EOS-80. P is sea pressure above the atmosphere in Pa. T is
// ITS-90, converted for the historical polynomial. SP is on PSS-78.
// Return null outside the fit; the thermodynamic model handles extremes.
export function marineDensity(T,s,P=0){
    if(!(T>=-2&&T<=40&&s>=0&&s<=42&&P>=0&&P<=1e8))return null;
    const t=T*1.00024,p=P*1e-5,r=Math.sqrt(s);
    const fresh=999.842594+t*(.06793952+t*(-.00909529+t*(.0001001685+t*(-1.120083e-6+t*6.536332e-9))));
    const saline=.824493+t*(-.0040899+t*(.000076438+t*(-8.2467e-7+t*5.3875e-9)));
    const root=-.00572466+t*(.00010227-t*1.6546e-6);
    const atSea=fresh+s*(saline+r*root+.00048314*s);
    const kw=19652.21+t*(148.4206+t*(-2.327105+t*(.01360477-t*5.155288e-5)));
    const k=kw+s*(54.6746+t*(-.603459+t*(.0109987-t*6.167e-5))+
        r*(.07944+t*(.016483-t*.00053009)));
    const a=3.239908+t*(.00143713+t*(.000116092-t*5.77905e-7))+
        s*(.0022838+t*(-1.0981e-5-t*1.6078e-6)+.000191075*r);
    const b=.0000850935+t*(-6.12293e-6+t*5.2787e-8)+s*(-9.9348e-7+t*(2.0816e-8+t*9.1697e-10));
    return atSea/(1-p/(k+p*(a+p*b)));
}
// Hydrostatic balance with a variable-density column. Integrate over
// each sampled interval; any continuation at depth is labelled. No
// extrapolated T or S is returned as an observation.
export function oceanPressure(column,depth,top,gravity=9.81){
    if(!Number.isFinite(depth)||depth<0||depth>12000)throw RangeError('ocean depth');
    const surface={T:top.T,SP:top.S/sRef,S:top.S,depth:0};
    let from=surface,p=0,limit=false,covered=0,stop=false,last=surface;
    for(let i=1;i<=depths.length&&from.depth<depth;i++){
        const end=Math.min(depths[i]??depth,depth);
        if(!column[i])stop=true;
        const to=stop?{...from,depth:end}:column[i];
        const n=Math.max(1,Math.ceil((end-from.depth)/80)),h=(end-from.depth)/n;
        for(let j=0;j<n;j++){
            const t=(j+.5)*h/(to.depth-from.depth);
            const T=mix(from.T,to.T,t),s=mix(from.SP,to.SP,t);
            // One midpoint correction for the pressure-dependent density.
            const rho=marineDensity(T,s,p+.5*gravity*h*1025);
            if(rho==null)limit=true;
            p+=gravity*h*(rho??marineDensity(clamp(T,-2,40),clamp(s,0,42),Math.min(1e8,p)));
        }
        if(!stop){
            covered=end;
            last=blend(from,to,(end-from.depth)/(to.depth-from.depth));
        }
        from=to;
    }
    return {pressure:top.p+p,covered,limit,sample:covered===depth?last:null};
}
