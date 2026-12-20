// Bundled NCEP forecasts. Run and lead are integral UTC hours. Keep
// issuance and valid time distinct, including during backward playback.
import {fineLayers} from './RelationCloudSynopticIndex.js';
import {analysisLayers} from './RelationCloudAnalysisIndex.js';
import {atlasBytes} from './RelationCloudAtlasIO.js';
import {runs} from './RelationCloudWeatherRunIndex.js';
import {forecasts} from './RelationCloudWeatherIndex.js';
export const epochHour=Date.UTC(2000,0,1,12)/3600000;
const valid=([ref,lead])=>ref+lead;
const files=new Map(),frames=new Map();
export async function compressed(layer,start=0,end){
    if(end!==undefined&&typeof globalThis.XMLHttpRequest?.prototype?.setRequestHeader==='function')
        return inflate(await atlasBytes(layer,start,end));
    const group=layer.match(/^(Analysis|Synoptic|Habitat)/)?.[0];
    if(group&&!files.has(layer)){
        const prior=[...files.keys()].filter(k=>k.startsWith(group));
        if(prior.length>=3)files.delete(prior[0]);
    }
    if(!files.has(layer))files.set(layer,atlasBytes(layer).catch(err=>{
        files.delete(layer);throw err;
    }));
    const blob=await files.get(layer);
    return inflate(blob.slice(start,end));
}
export function releaseLayer(name){files.delete(name);}
export async function inflate(blob){
    const stream=blob.stream().pipeThrough(new DecompressionStream('gzip'));
    return new Uint8Array(await new Response(stream).arrayBuffer());
}

export function selectForecast(hour,reference=false,fine=false){
    if(!Number.isFinite(hour))return null;
    for(const [all,width,source] of [[runs,360,'WeatherRuns'],[forecasts,1440,'WeatherMaps']]){
        if(fine&&width!==1440)continue;
        for(let i=1;i<all.length;i++){
            const l=all[i-1],r=all[i],a=valid(l),b=valid(r);
            if(l[0]!==r[0]||hour<a||hour>b)continue;
            return {key:source+i,hour,l,r,a,b,width,height:width/2+1,source,
                fraction:(hour-a)/(b-a),ref:l[0]};
        }
    }
    if(!reference)return null;
    return selectForecast(valid(forecasts[0]));
}
export const referenceHour=valid(forecasts[0]);
// Seekable 6-hour analysis sequence. Index by UTC hour, including leap
// day, so adjacent frames can come from different files or years.
// A missing member must never turn into a longer interpolation interval.
const analysis=new Map();
for(const [month,lengths] of Object.entries(analysisLayers)){
    const start=Date.UTC(+month.slice(0,4),+month.slice(4)-1,1)/3600000;
    const source='Analysis'+month;
    let offset=8+4*lengths.length;
    for(let i=0;i<lengths.length;i++){
        const hour=start+6*i,size=lengths[i];
        if(size)analysis.set(hour,[hour,0,offset,size,source]);
        offset+=size;
    }
}
export const analysisStart=analysis.keys().next().value;
export const analysisEnd=Array.from(analysis.keys()).at(-1);
export function selectAnalysis(hour){
    if(!Number.isFinite(hour)||hour<analysisStart||hour>analysisEnd)return null;
    let a=6*Math.floor(hour/6);
    if(hour===a&&!analysis.has(a+6))a-=6;
    const l=analysis.get(a),r=analysis.get(a+6);
    if(!l||!r)return null;
    return {key:'Analysis'+a,hour,l,r,a,b:a+6,width:360,height:181,analysis:true,
        source:'Analysis',fraction:(hour-a)/6,ref:null};
}

export function selectWeather(hour,reference=false,source='auto'){
    if(source==='gfs'||source==='gfs025'||reference&&hour===referenceHour)
        return selectForecast(hour,reference,source==='gfs025');
    const p=selectAnalysis(hour);
    if(p)return p;
    const f=selectForecast(hour,reference);
    // When the archive ends in the middle of a forecast run, keep the
    // last measured-time analysis as the left endpoint of the handover.
    if(!f||f.width!==360||f.a!==analysisEnd)return f;
    return {...f,l:analysis.get(analysisEnd),key:'Handover'+f.a,handover:true};
}

