// Original GG archipelago. A single packed mesh, relief, contact shade and
// a one-channel light projection. All assets ship with the application.
export {spaceView} from './RelationCloudSpaceView.js';
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {radius,planetFrame} from './RelationCloudPlanet.js';
import {beacon,eaves,sloop,berth,islandHeight,pier,cottages,reefPoint,beaconPoint,reefs,outerIslands} from './RelationCloudSceneCamera.js';
import {stoneView} from './RelationCloudStoneView.js';
import {beachStep,side} from './RelationCloudSediment.js';
import {surfSize,coastalModes,deckFrame,mooredHull,wakeField,wakeSize,seaSpan,columnSize,columnLayers} from './RelationCloudSurf.js';
import {beachFire,lagoonLife} from './RelationCloudLagoon.js';
import {reefArrival} from './RelationCloudCoast.js';
import {islandMaterials} from './RelationCloudIslandMaterials.js';
import {community,fieldNoise,herbarium} from './RelationCloudFlora.js';
import {plantView} from './RelationCloudPlantView.js';
import {exposedSurface,rainShelter} from './RelationCloudInterception.js';
import {canopyField} from './RelationCloudIslandCanopy.js';
import {graniteMass} from './RelationCloudIslandGranite.js';

import {curvature} from './RelationCloudPlanetView.js';
const tau=2*Math.PI;
const v=(x,y,z)=>new T.Vector3(x,y,z);
const at=(p,a,r,h=0)=>v(p.x+r*Math.cos(a),p.y+h,p.z+r*Math.sin(a));

// Project height along the daylight key. The highest fragment on a ray
// wins. The two passes share vertex motion, including the foliage and sails.
const shadowSize=1536;
const projection=`
    uniform vec2 shadowSlope;
    // Concentrate the finite shadow map around the jetty and cottages.
    // The warp is fixed to the islands and shared by caster and receiver.
    vec2 projectLight(vec3 x){
        vec2 q=x.xz-x.y*shadowSlope;
        return .5+q/(54.+1.2*abs(q));
    }
`;
export const islandLight=projection+`
    uniform sampler2D canopy;
    uniform vec3 lamps[10];
    uniform vec4 flames[5];
    uniform vec3 beacons[2];
    uniform vec2 beamDir[2];
    uniform float flamePower[5];
    float sweep(vec2 q,int id){
        float c=dot(q,beamDir[id])*inversesqrt(max(.0001,dot(q,q)));
        return smoothstep(.96,.9996,abs(c));
    }
    vec3 lamplight(vec3 x){
        float evening=max(dusk(),night());
        if(x.y>4.)return vec3(0.);
        vec3 firelight=vec3(0.);
        for(int i=0;i<5;i++){
            vec3 delta=x-flames[i].xyz;
            float r2=dot(delta,delta);
            if(r2>7.)continue;
            firelight+=vec3(.69,.273,.041)*flamePower[i]*
                max(0.,1.-r2/7.)/(.33+r2);
        }
        if(evening<.025)return firelight;
        float power=0.;
        for(int i=0;i<10;i++){
            vec3 delta=x-lamps[i];
            float r2=dot(delta,delta);
            power+=max(0.,1.-r2*.25)/(.23+r2);
        }
        for(int i=0;i<2;i++){
            vec3 delta=x-beacons[i];
            float r2=dot(delta,delta);
            power+=1.75*sweep(delta.xz,i)*max(0.,1.-r2/252.)/(1.+.014*r2);
        }
        return firelight+vec3(.43,.205,.048)*evening*power;
    }
    float visibility(vec3 x,float bias){
        vec2 uv=projectLight(x);
        float fade=smoothstep(.467,.5,max(abs(uv.x-.5),abs(uv.y-.5)));
        // Compare heights before filtering. Blending heights would invent
        // a wall at both edges of every leaf, rope and fence post.
        vec2 q=uv*${shadowSize}.-.5,i=floor(q+.5);
        vec2 a=.5+q-i;
        vec2 left=.5*(1.-a)*(1.-a),right=.5*a*a;
        vec2 center=1.-left-right;
        vec3 wx=vec3(left.x,center.x,right.x),wz=vec3(left.y,center.y,right.y);
        float shade=0.;
        for(int j=0;j<3;j++)for(int k=0;k<3;k++){
            ivec2 ij=clamp(ivec2(i)+ivec2(j-1,k-1),ivec2(0),ivec2(${shadowSize-1}));
            float h=texelFetch(canopy,ij,0).r*16.-2.;
            shade+=wx[j]*wz[k]*smoothstep(bias,bias+.098,h-x.y);
        }
        return 1.-(1.-fade)*shade;
    }
    uniform sampler2D basalt;
    uniform sampler2D heartwood;
    // Project the same chipped, pitted stone onto cliffs and loose boulders.
    vec4 outcrop(vec3 point,vec3 n){
        vec3 w=n*n; w*=w; w/=max(.001,w.x+w.y+w.z);
        vec3 a=texture2D(basalt,point.zy).rgb-vec3(.5,.5,0.);
        vec3 b=texture2D(basalt,point.xz).rgb-vec3(.5,.5,0.);
        vec3 c=texture2D(basalt,point.xy).rgb-vec3(.5,.5,0.);
        vec3 bump=vec3(0.,a.g,a.r)*w.x+vec3(b.r,0.,b.g)*w.y+vec3(c.r,c.g,0.)*w.z;
        return vec4(bump,dot(w,vec3(a.b,b.b,c.b)));
    }
`;

// Bake local sky occlusion into the existing colours. A column is a
// bit field of 32 heights at 25 cm intervals. Only static geometry
// contributes, so the moving shadow pass remains free to follow the sun.
function shelter(points,colors,count,kinds,sea){
    const side=672,columns=new Uint32Array(side*side);
    const moving=m=>m>=kinds.FLOAT||m===kinds.HULL||m===kinds.RIG||m===kinds.SAIL;
    for(let i=0;i<count;i++){
        const m=colors[4*i+3];
        if(moving(m)||m===kinds.GRASS||m===kinds.PETAL)continue;
        const h=Math.floor(points[3*i+1]/125-sea*4);
        if(h<0||h>=32)continue;
        const x=Math.floor(points[3*i]/100)+side/2,z=Math.floor(points[3*i+2]/100)+side/2;
        if(x>=0&&z>=0&&x<side&&z<side)columns[z*side+x]|=1<<h;
    }
    const offsets=[-1,1,-side,side,-side-1,side-1,-side+1,side+1];
    for(let i=0;i<count;i++){
        const m=colors[4*i+3];
        if(moving(m)||m===kinds.LAMP||m===kinds.OPTIC||m===kinds.COAL)continue;
        const height=points[3*i+1]/125-sea*4;
        if(height<0||height>=30)continue;
        const h=Math.floor(height),f=height-h;
        const x=Math.floor(points[3*i]/100)+side/2,z=Math.floor(points[3*i+2]/100)+side/2;
        if(x<3||z<3||x>=side-3||z>=side-3)continue;
        const k=z*side+x;
        let close=0,far=0;
        for(let j=0;j<8;j++){
            const a=columns[k+offsets[j]]>>>h,b=columns[k+3*offsets[j]]>>>h;
            close+=(a&6?1-f:0)+(a&12?f:0);
            if(b&120)far++;
        }
        const exposure=1.-(.026*close+.013*far)*(m===kinds.LEAF?.75:1.);
        colors[4*i]*=exposure;
        colors[4*i+1]*=exposure;
        colors[4*i+2]*=.21+.79*exposure;
    }
    // Reuse the same 20 × 20 × 25 cm bins for the chase-camera boom.
    // Probe a narrow capsule so the near plane stays clear of palm fronds.
    return function blocked(x,y,z){
        const i=Math.floor(x*5)+side/2,j=Math.floor(z*5)+side/2,h=Math.floor((y-sea)*4);
        if(h<0||h>=32||i<1||j<1||i>=side-1||j>=side-1)return false;
        const k=i+j*side;
        const near=columns[k]|columns[k-1]|columns[k+1]|columns[k+side]|columns[k-side];
        return !!((near>>>Math.max(0,h-1))&(h?7:3));
    };
}

const reliefSize=768;
// The packed bed covers [-72,72) on each axis. A single keel sample
// beyond an edge used to wrap rows or return NaN, hiding hull and rider.
// Three metres is the solver's open-water limit outside the lagoon.
export function reliefDepth(bed,sea,x,z){
    const u=Math.floor((x+72)*reliefSize/144),v=Math.floor((z+72)*reliefSize/144);
    if(u<0||v<0||u>=reliefSize||v>=reliefSize)return 3;
    const i=2*(u+v*reliefSize);
    return sea+4-(256*bed[i]+bed[i+1])/4096;
}
function relief(g){
    const size=reliefSize,bytes=new Uint8Array(size*size*2);
    // Outside the central coast and all offshore falloffs the bed is
    // exactly three metres below sea level. Skip the empty ocean in runs.
    const bottom=Math.min(65535,Math.max(0,Math.round((g[17]+1)*4096)));
    const bounds=[[0,0,34,34],...outerIslands.map(([x,z,r,s])=>[x,z,1.55*r,1.55*s])];
    const mask=new Uint8Array(size);
    for(let j=0,k=0;j<size;j++){
        const z=((j+.5)/size-.5)*144;
        mask.fill(0);
        for(const [x,cz,r,s] of bounds)if(Math.abs(z-cz)<=s)
            mask.fill(1,Math.max(0,Math.floor((x-r+72)*size/144)),Math.ceil((x+r+72)*size/144));
        for(let i=0;i<size;i++){
            let q=bottom;
            if(mask[i]){
                const h=islandHeight(g,((i+.5)/size-.5)*144,z);
                q=Math.min(65535,Math.max(0,Math.round((h+4)*4096)));
            }
            bytes[k++]=q>>8;bytes[k++]=q&255;
        }
    }
    return bytes;
}
function reliefMap(bytes){
    const map=new T.DataTexture(bytes,reliefSize,reliefSize,T.RGFormat);
    map.magFilter=map.minFilter=T.LinearFilter;
    map.needsUpdate=true;
    return map;
}

// One set of vertex buffers and a single index. Sort triangles into coastal
// tiles once. The caster needs all tiles, while each eye can cull its own
// ranges, including the mirror's vertically flipped bounds.
function coastalTiles(geo,shader,scene,mirror,sea,kinds){
    const p=geo.attributes.position.array,m=geo.attributes.pigment.array;
    const order=geo.index.array;
    const tiles=Array.from({length:198},()=>({length:0,box:new T.Box3()}));
    const tileOf=new Uint8Array(order.length/3);
    for(let i=0;i<order.length;i+=3){
        const k=order[i],kind=m[4*k+3];
        const moving=kind>=kinds.FLOAT||kind===kinds.HULL||kind===kinds.RIG||kind===kinds.SAIL;
        const x=Math.floor(p[k*3]/5000)+7,z=Math.floor(p[k*3+2]/5000)+7;
        const vessel=kind===kinds.HULL||kind===kinds.RIG||kind===kinds.SAIL;
        const id=vessel?197:moving?196:x+14*z;
        const tile=tiles[id];
        tileOf[i/3]=id;
        tile.length+=3;
        if(!moving){
            // Bound packed coordinates directly, scaling each box only once.
            const {min,max}=tile.box;
            for(let f=i;f<i+3;f++){
                const j=3*order[f],x=p[j],y=p[j+1],z=p[j+2];
                if(x<min.x)min.x=x;if(x>max.x)max.x=x;
                if(y<min.y)min.y=y;if(y>max.y)max.y=y;
                if(z<min.z)min.z=z;if(z>max.z)max.z=z;
            }
        }
    }
    let offset=0;
    for(const tile of tiles){
        tile.next=offset;
        if(!tile.length)continue;
        const part=new T.BufferGeometry();
        part.setIndex(geo.index);
        for(const [name,buffer] of Object.entries(geo.attributes))part.setAttribute(name,buffer);
        part.setDrawRange(offset,tile.length);
        offset+=tile.length;
        const normal=new T.Mesh(part,shader),reflection=new T.Mesh(part,shader);
        if(tile.box.isEmpty()){
            // Birds may travel far outside the original rest pose.
            normal.frustumCulled=reflection.frustumCulled=false;
            part.boundingSphere=new T.Sphere(v(0,0,0),64);
        }else{
            tile.box.min.multiplyScalar(.002);tile.box.max.multiplyScalar(.002);
            normal.boundingSphere=tile.box.expandByScalar(.98).getBoundingSphere(new T.Sphere());
            reflection.boundingSphere=normal.boundingSphere.clone();
            reflection.boundingSphere.center.y=2*sea-normal.boundingSphere.center.y;
        }
        if(tile===tiles[197])scene.userData.sloop=normal;
        scene.add(normal);mirror.add(reflection);
    }
    const sorted=new Uint32Array(order.length);
    for(let i=0;i<order.length;i+=3){
        const tile=tiles[tileOf[i/3]],j=tile.next;
        sorted[j]=order[i];sorted[j+1]=order[i+1];sorted[j+2]=order[i+2];
        tile.next+=3;
    }
    geo.index.array=sorted;
    // All tiles, their reflections and the shadow caster share these
    // immutable attributes in ONE WebGL context. Only GPU copies are needed
    // after upload. The program and clock regenerate them on a new context.
    for(const attribute of [geo.index,...Object.values(geo.attributes)])
        attribute.onUpload(function(){this.array=null;});
    return order.length-tiles[196].length-tiles[197].length;
}

// Solve the fixed shallow-water response while the display worker builds
// occlusion and uploads materials. Keep the bed until success so a host
// without nested workers can perform the identical solve locally.
function solveCoast(depth){
    if(typeof Worker==='undefined')return coastalModes(depth);
    return new Promise((resolve,reject)=>{
        const job=new Worker(new URL('./RelationCloudSurfWorker.js',import.meta.url),{type:'module'});
        const timer=setTimeout(()=>{job.terminate();reject();},6000);
        const stop=()=>{clearTimeout(timer);job.terminate();};
        job.onmessage=({data})=>{
            stop();
            if(data instanceof Uint8ClampedArray&&data.length===4*depth.length)resolve(data);
            else reject();
        };
        job.onerror=job.onmessageerror=event=>{event.preventDefault();stop();reject();};
        job.postMessage(depth);
    }).catch(()=>coastalModes(depth));
}

