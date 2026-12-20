// Time is UTC hours from the Unix epoch, including fractional minutes.
// Point observations use K, Pa, m, m/s and fractions. Accumulations keep
// their individual *trailing* time intervals and are never added together.
import {compressed,releaseLayer} from './RelationCloudForecastAtlas.js';
import {stations,periods} from './RelationCloudWeatherStations.js';
export {stations,periods};
export const hourOf=y=>Date.UTC(y,0,1)/3600000;
export const yearOf=h=>new Date(h*3600000).getUTCFullYear();
const radians=Math.PI/180;
export function distance(x,y,lon,lat){
    const u=Math.sin((lat-y)*radians/2)**2+
        Math.cos(lat*radians)*Math.cos(y*radians)*Math.sin((lon-x)*radians/2)**2;
    return 12742*Math.asin(Math.sqrt(Math.max(0,Math.min(1,u))));
}
const utf8=new TextDecoder('utf-8',{fatal:true});
const tables=new Map();
async function catalogue(layer){
    if(tables.has(layer))return tables.get(layer);
    const get=compressed(layer).then(bytes=>{
        if(layer==='StationIndex'){
            const index=JSON.parse(utf8.decode(bytes));
            if(index.v!==1)throw Error('GHCNh index');
            return index.years;
        }
        const start=4+new DataView(bytes.buffer,bytes.byteOffset).getUint32(0,true);
        const info=JSON.parse(utf8.decode(bytes.subarray(4,start)));
        const data=new DataView(bytes.buffer,bytes.byteOffset+start,bytes.length-start);
        if(info.size!==(layer==='MonthlyAir'?26:20))throw Error('Station record size');
        return {...info,data};
    }).catch(err=>{tables.delete(layer);throw err;}).finally(()=>releaseLayer(layer));
    tables.set(layer,get);return get;
}
export async function inventory(){
    return catalogue('StationIndex');
}

// The station index contains independent byte ranges. Retain the compressed
// backing file only until all concurrent range reads have been started.
const cache=new Map();
let retained=0;
function unpack(bytes,site){
    const n=site[12];
    if(!n||n>1054080||bytes.length!==40*n)throw Error('GHCNh station length');
    const words=new Uint16Array(n*20);
    for(let j=0;j<20;j++){
        let v=0;
        const lo=2*n*j,hi=lo+n;
        for(let i=0;i<n;i++)words[n*j+i]=v=(v+bytes[lo+i]+256*bytes[hi+i])&65535;
    }
    const minute=i=>words[i]+65536*words[n+i];
    if(minute(0)!==site[10]||minute(n-1)!==site[11])throw Error('GHCNh station time');
    return {n,words,minute};
}
export function annualSeries(year,site){
    const key=year+'/'+site[0];
    if(cache.has(key)){
        const old=cache.get(key);cache.delete(key);cache.set(key,old);return old.data;
    }
    const layer='Weather'+year+'_'+String(site[7]).padStart(2,'0');
    const bytes=40*site[12];
    while(cache.size>0&&retained+bytes>48*1024*1024){
        const id=cache.keys().next().value;
        retained-=cache.get(id).bytes;cache.delete(id);
    }
    const data=compressed(layer,site[8],site[8]+site[9]).then(raw=>unpack(raw,site)).catch(error=>{
        if(cache.get(key)?.data===data){cache.delete(key);retained-=bytes;}
        throw error;
    }).finally(()=>releaseLayer(layer));
    retained+=bytes;cache.set(key,{bytes,data});return data;
}

function components(row,from,speed){
    if(speed===0){row.east=row.north=0;}
    else if(speed!=null&&from!=null){
        row.east=-speed*Math.sin(from*radians);
        row.north=-speed*Math.cos(from*radians);
    }
}
const qNames=['air','dew','localPressure','pressure','east','north','gust','humidity',
    'visibility','ceiling','cover','base','mm60','mm5','mm15'];
