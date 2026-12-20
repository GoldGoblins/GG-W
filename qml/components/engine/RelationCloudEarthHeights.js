// ETOPO 2022 surface heights in m relative to EGM2008. Samples are area
// centres. The Nordic inset and the coarser global grid share one datum.
import {longitude} from './RelationCloudGeodesy.js';
import {data,offset} from './RelationCloudReliefData.js';

import * as bathymetry from './RelationCloudBathymetryData.js';

const side=30,polar=[null,null];
// ETOPO and the sea-floor inset use the same integer delta codec.
function gridReader(data,offset){
    const cache=new Map();
    let recent=-1,values;
    function block(id){
        if(recent===id)return values;
        recent=id;
        values=cache.get(id);
        if(values){
            cache.delete(id);
        }else{
            const digits=atob(data.slice(offset[id]*4,offset[id+1]*4));
            values=new Int16Array(side*side);
            let p=side,word=0,bits=0;
            for(let i=0,k=0;i<side;i++){
                const size=digits.charCodeAt(i),mask=(1<<size)-1;
                let col=0;
                for(let j=0;j<side;j++,k++){
                    while(bits<size){
                        word|=digits.charCodeAt(p++)<<bits;
                        bits+=8;
                    }
                    const u=word&mask;
                    word>>>=size;
                    bits-=size;
                    col+=(u>>>1)^-(u&1);
                    values[k]=col+(i?values[k-side]:0);
                }
            }
            if(cache.size>=768)cache.delete(cache.keys().next().value);
        }
        cache.set(id,values);
        return values;
    }
    function height(x,y,width,inset){
        const i=Math.floor(x/side),j=Math.floor(y/side);
        return block(inset+j*width+i)[(y-j*side)*side+x-i*side];
    }
    return height;
}
const height=gridReader(data,offset);
const depth=gridReader(bathymetry.data,bathymetry.offset);
function bilinear(u,v,width,inset=0){
    const x=Math.floor(u),y=Math.min(inset?1198:2698,Math.floor(v)),t=u-x,b=x+1===width*side?0:x+1;
    const a=height(x,y,width,inset),c=height(x,y+1,width,inset);
    const top=a+t*(height(b,y,width,inset)-a);
    return top+(v-y)*(c+t*(height(b,y+1,width,inset)-c)-top);
}
function pole(north){
    const key=north?0:1;
    if(polar[key]===null){
        let sum=0;
        for(let i=0;i<5400;i++)sum+=height(i,north?0:2699,180,0);
        polar[key]=sum/5400;
    }
    return polar[key];
}
export function heightAt(lon,lat){
    if(!Number.isFinite(lon)||!Number.isFinite(lat)||Math.abs(lat)>90)return null;
    lon=longitude(lon);
    const u=(lon+180)*15-.5,v=(90-lat)*15-.5;
    const base=bilinear(u<0?u+5400:u,Math.min(2699,Math.max(0,v)),180);
    if(v<0||v>2699){
        const d=v<0?-v:v-2699;
        return d>=.5?pole(v<0):base+2*d*(pole(v<0)-base);
    }
    // Fade over the outer two coarse cells, independently of camera zoom.
    const t=Math.min(lon-4,32-lon,lat-52,72-lat)*60-.5;
    if(t<=0)return base;
    const fine=bilinear((lon-4)*60-.5,(72-lat)*60-.5,56,16200);
    const f=Math.min(1,t/8);
    return base+f*f*(3-2*f)*(fine-base);
}

// Positive depth (m) below MSL. The DTM is not a nautical chart. Zero
// codes have no submerged samples. The shoreline always comes from the
// vector atlas. Interpolate wet samples only and retain the distance to
// shore to avoid a stair-step where the DEM pixel straddles the bank.
const boxes=bathymetry.boxes;
function underSea(lon,lat,box,previous){
    const [west,south,rate,w,h,start]=box;
    const u=(lon-west)*rate-.5,v=(lat-south)*rate-.5;
    const edge=Math.min(u,v,w-1-u,h-1-v);
    if(!(edge>0))return previous;
    const x=Math.floor(u),y=Math.floor(v),t=u-x,b=v-y;
    const sample=(i,j)=>depth(i,j,w/side,start);
    const a=sample(x,y),c=sample(x+1,y),e=sample(x,y+1),f=sample(x+1,y+1);
    const sum=(1-b)*((1-t)*a+t*c)+b*((1-t)*e+t*f);
    const weight=(1-b)*((a?1-t:0)+(c?t:0))+b*((e?1-t:0)+(f?t:0));
    if(weight<=.005)return previous;
    const q=Math.min(1,edge/6,weight*3);
    const fade=q*q*(3-2*q);
    const value=sum*.1/weight;
    return {depth:previous?previous.depth+fade*(value-previous.depth):value,
        weight:previous?previous.weight+fade*(1-previous.weight):fade,rate};
}
export function chartDepth(lon,lat){
    if(lon<=10||lon>=30||lat<=54||lat>=66.5)return null;
    let v=underSea(lon,lat,boxes[0],null);
    for(let i=1;i<boxes.length;i++){
        const a=boxes[i];
        if(lon>=a[0]&&lon<=a[0]+.5&&lat>=a[1]&&lat<=a[1]+.3125)v=underSea(lon,lat,a,v);
    }
    return v;
}
export function oceanBed(lon,lat,bed,d,out){
    const f=d/600;
    // At a river mouth the relief cell often contains more land than
    // water. In a DEM gap extend the bank into a shallow channel using
    // a nominal 1:35 slope, capped at four metres. No chart flag for it.
    const inset=out.regional&&bed>=-1;
    const old=Math.max(.02,inset?Math.min(4,d/35):Math.max(1,-bed)*f*(2-f));
    const q=chartDepth(lon,lat);
    if(!q)return old;
    out.msl=q.rate;
    const near=Math.min(1,d/(q.rate===960?55:240));
    return Math.max(.02,old+q.weight*(q.depth*near*(2-near)-old));
}