export function createIsland(scene,program,uniforms,optics,mirror,coast,prepare,fields){
    const kinds={WOOD:0,LEAF:1,ROCK:2,STRAW:3,LAMP:4,HULL:5,CLOTH:6,BARK:7,
        BOARD:8,WICKER:9,ROPE:10,SAIL:11,RIG:12,PETAL:13,GRASS:14,BRASS:15,COAL:16,
        MASONRY:17,OPTIC:18,FLOAT:19,GULL:24};
    const {cast,shader}=islandShaders(uniforms,kinds,optics);
    const g=coast??program.subarray(16,48),sea=g[17];
    uniforms.shoreHeight=(x,z)=>islandHeight(g,x,z)-sea;
    // The survey view takes the actual scatter and tilt from these placements.
    // Floats per record: kind, XYZ at mean sea level, XYZ of crown or radii, size.
    const scenery=[];
    // These passes share the uniform objects. Queue their programs while
    // building the coast. The fish query the bed only at simulation time.
    beachFire(scene,mirror,uniforms);
    const shoal=lagoonLife(scene,mirror,uniforms,bottom);
    const bake=islandMaterials(uniforms,material=>prepare?.(shader,cast,material));
    // A view change can carry the two immutable packed fields. Check all
    // coast inputs, including the learned reef offsets, before using either.
    const reuse=fields?.ground?.length===g.length&&g.every((x,i)=>x===fields.ground[i])
        &&fields.bed instanceof Uint8Array&&fields.bed.length===2*reliefSize*reliefSize
        &&fields.modes instanceof Uint8ClampedArray&&fields.modes.length===4*surfSize*surfSize;
    const original=reuse?fields.bed:relief(g);
    let bed=original;
    uniforms.heights={value:reliefMap(bed)};
    uniforms.worksite={value:0};
    const signedDepth=(x,z)=>reliefDepth(bed,sea,x,z);
    function bottom(x,z){
        return Math.max(0,Math.min(3,signedDepth(x,z)));
    }
    // Two resolutions of the same seabed. Fixed scenery restricts the
    // faces on both grids before either of the water solvers is started.
    function bathymetry(n){
        const depth=new Float32Array(n*n),h=seaSpan/n;
        for(let i=0;i<depth.length;i++)
            depth[i]=bottom((i%n+.5)*h-seaSpan/2,(Math.floor(i/n)+.5)*h-seaSpan/2);
        return depth;
    }
    const depth=bathymetry(surfSize),liveDepth=bathymetry(wakeSize);
    function obstruct(x,z,y){
        const i=(x+seaSpan/2),j=(z+seaSpan/2);
        if(i<0||j<0||i>=seaSpan||j>=seaSpan)return;
        const a=Math.floor(i*2)+surfSize*Math.floor(j*2);
        const b=Math.floor(i*3)+wakeSize*Math.floor(j*3);
        depth[a]=Math.min(depth[a],y);
        liveDepth[b]=Math.min(liveDepth[b],y);
    }
    let seed=(g[31]*100000|0)^7243;
    const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
    const land=(x,z)=>v(x,islandHeight(g,x,z),z);
    // Sample the very same two triangles as the visible ground. The mesh
    // corners lie halfway between texel centres in the packed relief.
    function floorAt(x,z){
        const u=(x+72)*16/3,w=(z+72)*16/3;
        const i=Math.floor(u),j=Math.floor(w),a=u-i,b=w-j;
        const height=k=>bed[k]*256+bed[k+1];
        const corner=(x,z)=>{
            const k=((z-1)*768+x-1)*2;
            return (height(k)+height(k+2)+height(k+1536)+height(k+1538))/16384-4;
        };
        const left=corner(i,j+1),right=corner(i+1,j);
        return a+b<=1?corner(i,j)*(1-a-b)+right*a+left*b:
            corner(i+1,j+1)*(a+b-1)+right*(1-b)+left*(1-a);
    }
    // A compact contact field contains only shade directly under objects.
    // The projected shadow map handles every directional shadow, including
    // palms, so the midday shadow does not linger when the sun moves.
    const edgeSize=1536;
    let contact=new Uint8Array(edgeSize*edgeSize);
    const coord=x=>edgeSize*(.5+x/(54+1.2*Math.abs(x)))-.5;
    const metres=Float32Array.from({length:edgeSize},(_,i)=>{
        const u=(i+.5)/edgeSize-.5;
        return 54*u/(1-1.2*Math.abs(u));
    });
    function shadow(p,rx,rz=rx,alpha=.84){
        const a=Math.max(0,Math.floor(coord(p.x-rx))),b=Math.min(edgeSize-1,Math.ceil(coord(p.x+rx)));
        const c=Math.max(0,Math.floor(coord(p.z-rz))),d=Math.min(edgeSize-1,Math.ceil(coord(p.z+rz)));
        for(let j=c;j<=d;j++)for(let i=a;i<=b;i++){
            const r=((metres[i]-p.x)/rx)**2+((metres[j]-p.z)/rz)**2;
            const falloff=Math.max(0,1-r);
            const k=j*edgeSize+i;
            contact[k]=Math.max(contact[k],Math.round(255*alpha*falloff*falloff*(1+2*r)));
        }
    }

    // All scenery shares an indexed, packed mesh. Local coordinates stay
    // attached to the surface during wind and boat motion. Supply a smooth
    // normal for curved surfaces and use the face normal for flat faces.
    const up=v(0,1,0),east=v(1,0,0);
    // Size the first allocation for the current coast, wildlife and foliage.
    // Retain growth for other seeds without repeated doubling on every load.
    const capacity=g.length===42?1196032:1015808;
    let points=new Int16Array(capacity*3),colors=new Uint8ClampedArray(capacity*4);
    let shading=new Int8Array(capacity*3),coords=new Uint16Array(capacity*2);
    let indices=new Uint32Array(g.length===42?4210688:3538944);
    let material=kinds.WOOD,size=0,elements=0;
    function grow(a){
        const b=new a.constructor(a.length+Math.ceil(a.length/4));
        b.set(a);
        return b;
    }
    function vertex(a,rgb,f=1,s=0,t=0,n=null){
        if(size*3===points.length){
            points=grow(points);colors=grow(colors);shading=grow(shading);coords=grow(coords);
        }
        const i=size++;
        points[i*3]=Math.round(a.x*500);points[i*3+1]=Math.round(a.y*500);points[i*3+2]=Math.round(a.z*500);
        colors[i*4]=(rgb>>16)*f;colors[i*4+1]=((rgb>>8)&255)*f;colors[i*4+2]=(rgb&255)*f;
        colors[i*4+3]=material;
        coords[i*2]=Math.round(s*65535);coords[i*2+1]=Math.round(t*65535);
        if(n){
            shading[i*3]=Math.round(127*n.x);shading[i*3+1]=Math.round(127*n.y);
            shading[i*3+2]=Math.round(127*n.z);
        }
        return i;
    }
    function face(a,b,c){
        if(elements+3>indices.length)indices=grow(indices);
        indices[elements++]=a;indices[elements++]=b;indices[elements++]=c;
    }
    function tri(a,b,c,rgb,f=1){
        face(vertex(a,rgb,f,.5,0),vertex(b,rgb,f,0,1),vertex(c,rgb,f,1,1));
    }
    function quad(a,b,c,d,rgb,f=1){
        const i=vertex(a,rgb,f);
        vertex(b,rgb,f,1);vertex(c,rgb,f,1,1);vertex(d,rgb,f,0,1);
        face(i,i+1,i+2);face(i,i+2,i+3);
    }
    // Shared vertices plus central differences for curved normals. Closed
    // loops duplicate the seam so u runs from zero to one without a jump.
    function surface(cols,rows,point,rgb,closed=false){
        const w=cols+1,rowsOfPoints=[];
        for(let j=0;j<=rows;j++)for(let i=0;i<w;i++)
            rowsOfPoints.push(point(i/cols,j/rows,i,j));
        const du=v(0,0,0),dv=v(0,0,0);
        for(let j=0;j<=rows;j++)for(let i=0;i<w;i++){
            const k=j*w+i;
            const prev=i?k-1:closed?k+cols-1:k,next=i<cols?k+1:closed?k-cols+1:k;
            du.subVectors(rowsOfPoints[next],rowsOfPoints[prev]);
            dv.subVectors(rowsOfPoints[j<rows?k+w:k],rowsOfPoints[j?k-w:k]);
            const idx=vertex(rowsOfPoints[k],rgb,1,i/cols,j/rows,du.cross(dv).normalize());
            if(i&&j){
                face(idx-w-1,idx-w,idx);face(idx-w-1,idx,idx-1);
            }
        }
    }
    function log(a,b,r,color,r2=r,sides=10){
        const y=b.clone().sub(a).normalize();
        const u=y.clone().cross(Math.abs(y.y)>.9?east:up).normalize(),w=y.clone().cross(u);
        const cap=vertex(b,color,1,.5,.5,y);
        for(let i=0;i<=sides;i++){
            const t=i*tau/sides;
            const n=u.clone().multiplyScalar(Math.cos(t)).addScaledVector(w,Math.sin(t));
            const j=vertex(a.clone().addScaledVector(n,r),color,1,i/sides,0,n);
            vertex(b.clone().addScaledVector(n,r2),color,1,i/sides,1,n);
            if(i){
                face(j-2,j,j+1);face(j-2,j+1,j-1);
            }
        }
        // Split the end face from the cylindrical side so sunlight and
        // timber grain no longer rotate across the top of each post.
        const rim=size;
        for(let i=0;i<sides;i++){
            const t=i*tau/sides,c=Math.cos(t),s=Math.sin(t);
            const end=b.clone().addScaledVector(u,c*r2).addScaledVector(w,s*r2);
            vertex(end,color,1,.5+.5*c,.5+.5*s,y);
            face(cap,rim+i,rim+(i+1)%sides);
        }
    }
    function oval(p,rx,ry,rz,color,segments=12,rings=8){
        surface(segments,rings,(s,t)=>{
            const a=tau*s,b=(t-.5)*Math.PI,r=Math.cos(b);
            return v(p.x+rx*r*Math.cos(a),p.y+ry*Math.sin(b),p.z+rz*r*Math.sin(a));
        },color,true);
    }
    function boulder(p,r,ry,color){
        const twist=random()*tau,stretch=.65+.4*random();
        if(r>.28)scenery.push(2,p.x,p.y-sea,p.z,r,ry,r*stretch,twist);
        // Granite domes split along steep joints. Pinch the entire profile
        // of a joint so it changes the silhouette as well as the shading.
        // Tiny pebbles need a continuous outline but no deep fluting.
        // Reserve the dense cross sections for the rocks at eye height.
        const count=r>.67?34:r>.32?24:r>.16?18:r>.09?12:8;
        const joint=3+Math.floor(twist*.47),lean=.23*Math.cos(3*twist);
        surface(count,count/2,(s,t)=>{
            const a=s*tau,b=(t-.5)*Math.PI,h=Math.sin(b);
            const theta=a+twist+.23*h+.045*Math.sin(7*a+3*h);
            const seam=Math.abs(Math.sin(joint*theta));
            const section=Math.pow(Math.max(0,Math.cos(b)),.68+.13*Math.cos(twist));
            const ridges=.074*Math.cos(3*a+twist)+.091*Math.sin(2*a-1.6*h)
                -.235*Math.exp(-seam*seam*14)*(.65+.35*Math.cos(a+twist+h));
            const radial=section*(1+ridges+.026*Math.sin(9*a+twist+h*2));
            const ledge=.94+.13*Math.sin(twist-h*2.7)-.14*h;
            const x=(Math.cos(a)*radial*ledge+lean*h)*r;
            const z=(Math.sin(a)*radial*ledge+.21*h)*r*stretch;
            const crown=h*(1.17-.17*h*h)+radial*(.27*Math.sin(a+twist)+.7*ridges);
            return v(p.x+x*Math.cos(twist)-z*Math.sin(twist),
                     p.y+ry*crown,p.z+x*Math.sin(twist)+z*Math.cos(twist));
        },color,true);
    }
    function palm(x,z,h,lean,angle,reef=false){
        const p=land(x,z);
        p.y=floorAt(x,z);
        // Mature palms have longer, thinner stems. Keep the root and the
        // original scatter sequence fixed as crown detail changes.
        const vigour=.5+.5*Math.sin(13.71*x-9.14*z),size=h;
        h*=1.04+.61*vigour;
        lean*=.82+.8*(1-vigour);
        const trunk=t=>at(p,angle+.16*Math.sin(3*t+x),lean*t*(1.78-.78*t),h*t-.09);
        const crown=trunk(1);
        scenery.push(1,x,p.y-sea,z,crown.x,crown.y-sea,crown.z,size);
        shadow(p,.48);
        material=kinds.BARK;
        surface(reef===2?12:26,reef===2?26:64,(s,t)=>{
            const buttress=.039+.013*Math.sin(7*tau*s+6*t);
            const r=size*(.043-.016*t+buttress*Math.exp(-t*25)+.009*Math.pow(t,9));
            const bark=1+.026*Math.sin(6*tau*s+3*t)+.031*Math.cos(t*18*tau+.61*Math.sin(s*tau*3));
            return at(trunk(t),tau*s,r*bark,.006*Math.sin(3*tau*s));
        },vigour>.65?0xcfb695:0xc69467,true);
        if(!reef)for(let i=0;i<13;i++){
            const a=i*2.4+angle,reach=size*(.079+.029*Math.cos(i*13.9+x));
            const start=trunk(.041+.009*Math.sin(i));
            const end=at(p,a,reach);
            end.y=floorAt(end.x,end.z)-.045;
            // Continuous taper from a flared foot into the soil. Place the
            // ridges on a curved tube, avoiding separate, open cylinders.
            const reachAxis=v(-Math.sin(a),0,Math.cos(a));
            const lift=.021+.012*Math.sin(7.31*i);
            surface(9,8,(u,t)=>{
                const root=start.clone().lerp(end,t);
                const bulge=Math.sin(Math.PI*t);
                root.y+=bulge*lift;
                root.addScaledVector(reachAxis,.032*bulge*Math.sin(2.7*t+i));
                const r=(.044*(1-t)**1.35+.005)*(1+.083*Math.sin(3*tau*u+4*t));
                root.addScaledVector(reachAxis,r*Math.sin(u*tau));
                root.y+=r*1.23*Math.cos(u*tau);
                return root;
            },i%3?0x956b4c:0x80634c,true);
        }
        // Coconut fronds: arched rachis and two rows of independently
        // tapered pinnae. The gaps and folds survive a view from below.
        material=kinds.LEAF;
        for(let j=0;j<14;j++){
            const age=1-j/13,t=angle+j*2.4+.22*Math.sin(z+j);
            const r=size*(.56+.12*random()-.009*j)*(.98+.23*vigour);
            const lift=.12+.59*(1-age),fall=.84*age+.06+.12*Math.sin(3.1*x+j*1.72);
            const curl=(random()-.5)*.49;
            const blade=u=>{
                const sail=at(crown,t+curl*u,u*r*(.61+.39*Math.sqrt(age)),
                    r*(lift*Math.sin(Math.PI*u*.68)-fall*u*u));
                sail.x+=r*.155*u*u;
                return sail;
            };
            const color=j<2&&Math.sin(x+z+j)>.12?0x826035:
                [0x619137,0x4a872b,0x8cad2e,0x36702a,0x558d24,0x9ebd3d,0x3b822f][j%7];
            const count=reef===2?11:reef?17:x>-5&&z>-11?24:16;
            for(let k=0;k<count;k++){
                const s=k/count,a=blade(s);
                const width=r*.241*Math.sin(Math.PI*(s+.022))**.61;
                if(k%2===0){
                    const e=Math.min(1,(k+2)/count),b=blade(e);
                    const spine=at(a,t+1.57,.012*r*(1-s),-.009);
                    quad(a,b,at(b,t+1.57,.012*r*(1-e),-.009),spine,0xb5be53,.78);
                }
                if(k<2)continue;
                for(const side of [-1,1]){
                    const along=.078+.07*s+.022*random();
                    const span=width*(.84+.28*random()),drop=span*(.54+.51*random());
                    const sideAngle=t+curl*s+side*1.57;
                    const f=.76+side*.061+random()*.23+.18*s+.13*(1-age);
                    // The pinnae nearest the bathing beach split into finer
                    // leaflets. Vary pitch, separation and the droop at the tip.
                    const blades=reef===2?1:2,step=1/(count*blades);
                    for(let i=0;i<blades;i++){
                        const u=s+i*step,roll=Math.sin(k*57+side*13+i*3+j);
                        const length=span*(1+.148*roll);
                        const n=v(.37*Math.cos(sideAngle),.85+.22*roll,.37*Math.sin(sideAngle)).normalize();
                        const base=blade(u+step*.89);
                        const mid=at(blade(u+along*.53),sideAngle,length*.72,-drop*.42);
                        const fold=at(blade(u+along*.53+.78*step),sideAngle,length*.73,-drop*.41);
                        const tip=at(blade(Math.min(1.09,u+along+.014*roll)),sideAngle,length,-drop*(1.11+.18*roll));
                        const k0=vertex(i?blade(u):a,color,f*.74,0,0,n);
                        vertex(base,color,f*.8,1,0,n);
                        n.y=.48+.20*roll;n.normalize();
                        vertex(fold,color,f*1.08,1,.65,n);
                        vertex(mid,color,f*.93,0,.65,n);
                        n.y=.16;n.normalize();
                        vertex(tip,color,f+.14,.5,1,n);
                        face(k0,k0+1,k0+2);face(k0,k0+2,k0+3);face(k0+3,k0+2,k0+4);
                    }
                }
            }
        }
        material=kinds.WOOD;
        for(let j=0;j<4;j++)oval(at(crown,j*1.57,.14,-.12),.116,.153,.116,j%2?0x9b7428:0xb29641);
    }
    function outcrop(x,z,r){
        const p=land(x,z);
        material=kinds.ROCK;
        const mass=r>.54&&Math.max(Math.abs(x),Math.abs(z))<32?[]:null;
        for(let j=0;j<8;j++){
            const a=at(p,j*2.4,r*random()),s=r*(.19+.44*random());
            a.y=floorAt(a.x,a.z)+s*.15;
            const ry=s*(.47+random()*.88);
            if(mass)mass.push({p:a,r:s,ry,angle:tau*random(),stretch:.65+.4*random()});
            else boulder(a,s,ry,j%2?0xd4ac89:0xb7957d);
            shadow(a,s*1.48,s*1.39,.94);
        }
        if(mass)graniteMass(mass,vertex,face);
        for(let j=0;j<12;j++){
            const a=at(p,j*2.4,r*(.72+random()*.94)),s=(.045+.085*random())*Math.min(1.7,r);
            const h=islandHeight(g,a.x,a.z);
            if(h<sea-.11)continue;
            a.y=floorAt(a.x,a.z)-.12*s;
            boulder(a,s,s*.66,0xbcaa95);shadow(a,1.47*s+.024,1.38*s+.024,.93);
        }
        material=kinds.WOOD;
    }
    for(const row of [[2.56,3.8,3.13,1.28,3.75],[3.85,1.9,3.95,.87,3.87],
        [2.78,-2.1,3.2,1.15,3.1],[1.83,-7.2,3.64,1.41,3.68],[-.66,-10,2.97,1.38,3.5],
        [-13,-9.6,3.3,1.26,.68],[-13.84,-11,2.95,.9,2.7],[-11.47,-10,2.43,.93,.25],
        [-7.05,-18.54,2.95,.99,.3],[-9,-19.05,3.48,1.25,2.8],[-4.5,-19.6,2.76,.94,.18],
        [-25,-.6,3.4,1.56,1.28],[-22.3,-1.23,2.76,.88,2.],
        [-16,11,3.11,1.2,.61],[-13,11.4,3.62,1.38,4.59],[-11.6,12.3,3.26,1.31,5.7],
        [1.32,10,3.83,1.74,2.7],[.52,12,3.35,1.24,2.31],[5.3,8.52,4.05,1.65,5.4],
        [18,-10,3.9,1.68,5.8],[20,5,4.1,1.1,.6],[10,14,3.4,1.43,1.36]])palm(...row);
    for(const row of [[1.75,3.5,.58],[2.5,-1.36,.72],[-1.4,-9.6,.93],[-3.4,-12,1.6],
        [-12.2,-8.7,.81],[-15,-10,1.21],[-10,9,.95],[-21,.01,2.1],[-1.25,11,.95],
        [-1.4,-21,1.76],[-9,-20,1.85],[5.3,-10.9,1.71],[6.8,-11.3,2.96],[17,9,2.7]])outcrop(...row);
    // Broad leaves curve away from the node and fold down either side.
    // The stalks and flower heads break up the tree line at walking height.
    function rosette(p,r,count,bloom){
        p.y=floorAt(p.x,p.z)-.025;
        for(let j=0;j<count;j++){
            const a=j*2.4+p.x,s=r*(.43+.64*random());
            const grow=.24+.84*random(),spread=s*(1.18-.55*grow);
            const twist=random()-.5;
            // Each blade has a short petiole, a flexible midrib and two
            // unequal margins. Older, lower leaves sag and turn amber.
            const arch=.19+.13*grow+.07*Math.sin(a*9);
            const center=t=>at(p,a+.27*twist*t,spread*t*(.63+.37*t),
                s*(grow*t+arch*Math.sin(t*2.87)-(.19-.11*grow)*t*t*t));
            const width=.135+.042*Math.sin(a*11.7);
            const rgb=grow<.39?0x798442:
                [0x47702e,0x769636,0x4f8231,0x688330,0x356538][j%5];
            material=kinds.LEAF;
            surface(s>.61?8:6,s>.61?18:13,(u,t)=>{
                const side=u*2-1;
                const z=Math.max(0,(t-.09)/.91);
                const margin=1+side*(.053*Math.sin(t*26+a)+.046*Math.cos(t*13-a))+.018*Math.sin(t*57+a);
                const span=s*(.006*(1-t)+width*Math.pow(Math.sin(Math.PI*z),.71)*(.82+.42*z)*margin);
                const roll=side*(twist*(t*2-.45)+.11*Math.sin(t*12+a));
                const fold=.38*Math.abs(side)-.21*side*side+.18*Math.sin(t*18+a)*side*side;
                return at(center(t),a+1.57+twist*t*.27,side*span,-span*(fold+roll));
            },rgb);
            if(!bloom||j%5!==0)continue;
            const blossom=at(center(.61),a,.04,.12*s);
            const scale=.64+.18*Math.sin(91*p.x+32*p.z+1.79*j)+.22*Math.min(1.,s);
            const tilt=.49*Math.sin(a+1.33*p.z),roll=.47*Math.cos(a-2.61*p.x);
            material=kinds.PETAL;
            for(let l=0;l<5;l++){
                const angle=l*tau/5+a+.091*Math.sin(6.7*l+p.x);
                surface(16,12,(u,t)=>{
                    const rim=t*t*t*(.11*Math.sin(21*u+l)+.076*Math.cos(8*u-2*l));
                    const mid=at(blossom,angle,.135*(t+rim),.067*Math.sin(t*2.29));
                    const span=.096*Math.pow(Math.sin(Math.PI*t*.92),.69)*(1+.052*Math.sin(11*t+l));
                    const flounce=.007*Math.sin(15*u+1.9*l)*t*t+.003*Math.cos(24*u+l*2)*t
                        +.038*(u-.5)**2*t-.012*Math.sin(Math.PI*t)*Math.cos(6*u+l);
                    const q=at(mid,angle+1.57,(2*u-1)*span,flounce+.017*(u-.5)*t);
                    q.y+=tilt*(q.x-blossom.x)-roll*(q.z-blossom.z);
                    return q.sub(blossom).multiplyScalar(scale).add(blossom);
                },l%2?0xff5947:0xff3852);
            }
            const tip=v(blossom.x-.096*tilt*scale,blossom.y+.114*scale,blossom.z+.096*roll*scale);
            log(blossom,tip,.008,0xffd433,.005,5);
            for(let f=0;f<9;f++){
                const base=at(tip,a,0,-.029+.003*f);
                const end=at(base,2.4*f,.012+.003*(f%3),.015);
                log(base,end,.0019,0xffb32c,.0016,4);
                oval(end,.0045,.005,.0045,0xffdf52,5,3);
            }
            oval(tip,.008,.009,.008,0xffad33,7,5);
        }
        shadow(p,.83*r,.79*r,.85);
    }
    function nearHut(p){
        return cottages.some(([x,z,r])=>Math.hypot(p.x-x,p.z-z)<r*1.6);
    }
    for(let i=0;i<850;i++){
        const p=land(random()*54-28,random()*48-30);
        if(p.y<sea+.65||nearHut(p))continue;
        const s=.45+random()*1.08;
        rosette(p,s,9,false);
    }
    const canopy=canopyField();
    // Branching beach shrubs fill the space between ground cover and
    // palm crowns. Each tip carries a spray of folded, waxy leaves.
    function thicket(p,r){
        p.y=floorAt(p.x,p.z)-.04;
        const phase=p.x*3.47-p.z*1.93;
        const joint=at(p,phase,.08*r,.41*r);
        material=kinds.WOOD;
        log(p,joint,.049*r,0x775436,.027*r,6);
        for(let b=0;b<6;b++){
            const angle=phase+b*2.4;
            const stem=at(joint,angle,(.56-.075*b)*r,(.24+.104*b)*r);
            material=kinds.WOOD;
            log(joint,stem,.024*r,0x816340,.009*r,5);
            for(let i=0;i<5;i++){
                const turn=angle+i*2.4;
                const end=at(stem,turn,r*(.24-.036*i),r*(.11+.056*i));
                canopy.spray(end,.245*r);
                material=kinds.WOOD;
                log(stem,end,.01*r,0x765633,.003*r,4);
                material=kinds.LEAF;
                const tint=[0x516f2a,0x789037,0x37652d,0x889438,0x45692b][i];
                for(let j=0;j<12;j+=4){
                    const a=turn+j*2.4,tilt=Math.sin(a*7);
                    const span=r*(.19+.052*tilt),height=r*(.03*j-.093);
                    surface(4,8,(u,t)=>{
                        const side=u*2-1;
                        const mid=at(end,a,span*t,height*t+span*.23*Math.sin(Math.PI*t));
                        const w=span*(.012+.245*Math.pow(Math.sin(t*Math.PI),.72)*(.83+.31*t));
                        const curled=.16*side*side+.14*Math.abs(side)+tilt*side*(t-.35);
                        return at(mid,a+1.57+.19*tilt*t,side*w,-w*(curled+.043*side*Math.sin(12*t+a)));
                    },tint);
                }
            }
        }
        shadow(p,.56*r,.54*r,.72);
    }
    for(const [x,z,r] of [[4.4,3.8,1.32],[3.3,2.7,.73],[3.6,-2.5,1.54],[1.5,-8,1.14],
        [-.9,-11,1.43],[-2.8,-12,1.81],[-12.6,-10.3,1.12],[-14,-10,.85],[-6.1,-19,1.7],
        [-8.4,-20.4,1.2],[-11.9,11.9,1.26],[-15,12,1.72],[2.5,10,1.56],[3.7,9,1.13],
        [6.9,-9,2.1],[8,-11,2.57],[5.3,-8.6,1.74],[7.8,-7,2.05],[5.1,7.8,1.55],
        [-24,1,1.42],[-24,-2.4,1.7],[-22.3,-2.35,1.19],[-21.9,1.6,.89],[-23.2,.37,1.43],
        [-11.4,9.78,.86],[-9.6,10.48,1.11],[-12.6,12.12,1.42],[-17,11.44,1.73],
        [-11.67,-9.6,.82],[-13.7,-8.75,.71],[-7,-21.5,1.95],[-4.7,-20.4,1.6],
        [-7.8,-23,2.2],[1.76,10.83,1.84],[2.5,8.35,1.32],[3.83,-7.2,1.33]]){
        const p=land(x,z);
        if(p.y>sea+.14&&!nearHut(p))thicket(p,r);
    }
    // Clusters of blades give the textured hills a fine moving silhouette.
    function grassClump(p,close,height,count=close?12:7){
        material=kinds.GRASS;
        for(let j=0;j<count;j++){
            const a=j*2.4+random(),base=at(p,a,.30*random());
            base.y=floorAt(base.x,base.z)-.018;
            const h=.039+height*random(),rgb=[0x93a45a,0x718c3d,0x557431,0x819749][j%4];
            const w=close ? .003+.004*random() : .008;
            const lean=random();
            const tip=at(base,a+.18*Math.cos(j),h*(.28+.85*lean),h*(1.08-.54*lean*lean));
            if(base.y<sea+.2)continue;
            const bend=at(base,a,h*(.073+.25*lean),h*.61);
            const k=vertex(at(base,a+1.57,w),rgb,.85,0,0);
            vertex(at(base,a-1.57,w),rgb,.85,1,0);
            vertex(at(bend,a+1.97,w*.61),rgb,.92,0,.53);
            vertex(at(bend,a-1.17,w*.61),rgb,.92,1,.53);
            vertex(tip,rgb,1.08,.5,1);
            face(k,k+1,k+2);face(k+1,k+3,k+2);face(k+2,k+3,k+4);
        }
    }
    for(let i=0;i<4200;i++){
        // More short blades near the path through the village.
        const p=i<2600?land(random()*26-3,random()*31-17):land(random()*9-.6,random()*18-9);
        if(p.y<sea+.49||nearHut(p))continue;
        grassClump(p,p.x<8&&p.x>-2&&p.z>-10&&p.z<11,i<2600?.188:.124);
    }
    for(const [x,z,r] of [[2.3,3.54,.71],[1.49,3.92,.34],[2.76,4.23,.56],[3.3,1.63,.88],
        [2.83,-1.02,.58],[2.13,-2.35,.61],[2.9,-6.8,.74],[1.2,-7.72,.8],[-1.2,-9.6,.59],
        [-13,-9,.82],[-11.73,-10.33,.68],[-17,11,.77],[-24,-1.9,.92],[-8,-19,.72],
        [1.31,9.98,.83],[.67,12,.69],[3.38,6.98,.76]])rosette(land(x,z),r,19,true);

    const wood=0xb87b4d,lamps=[];
    function cottage(x,z,r,heading){
        const p=land(x,z);p.y+=.16;
        const roof=eaves,step=tau/16;
        const rim=(i,h=0,scale=1)=>at(p,heading+step*i,r*scale,h);
        shadow(p,r*1.28,r*1.27);
        for(let i=-1;i<15;i++){
            const a=rim(i),b=rim(i+1);
            material=kinds.WOOD;
            if(i!==0)log(rim(i,-.49),rim(i,roof+.07),.052,0x985732,.053);
            log(rim(i,roof-.09),rim(i+1,roof-.09),.068,0x84462b);
            material=kinds.BOARD;
            tri(p,rim(i,0,1.26),rim(i+1,0,1.26),wood);
            quad(rim(i,0,1.26),rim(i+1,0,1.26),rim(i+1,-.085,1.26),rim(i,-.085,1.26),0x93542b);
            if(i===-1||i===0)continue;
            const window=(i%4===2||i%4===1);
            material=kinds.WICKER;
            quad(a,b,rim(i+1,.63),rim(i,.63),i%4===3?0xb36535:0xc78750);
            quad(rim(i,.63),rim(i+1,.63),rim(i+1,roof),rim(i,roof),window?0x36231e:0xd19a58);
            material=kinds.WOOD;
            log(rim(i,.63,1.02),rim(i+1,.63,1.02),.038,0xd99051);
            if(window){
                for(let j=0;j<7;j++){
                    const h=.68+.096*j;
                    const left=rim(i,h,1.08),right=rim(i+1,h,1.08);
                    const high=rim(i,h+.071,1.01),far=rim(i+1,h+.071,1.01);
                    const low=point=>point.clone().addScaledVector(up,-.014);
                    material=kinds.BOARD;
                    quad(left,right,far,high,j%3?0x397d75:0x44877c);
                    quad(low(left),low(right),right,left,0x24574e);
                    quad(low(high),low(far),low(right),low(left),0x204539);
                    quad(left,high,low(high),low(left),0x356859);
                    quad(right,low(right),low(far),far,0x356859);
                    material=kinds.WOOD;
                }
                log(rim(i,1.38),rim(i+1,1.38),.044,0xc6733d);
            }
            if(i===1||i===13){
                log(rim(i,.47,1.24),rim(i+1,.47,1.24),.036,wood);
                for(const j of [i,i+.5,i+1])log(rim(j,0,1.24),rim(j,.47,1.24),.024,wood);
            }
        }
        // Curved overlapping skirts. Texture coordinates follow the bundles
        // down the slope. A separate fringe breaks up each real silhouette.
        material=kinds.STRAW;
        for(let j=0;j<5;j++){
            const radius=1.48-.283*j,base=roof-.125+.208*j;
            const end=Math.max(.026,radius-.386);
            const straw=(u,t)=>{
                const a=tau*u;
                const wave=.031*Math.cos(23*a+2*j)+.016*Math.sin(47*a)+.026*Math.cos(7*a+j);
                return at(p,a,r*(end+(radius-end)*t+wave*t),
                    base+.315*(1-t)-.012*Math.sin(Math.PI*t)+wave*t+.033*Math.sin(a*4));
            };
            surface(104,5,straw,[0xc69966,0xe0b57d,0xc79962,0xd4a468,0xcc9b5b][j],true);
            const count=232-38*j;
            for(let k=0;k<count;k++){
                const s=k/count,tail=straw(s,1);
                tail.y-=.029+random()*(j?.084:.174);
                const shade=.67+.36*random();
                tri(straw(s-.61/count,.71),straw(s+.61/count,.71),tail,k%3?0xb38852:0xdebb81,shade);
                // Folded, uneven rushes interrupt the long, level eave.
                const root=straw(s,.24+.11*Math.cos(41*k));
                root.y+=.018;
                const end=straw(s+.24/count,.92);
                end.y+=.022;
                tri(root,end,straw(s+.73/count,.85),k%4?0xdbb378:0x9d703d,shade);
            }
        }
        material=kinds.WOOD;
        log(rim(0,roof+.93,0),rim(0,roof+1.35,0),.108,0x865535,.056);
        material=kinds.ROPE;
        for(let j=0;j<3;j++)log(rim(0,roof+1.09+j*.043,0),rim(0,roof+1.131+j*.043,0),.102-.007*j,0xe8c180);
        for(const i of [-1.34,1.34]){
            const lamp=rim(i,1.22,1.23);
            lamps.push(lamp);
            material=kinds.WOOD;
            log(lamp,lamp.clone().addScaledVector(up,.42),.012,wood);
            log(lamp.clone().addScaledVector(up,.124),lamp.clone().addScaledVector(up,.18),.096,wood,.039);
            log(lamp.clone().addScaledVector(up,-.158),lamp.clone().addScaledVector(up,-.128),.065,wood,.085);
            material=kinds.LAMP;
            oval(lamp,.097,.159,.097,0xffcb61);
        }
    }
    for(const row of cottages)cottage(...row);
    uniforms.lamps={value:lamps};
    const {start,end,z,half,height}=pier,y=sea+height;
    // Deck boards, bevelled edges, nails and continuous support beams.
    const boards=41;
    for(let i=0;i<boards;i++){
        const x=start+(end-start)*i/boards,b=x+(end-start)/boards-.011;
        const a=v(x,y,z-half),c=v(x,y,z+half),d=v(b,y,z+half),e=v(b,y,z-half);
        material=kinds.BOARD;
        quad(a,c,d,e,0xdd9f61,.83+.17*random());
        quad(c,d,v(b,y-.084,z+half),v(x,y-.084,z+half),wood,.73);
        quad(a,e,v(b,y-.084,z-half),v(x,y-.084,z-half),wood,.73);
        for(const side of [-1,1]){
            material=kinds.BOARD;
            const u=side===1?b:x;
            quad(v(u,y,z-half),v(u,y,z+half),v(u+side*.004,y-.025,z+half),
                v(u+side*.004,y-.025,z-half),wood,.71);
            material=kinds.BRASS;
            const base=v(x+.11,y,z+side*(half-.13));
            log(base,base.clone().addScaledVector(up,.006),.014,0x614d43,.014,7);
        }
    }
    shadow(v((start+end)*.5,y,z),(end-start)*.71,half*1.81,.47);
    for(const side of [-1,1]){
        const edge=z+side*half;
        material=kinds.WOOD;
        log(v(start,y-.15,edge-side*.13),v(end,y-.15,edge-side*.13),.089,0x794229);
        for(let i=0;i<7;i++){
            const x=start+i*1.52;
            material=kinds.WOOD;
            log(v(x,sea-.72,edge),v(x,y+.51+.013*Math.sin(i*15+side),edge),.092,0x975e3e,.085,22);
            shadow(v(x,sea,edge),.24,.24,.68);
            material=kinds.ROPE;
            surface(8,72,(s,t)=>{
                const r=.092+.019*Math.cos(s*tau),a=t*tau*3.35;
                return v(x+r*Math.sin(a),y+.30+t*.129+.019*Math.sin(s*tau),edge+r*Math.cos(a));
            },0xc69b61,true);
            if(i>=6)continue;
            surface(8,20,(s,t)=>v(x+1.52*t,y+.35-.19*Math.sin(Math.PI*t)+.024*Math.sin(s*tau),
                edge+.024*Math.cos(s*tau)),0xe7b56e,true);
        }
    }
    function parasol(x,z,r){
        const p=land(x,z),top=at(p,0,0,1.93*r);
        scenery.push(3,x,p.y-sea,z,r,top.y-p.y,r,0);
        material=kinds.WOOD;
        log(p,top,.033,0xdfc08e);
        oval(top,.061,.084,.061,wood);
        material=kinds.CLOTH;
        for(let i=0;i<12;i++){
            const point=(u,t)=>{
                const fold=Math.sin(u*Math.PI);
                return at(p,(i+u)*tau/12,r*t,r*(1.9-.381*t*t+.052*t*fold));
            };
            const color=i%2?0xef402f:0xfff4c8;
            surface(7,7,point,color);
            surface(7,2,(u,t)=>{
                const a=point(u,1);
                a.y-=(.052+.11*Math.sin(u*Math.PI))*t;
                return a;
            },color);
            log(at(p,0,0,1.36*r),point(0,.84),.009,0xeecc9a,.009,5);
        }
        shadow(p,.13,.13,.77);
    }
    parasol(1.86,.24,.84);parasol(-12.2,10.64,.71);

    // The stone circle rests on the local beach slope. The fire, material
    // lighting and flying sparks all use the same five world positions.
    const hearth=land(.93,3.08);
    const flames=[new T.Vector4(hearth.x,hearth.y+.135,hearth.z,1)];
    shadow(hearth,.81,.76);
    material=kinds.ROCK;
    for(let i=0;i<16;i++){
        const stone=at(hearth,tau*i/16,.461+.02*Math.sin(i*7));
        stone.y=floorAt(stone.x,stone.z)+.058;
        boulder(stone,.105+.022*random(),.092+.048*random(),i%2?0x756459:0x867869);
    }
    for(let i=0;i<5;i++){
        const a=i*2.4;
        material=kinds.WOOD;
        log(at(hearth,a,.408,.091),at(hearth,a+2.7,.148,.247),.061,0x542619,.045);
        material=kinds.COAL;
        for(let j=0;j<4;j++)oval(at(hearth,a+.5*j,.09+.061*j,.092),.082,.041,.067,0xde4b0d,7,5);
    }
    for(const [x,z] of [[1.37,5.04],[2.25,-3.45],[2.1,-5.78],[-12.96,-7.95]]){
        const p=land(x,z),head=at(p,0,0,1.43);
        material=kinds.WOOD;
        log(at(p,0,0,-.08),head,.039,0x744426,.05);
        log(at(p,0,0,1.19),head,.048,0x512514,.106);
        material=kinds.ROPE;
        for(let j=0;j<4;j++)log(at(p,0,0,1.267+.034*j),at(p,0,0,1.298+.034*j),
            .082+.009*j,0xb47438);
        material=kinds.COAL;
        oval(head,.078,.033,.078,0xff6922,10,5);
        flames.push(new T.Vector4(head.x,head.y,head.z,.43));
    }
    uniforms.flames={value:flames};
    const power=new Float32Array(5),beamDir=new Float32Array(4);
    uniforms.flamePower={value:power};
    uniforms.beamDir={value:beamDir};

    // One rigid, moored hull. Only the cloth billows between its seams.
    const boat=v(berth.x,sea+sloop.waterline,berth.z);
    const deck=(u,h,w=0)=>at(at(boat,.25,u*sloop.scale,h*sloop.scale),.25+Math.PI/2,w*sloop.scale);
    const hull=(s,t)=>deck((1.1+.23*t)*Math.cos(s*tau),-.22+.44*t+.112*t*Math.cos(s*tau)**4,
        (.21+.24*t)*Math.sin(s*tau));
    material=kinds.HULL;
    const rails=88;
    surface(rails,12,hull,0xac4c25,true);
    // One chart across the whole cap. Repeating the complete wood map
    // in every narrow fan triangle made the foredeck look corrugated.
    material=kinds.RIG;
    const floor=vertex(deck(0,.14),0xc18450,1,.5,.5);
    function rim(i){
        const angle=i*tau/rails;
        return vertex(hull(i/rails,1),0xc18450,1,.5+.5*Math.cos(angle),.5+.5*Math.sin(angle));
    }
    const first=rim(0);
    let last=first;
    for(let j=0;j<rails;j++){
        const a=hull(j/rails,1),b=hull((j+1)/rails,1);
        const next=j+1===rails?first:rim(j+1);
        face(floor,last,next);
        last=next;
        log(a,b,.024,0xe8c795,.024,10);
        log(hull(j/rails,.93),hull((j+1)/rails,.93),.017,0x744126,.017,8);
    }
    for(const u of [-.65,-.37,.26,.81]){
        const w=.43*Math.sqrt(1-u*u/1.76);
        quad(deck(u-.083,.259,-w),deck(u-.083,.259,w),deck(u+.083,.259,w),deck(u+.083,.259,-w),0xd49856);
        log(deck(u-.083,.25,-w),deck(u-.083,.25,w),.019,wood);
    }
    // The cockpit floor, thwarts and running rigging share the hull's
    // rolling frame. Keep the ropes out of the cloth deformation path.
    for(let i=-4;i<=4;i++){
        const w=i*.084,span=1.16*Math.sqrt(1-w*w/.178);
        surface(10,6,(s,t)=>{
            const z=w+.081*(t-.5);
            const end=1.16*Math.sqrt(1-z*z/.178);
            const bevel=.005*Math.pow(Math.abs(2*t-1),7);
            return deck((2*s-1)*end,.237-bevel+.002*Math.sin(Math.PI*s),z);
        },i%2?0xa57452:0xb58153);
        for(const side of [-1,1]){
            const top=deck(.90*span*side,.241,w);
            log(deck(.90*span*side,.236,w),top,.007,0x62452c,.006,8);
        }
    }
    for(const side of [-1,1]){
        log(deck(0,2.57),deck(.12,.25,side*.437),.006,0xd4c59f,.006,5);
        log(deck(-1.04,.44),deck(-.87,.27,side*.31),.008,0x805941,.008,5);
        log(deck(.91,.268,side*.25),deck(.91,.311,side*.25),.018,0x463a32);
        log(deck(.85,.31,side*.25),deck(.97,.31,side*.25),.013,0xb7b2a1);
    }
    for(let i=0;i<4;i++){
        const r=.055+i*.018;
        surface(30,5,(s,t)=>deck(-.67+1.52*(r+.008*Math.cos(t*tau))*Math.cos(s*tau),
            .268+.009*Math.sin(t*tau),.082+(r+.008*Math.cos(t*tau))*Math.sin(s*tau)),0xe7d5a5,true);
    }
    log(boat,deck(0,2.95),.073,0x713524,.041);
    log(deck(0,.427),deck(-1.16,.427),.046,wood);
    log(deck(0,2.86),deck(1.21,.27,.25),.009,0xecc78d,.009,5);
    log(deck(0,2.86),deck(-1.19,.27),.009,0xecc78d,.009,5);
    material=kinds.SAIL;
    for(let i=0;i<5;i++){
        surface(10,4,(s,t)=>{
            const k=(i+t)/5;
            return deck((.04+s*1.1)*(k-1),.43+k*2.43,.17*Math.sin(Math.PI*s)*(1-k));
        },i%2?0xf9522a:0xffe6a3);
    }
    surface(8,10,(s,t)=>deck((.055+s*.94)*(1-t),.465+t*2.10,(.105+.14*s+.08*Math.sin(Math.PI*s))*(1-t)),0xfffcf0);
    surface(6,2,(s,t)=>deck(-.39*s,2.97-.16*t*(1-s)-.045*s,.055*Math.sin(s*tau)),0xff4732);
    // Moving hull contact comes from the live wake and light projection.
    // Rest pose looks along -Z. The shoulders and primaries flex in flight.
    for(let i=0;i<8;i++){
        material=kinds.GULL+i;
        oval(v(0,0,.006),.083,.076,.195,0xe5e8e4,22,14);
        oval(v(0,.026,-.099),.072,.068,.106,0xf0f0ea,18,12);
        oval(v(0,.052,-.155),.065,.063,.078,0xfffcf4,24,16);
        // Flat-sided upper mandible with a curved tip and a lower lip.
        surface(14,12,(s,t)=>{
            const r=.021*(1-.83*t*t),hook=.014*t**5;
            return v(r*Math.cos(s*tau),.043+.78*r*Math.sin(s*tau)-hook,-.205-.102*t);
        },0xe5a335,true);
        log(v(0,.028,-.204),v(0,.028,-.297),.014,0xc9801e,.003,10);
        for(const side of [-1,1]){
            oval(v(side*.057,.062,-.188),.006,.007,.008,0x211c12,12,8);
            for(let f=0;f<6;f++){
                const turn=side*(f+.5)*.084;
                surface(5,6,(s,t)=>{
                    const w=.018*(2*s-1)*Math.pow(1-t**6,.43);
                    return v(turn*t*.244+w,-.017+.051*t*t-.01*turn*turn,.105+.19*t-.009*t*f);
                },f<5?0xe9ebe9:0xc2cbd5);
            }
            const wing=(s,t)=>v(side*(.049+.537*s),.159*Math.sin(3.43*s)+.036*Math.sin(Math.PI*t),
                -.11-.062*Math.sin(4.6*s)+.156*s*s+t*(.202-.102*s*s));
            surface(21,8,wing,0xc0cddb);
            // Layered secondaries and a splayed fan of dark primaries.
            for(let f=0;f<18;f++){
                surface(4,5,(s,t)=>{
                    const w=Math.pow(Math.max(0,1-t**5),.44);
                    const feather=wing(.065+.048*f+.033*w*(2*s-1)+.047*t,.49+(.68+.044*Math.sin(f*2.7))*t);
                    feather.y+=.006-.014*t+.005*Math.sin(Math.PI*s);
                    return feather;
                },f%2?0xe1e7eb:0xd3dfe7);
            }
            for(let f=0;f<7;f++){
                surface(7,11,(s,t)=>{
                    const width=Math.pow(1-t**6,.43);
                    const q=wing(.78+.213*t,f/7+.166*(2*s-1)*width);
                    q.x+=side*(.118-.011*f)*t;
                    q.z+=(.012+.016*f)*t;
                    q.y-=.065*t*t+.004*Math.abs(2*s-1);
                    return q;
                },f<5?0x34394b:0x8594a5);
            }

            oval(v(side*.062,.065,-.191),.0014,.0014,.0014,0xffffff,6,4);
        }
    }
    // Place objects against the same solved reef used by the walker. Keep
    // the navigation strip clear. Collect the towers for the moving lights.
    const beacons=[v(0,-50,0),v(0,-50,0)];
    uniforms.beacons={value:beacons};
    function lighthouse(base,id){
        const trim=0x29414a,white=0xf5ebce,red=id?0x167073:0xbb3928;
        const lift=y=>base.clone().addScaledVector(up,y);
        const ring=(y,r,color,h=.04)=>{
            material=kinds.MASONRY;
            log(lift(y),lift(y+h),r,color,r,40);
        };
        const {foot,wall:width,gallery,top}=beacon;
        shadow(base,foot*1.21,foot*1.15,.91);
        ring(-3.8,foot,0x806f60,3.98);
        ring(.18,foot-.09,0xddd2b9,.12);
        const storey=(gallery-.3)/5;
        for(let i=0;i<5;i++){
            const floor=.30+i*storey;
            log(lift(floor),lift(floor+storey),width(floor),i%2?red:white,width(floor+storey),56);
            ring(floor,width(floor)+.035,0xe4cfad,.062);
        }
        ring(gallery,1.47,trim,.19);
        ring(gallery+.19,1.88,white,.21);
        material=kinds.BRASS;
        for(let j=0;j<28;j++){
            const a=tau*j/28;
            log(at(base,a,1.78,13.3),at(base,a,1.78,14.4),.026,trim,.026,8);
            for(const h of [13.84,14.4])log(at(base,a,1.78,h),at(base,a+tau/28,1.78,h),.03,trim,.03,8);
            if(j%2===0)log(at(base,a,1.15,12.12),at(base,a,1.75,13.1),.072,trim,.088,8);
        }
        // Recessed planks follow the taper, with an arch facing the lagoon.
        const heading=Math.atan2(reefs[id][1]-base.z,reefs[id][0]-base.x);
        const door=(u,y,r=.028)=>at(base,heading+.308*u,width(y)+r,y);
        const arch=u=>door(u,2.34+.42*Math.sqrt(Math.max(0,1-u*u)));
        for(let j=0;j<12;j++){
            const u=j/6-1,w=(j+1)/6-1;
            material=kinds.WOOD;
            quad(door(u,.259),arch(u),arch(w),door(w,.259),j%2?0x22636d:0x286f73);
            log(arch(u),arch(w),.035,trim,.035,6);
        }
        for(const u of [-1,1])log(door(u,.26),arch(u),.04,trim,.04,8);
        material=kinds.BRASS;
        for(const y of [.53,1.31]){
            log(door(-.94,y,.057),door(-.25,y,.057),.026,0x614831,.014,7);
            oval(door(-.81,y,.081),.017,.017,.017,0xe5af5d);
        }
        oval(door(.65,.91,.085),.042,.042,.042,0xe5af5d);
        for(let i=0;i<4;i++){
            const y=1.7+i*2.95;
            for(let j=0;j<4;j++){
                const a=tau*j/4+.4;
                if(i<2&&Math.cos(a-heading)>.74)continue;
                const p=at(base,a,width(y)-.028,y);
                material=kinds.BRASS;
                oval(p,.244,.45,.244,trim);
                material=kinds.LAMP;
                oval(at(p,a,.070),.214,.387,.214,0xffdc87);
            }
        }
        ring(13.3,1.07,trim,.61);
        material=kinds.OPTIC;
        log(lift(13.91),lift(15.43),.98,0xc0dfdc,.98,24);
        beacons[id]=lift(14.68);
        material=kinds.BRASS;
        for(let j=0;j<12;j++){
            const a=tau*j/12;
            log(at(base,a,1,13.90),at(base,a,1,15.46),.046,trim,.046,8);
        }
        ring(15.43,1.27,trim,.16);
        log(lift(15.59),lift(16.51),1.25,red,.11,40);
        material=kinds.BRASS;
        log(lift(16.48),lift(top),.046,0xd1a057,.022);
        oval(lift(16.62),.135,.135,.135,0xfebb58);
    }
    if(g.length===42){
        for(let id=0;id<2;id++){
            const place=(a,d)=>land(...reefPoint(g,id,a,d));
            lighthouse(land(...beaconPoint(g,id)),id);
            for(let j=0;j<23;j++){
                // Clear a sight line at the arrival point, even when the
                // position of the palms changes with the radius of the reef.
                const angle=-2.30+j*.203,side=angle-reefArrival(id);
                const a=j%5===1&&Math.abs(side)<.43?reefArrival(id)+Math.sign(side||1)*.43:angle;
                if(Math.abs(a-(id?-.55:.14))<.32)continue;
                const p=place(a,.85+.4*random());
                if(p.y<sea+.075)continue;
                if(j%5===1)palm(p.x,p.z,2.38+random()*.81,.82,a+1.57,true);
                else if(j%3===0)outcrop(p.x,p.z,.48);
                else rosette(p,.44+random()*.53,12,j%4===0);
            }
            for(let j=0;j<28;j++){
                const a=-2.26+Math.floor(j/4)*.74+random()*.32,p=place(a,-.74-random()*.96);
                if(p.y>sea+.1){
                    rosette(p,.23+random()*.41,9,j%7===0);
                    for(let k=0;k<4;k++)grassClump(at(p,2.4*k,.22),true,.132,8);
                }
                else if(p.y>sea-.14&&j%3===0)outcrop(p.x,p.z,.24);
            }
            for(let j=0;j<85;j++){
                const a=(random()-.5)*(id?tau:4.7);
                const p=place(a,.51+1.76*random());
                if(p.y<sea+.25||Math.hypot(p.x-beacons[id].x,p.z-beacons[id].z)<beacon.foot+.28)continue;
                rosette(p,.21+random()*.57,7,false);
                if(j%2===0)grassClump(p,true,.22,14);
            }
        }
    }
    // Populate the outer shores after the learned coast. Their random
    // draws must never change one of the original landings or cottages.
    for(const [cx,cz,rx,rz,type] of outerIslands){
        let trees=0,shrubs=0;
        const sparse=type==='stacks';
        for(let i=0;i<58;i++){
            const a=i*2.39996+g[31],r=.32+.68*random();
            const p=land(cx+rx*r*Math.cos(a),cz+rz*r*Math.sin(a));
            if(p.y<sea+.07)continue;
            const steep=Math.abs(land(p.x+.32,p.z).y-p.y)+Math.abs(land(p.x,p.z+.32).y-p.y)>.33;
            if(steep||sparse){
                if(i%4===0)outcrop(p.x,p.z,.49+.57*random());
                else if(!sparse&&shrubs<3&&p.y>sea+.71){
                    thicket(p,.86+.18*shrubs);
                    shrubs++;
                }
            }else if(trees<3&&i%3===0){
                palm(p.x,p.z,2.52+1.6*random(),.58+.6*random(),a,2);
                trees++;
            }else{
                rosette(p,.29+random()*.72,7,i===13);
                if(i%3===0)grassClump(p,true,.22,10);
            }
        }
    }
    // Thin tussocks also reach the inland edges of the two lighthouse
    // coves. Keep their sampling independent of the other island props.
    const beforeGrass=seed;
    if(g.length===42)for(let id=0;id<2;id++)for(let i=0;i<360;i++){
        const q=land(...reefPoint(g,id,random()*tau,random()*3.8-.9));
        if(q.y<sea+.49||Math.hypot(q.x-beacons[id].x,q.z-beacons[id].z)<beacon.foot+.28)continue;
        grassClump(q,true,.09,9);
    }
    seed=beforeGrass;
    // Small beach finds have real silhouettes and cast contact shadows.
    for(let i=0;i<120;i++){
        const p=land(random()*5-1.6,random()*16-7);
        if(p.y<sea+.022||p.y>sea+.218||Math.abs(p.z-pier.z)<1.)continue;
        p.y=floorAt(p.x,p.z);
        const a=random()*tau,r=.038+random()*.064;
        material=kinds.MASONRY;
        if(i%3===0){
            for(let j=0;j<5;j++){
                const dir=a+j*tau/5;
                surface(6,5,(u,t)=>at(at(p,dir,r*t),dir+1.57,(2*u-1)*r*.23*(1-t*t),
                    r*(.24*Math.sin(u*Math.PI)*(1-t)+.014)),0xe77c3e);
            }
        }else{
            surface(18,6,(u,t)=>at(p,a+(u-.5)*1.6,r*t,r*t*(.24+.043*Math.cos(56*u))*
                Math.sin(u*Math.PI)+.007),i%2?0xf9d9b8:0xfff8ef);
        }
        shadow(p,r*1.18,r,.73);
    }
    // Each channel marker samples five positions in the same wave field
    // as the sailboat. Use a short lever arm for a small round float.
    const markers=[v(-3.42,sea+.043,.65),v(-5.4,sea+.043,2.52),v(-3,sea+.043,22),v(-21,sea+.043,-19),v(-4.6,sea+.065,-2.89)];
    uniforms.markers={value:markers};
    const roll=new Float32Array(markers.length*3);
    uniforms.floatPose={value:roll};
    for(let i=0;i<markers.length;i++){
        const p=markers[i];
        material=kinds.FLOAT+i;
        if(i===4){
            const corner=(u,h,w)=>v(p.x+.23*u,p.y+.195*h,p.z+.23*w);
            for(const sign of [-1,1]){
                const a=corner(sign,-1,-1),b=corner(sign,-1,1),c=corner(sign,1,1),d=corner(sign,1,-1);
                quad(a,b,c,d,0xb77941,1);
                quad(corner(-1,-1,sign),corner(1,-1,sign),corner(1,1,sign),corner(-1,1,sign),0xa77240);
                quad(corner(-1,sign,-1),corner(-1,sign,1),corner(1,sign,1),corner(1,sign,-1),0xcb9258);
                log(a,c,.021,0x714124);
                log(corner(sign,1,-1),corner(-sign,1,1),.019,0x834c29);
            }
            continue;
        }
        const lift=h=>p.clone().addScaledVector(up,h);
        oval(p,.156,.133,.156,i%2?0x09958c:0xed4826,22,12);
        // Two rolled seams, a faded stripe and a vertical lifting eye.
        log(lift(.056),lift(.099),.146,0xffefd7,.123,22);
        for(const [h,r] of [[.058,.145],[.095,.126],[.132,.054]]){
            surface(24,5,(s,t)=>at(lift(h),s*tau,r+.005*Math.cos(t*tau),.005*Math.sin(t*tau)),
                h<.10?0xd4c6a9:0x594737,true);
        }
        log(lift(.096),lift(.276),.063,i%2?0x14867b:0xde4a23,.039,18);
        log(lift(.228),lift(.259),.048,0xffecb9,.043,18);
        log(lift(.267),lift(.291),.053,0x484441,.045,18);
        surface(20,8,(s,t)=>{
            const r=.037+.008*Math.cos(t*tau);
            return at(at(lift(.32),.47*i,r*Math.cos(s*tau),r*Math.sin(s*tau)),
                .47*i+1.57,.008*Math.sin(t*tau));
        },0xa6a39b,true);
    }
    // Sample all submerged static vertices and waterline crossings.
    // Animated shapes submit their displaced volumes in contacts() instead.
    for(let i=0;i<elements;i+=3){
        const kind=colors[4*indices[i]+3];
        if(kind>=kinds.FLOAT||kind===kinds.HULL||kind===kinds.RIG||kind===kinds.SAIL)continue;
        const top=sea*500;
        if(points[3*indices[i]+1]>top&&points[3*indices[i+1]+1]>top&&points[3*indices[i+2]+1]>top)continue;
        for(let j=0;j<3;j++){
            const a=3*indices[i+j],b=3*indices[i+(j+1)%3];
            const h=sea-points[a+1]/500,k=sea-points[b+1]/500;
            if(h>=0)obstruct(points[a]/500,points[a+2]/500,h);
            if((h<0)===(k<0))continue;
            const f=h/(h-k);
            obstruct((points[a]+f*(points[b]-points[a]))/500,
                (points[a+2]+f*(points[b+2]-points[a+2]))/500,0);
        }
    }
    const response=reuse?fields.modes:solveCoast(depth);
    scene.userData.boomBlocked=shelter(points,colors,size,kinds,sea);
    const catchMap=new T.DataTexture(rainShelter(points,colors,indices,elements,kinds,sea,
        (x,z)=>Math.abs(x)<71.8&&Math.abs(z)<71.8?floorAt(x,z):sea),768,768);
    catchMap.needsUpdate=true;
    uniforms.rainLid={value:catchMap};
    const modes=response instanceof Promise?new Uint8ClampedArray(4*depth.length):response;
    const waves=new T.DataTexture(modes,surfSize,surfSize,T.RGBAFormat);
    waves.magFilter=waves.minFilter=T.LinearFilter;
    waves.needsUpdate=true;
    uniforms.breakers={value:waves};
    uniforms.amplitude={value:Math.max(.038,Math.min(.066,g[18]))};
    uniforms.seaLevel={value:sea};
    uniforms.reflected={value:false};
    const berthPoint=boat.clone(),course=new T.Vector2(Math.cos(.25),Math.sin(.25));
    uniforms.mooring={value:boat};
    const tangent=new T.Matrix3(),anchor=new T.Vector3(),homeFrame=planetFrame(boat.x,boat.z);
    uniforms.hullBasis={value:tangent};
    uniforms.hullAnchor={value:anchor};
    scene.userData.placeBoat=(camera,withinSight=()=>true)=>{
        const b=uniforms.life?.boat??berth,[e,n,s]=b.frame??homeFrame;
        tangent.fromArray([...e,...n,...s]);
        anchor.fromArray(n).multiplyScalar(radius+sloop.waterline).sub(uniforms.chartOrigin.value);
        anchor.y+=sea;
        const visible=withinSight(anchor.distanceTo(camera.position));
        scene.userData.sloop.visible=visible;
        if(visible){
            sail();
            uniforms.hullPose.value=pose(uniforms.clockS.value);
        }
    };
    uniforms.berthPoint={value:berthPoint};
    uniforms.hullAxis={value:course};
    uniforms.hullTurn={value:new T.Vector2(1,0)};
    let hullYaw=NaN;
    function sail(){
        const b=uniforms.life?.boat??berth;
        if(b.x===boat.x&&b.z===boat.z&&b.yaw===hullYaw)return;
        boat.set(b.x,berthPoint.y,b.z);hullYaw=b.yaw;
        const heading=hullYaw+Math.PI/2;
        course.set(Math.cos(heading),Math.sin(heading));
        uniforms.hullTurn.value.set(Math.cos(heading-.25),Math.sin(heading-.25));
        pose=mooredHull(modes,uniforms.amplitude.value,b.x,b.z,heading,sloop.keel,bottom);
        uniforms.hullPose.value=pose(uniforms.clockS.value);
    }
    let pose,heave;
    uniforms.hullPose={value:null};
    function rig(){
        uniforms.sampleKeel=(x,z,heading,length)=>mooredHull(modes,uniforms.amplitude.value,x,z,heading,length);
        pose=mooredHull(modes,uniforms.amplitude.value,boat.x,boat.z,.25,sloop.keel,bottom);
        uniforms.hullPose.value=pose(0);
        heave=markers.map((p,i)=>mooredHull(modes,uniforms.amplitude.value,p.x,p.z,0,i===4?.23:.18,bottom));
    }
    const wake=wakeField(liveDepth,modes,uniforms.amplitude.value,signedDepth);
    // Keep the baked island immutable. Allocate a working copy only after
    // the first scoop, and retain the depth restrictions from solid props.
    scene.userData.mapScenery=new Float32Array(scenery);
    let stones,initialDepth,changedHeight,revision='';
    scene.userData.worksite=(b,visitId)=>{
        if(stones||b?.stones.length){
            stones??=stoneView(scene);
            stones(b);
        }
        const key=b?[visitId,b.x,b.z,b.revision].join(','):'';
        if(revision===key)return;
        revision=key;
        if(!initialDepth){
            initialDepth=liveDepth.slice();
            bed=original.slice();
            const rgba=new Uint8Array(2*bed.length);
            changedHeight=new T.DataTexture(rgba,reliefSize,reliefSize,T.RGBAFormat);
            changedHeight.minFilter=changedHeight.magFilter=T.LinearFilter;
            uniforms.heights.value.dispose();
            uniforms.heights.value=changedHeight;
        }else bed.set(original);
        if(b){
            const left=Math.floor((b.x+72)/beachStep)-(side-1)/2;
            const top=Math.floor((b.z+72)/beachStep)-(side-1)/2;
            for(let i=0;i<side*side;i++){
                const k=2*(left+i%side+(top+Math.floor(i/side))*reliefSize);
                const q=Math.min(65535,Math.max(0,bed[k]*256+bed[k+1]+Math.round(b.change[i]*4096)));
                bed[k]=q>>8;bed[k+1]=q&255;
            }
        }
        // BA retain the pre-excavation height for material selection.
        const rgba=changedHeight.image.data;
        for(let i=0;i<bed.length;i+=2){
            rgba[i*2]=bed[i];rgba[i*2+1]=bed[i+1];
            rgba[i*2+2]=original[i];rgba[i*2+3]=original[i+1];
        }
        uniforms.worksite.value=b?(b.wet?2:1):0;
        changedHeight.needsUpdate=true;
        liveDepth.set(initialDepth);
        if(b){
            const scale=wakeSize/seaSpan;
            for(let i=0;i<liveDepth.length;i++){
                const z=(Math.floor(i/wakeSize)+.5)/scale-seaSpan/2;
                if(Math.abs(z-b.z)>7)continue;
                const x=(i%wakeSize+.5)/scale-seaSpan/2;
                if(Math.abs(x-b.x)>7)continue;
                const prior=reliefDepth(original,sea,x,z);
                if(initialDepth[i]+.0001>=prior)liveDepth[i]=bottom(x,z);
            }
        }
        wake.rebed();
    };
    const volume=new T.Data3DTexture(wake.column.packed,columnSize,columnSize,columnLayers);
    volume.magFilter=volume.minFilter=T.LinearFilter;
    volume.needsUpdate=true;
    uniforms.suspension={value:volume};
    const texture=new T.DataTexture(wake.packed,wakeSize,wakeSize,T.RGBAFormat);
    texture.magFilter=texture.minFilter=T.LinearFilter;
    uniforms.wakes={value:texture};
    uniforms.impacts={value:wake.hits};
    uniforms.jets={value:wake.jets};
    const mask=new T.DataTexture(exposedSurface(contact,metres,bed,catchMap.image.data,sea),
        edgeSize,edgeSize,T.RGFormat);
    contact=null;
    mask.magFilter=T.LinearFilter;mask.minFilter=T.LinearMipmapLinearFilter;
    mask.generateMipmaps=true;mask.needsUpdate=true;
    mask.onUpdate=()=>{mask.image.data=null;};
    uniforms.shadeMap={value:mask};
    const geo=new T.BufferGeometry();
    // Release spare builder capacity when it would pin a large unused tail.
    const compact=(a,n)=>a.length>1.25*n?a.slice(0,n):a.subarray(0,n);
    geo.setIndex(new T.BufferAttribute(compact(indices,elements),1));
    geo.setAttribute('position',new T.BufferAttribute(compact(points,size*3),3));
    geo.setAttribute('pigment',new T.BufferAttribute(compact(colors,size*4),4));
    geo.setAttribute('flow',new T.BufferAttribute(compact(coords,size*2),2,true));
    geo.setAttribute('shading',new T.BufferAttribute(compact(shading,size*3),3,true));
    points=colors=shading=coords=indices=null;
    const target=new T.WebGLRenderTarget(shadowSize,shadowSize,{format:T.RedFormat,depthBuffer:false});
    uniforms.canopy={value:target.texture};
    const caster=new T.Mesh(geo,cast);
    geo.boundingSphere=new T.Sphere(v(0,0,0),64);
    caster.frustumCulled=false;
    const fixedCount=coastalTiles(geo,shader,scene,mirror,sea,kinds);
    // Independent seeds keep all the existing placements fixed. A shoot
    // starts on the same pair of triangles as a foot or a shell. Shoal
    // silhouettes go through the submerged depth/refraction pass as well.
    const renewal=()=>{scene.userData.refreshExhibits=true;};
    const shadows=new T.Group();
    const herbs=plantView(scene,uniforms,'BEACH',renewal,mirror,shadows);
    const grass=plantView(shoal.shoal,uniforms,'REEF',renewal);
    let planted=null,chosen=null,landRoots=0,wetRoots=0;
    function populate(specimen){
        herbs.clear();grass.clear();
        const shelter=catchMap.image.data;
        for(let i=-47;i<=47;i++)for(let j=-47;j<=47;j++){
            const rand=tag=>fieldNoise(i,j,tag);
            const x=.71*(i+rand(1)-.5),z=.71*(j+rand(2)-.5);
            const y=floorAt(x,z),h=y-sea;
            if(h>-.49&&h<.29||h< -2.57)continue;
            const size=.71+.53*rand(4);
            const patch=.44+.28*Math.sin(.63*x+.57*z)+.2*Math.cos(.92*x-.33*z)+.14*Math.sin(x*1.52-z*1.28);
            const uv=4*(Math.floor((x+72)*16/3)+768*Math.floor((z+72)*16/3));
            const top=shelter[uv]*256+shelter[uv+1],cover=shelter[uv+2]*256+shelter[uv+3];
            if(top>Math.max(0,1000*h)+150)continue;
            if(h>0&&(patch<.29||nearHut({x,z})||rand(3)>Math.min(.62,(h-.22)*.81)*patch))continue;
            if(h<0&&(patch<.53||rand(3)>.56*patch))continue;
            const coarse=Math.abs(floorAt(x-.19,z)-floorAt(x+.19,z))+
                Math.abs(floorAt(x,z-.19)-floorAt(x,z+.19));
            if(coarse>.39)continue;
            const key=h<0?(h< -1.05&&(coarse>.18||rand(5)<.2)?'reef':'lagoon'):
                cover>1000*h+400&&h>.74&&rand(5)<.28?'grove':'shore';
            const id=community(key,rand(6));
            const copies=key==='lagoon'?3:key==='shore'?2:1;
            for(let c=0;c<copies;c++){
                const u=x+c*(rand(7+c)-.5)*.24,v=z+c*(rand(11+c)-.5)*.24;
                const ht=floorAt(u,v);
                const r=Math.min(size*(.62+.26*rand(15+c)),h<0?(sea-ht-.11)/herbarium[id].height:1.35);
                if(r<.44||Math.abs(ht-y)>.14)continue;
                (h<0?grass:herbs).add(id,u,ht-.009,v,r,6.283*rand(20+c),rand(24+c));
            }
        }
        landRoots=herbs.count;wetRoots=grass.count;
        if(specimen?.id&&herbarium[specimen.id]&&specimen.site==='lagun'){
            const {id,x,z}=specimen,wet=herbarium[id].group==='lagoon';
            if(Math.abs(x)<67&&Math.abs(z)<67)
                (wet?grass:herbs).add(id,x,floorAt(x,z)-.002,z,1,specimen.yaw,.42,null,true);
        }
    }
    scene.userData.coastPlants=(camera,detail,view)=>{
        const local=uniforms.coastOffset.value;
        const x=camera.position.x-local.x,z=camera.position.z-local.z;
        const r2=x*x+z*z+(camera.position.y-local.y-sea)**2;
        const near=(detail||view.diving)&&r2<Math.pow(75+42*camera.zoom,2);
        if(near){
            const name=view.shoot?.site==='lagun'?view.shoot.id:'';
            if(chosen!==name||planted!==revision){
                populate(view.shoot);chosen=name;planted=revision;
                scene.userData.vegetation={land:landRoots,lagoon:wetRoots};
            }
        }
        herbs.update(near&&!view.diving?camera:null,local);
        grass.update(near?camera:null,local);
    };
    const projectShade=shadowPass(caster,fixedCount,uniforms,target,shadows);
    // Store first sunlit surfaces on the static coast independently of the
    // main view. Only the lighting, never the moving hull, enters this cache.
    const atlas=new T.WebGLRenderTarget(512,512,{depthTexture:new T.DepthTexture(512,512)});
    const lamp=new T.OrthographicCamera(-36,36,36,-36,.2,122);
    const receiver=new T.Mesh(geo,new T.ShaderMaterial({side:T.DoubleSide,
        vertexShader:curvature+`
            attribute vec4 pigment;
            varying vec3 colour,sunView;
            uniform float seaLevel;
            void main(){
                colour=pigment.rgb/255.;
                sunView=(viewMatrix*vec4(bendPoint(position/500.,seaLevel),1.)).xyz;
                gl_Position=projectionMatrix*vec4(sunView,1.);
            }`,uniforms:{seaLevel:uniforms.seaLevel,coastOffset:{value:new T.Vector3()}},
        fragmentShader:`varying vec3 colour,sunView;
            void main(){
                vec3 n=cross(dFdx(sunView),dFdy(sunView));
                float cosine=abs(n.z)/max(length(n),1.e-10);
                gl_FragColor=vec4(colour*colour*vec3(1.,.91,.79)*cosine,1.);
            }`}));
    receiver.frustumCulled=false;
    const indirect={projection:new T.Matrix4(),depth:atlas.depthTexture,flux:atlas.texture,span:lamp.far-lamp.near,energy:0};
    const priorSun=new T.Vector3();
    function sunlight(renderer){
        const sun=uniforms.solarVector?.value;
        const y=sun?.y??0;
        if(y<.01)return;
        // Equal solar heights at dawn and dusk have different azimuths.
        // Rewinding time can change one without changing the other.
        if(priorSun.distanceToSquared(sun)>=.009**2){
            lamp.position.copy(sun).multiplyScalar(61);
            lamp.lookAt(0,0,0);lamp.updateMatrixWorld();
            indirect.projection.multiplyMatrices(lamp.projectionMatrix,lamp.matrixWorldInverse);
            const {start,count}=geo.drawRange;
            geo.setDrawRange(0,fixedCount);
            renderer.setRenderTarget(atlas);
            try{renderer.render(receiver,lamp);}finally{geo.setDrawRange(start,count);}
            priorSun.copy(sun);
        }
        indirect.energy=1.35*T.MathUtils.smoothstep(y,0,.4);
        scene.userData.incident=indirect;
    }
    canopy.draw(scene,mirror,uniforms,projection);
    function contacts(t,touch){
        shoal.move(t,touch);
        // Footfalls share the view's small timestamp buffer. Ignore the
        // camera unless a foot actually reached the water (sceneNavigation).
        const steps=uniforms.ripples?.value;
        if(steps)for(let k=0;k<12;k+=3){
            if(!steps[k+2])continue;
            const age=t-uniforms.clockS.value+steps[k+2];
            if(age>=-.15&&age<.23)
                touch(220+k,steps[k],.18-1.6*(age+.15),steps[k+1],.12,.08);
            else touch(220+k,0,0,0,0);
        }
        const b=pose(t);
        for(let j=-2;j<=2;j++){
            const u=j*.49*sloop.scale,dx=u*course.x,dz=u*course.y;
            touch(200+j,boat.x+dx,boat.y-sea+b[1]+b[0]*dx+b[2]*dz,boat.z+dz,.26*sloop.scale,.22*sloop.scale);
        }
        for(let i=0;i<markers.length;i++){
            const p=markers[i];
            touch(210+i,p.x,p.y-sea+heave[i](t)[1],p.z,i===4?.23:.15,i===4?.195:.133);
        }
    }
    const reflectedScene=new T.WebGLRenderTarget(640,360,{type:uniforms.colourType?.value??T.UnsignedByteType});
    uniforms.reflectionMap={value:reflectedScene.texture};
    function advanceWater(){
        const revision=wake.column.revision;
        if(wake.update(uniforms.clockS.value,contacts))texture.needsUpdate=true;
        if(wake.column.revision!==revision)volume.needsUpdate=true;
    }
    scene.userData.advanceWater=advanceWater;
    function castFrame(renderer,camera,detail=true){
        bake(renderer);
        // Share the flame flicker and lighthouse headings across pixels,
        // materials and both views of this instant.
        const clock=uniforms.clockS.value,phase=uniforms.phase.value;
        const light=.18+Math.max(phase.x,phase.y);
        for(let i=0;i<flames.length;i++){
            const t=clock+i;
            power[i]=(i===0?uniforms.burn.value.x:uniforms.burn.value.w)*light*flames[i].w*(.89+.079*Math.sin(13*t)+.056*Math.sin(21*t+Math.sin(7*t)));
        }
        for(let i=0;i<2;i++){
            const a=clock*.78+i;
            beamDir[i*2]=Math.cos(a);beamDir[i*2+1]=Math.sin(a);
        }
        sail();
        if(detail)advanceWater();
        const hull=pose(clock);
        const samples=uniforms.life?.samples;
        if(samples&&detail){
            samples.observe(6,clock,hull[0],hull[1],hull[2]);
            const i=wakeSize*(wakeSize/2)+wakeSize/2;
            samples.observe(7,clock,wake.level[i],wake.level[i+1],wake.level[i+wakeSize]);
        }
        shoal.move(uniforms.clockS.value);
        for(let i=0;i<heave.length;i++)roll.set(heave[i](uniforms.clockS.value),i*3);
        shoal.flight(clock);
        if(detail)shoal.draw(renderer,camera);
        projectShade(renderer,camera);
        if(!detail){renderer.setRenderTarget(null);return;}
        sunlight(renderer);
        uniforms.reflected.value=true;
        const size=uniforms.sceneSize?.value,w=size?.x,h=size?.y;
        size?.set(reflectedScene.width,reflectedScene.height);
        renderer.setRenderTarget(reflectedScene);
        try{renderer.render(mirror,camera);}
        finally{
            size?.set(w,h);
            uniforms.reflected.value=false;
        }
        renderer.setRenderTarget(null);
    }
    if(response instanceof Promise){
        castFrame.ready=response.then(field=>{modes.set(field);rig();});
        castFrame.bake=bake;
    }else rig();
    castFrame.fields={ground:g.slice(),bed:original,modes};
    return castFrame;
}