export const quality=k=>k==='east'||k==='north'?48:qNames.includes(k)?1<<qNames.indexOf(k):0;
export function observation({n,words,minute},year,i){
    if(i<0||i>=n)return null;
    const field=(k,a=1,b=0)=>{
        const x=words[n*k+i];return x===65535?null:x*a+b;
    };
    const vis=words[10*n+i]+65536*words[11*n+i];
    const flags=words[19*n+i];
    const row={hour:hourOf(year)+minute(i)/60,source:'GHCNh',mask:words[18*n+i],flags,
        air:field(2,.1,153.15),dew:field(3,.1,153.15),localPressure:field(4,10),pressure:field(5,10),
        gust:field(8,.1),humidity:field(9,.01),visibility:vis===4294967295?null:vis,
        visLower:!!(flags&8),ceiling:field(12),cover:field(13,.125),base:field(14),
        mm60:field(15,.01),mm5:field(16,.01),mm15:field(17,.01)};
    components(row,field(6),field(7,.1));
    return row;
}
function lowerBound(n,at,key){
    let a=0,b=n;
    while(a<b){
        const j=(a+b)>>1;
        if(at(j)<key)a=j+1;else b=j;
    }
    return a;
}
export async function hourlyRows(site,year,from,until){
    const data=await annualSeries(year,site),base=hourOf(year);
    const start=lowerBound(data.n,data.minute,(from-base)*60-.00001);
    const end=lowerBound(data.n,data.minute,(until-base)*60+.00001);
    const rows=[];
    for(let i=start;i<end;i++)rows.push(observation(data,year,i));
    return rows;
}

export function nationalRow(s,p,i,j=0){
    const row=s.runs[p]?.[i]?.[j];
    if(!row)return null;
    const [air,rh,msl,east,north,gust,visibility,cover,low,mid,high,base,top,warning]=row;
    const frac=x=>x==null?null:x*.01;
    let mask=0;
    for(const [k,f,b] of [['air',air,1],['humidity',rh,2],['pressure',msl,4],
        ['east',east,24],['gust',gust,32],['visibility',visibility,64],['cover',cover,128],['base',base,256]]){
        if(f!=null&&!(warning&b))mask|=quality(k);
    }
    return {hour:periods[p][0]+i,source:['SMHI','IFS','ICON','SNOW'][j],mask,flags:warning??0,
        ref:j===3?Date.parse(s.snow)/3600000:j?periods[p][0]:undefined,
        air:air==null?null:air+273.15,humidity:frac(rh),pressure:msl==null?null:msl*100,
        east,north,gust,visibility,cover:frac(cover),low:frac(low),mid:frac(mid),high:frac(high),base,top};
}

function metar({data:d},o){
    const short=(k,a=1,b=0)=>{
        const x=d.getUint16(o+k,true);return x===65535?null:x*a+b;
    };
    const byte=(k,a=1)=>{
        const x=d.getUint8(o+k);return x===255?null:x*a;
    };
    const flags=byte(18),kn=1852/3600;
    const row={hour:d.getUint32(o,true)/60,mask:0,source:'METAR',flags,
        air:short(4,.1,173.15),humidity:byte(6,.01),
        cover:[null,0,1.5/8,3.5/8,6/8,1][byte(7)],pressure:short(8,10),
        gust:byte(13,kn),visibility:short(14),visLower:!!(flags&1),ceiling:short(16)};
    components(row,short(10),byte(12,kn));
    return row;
}

export const inMetarRange=hour=>{
    const d=Date.UTC(2025,6,6)/3600000;
    return hour>=d-24&&hour<=d+48||periods.some(([h,n])=>hour>=h-24&&hour<=h+n+24);
};
export async function metarIndex(){return catalogue('Metar');}
export function metarRows(table,s,from,until){
    const read=i=>table.data.getUint32(s[4]+table.size*i,true);
    const i=lowerBound(s[5],read,from*60-.00001);
    const n=lowerBound(s[5],read,until*60+.00001);
    return Array.from({length:n-i},(_,j)=>metar(table,s[4]+table.size*(j+i)));
}
export const cleanName=q=>q.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim();
export async function locateSite(query,hour){
    const key=cleanName(query),year=yearOf(hour);
    const s=stations.find(s=>cleanName(s.name)===key||String(s.site)===key);
    if(s)return {lon:s.lon,lat:s.lat,label:s.name,code:String(s.site),source:'SMHI'};
    const candidates=[];
    if(year>=2024&&year<=2026){
        const years=await inventory();
        for(const row of years[year]?.sites??[]){
            if(!(row[14]>0))continue;
            const [code,label,lon,lat,elevation,icao]=row;
            if(cleanName(code)===key||icao&&cleanName(icao)===key)
                return {code,label,lon,lat,elevation,source:'GHCNh'};
            if(cleanName(label)===key)candidates.push({code,label,lon,lat,elevation,source:'GHCNh'});
        }
    }
    if(inMetarRange(hour)){
        const table=await metarIndex();
        const match=table.sites.find(r=>cleanName(r[0])===key);
        if(match)return {lon:match[1],lat:match[2],label:match[0],code:match[0],source:'METAR'};
    }
    if(year>=1701&&year<=2026&&!candidates.length){
        const table=await catalogue('MonthlyAir');
        for(const [label,lon,lat,elevation,,,code,start,last] of table.sites){
            if(year<start||year>last)continue;
            if(cleanName(code)===key)return {code,label,lon,lat,elevation,source:'GHCNm'};
            if(cleanName(label)===key)candidates.push({code,label,lon,lat,elevation,source:'GHCNm'});
        }
    }
    if(candidates.length>1)return {ambiguous:candidates.slice(0,6)};
    return candidates[0]??null;
}

