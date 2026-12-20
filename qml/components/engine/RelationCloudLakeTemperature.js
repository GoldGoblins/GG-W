// Tong et al., GLAST historical model on HydroLAKES, 1981–2020.
// Readers keep the compact directory and a few individual lake series.
// Every date is a civil day label centred on 12 UTC, as in History.js.
import {atlasBytes,checkedAtlas} from './RelationCloudAtlasIO.js';
import {compressed} from './RelationCloudForecastAtlas.js';
import {bridge} from './RelationCloudWeatherFit.js';

const layer='LakeTemperature',count=92245,days=14610,stride=20;
const dateDay=(year,month=0,d=1)=>Date.UTC(year,month,d)/86400000;
const epoch=dateDay(2000),first=dateDay(1981)-epoch,normalStart=dateDay(1991)-epoch;
const cached=new Map(),pending=new Map();
let opening;
async function directory(){
    const base=16+count*stride;
    const all=new DataView(await (await atlasBytes(layer,0,base)).arrayBuffer());
    if(all.byteLength!==base||all.getUint32(0)!==0x47474c53||all.getUint32(4)!==0x54303031||
       all.getUint32(8,true)!==count||all.getUint32(12,true)!==days)throw Error('GLAST header');
    let end=base,last=0;
    for(let i=16;i<base;i+=stride){
        const id=all.getUint32(i,true),offset=all.getUint32(i+12,true),size=all.getUint32(i+16,true);
        if(id<=last||id>1427688||offset!==end||size<18||size>days*2+128||
           Math.abs(all.getInt32(i+4,true))>18000000||Math.abs(all.getInt32(i+8,true))>9000000)
            throw Error('GLAST index');
        end+=size;last=id;
    }
    await checkedAtlas(layer,end);
    return all;
}
function rowOf(index,id){
    let lo=0,hi=count;
    while(lo<hi){
        const mid=(lo+hi)>>>1;
        if(index.getUint32(16+mid*stride,true)<id)lo=mid+1;else hi=mid;
    }
    const row=16+lo*stride;
    return lo<count&&index.getUint32(row,true)===id?row:null;
}
async function read(id){
    const index=await (opening??=directory().catch(error=>{opening=null;throw error;}));
    const i=rowOf(index,id);
    if(i===null)return null;
    const a=index.getUint32(i+12,true),n=index.getUint32(i+16,true);
    const bytes=await compressed(layer,a,a+n);
    if(bytes.length!==days*2)throw Error('GLAST length');
    const series=new Int16Array(days);
    let v=0,maximum=0;
    for(let j=0;j<days;j++){
        v+=((bytes[j]|bytes[j+days]<<8)<<16)>>16;
        if(v<0||v>1937)throw Error('GLAST temperature');
        series[j]=v;maximum=Math.max(v,maximum);
    }
    return {series,maximum};
}
export async function prepareLakeTemperature(id){
    if(!(Number.isInteger(id)&&id>0&&id<=1427688))return false;
    if(cached.has(id)){
        const value=cached.get(id);
        cached.delete(id);cached.set(id,value);return !!value;
    }
    if(!pending.has(id))pending.set(id,read(id).then(value=>{
        if(cached.size>=24)cached.delete(cached.keys().next().value);
        cached.set(id,value);return !!value;
    }).finally(()=>pending.delete(id)));
    return pending.get(id);
}
// Calendar slots in leap year 2000 keep March aligned in all input
// years. Average each calendar date over 1991–2020, then apply a
// centred 15-day circular mean, including across New Year.
const slot=d=>{
    const date=new Date((epoch+d)*86400000);
    return dateDay(2000,date.getUTCMonth(),date.getUTCDate())-epoch;
};
function normal(data){
    if(data.normal)return data.normal;
    const count=new Uint8Array(366),sum=new Float64Array(366);
    for(let d=normalStart;d<first+days;d++){
        const s=slot(d);
        sum[s]+=data.series[d-first];count[s]++;
    }
    const cycle=new Float64Array(366);
    for(let j=0;j<366;j++)for(let k=-7;k<=7;k++){
        const s=(j+k+366)%366;
        cycle[j]+=sum[s]/count[s]/300;
    }
    return data.normal=cycle;
}
const isDaily=d=>d>=first&&d<first+days;
const anchor=(data,d)=>isDaily(d)?data.series[d-first]/20:normal(data)[slot(d)];
const slope=(a,b)=>a*b>0?2*a*b/(a+b):0;
export function lakeTemperature(site,day){
    const data=cached.get(site?.hylak);
    if(!data||!Number.isFinite(day)||Math.abs(day+epoch)>99999996)return null;
    const d=Math.floor(day),a=anchor(data,d-1),b=anchor(data,d),c=anchor(data,d+1),e=anchor(data,d+2);
    // Shared harmonic endpoint derivatives give C¹ joins without
    // overshoot, including the two transitions into the climatology.
    const {value,rate}=bridge({hour:d*24,value:b,slope:slope(b-a,c-b)/24},
        {hour:(d+1)*24,value:c,slope:slope(c-b,e-c)/24},day*24);
    const daily=isDaily(d),edge=d!==day&&daily!==isDaily(d+1);
    // Keep outliers visible in the reference plot. A constant lower
    // bound or extreme heat is not evidence for the surface heat store.
    // Fade back to the air-based prior near the warm limit of the
    // local density model, instead of jumping on crossing 40 °C.
    const t=data.maximum>0&&!site.brine?Math.max(0,Math.min(1,(40-value)/5)):0;
    const weight=t*t*(3-2*t);
    return {value,rate,daily,edge,weight,usable:weight>0,abrupt:Math.abs(c-b)>8||Math.abs(b-a)>8};
}
const fixed=x=>x.toLocaleString('sv-SE',{minimumFractionDigits:2,maximumFractionDigits:2});
export function lakeTemperatureLabel(q,start=false){
    const source=q.edge?'dygnsserie och normal':q.daily?'dygnsserie 1981–2020':'säsongsnormal 1991–2020';
    return 'GLAST · modell · '+source+' · '+(start&&q.usable?'startunderlag ':'')+fixed(q.value)+' °C'+
        (!q.usable?' · endast jämförelse':q.weight<1?' · blandat med luftmodell':q.value===0?' · modellgolv, okänd istjocklek':
            q.abrupt?' · stort dygnssprång':start?'':' · '+q.rate.toLocaleString('sv-SE',{maximumFractionDigits:4})+' °C/h')+
        ' · @kurva sjötemperatur';
}
export function lakeTemperatureCurve(site,years,now){
    const data=cached.get(site?.hylak);
    if(!data)return {message:!site||site.width||site.kind==='ocean'?
        'Välj en sjö först, till exempel @vatten Vänern.':
        'Ingen GLAST-serie tillgänglig för den här sjön. Prova @vatten Vänern.'};
    const [from,to]=years??[1981,2020];
    if(from<1981||to>2020||to<from)return {message:'GLAST omfattar 1981–2020. Prova @kurva sjötemperatur 2019.'};
    const labels=[],times=[],values=[],compare=[],daily=to-from<=2;
    const lo=dateDay(from)-epoch,hi=dateDay(to+1)-epoch;
    let pinned=0,hot=0,jumps=0,selected;
    for(let d=lo;d<hi;){
        const date=new Date((d+epoch)*86400000);
        const end=daily?d+1:dateDay(date.getUTCFullYear(),date.getUTCMonth()+1)-epoch;
        let sum=0,ref=0;
        for(let i=d;i<end;i++){
            const t=data.series[i-first];
            if(t===0)pinned++;
            if(t>800)hot++;
            if(i>lo&&Math.abs(t-data.series[i-first-1])>160)jumps++;
            sum+=t;ref+=normal(data)[slot(i)];
        }
        if(now>=d-.5&&now<end-.5)selected=times.length;
        labels.push(date.toISOString().slice(0,daily?10:7));times.push(Math.floor((d+end)/2));
        values.push(sum/(20*(end-d)));compare.push(ref/(end-d));d=end;
    }
    const title=site.name+' · modellerad yttemperatur · GLAST';
    const message=[title+' · '+from+(from!==to?'–'+to:'')+' · '+(hi-lo)+' dygn',
        'Tong m.fl. · GLAST 1981–2020 · upplösning 0,05 °C · sjömedel, ej lokal mätning.',
        'Jämförelse med 1991–2020, utjämnad över 15 kalenderdagar.',
        pinned+' dygn vid modellgolvet 0 °C. Det avgör inte isens tjocklek.',
        jumps||hot?jumps+' dygnssprång över 8 °C · '+hot+' dygn över 40 °C.':'',
        daily?'':'Ange ett till tre år för dygnsvärden, t.ex. @kurva sjötemperatur 2019.'];
    return {title,unit:'°C',labels,values,times,selected,primary:daily?'Dygn':'Månadsmedel',
        compare,compareName:'Normal',message:message.filter(Boolean).join('\n')};
}