function islandShaders(uniforms,kinds,optics){
    const vertexShader=projection+curvature+deckFrame+`
            uniform float clockS;
            uniform vec3 mooring,berthPoint,hullAnchor;
            uniform mat3 hullBasis;
            uniform vec2 hullTurn;
            uniform vec3 hullPose;
            uniform vec3 markers[5];
            uniform vec3 floatPose[5];
            uniform vec4 gullPose[8];
            uniform float seaLevel;
            uniform bool reflected;
            attribute vec4 pigment;
            attribute vec3 shading;
            attribute vec2 flow;
            centroid varying vec3 paint,world,local,axis;
            centroid varying vec2 st;
            varying float kind;
            uniform vec4 windTrack;
            uniform float rainCloud;
            void main(){
                paint=pigment.rgb/255.;kind=pigment.w;
                st=flow;axis=shading;
                local=position/500.;
                world=local;
                int m=int(kind);
                if(m==LEAF||m==PETAL||m==GRASS){
                    vec2 flowDir=normalize(windTrack.zw+vec2(.001));
                    float front=dot(local.xz,flowDir);
                    float gust=(.62+.38*sin(.78*clockS-front*.57))*min(2.4,.6+.24*length(windTrack.zw)+rainCloud*.74);
                    float wind=(.031*sin(1.64*clockS-front*1.77)+.012*sin(3.83*clockS-local.z*4.1))*gust;
                    wind*=m==GRASS?st.y:smoothstep(.04,.79,st.y);
                    world.xz+=wind*flowDir;
                    world.y+=.42*wind;
                }
                bool marker=m>=FLOAT&&m<GULL;
                if(m==HULL||m==RIG||m==SAIL||marker){
                    int slot=clamp(m-FLOAT,0,4);
                    vec3 motion=marker?floatPose[slot]:hullPose;
                    vec3 anchor=marker?markers[slot]:mooring;
                    mat3 attitude=deckAttitude(motion);
                    vec3 offset=local-(marker?anchor:berthPoint);
                    if(!marker){
                        mat2 turn=mat2(hullTurn.x,hullTurn.y,-hullTurn.y,hullTurn.x);
                        offset.xz=turn*offset.xz;axis.xz=turn*axis.xz;
                    }
                    world=anchor+attitude*offset;
                    axis=attitude*axis;
                    world.y+=motion.y;
                    if(m==SAIL)world.z+=.021*sin(2.4*clockS+local.y)*sin(st.x*3.14159);
                }
                if(m>=GULL){
                    vec4 flight=gullPose[clamp(m-GULL,0,7)];
                    float i=kind-float(GULL),a=flight.w;
                    float span=smoothstep(.072,.73,abs(local.x));
                    float flap=sin(clockS*(9.+i*.4)+i-span*.95);
                    float beat=smoothstep(.05,.81,sin(2.4*a));
                    world.y+=span*(.113+beat*(flap*.25-.084))+.18*world.x;
                    world.x*=1.-span*beat*.09*abs(flap);
                    mat2 turn=mat2(cos(a),-sin(a),sin(a),cos(a));
                    world.xz=turn*world.xz+flight.xz;
                    world.y+=seaLevel+flight.y+.043*beat*flap;
                    axis.xz=turn*axis.xz;
                }
                #ifdef CAST
                gl_Position=vec4(2.*projectLight(world)-1.,0.,1.);
                #else
                vec3 projected=world;
                if(reflected)projected.y=2.*seaLevel-world.y;
                vec3 positionOnGlobe=bendPoint(projected,seaLevel);
                if(!reflected&&(m==HULL||m==RIG||m==SAIL)){
                    positionOnGlobe=hullAnchor+hullBasis*(world-mooring);
                    axis=hullBasis*axis;
                }
                gl_Position=projectionMatrix*viewMatrix*vec4(positionOnGlobe,1.);
                #endif
            }`;
    const cast=new T.ShaderMaterial({uniforms,defines:{...kinds,CAST:1},
        vertexShader,side:T.DoubleSide,depthTest:false,depthWrite:false,blending:T.CustomBlending,
        blendSrc:T.OneFactor,blendDst:T.OneFactor,blendEquation:T.MaxEquation,
        fragmentShader:`centroid varying vec3 world;
            void main(){gl_FragColor=vec4((world.y+2.)/16.,0.,0.,1.);}`});
    const shader=new T.ShaderMaterial({uniforms,defines:{...kinds,ISLAND:1},side:T.DoubleSide,vertexShader,
        fragmentShader:optics+islandLight+`
            uniform vec4 burn;
            centroid varying vec3 paint,world,local,axis;
            centroid varying vec2 st;
            varying float kind;
            uniform sampler2D heights;
            uniform vec3 mooring,hullAnchor;
            uniform mat3 hullBasis;
            uniform highp sampler2DArray botany;
            uniform bool reflected;
            // Keep grain attached to the rest pose. Attenuate detail above
            // the pixel footprint instead of letting patterns shimmer.
            float band(float footprint){return 1.-smoothstep(.21,.85,footprint);}
            float line(float x,float width,float aa){
                return 1.-smoothstep(width,width+max(.0001,aa),abs(x));
            }
            float fibre(vec2 q,float px){
                return (grain(q)-.5)*band(px);
            }
            void main(){
                int m=int(kind+.5);
                if(reflected&&world.y<p[33])discard;
                vec3 toEye=cameraPosition-bendPoint(world,p[33]);
                if(m==HULL||m==RIG||m==SAIL){
                    toEye=cameraPosition-hullAnchor-hullBasis*(world-mooring);
                }
                if(reflected)toEye.y=2.*p[33]-cameraPosition.y-world.y;
                float dist=length(toEye);
                if(!reflected&&behindSea(dist,world.y-p[33]))discard;
                vec3 eye=normalize(toEye),sun=sunDir();
                vec3 face=cross(dFdx(world),dFdy(world));
                vec3 n=normalize(dot(axis,axis)>.05?axis:face);
                if(dot(n,eye)<0.)n=-n;
                vec2 q=local.xz+local.y*vec2(.617,.71);
                float px=length(fwidth(q))*.68;
                vec2 aa=fwidth(st);
                // Subpixel leaf tips often cover only one MSAA sample.
                // Keep interpolation inside the triangle even at grazing angles.
                float u=clamp(st.x,0.,1.),t=clamp(st.y,0.,1.);
                float terrain=dot(texture2D(heights,world.xz/144.+.5).rg,vec2(256.,1.))*255./4096.-4.;
                float contact=smoothstep(.0,.32,world.y-max(terrain,p[33]-.1));
                vec3 albedo=clamp(paint,0.,1.);
                float gloss=.025,wrap=.0,occlusion=.71+.29*contact;
                vec3 emission=vec3(0.);
                // Material height is independent of pigment. A paint stripe
                // should not become a groove in a plank or a feather.
                float relief=0.,translucency=0.;
                vec3 transmissionTint=vec3(1.,.84,.56);
                vec2 flowAxis=vec2(0.,1.);
                float anisotropy=0.;
                float fine=fibre(q*124.,px*124.);
                if(m==LEAF||m==GRASS||m==PETAL){
                    float mid=abs(2.*u-1.);
                    float grooves=fibre(st*vec2(69.,3.),aa.x*69.);
                    if(m==PETAL){
                        float fan=(u+.042*sin(t*4.+u*8.)+.16*(u-.5)*t)*9.4;
                        fan+=.22*grain(vec2(u*19.,t*2.7))+.073*sin(t*8.+u*37.);
                        float folds=cos(fan*6.283)*band(aa.x*24.);
                        float edge=smoothstep(.75,1.,max(t,mid));
                        vec3 bloom=mix(vec3(.38,.008,.048),paint,smoothstep(.08,.82,t));
                        float capillary=fibre(vec2(54.*u+folds,t*4.),aa.x*54.);
                        albedo=bloom*(.89+.31*grooves+.109*folds+.19*fine+.21*capillary)+vec3(.15,.077,.051)*edge;
                        albedo.g+=.083*pow(t,3.)+.029*capillary;
                        float vessels=line(fract(fan*2.)-.5,.015,.057+aa.x*22.)*band(aa.x*21.);
                        albedo+=vec3(.041,.024,.021)*vessels;
                        relief=.36*folds+.18*capillary+.07*vessels;
                        transmissionTint=vec3(1.,.36,.19);
                        translucency=.78*smoothstep(.03,.46,t);
                        if(paint.g>.56){albedo=paint*(.98+.12*fine);relief=.14*fine;translucency=.12;}
                    }
                    if(m==LEAF){
                        // Narrow secondary veins fork and fade towards the
                        // margin. Break up both spacing and wax with the
                        // measured coastal microrelief, fixed to the rest pose.
                        float age=grain(q*.89),curl=grain(q*3.5);
                        vec3 speckle=texture2D(coastGrain,2.1*q).rgb-.5;
                        float chlorophyll=grain(q*8.6);
                        float ridge=mid*(.34-.066*mid)*sin(3.14*t);
                        float ribY=(t-ridge)*10.7+.26*curl+.066*chlorophyll+.037*speckle.x;
                        float veinAA=min(.43,aa.y*9.+aa.x*5.);
                        float capillary=line(fract(ribY)-.5,.009,.041+veinAA)*band(veinAA*1.7);
                        float fan=cos(6.283*ribY)*band(veinAA);
                        float network=texture2D(meadowSky,vec2(.003+.994*t,.003+.994*u)).b-.5;
                        float central=line(mid,.004+.011*(1.-t),.008+aa.x)*band(aa.x*23.);
                        float lip=smoothstep(.86,1.,mid);
                        float aged=smoothstep(.58,.93,age+.24*speckle.z)*max(lip,t*t);
                        float wax=.34*grooves+.54*speckle.y+.38*fine+.42*network;
                        albedo=paint*(.73+.27*t+.23*chlorophyll+.27*wax+.21*(curl-.5)+.055*fan);
                        albedo+=vec3(.18,.115,.029)*smoothstep(.59,.87,chlorophyll+speckle.b*.34)*t;
                        albedo=mix(albedo,vec3(.49,.353,.135),aged*.69);
                        albedo+=vec3(.13,.115,.041)*(.76*capillary*(1.-mid*mid)+central*(1.-.67*t));
                        albedo+=vec3(.04,.029,.007)*lip;
                        float fork=line(fract(3.*ribY+mid*7.+.4*curl)-.5,.018,.092+veinAA)*band(veinAA*3.);
                        float veins=central+.57*capillary*(1.-mid)+.28*fork;
                        float thin=clamp(.65+.33*t+.19*wax-.55*veins,.05,1.);
                        vec4 tissue=texture(botany,vec3(.5+.43*(u-.5),.09+.79*t,4.));
                        float pores=tissue.g-.52*tissue.a;
                        albedo*=1.+.39*pores;
                        relief=.18*wax+.51*veins+.22*network+.062*fan+.41*pores;
                        albedo*=vec3(1.02,.97,.94)*(.94+.095*thin+.062*fork);
                        transmissionTint=mix(vec3(.71,.95,.32),vec3(1.,.66,.25),aged);
                        translucency=.77*thin;
                        anisotropy=.32;
                        n=normalize(n+vec3(.042*wax,.033*capillary,.051*speckle.x));
                        occlusion*=.82+.18*smoothstep(.05,.81,t);
                    }
                    if(m==GRASS){
                        albedo*=.89+.31*t+.20*grooves;
                        albedo+=vec3(.11,.088,.015)*smoothstep(.68,.95,t);
                        occlusion=.72+.28*t;
                        relief=.17*grooves;translucency=.61*t;
                        transmissionTint=vec3(.86,1.,.35);
                    }
                    wrap=m==LEAF?.45:.39;
                    gloss=(m==LEAF?.216:.055)*(1.-.94*night())*band(px*6.);
                }else if(m==ROCK){
                    vec4 rock=outcrop(local*.61,n);
                    float strata=grain(local.xz*1.25+local.y*vec2(.73,3.8));
                    float pit=rock.w-.42;
                    vec3 granite=stoneSample(local*.49,n,vec2(0.,1.));
                    float faceWeight=samplesReady*(1.-smoothstep(10.,35.,dist));
                    n=microNormal(local,n,.024*grainHeight(granite)*faceWeight);
                    albedo=mix(albedo,albedo*.4+granite*vec3(.69,.66,.64),.8*faceWeight);
                    vec3 planes=local*vec3(4.14,3.8,4.14)+rock.xyz*.27+.20*strata;
                    float crystal=dot(n*n,vec3(texture2D(coastGrain,planes.zy).b,
                        texture2D(coastGrain,planes.xz).b,texture2D(coastGrain,planes.xy).b))-.5;
                    float faults=grain(local.xz*3.14+local.y*vec2(.31,.41)+.066*strata);
                    float split=smoothstep(.72,.93,faults+.28*pit);
                    float mica=grain(q*43.+.62*faults);
                    albedo*=1.09+1.21*pit+.24*(strata-.5)+.42*fine+.31*crystal-.43*split
                        +.36*(mica-.5)*band(px*28.);
                    albedo+=vec3(.11,.048,.016)*smoothstep(.34,.75,strata+.18*crystal);
                    float dry=smoothstep(.064,.193,local.y-p[33]+pit*.14+.031*crystal);
                    float moss=smoothstep(.77,1.03,strata+.33*n.y+pit)*dry;
                    albedo=mix(albedo,vec3(.32,.391,.143)*(.91+.78*pit+.28*fine),moss*.52);
                    albedo*=mix(vec3(.58,.50,.44),vec3(1.),dry);gloss+=.41*(1.-dry);
                    relief=.68*pit+.19*crystal-.67*split+.07*fine;
                    n=normalize(n+rock.xyz*(.64-.19*moss));
                }else if(m==STRAW){
                    float bend=u+.0026*sin(37.7*u+2.7*t)+.0007*sin(194.*u+t);
                    float straw=fibre(vec2(284.*bend,3.*t),aa.x*284.);
                    float bunch=fibre(vec2(67.*bend,1.4*t),aa.x*67.);
                    float reed=fibre(vec2(1300.*bend,4.*t),aa.x*1300.);
                    vec4 strawMat=texture2D(heartwood,vec2(.38*t+.12*bunch,bend*8.));
                    albedo*=vec3(.89,.84,.83)*(.9+.16*t+.53*straw+.43*bunch+.31*reed+
                        .58*(strawMat.g-.5)+.29*(strawMat.r-.5)+.13*fine);
                    occlusion*=.62+.38*smoothstep(.12,.49,t);
                    relief=.35*straw+.7*bunch+.19*reed;anisotropy=.53;
                    wrap=.14;
                }else if(m==BARK){
                    float knot=grain(vec2(u*19.,t*9.));
                    float ring=t*34.+.08*sin(u*25.13)+.16*knot+.29*sin(t*19.);
                    float seam=line(fract(ring+.5)-.5,.024,.059)*band(aa.y*34.);
                    float husk=fibre(vec2(u*93.,t*9.+knot),aa.x*93.);
                    albedo*=.77+.37*knot+.064*sin(6.283*ring)*band(34.*aa.y)-.23*seam+.52*husk+.33*fine;
                    float split=fibre(vec2(196.*u+1.7*knot,21.*t),196.*aa.x);
                    float strand=fibre(vec2(433.*u+3.*split,53.*t),433.*aa.x);
                    albedo*=1.+.36*split+.23*strand;
                    vec4 bark=texture2D(heartwood,vec2(2.4*t,u+.013*sin(12.56*t)));
                    albedo=mix(albedo,vec3(dot(albedo,vec3(.38,.51,.11))),.42);
                    vec2 stem=vec2(4.*u+.024*sin(t*24.),8.3*t+.025*sin(u*12.566));
                    float scars=texture2D(coastGrain,stem).r-.5;
                    float scarsFine=texture2D(coastGrain,stem*2.).r-.5;
                    albedo*=1.01+.31*(bark.r-.5)+.21*(bark.g-.5)-.19*bark.a+.66*scars+.23*scarsFine;
                    albedo+=vec3(.14,.07,.009)*smoothstep(.59,.83,grain(q*4.6));
                    float fibreCrack=smoothstep(.71,.91,grain(vec2(u*72.,t*13.)+.35*knot));
                    float lenticel=band(60.*aa.x)*fibreCrack*seam;
                    albedo*=1.-.33*lenticel;
                    relief=.27*husk+.43*scars-.42*seam-.36*lenticel+.17*strand;
                    anisotropy=.28;
                    n=normalize(n+.081*vec3(split,strand-.8*seam,fine));
                    albedo=mix(albedo,vec3(.39,.42,.12),.51*smoothstep(.89,.99,t));
                }else if(m==WICKER){
                    vec2 tile=st*vec2(22.,39.);
                    float weave=mod(floor(tile.x)+floor(tile.y),2.);
                    float cord=mix(fract(tile.x),fract(tile.y),weave);
                    float gap=(.5-abs(cord-.5));
                    albedo*=1.+band(max(aa.x*22.,aa.y*39.))*(.15*sin(3.14*cord)-.27*line(gap,0.,.17)-.08*weave);
                    albedo*=.91+.28*(texture2D(heartwood,vec2(u,t*.56)).g-.5)+.15*fine;
                    relief=.46*sin(3.14*cord)*band(max(aa.x*22.,aa.y*39.));
                    occlusion*=.62+.23*sin(3.14*u);
                }else if(m==ROPE){
                    float helix=6.283*(u*3.-t*42.);
                    albedo*=.84+.13*sin(t*3.14)+.18*fibre(vec2(u*71.,t*18.),aa.x*71.);
                    relief=.48*cos(helix)*band(aa.x*3.+aa.y*42.)+.17*fine;
                    albedo*=.95+.37*relief+.11*fine;
                }else if(m==CLOTH||m==SAIL){
                    float border=min(min(u,1.-u),min(t,1.-t));
                    float stitch=line(border,.004,.009)*band(length(aa)*9.);
                    float canvas=fibre(st*vec2(172.,68.),aa.x*172.+aa.y*68.);
                    float panel=line(fract(u*4.)-.5,.015,.03)*band(aa.x*16.);
                    albedo*=.84+.088*fine-.24*stitch+.16*sin(u*3.14)+.13*canvas-.062*panel;
                    float tension=(1.-u)*sin(32.*t+17.*u)+u*sin(13.*t+22.*u);
                    float crease=.045*tension*band(aa.y*6.);
                    albedo+=.035*sin(25.13*u+.34*t)*band(aa.x*8.)+crease;
                    n=normalize(n+vec3(crease,.063*tension*band(aa.y*9.),0.));
                    float thread=band(aa.x*253.+aa.y*188.)*sin(u*1589.)*sin(1181.*t);
                    relief=.055*thread-.38*stitch+.041*tension;
                    albedo*=1.+.058*thread;
                    translucency=.39;wrap=.29;
                }else if(m==MASONRY){
                    float salt=fibre(q*29.,px*29.)+.51*fine;
                    float row=local.y*6.+.035*salt;
                    vec2 tile=vec2(12.*u+.5*mod(floor(row),2.),row);
                    float grout=1.-smoothstep(.012,.053,min(abs(fract(tile.x+.5)-.5),abs(fract(tile.y+.5)-.5)));
                    float joint=grout*band(px*10.);
                    float streak=grain(vec2(u*109.,local.y*1.9))-.5;
                    float chip=smoothstep(.72,.93,grain(q*9.)+.36*salt+.29*streak);
                    albedo=mix(albedo,vec3(.69,.64,.52),chip*.48);
                    albedo*=.96+.21*salt-.118*joint+.17*(grain(q*3.2)-.5)+.086*streak;
                    n=normalize(n+.059*vec3(salt,fine-joint,-salt));
                }else if(m==OPTIC){
                    float column=line(fract(u*16.)-.5,.024,.059);
                    float beam=sweep(eye.xz,local.x<-13.?1:0);
                    emission=vec3(1.,.72,.35)*(.29+beam*1.35)*(1.-.85*column);
                    gloss=.67;
                }else if(m>=FLOAT&&m<FLOAT+4){
                    float stain=smoothstep(.01,.17,world.y-p[33]);
                    float patina=texture2D(coastGrain,local.xy*5.+local.z).b;
                    float salt=smoothstep(.71,.91,patina+.19*fine);
                    albedo=mix(albedo,vec3(.69,.7,.648),.42*salt+.074);
                    albedo*=.71+.28*stain+.14*fine+.15*(patina-.5);
                    float enamel=1.-abs(paint.r-paint.b);
                    gloss=.56-.36*stain+.21*enamel;
                }else if(m>=GULL){
                    float wing=smoothstep(.074,.17,abs(local.x));
                    float vane=abs(2.*u-1.);
                    float rake=t-.22*vane+.042*sin(5.*t+local.x*9.);
                    float barbAA=(aa.y+.58*aa.x)*49.;
                    float shaft=line(u-.49,.006,.014+aa.x)*band(aa.x*14.);
                    float plume=line(fract(49.*rake+.35*grain(local.xz*123.))-.5,.023,.14+barbAA)*band(barbAA);
                    float feather=wing*smoothstep(-.116,.056,local.z);
                    float down=fibre(vec2(196.*local.x,46.*local.z),px*169.);
                    float trim=smoothstep(.85,1.,t);
                    albedo*=.94+.08*t+.095*down+feather*(.19*shaft-.19*plume+.048*trim);
                    if(paint.b<.4&&paint.r<.4)albedo+=vec3(.57,.61,.62)*trim*wing;
                    relief=.19*down+feather*(.35*shaft-.092*plume);
                    gloss=.115;anisotropy=.62*feather;
                    flowAxis=normalize(vec2(.51*sign(u-.49),1.));
                    translucency=.26*feather;wrap=.28;
                }else if(m==LAMP){
                    float frame=line(fract(u*8.)-.5,.03,.063)*band(aa.x*8.);
                    albedo*=1.-.52*frame;
                    emission=vec3(1.,.51,.13)*(.22+1.24*max(night(),dusk()))*(1.-.82*frame);
                }else if(m==COAL){
                    float heat=grain(q*33.+clockS*.12);
                    float power=distance(world,flames[0].xyz)<.9?burn.x:burn.w;
                    albedo=mix(vec3(.048,.038,.03),albedo,min(1.,power));
                    emission=power*vec3(1.,.26,.025)*(.24+.87*smoothstep(.22,.74,heat));
                }else if(m==BRASS){
                    gloss=.5;
                }else{
                    float warp=grain(st*vec2(4.,3.));
                    vec2 board=vec2(5.*u,t*44.+2.*warp);
                    float oak=m==BOARD?fibre(board,aa.y*44.):
                        fibre(vec2(u*48.+warp,4.*t),aa.x*48.);
                    vec2 wood=m==BOARD?vec2(.89*u,.22*t+.47*local.x):
                        vec2(t*.67+.11*local.y,u*.68+.21*local.z);
                    vec4 timber=texture2D(heartwood,wood);
                    float soak=1.-smoothstep(.04,.40,world.y-p[33]+.08*warp);
                    albedo*=.96+.14*(warp-.5)+.29*oak+.14*fine+
                        .54*(timber.r-.5)+.31*(timber.g-.5)-.17*timber.a-.36*soak;
                    // Pores follow the length of sawn planks. The knot
                    // shears the fibres on either side of the growth ring.
                    bool along=m==BOARD||m==RIG||m==HULL;
                    vec2 uv=along?st:st.yx;
                    vec2 duv=along?aa:aa.yx;
                    vec2 knotUV=(uv-vec2(.31,.57))*vec2(41.,8.);
                    float knot=dot(knotUV,knotUV);
                    float fibreY=uv.y+.043*exp(-knot*.23)*tanh(3.*knotUV.y)+.034*(warp-.5);
                    float phaseY=209.*fibreY+2.3*timber.g+3.1*warp;
                    float rings=sin(phaseY)*band(fwidth(phaseY)*.15915);
                    float grainWidth=fwidth(fibreY);
                    float streak=fibre(vec2(uv.x*19.,fibreY*163.),grainWidth*163.+duv.x*19.);
                    float pores=fibre(vec2(uv.x*53.,fibreY*391.),grainWidth*391.+duv.x*53.);
                    float wear=band(duv.y*39.)*exp(-knot*.55);
                    relief=.23*streak+.14*pores+.068*rings-.34*wear+.17*(timber.r-.5);
                    albedo*=1.+.085*rings+.22*streak+.16*pores-.26*wear;
                    flowAxis=along?vec2(1.,0.):vec2(0.,1.);
                    anisotropy=.52;
                    gloss+=.42*soak+(m==RIG?.16:.054);
                    if(m==BOARD){
                        float bevel=line(abs(t-.5)-.5,.009,.021)*band(aa.y*5.);
                        albedo=mix(albedo,vec3(.655,.591,.514),.21+.28*timber.b);
                        float sunBleach=texture2D(coastGrain,vec2(t*.57+local.x*.63,u*1.04)).r;
                        albedo*=.954+.25*(sunBleach-.5);
                        vec4 wear=texture2D(heartwood,vec2(.47*u-.39,.23*t+local.x*.73));
                        vec4 weather=texture2D(basalt,vec2(.63*u,local.x*.9));
                        albedo*=.97+.39*(weather.b-.42)+.19*(weather.a-.5);
                        float split=smoothstep(.62,.85,wear.g)*smoothstep(.59,.83,timber.g);
                        albedo*=1.-.53*split;
                        n=normalize(n+.12*vec3(weather.r-.5,0.,weather.g-.5));
                        albedo*=1.+.42*(wear.r-.5)+.28*(wear.g-.5)+.27*(wear.b-.5);
                        albedo*=1.-.38*bevel;
                        if(abs(local.y-p[33]-${pier.height})<.002){
                            float across=abs(local.z-(${pier.z}))-${pier.half-.13};
                            float nail=length(vec2(across,(t-.5)*.23));
                            albedo*=.74+.26*smoothstep(.013,.052,nail);
                        }
                    }
                    if(m==WOOD&&abs(n.y)>.99){
                        float radius=length(st-.5)+.028*warp;
                        float rings=sin(187.*radius+1.6*warp);
                        float split=line(abs(u-.4+.057*warp),.003,.009)*smoothstep(.13,.5,radius);
                        albedo=mix(paint,vec3(.75,.678,.568),.33)*
                            (1.07+.106*rings*band(30.*length(aa))+.38*fine-.47*split);
                    }
                    if(m==HULL){
                        albedo=mix(albedo,vec3(.99,.88,.62),line(t-.81,.038,aa.y));
                        float seam=abs(fract(t*6.)-.5);
                        float groove=(1.-smoothstep(.0,.064+aa.y*4.,seam))*band(aa.y*6.);
                        float scuff=texture2D(coastGrain,vec2(12.*u,1.3*t)).b-.5;
                        albedo*=.95+.072*sin(t*37.7)-.43*groove+.24*scuff;
                        albedo=mix(albedo,vec3(.18,.263,.27),.72*(1.-smoothstep(.31,.36,t)));
                        gloss=.41;
                    }
                }
                // Reconstruct relief from the material itself. Attenuate
                // microfacets below one pixel to keep walking shots steady.
                vec3 dx=dFdx(world),dy=dFdy(world);
                vec3 du=cross(dy,n),dv=cross(n,dx);
                float det=dot(dx,du);
                relief+=.26*dot(albedo,vec3(.27,.62,.11));
                vec3 gradient=dFdx(relief)*du+dFdy(relief)*dv;
                float rough=m==BRASS||m==OPTIC?.09:m==ROCK?.93:m==PETAL?.18:.47;
                n=normalize(n-clamp(gradient*sign(det)/max(1.e-7,abs(det)),vec3(-92.),vec3(92.))*
                    (.0046*rough*band(px*14.)));
                float lit=dot(n,sun);
                float sky=visibility(world,.068+.054*(1.-abs(lit)));
                float openSky=sky*cloudLight(world);
                float film=(m==LEAF||m==PETAL||m==GRASS?wetLayer.x:wetLayer.y)*sky;
                float rime=wetLayer.w*sky*smoothstep(.22,.85,n.y)*smoothstep(.0,.08,world.y-p[33]);
                albedo=mix(albedo*(1.-film*.23),vec3(.86,.91,.96),rime);
                gloss=mix(gloss+.32*film*(1.-gloss),.07,rime);
                vec3 bounce=mix(vec3(.85,.54,.27),vec3(.22,.62,.75),1.-smoothstep(-.24,.23,terrain-p[33]));
                vec3 ambient=mix(bounce*.28,vec3(.33,.415,.56),.5+.5*n.y);
                vec3 direct=vec3(1.48,1.31,1.04)*max(0.,lit);
                // Diffuse and GGX specular in linear light. A leaf also
                // transmits warm light on the side facing away from the sun.
                float forward=pow(max(0.,dot(-eye,sun)),4.);
                direct+=transmissionTint*max(0.,-lit)*(wrap+translucency*(.91+1.57*forward));
                vec3 h=normalize(eye+sun);
                float nv=clamp(dot(n,eye),.002,1.),nh=clamp(dot(n,h),0.,1.);
                float nl=max(0.,lit);
                float alpha=mix(.54,.088,clamp(gloss*1.6,0.,1.));
                // Broaden glints when a pixel spans a distribution of normals.
                vec3 nx=dFdx(n),ny=dFdy(n);
                float variance=min(.16,.18*(dot(nx,nx)+dot(ny,ny)));
                float a2=alpha*alpha+variance;
                alpha=sqrt(a2);
                // UV-oriented highlight. Degenerate caps use an isotropic
                // lobe, and unresolved fibres converge to the same limit.
                vec2 across=vec2(-flowAxis.y,flowAxis.x);
                vec3 tangent=dx*dot(dFdy(st),across)-dy*dot(dFdx(st),across);
                tangent-=n*dot(n,tangent);
                float lt=dot(tangent,tangent);
                tangent*=inversesqrt(max(lt,1.e-24));
                float stretch=1.+anisotropy*band(px*42.)*smoothstep(1.e-24,1.e-18,lt);
                float ht=dot(h,tangent),hb=dot(h,cross(n,tangent));
                float f=1.+nh*nh*(a2-1.)+ht*ht*(stretch-1.)+hb*hb*(1./stretch-1.);
                float fresnel=.032+.968*pow(1.-clamp(dot(eye,h),0.,1.),5.);
                float visibilityTerm=.5/max(.01,nl*mix(nv,1.,alpha)+nv*mix(nl,1.,alpha));
                float spec=nl*visibilityTerm*fresnel*a2/max(.0001,f*f);
                vec3 radiance=albedo*albedo*(ambient+direct*openSky*(1.-fresnel));
                vec3 env=reflect(-eye,n);
                float wetEdge=.038+.41*pow(1.-nv,5.);
                radiance+=ambient*gloss*wetEdge*(.42+.58*max(env.y,0.))*sky;
                vec3 reflectedSun=vec3(1.,.949,.844)*min(12.,spec)*openSky;
                if(m==BRASS){
                    // Metal reflects coloured light in the highlight and the
                    // environment. The underside sees warm sand and cool water.
                    vec3 F=mix(paintLight(albedo),vec3(1.),pow(1.-nv,5.));
                    vec3 panorama=mix(.41*paintLight(bounce),paintLight(skyScatter(env,observer.w,1.)),
                        smoothstep(-.24,.24,env.y));
                    radiance=F*(panorama*(.31+.69*sky)+4.8*reflectedSun);
                }else radiance+=reflectedSun*(.16+gloss);
                vec3 c=radiance*paintLight(tint())*occlusion+2.25*paintLight(emission);
                c+=paintLight(albedo)*lamplight(world);
                gl_FragColor=vec4(aerial(c,-eye,dist),reflected?1.:float(min(m+1,20))*(5./255.));
            }`});
    return {cast,shader};
}