function adjacent(sites,lon,lat,radius,limit,column=2,valid=()=>true){
    const near=[];
    for(const row of sites){
        const y=row[column+1];
        if(Math.abs(y-lat)>radius/111||!valid(row))continue;
        const km=distance(lon,lat,row[column],y);
        if(km<=radius)near.push({km,row});
    }
    return near.sort((a,b)=>a.km-b.km).slice(0,limit);
}
const monthAt=(year,m)=>.5*(Date.UTC(year,m,1)+Date.UTC(year,m+1,1))/3600000;
export async function monthlyNeighbours(lon,lat,hour){
    const d=new Date(hour*3600000),y=d.getUTCFullYear(),m=d.getUTCMonth();
    if(y<1701||y>2026)return [];
    const table=await catalogue('MonthlyAir');
    const near=adjacent(table.sites,lon,lat,360,48,1,s=>s[7]<=y+1&&y-1<=s[8]);
    const result=[];
    for(const {row:s} of near){
        const [label,x,y0,z,start,n,code]=s;
        const years=i=>table.data.getUint16(start+26*i,true);
        const first=lowerBound(n,years,y-1),rows=[];
        for(let i=first;i<n&&years(i)<=y+1;i++){
            const yr=years(i);
            for(let j=0;j<12;j++){
                if(Math.abs(12*(yr-y)+j-m)>4)continue;
                const c=table.data.getInt16(start+26*i+2+2*j,true);
                if(c!==-9999)rows.push({hour:monthAt(yr,j),air:c/100+273.15,mask:1,source:'GHCNm'});
            }
        }
        if(rows.some(r=>Math.abs(r.hour-monthAt(y,m))<800))
            result.push({code,label,lon:x,lat:y0,elevation:z,source:'GHCNm',rows});
        if(result.length>=12)break;
    }
    return result;
}

export async function localReports(lon,lat,hour,{from=hour-36,until=hour+36,count=12,radius=220,only=null}={}){
    const sites=new Map(),reports=[];
    if(!only||only==='SMHI')for(const s of stations){
        if(distance(lon,lat,s.lon,s.lat)>radius)continue;
        const rows=[];
        for(let p=0;p<periods.length;p++){
            const [start,n]=periods[p];
            for(let i=Math.max(0,Math.ceil(from-start));i<n&&start+i<=until;i++){
                const v=nationalRow(s,p,i);
                if(v)rows.push(v);
            }
        }
        if(rows.length)reports.push({label:s.name,code:String(s.site),lon:s.lon,lat:s.lat,source:'SMHI',rows});
    }
    if((!only||only==='GHCNh')&&yearOf(from)<=2026&&yearOf(until)>=2024){
        const years=await inventory();
        for(let year=Math.max(2024,yearOf(from));year<=Math.min(2026,yearOf(until));year++){
            const base=hourOf(year);
            const near=adjacent(years[year]?.sites??[],lon,lat,radius,count,2,
                s=>s[14]>0&&base+s[10]/60<=until&&base+s[11]/60>=from);
            for(const {row:s} of near){
                const [code,label,x,y,z,icao]=s;
                if(!sites.has(code))sites.set(code,{code,label,lon:x,lat:y,elevation:z,icao,source:'GHCNh',series:[]});
                sites.get(code).series.push(hourlyRows(s,year,from,until));
            }
        }
    }
    for(const site of sites.values()){
        site.rows=(await Promise.all(site.series)).flat();delete site.series;
        if(site.rows.length)reports.push(site);
    }
    if((!only||only==='METAR')&&inMetarRange(hour)){
        const table=await metarIndex();
        for(const {row:s} of adjacent(table.sites,lon,lat,radius,count,1)){
            const [code,x,y,elevation]=s;
            const rows=metarRows(table,s,from,until);
            if(rows.length)reports.push({label:code,code,lon:x,lat:y,elevation,source:'METAR',rows});
        }
    }
    return reports.sort((a,b)=>distance(lon,lat,a.lon,a.lat)-distance(lon,lat,b.lon,b.lat));
}