function unpackAnalysis(bytes,w=360,bands=24){
    const n=w*(w/2+1);
    if(bytes.length!==n*bands)throw Error('GFS analysis size');
    const data=new Uint8Array(bytes.length);
    for(let k=0;k<bands;k++){
        const start=k*n,base=(k>>2)*n*4+(k&3);
        for(let i=0;i<n;i+=w){
            let v=0;
            for(let j=i;j<i+w;j++){
                v=(v+bytes[start+j])&255;
                data[base+4*j]=v;
            }
        }
    }
    return data;
}

export function readFrame(pair,row){
    const [ref,lead,start,size,layer]=row,k=(layer||pair.source)+ref+'/'+lead;
    if(frames.has(k))return frames.get(k);
    // The station analysis reuses the 18 frames bracketing the next day.
    if(frames.size>=(pair.analysis?19:4))frames.delete(frames.keys().next().value);
    const get=compressed(layer||pair.source,start,start+size).then(data=>{
        if(layer)return unpackAnalysis(data);
        const count=pair.width*pair.height*4;
        if(data.length!==count*(pair.width===1440?4:5))throw Error('GFS field size');
        return data;
    }).catch(error=>{frames.delete(k);throw error;});
    frames.set(k,get);
    return get;
}

// The quarter-degree analysis is an overlay of 16 layers, never a new
// forecast. The pressure, humidity, rain, skin and ice endpoints still
// come from the synchronous 1-degree analysis. A seam between resolutions
// interpolates the last fine endpoint to the next true coarse endpoint.
const fine=new Map(fineLayers.map(([h,key,i,n])=>[h,['Synoptic'+key,i,n]]));
const hires={width:1440,height:721};
const loaded=new Map(),sampled=new Map();
export function detailFrame(pair,row){
    if(!pair.analysis||!fine.has(row[0]))return null;
    const h=row[0];
    if(loaded.has(h))return loaded.get(h);
    const [file,i,n]=fine.get(h);
    const task=compressed(file,i,i+n).then(data=>unpackAnalysis(data,1440,16))
        .catch(error=>{loaded.delete(h);throw error;});
    if(loaded.size>=2)loaded.delete(loaded.keys().next().value);
    loaded.set(h,task);
    return task;
}
export function detailed(pair){
    return !!(pair.analysis&&(fine.has(pair.a)||fine.has(pair.b)));
}
export async function columnAt(pair,row,lon,lat){
    const t=row[0]+row[1],data=await readFrame(pair,row);
    const coarse=atForecast({...pair,hour:t,fraction:0},data,data,lon,lat);
    if(!pair.analysis||!fine.has(t))return coarse;
    const key=t+'/'+lon+'/'+lat;
    if(sampled.has(key))return sampled.get(key);
    const grid=await detailFrame(pair,row);
    const exact=atForecast({...pair,...hires,hour:t,fraction:0},grid,grid,lon,lat);
    const item={...coarse};
    for(const k of ['low','mid','high','cover','path','visibility','visLower','ceiling',
        'air','east','north','e850','n850','e500','n500','e300','n300','resolution'])item[k]=exact[k];
    if(sampled.size>127)sampled.delete(sampled.keys().next().value);
    sampled.set(key,item);
    return item;
}

// Only needed for the single 6-hour interval on either side of an inset.
// Register the grid on the original degree nodes, including both poles.
function magnify(data){
    const out=new Uint8Array(1440*721*16);
    for(let k=0;k<4;k++)for(let y=0;y<721;y++){
        const a=1440*(181*k+(y>>2)),d=(y&3)*.25,b=y<720?a+1440:a;
        let dest=(k*721+y)*5760;
        for(let x=0;x<1440;x++){
            const l=x&~3,r=l===1436?0:l+4,f=(x&3)*.25;
            for(let c=0;c<4;c++){
                const v=data[a+l+c]+f*(data[a+r+c]-data[a+l+c]);
                const w=data[b+l+c]+f*(data[b+r+c]-data[b+l+c]);
                out[dest++]=Math.round(v+d*(w-v));
            }
        }
    }
    return out;
}
export async function opticalPair(p){
    const dense=detailed(p);
    const frame=row=>dense?(detailFrame(p,row)??readFrame(p,row).then(magnify)):readFrame(p,row);
    const [a,b]=await Promise.all([frame(p.l),frame(p.r)]);
    const {width,height}=dense?hires:p;
    const size=width*height*16,data=new Uint8Array(2*size);
    data.set(a.subarray(0,size));data.set(b.subarray(0,size),size);
    return {width,height,data};
}