function shadowPass(caster,fixedCount,uniforms,target,shadows){
    const geo=caster.geometry;
    // The full coast occupies the first span of the shared index. Refresh
    // its slow leaf sway at sub-texel intervals, but cast the moving hull,
    // birds and floats on every frame. Never blend in an old moving shadow.
    const shade=new T.WebGLRenderTarget(shadowSize,shadowSize,{format:T.RedFormat,depthBuffer:false});
    const occluders=new T.Scene();
    const restore=new T.Mesh(new T.PlaneGeometry(2,2),new T.ShaderMaterial({
        uniforms:{fixedShade:{value:shade.texture}},depthWrite:false,depthTest:false,
        vertexShader:`void main(){gl_Position=vec4(position.xy,0.,1.);}`,
        fragmentShader:`uniform sampler2D fixedShade;
            void main(){gl_FragColor=texelFetch(fixedShade,ivec2(gl_FragCoord.xy),0);}`
    }));
    restore.frustumCulled=false;
    restore.renderOrder=-1;
    occluders.add(restore,caster,shadows);
    let lastShade=-Infinity,lastSun=NaN;
    return (renderer,camera)=>{
        const t=uniforms.clockS.value,sun=uniforms.shadowSlope.value.y;
        if(Math.abs(t-lastShade)>=.095||sun!==lastSun){
            lastShade=t;lastSun=sun;
            geo.setDrawRange(0,fixedCount);
            renderer.setRenderTarget(shade);
            renderer.render(caster,camera);
            geo.setDrawRange(fixedCount,geo.index.count-fixedCount);
        }
        renderer.setRenderTarget(target);
        renderer.render(occluders,camera);
    };
}
