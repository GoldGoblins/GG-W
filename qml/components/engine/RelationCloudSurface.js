// Body-fixed terrain shared by flight, landing and the tangent mesh.
// The global elevations are averages. Sub-grid roughness is synthetic.
import {substrate} from './RelationCloudGeology.js';
import {locateWater,waterStage,lakeElevation} from './RelationCloudWaterways.js';
import {moon,mars} from './RelationCloudTopography.js';
import {heightAt} from './RelationCloudEarthHeights.js';

const grids=new Map([['månen',moon],['mars',mars]]);
const width=1080,height=540,decoded=new Map();
function relief(name){
    if(!grids.has(name))return null;
    if(!decoded.has(name)){
        const bytes=atob(grids.get(name));
        if(bytes.length!==width*height*2)throw Error('Invalid elevation grid');
        const z=new Int16Array(width*height);
        for(let i=0;i<z.length;i++)z[i]=bytes.charCodeAt(2*i)|(bytes.charCodeAt(2*i+1)<<8);
        decoded.set(name,z);
    }
    return decoded.get(name);
}
function sample(z,u,v){
    const x=(u-Math.floor(u))*width+width-.5,y=Math.max(0,Math.min(height-1,v*height-.5));
    const i=Math.floor(x),j=Math.floor(y),a=i%width,b=(i+1)%width;
    const top=j*width,bot=Math.min(j+1,height-1)*width;
    const l=z[top+a]+(z[top+b]-z[top+a])*(x-i);
    const r=z[bot+a]+(z[bot+b]-z[bot+a])*(x-i);
    return l+(r-l)*(y-j);
}
export function elevation(name,lon,lat){
    if(name==='jorden')return heightAt(lon,lat);
    const data=relief(name);
    return data?sample(data,.5+lon/360,.5-lat/180):null;
}
export const envelope=o=>o.type===1||o.type===4||o.type===3&&o.name!=='venus';
export function surfaceLabel(o){
    return o.type===1?'Fotosfär · modell':envelope(o)?'Molntoppar · modell':
        grids.has(o.name)?'Höjddata · modellerad närterräng':'Modellerad yta';
}
// Value noise in three spatial dimensions. No UV seam or pole singularity.
function hash(n){
    n=Math.imul(n^(n>>>16),0x7feb352d);
    n=Math.imul(n^(n>>>15),0x846ca68b);
    return ((n^(n>>>16))>>>0)/2147483648-1;
}
const mix=(a,b,x)=>a+(b-a)*x;
const ease=v=>v*v*(3-2*v);
function field(x,y,z,seed){
    const i=Math.floor(x),j=Math.floor(y),k=Math.floor(z);
    const h=seed+i+Math.imul(j,463)+Math.imul(k,103123);
    const a=ease(x-i),b=ease(y-j),c=ease(z-k);
    return mix(mix(mix(hash(h),hash(h+1),a),mix(hash(h+463),hash(h+464),a),b),
        mix(mix(hash(h+103123),hash(h+103124),a),mix(hash(h+103586),hash(h+103587),a),b),c);
}
// Body-fixed, nested bands in metres. Only evaluate scales the local
// mesh can resolve. The floor is a material modelling assumption, not a
// renderer pixel size. A change of viewing distance never reseeds a band.
export const grainScale=.5/4**10;
export function microRelief(x,y,z,seed,spacing=0,grain=.001){
    let h=0;
    for(let size=.5;size>=grainScale&&size>spacing*2;size*=.25){
        const gain=ease(Math.min(1,(size/spacing-2)*.5));
        seed=Math.imul(seed+31,1664525);
        const ratio=size/grain;
        const strength=.065+.135*Math.min(ratio,1/ratio);
        h+=strength*size*gain*field(x/size,y/size,z/size,seed);
    }
    return h;
}
// Resolve the same bed, bank and water surface for flight, picking and
// profiles. At low detail the ocean can be inferred from global relief.
// At the ground use actual coast and lake polygons even below sea level.
export function earthLevel(lon,lat,space,spacing=0,out={},base=elevation('jorden',lon,lat)){
    const wet=locateWater(lon,lat,out,base,spacing<600);
    let z=base;
    if(wet.key&&wet.bank<=0){
        const stage=waterStage(space,wet.key,lon,lat);
        z=wet.level-wet.depth;
        wet.depth=Math.max(0,wet.depth+stage);
        wet.level+=stage;
        if(!wet.depth)wet.key=0;
    }else if(wet.key>0){
        const edge=wet.level+Math.max(0,waterStage(space,wet.key))+.12*wet.bank;
        z=mix(edge,base,ease(Math.min(1,wet.bank/150)));
        wet.key=0;
    }else if(wet.shore>=0){
        const d=wet.distance,shore=wet.shore;
        const level=shore?lakeElevation(shore)+waterStage(space,shore):waterStage(space,-1,lon,lat);
        z=mix(level+.045*d,Math.max(level,base),ease(d/600));
    }
    wet.z=z;
    if(!wet.key){wet.level=z;wet.depth=0;}
    return wet;
}
export function terrain(o,space,urban=null){
    const wet={};
    const data=relief(o.name),water=o.name==='jorden',seed=Math.imul(o.index,2654435761);
    const shift=.5;
    const R=o.radius,scale=Math.min(1,R/1500000);
    // Arguments are the outward unit vector in the object's own frame.
    // Return signed relief in metres. Below sea level Earth has a water surface.
    return (x,y,z,info,spacing=0)=>{
        const u=Math.atan2(z,-x)/(2*Math.PI)+shift,v=.5-Math.asin(Math.max(-1,Math.min(1,y)))/Math.PI;
        let base=water?heightAt((u-.5)*360,90-v*180):data?sample(data,u,v):scale*(1900*field(17*x,17*y,17*z,seed)+
            580*field(89*x,89*y,89*z,seed)+240*field(x*359,y*359,z*359,seed));
        if(info){info.base=base;info.u=u;info.v=v;info.water=0;}
        if(water){
            // Preserve a separate signed depth for optics. A mountain lake
            // may sit well above the ocean. River banks join the coarse
            // relief over the last 150 m. Distances are cartographic.
            if(spacing<2400){
                const lon=(u-.5)*360,lat=90-v*180;
                earthLevel(lon,lat,space,spacing,wet,base);
                // The reach model can span a whole island. Refine the dry
                // footprint using local polygons, retaining the stage on the
                // actual channel. Never replace the watershed's flow or key.
                const area=urban&&spacing<110?urban.wet(lon,lat):-1;
                if(area===0&&wet.key){
                    wet.z=Math.max(wet.level+.28,base);
                    wet.key=0;
                }else if(area===1&&!wet.key&&Math.abs(base)<80){
                    wet.level=waterStage(space,-1,lon,lat);
                    wet.depth=Math.max(.02,wet.level-base);
                    wet.key=-1;
                }else if(area>0&&!wet.key){
                    // Mapped surface water without a hydraulic match. Retain
                    // the sampled ground elevation and identify the wet skin
                    // separately. Do not invent a channel, depth or discharge.
                    if(info){info.base=-.001;info.water='surface';info.material=null;}
                    return wet.z;
                }
                if(wet.key){
                    if(info){info.base=-wet.depth;info.water=wet.key;info.material=null;}
                    return wet.level;
                }
                base=wet.z;
                if(info)info.base=Math.max(.001,base);
            }else if(base<=0){if(info){info.material=null;info.water=-1;}return 0;}
        }
        let correction=0;
        // The global grid smooths the 82 km Tycho basin. Fit its inner
        // bowl to the LRO rim-to-floor relief, with a modelled central peak.
        if(o.name==='månen'&&y<-.63&&y>-.74&&x<-.65){
            const d=Math.hypot((u-.5+11.32/360)*2*.727,v-.5-43.37/180)*Math.PI*R;
            if(d<52000){
                const bowl=ease(Math.max(0,Math.min(1,(d-24500)/16500)));
                const peak=2000*Math.exp(-(d*d)/18000000);
                correction=(-4000+4700*bowl+peak-base)*ease(Math.min(1,(52000-d)/11000));
            }
        }
        const rough=water?Math.max(0,Math.min(1,base/1300)):1;
        const a=R/(1600*scale),b=R/(167*scale);
        const hills=scale*(113*field(x*a,y*a,z*a,seed)+17*field(x*b,y*b,z*b,seed));
        const fine=2.1*field(x*R/18,y*R/18,z*R/18,seed)+.27*field(x*R/2,y*R/2,z*R/2,seed);
        const mat=spacing<.25||info?substrate(o.name,u,v):null;
        if(info)info.material=mat;
        if(!mat)return base+correction+rough*(hills+fine);
        const dry=water?ease(Math.max(0,Math.min(1,base/.4))):1;
        return base+correction+rough*(hills+fine)+dry*mat.rough*microRelief(x*R,y*R,z*R,seed,spacing,mat.grain);
    };
}