// Bilinear interpolation across the date line, with both polar nodes.
// Decode nonlinear variables at the four nodes *before* weighting.
const windScale=[3,3,2,2,1.25,1.25,1,1];
export function nodeValue(k,x,analysis=false){
    if(analysis){
        if(k===7)return 168+x/1.4;
        if(k===16)return 83500+x*105;
        if(k===20)return 159+x/1.25-273.15;
        if(k===21)return x===255?null:x/254;
        if(k===22)return 150+x/1.4;
        if(k===23)return Math.sign(x-128)*((x-128)/28)**2;
    }
    if(k<4)return x/255;
    if(k===4)return (x/100)**2;
    if(k===5)return 100*Math.expm1(Math.LN2*x/31);
    if(k===6)return (x/1.8)**2;
    if(k===7)return 199+x/1.8;
    if(k<16)return (x-128)/windScale[k-8];
    if(k===16)return 85500+80*x;
    if(k===17)return x/255;
    if(k===18)return x/3;
    return (x/21)**2;
}
export function metGrid({width:w,height:h,analysis},bytes,lon,lat){
    const x=(lon/360%1+1)%1*w,y=Math.min(1,Math.max(0,.5-lat/180))*(h-1);
    const i=Math.floor(x),j=Math.min(h-2,Math.floor(y)),dx=x-i,dy=y-j;
    const values=[],bands=bytes.length/(w*h);
    for(let k=0;k<bands;k++){
        const a=4*(w*(h*(k>>2)+j)+i)+(k&3),b=i+1===w?a+4-4*w:a+4;
        const at=q=>nodeValue(k,bytes[q],bands===24||!!analysis);
        if(k===21){
            // ICEC is masked over land. Preserve valid zero over open water.
            let sum=0,weight=0;
            for(const [q,f] of [[a,(1-dx)*(1-dy)],[b,dx*(1-dy)],[a+4*w,(1-dx)*dy],[b+4*w,dx*dy]]){
                const v=at(q);
                if(v!=null){sum+=v*f;weight+=f;}
            }
            values.push(weight>1.e-9?sum/weight:undefined);
            continue;
        }
        values.push((at(a)*(1-dx)+at(b)*dx)*(1-dy)+(at(a+4*w)*(1-dx)+at(b+4*w)*dx)*dy);
    }
    return values;
}
export function atForecast(pair,left,right,lon,lat){
    const a=metGrid(pair,left,lon,lat);
    const b=left===right?a:metGrid(pair,right,lon,lat);
    const [low,mid,high,cover,path,vis,ceiling,air,east,north,e850,n850,e500,n500,e300,n300,pressure,humidity,gust,rate,
        skin,ice,dew,omega850]=a.map((v,i)=>pair.fraction===0?v:pair.fraction===1?b[i]:
            v!=null&&b[i]!=null?v+(b[i]-v)*pair.fraction:undefined);
    return {low,mid,high,cover,path,visibility:vis,visLower:vis>=23800,ceiling:ceiling<19000?ceiling:null,
        air,east,north,e850,n850,e500,n500,e300,n300,pressure,humidity,gust,skin,ice,dew,omega850,
        rain:rate!=null?24*rate:undefined,model:pair.analysis?'GFS-analys':pair.handover?'GFS-analys + prognos':'GFS',
        ref:pair.ref,hour:pair.hour,resolution:360/pair.width};
}
export async function forecastPoint(hour,lon,lat){
    const pair=selectForecast(hour);
    if(!pair)return null;
    const [left,right]=await Promise.all([readFrame(pair,pair.l),readFrame(pair,pair.r)]);
    return atForecast(pair,left,right,lon,lat);
}
