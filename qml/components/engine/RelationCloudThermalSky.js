// GridSat-B1 infrared brightness temperature in kelvin. The coverage
// mask is a separate weight. A missing pixel is never a 0 K detection.
import {satellite} from './RelationCloudSatelliteIndex.js';
import {compressed,releaseLayer} from './RelationCloudForecastAtlas.js';
export const irWidth=2560,irHeight=1000;
const series=new Map(satellite.map(row=>[row[0],row]));
const cells=new Map(),layers=new Set();
export function infraredPair(hour){
    if(!Number.isFinite(hour))return null;
    let a=3*Math.floor(hour/3);
    if(hour===a&&!series.has(a+3))a-=3;
    const left=series.get(a),right=series.get(a+3);
    if(!left||!right)return null;
    const t=(hour-a)/3;
    // The overlap windows have a guard frame outside each selected day.
    const blend=!series.has(a-3)?t:!series.has(a+6)?1-t:1;
    return {a,left,right,hour,t,weight:blend*blend*(3-2*blend)};
}
export function thermalFrame([hour,name,start,size,used,total]){
    if(cells.has(hour))return cells.get(hour);
    const layer='Satellite'+name;
    if(!layers.has(layer)&&layers.size>1){
        const prev=layers.keys().next().value;
        releaseLayer(prev);layers.delete(prev);
    }
    layers.add(layer);
    if(cells.size>2)cells.delete(cells.keys().next().value);
    const promise=compressed(layer,start,start+size).then(data=>{
        if(data.length!==irWidth*irHeight)throw Error('GridSat size');
        let valid=0;
        for(let i=0;i<data.length;i+=irWidth){
            let v=0;
            for(let k=i;k<i+irWidth;k++){
                v=(v+data[k])&255;
                if(v>236)throw Error('GridSat temperature');
                if(v>0)valid++;
                data[k]=v;
            }
        }
        if(valid!==total||valid>used)throw Error('GridSat mask');
        return data;
    }).catch(error=>{cells.delete(hour);throw error;});
    cells.set(hour,promise);
    return promise;
}
export function readInfrared(data,lon,lat){
    const u=((lon+180)/360)%1;
    const x=(u<0?u+1:u)*irWidth-.5,y=(69.895-lat)/.14;
    if(!(y>=-.5&&y<=irHeight-.5))return null;
    const i=Math.floor(x),j=Math.floor(y),dx=x-i,dy=y-j;
    let w=0,t=0;
    for(let b=0;b<=1;b++)for(let a=0;a<=1;a++){
        const row=Math.min(irHeight-1,Math.max(0,j+b));
        const v=data[row*irWidth+(i+a+irWidth)%irWidth];
        if(!v)continue;
        const f=(a?dx:1-dx)*(b?dy:1-dy);
        w+=f;t+=f*v;
    }
    return w>=.5?139+t/w:null;
}
export async function brightnessAt(hour,lon,lat){
    const pair=infraredPair(hour);
    if(!pair)return null;
    const {left,right,t}=pair;
    const sample=async row=>readInfrared(await thermalFrame(row),lon,lat);
    if(t===0||t===1){
        const value=await sample(t===0?left:right);
        return value==null?null:{value,from:hour,to:hour};
    }
    const [a,b]=await Promise.all([sample(left),sample(right)]);
    if(a==null||b==null)return null;
    return {value:a+(b-a)*t,from:left[0],to:right[0]};
}

// Preserve raw brightness separately from derived cover. This short
// local timeline contains only values, not the global raster images.
export async function brightnessSeries(hour,lon,lat){
    if(Math.abs(lat)>70)return null;
    const values=new Map();
    for(let i=3*Math.floor(hour/3)-27;i<=hour+27;i+=3){
        const row=series.get(i);
        if(!row)continue;
        const t=readInfrared(await thermalFrame(row),lon,lat);
        if(t!=null)values.set(i,t);
    }
    return values.size?values:null;
}
export function localBrightness(series,hour){
    if(!series)return null;
    const p=infraredPair(hour);
    if(!p)return null;
    const a=series.get(p.a),b=series.get(p.a+3);
    if(a==null||b==null)return null;
    return {value:a+p.t*(b-a),from:p.a,to:p.a+3,weight:p.weight};
}

// Coefficients from tools/world/weather-validation.mjs --satellite --fine.
// The station target is reported sky cover. Retain half of the GFS
// estimate: sparse station layers cannot resolve the full cloud column.
export function correctedCover(a,t,weight=1){
    const d=(a.air-t)*.05;
    const z=.36698+.12064*a.cover+.91591*a.low-.0961*a.mid-.1417*a.high+
        .22294*Math.log1p(a.path*100)-1.19129*Math.max(-1,Math.min(1,(a.air-280)*.04))+
        .92885*Math.min(1,Math.max(-1,d))-.08609*Math.min(1,Math.max(0,d-1))+
        .24134*Math.min(1,Math.max(0,.5*d-1));
    return Number.isFinite(z)?a.cover+.5*weight*(1/(1+Math.exp(-z))-a.cover):a.cover;
}
