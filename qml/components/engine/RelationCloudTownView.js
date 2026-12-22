// The same footprints, holes and heights are used in both display paths.
// Positions stay local to the patch in metres until the final scale change.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {visitTown,heightSources,localTown,latTile,cityWindow} from './RelationCloudBuiltAtlas.js';

const colours=[
    // walls, roof, street, path, rail, water, arterial, shadow
    [0x498c9b,0xadeadc,0x285365,0x44877c,0x607a93,0x095580,0xfcc576,0x1b4159],
    [0xc6ba9e,0xfffcf0,0x807d72,0xcfbe95,0x564744,0x188cc1,0xf0cd91,0x6a6560],
    [0x805824,0xffca53,0x338c9f,0x194e62,0x785473,0x063e60,0x49ddee,0x422a12],
    [0xb69b77,0x776b64,0x545353,0x978264,0x554847,0x0d6083,0x686663,0x493836]
];
const widths=[0,0,0,0,0,0,0,0,15,9,5.4,1.8,2.1,0,8,2];
function townGeometry(tiles,frame,half,at,style,minSize,waterWeight=()=>0,stage=at){
    const palette=colours[style].map(c=>new T.Color(c)),color=new T.Color();
    const points=[],tints=[],faces=[],records=[],directions=[],levels=[];
    let houses=0,streets=0,lakes=0;
    function put(x,y,z,c,t=1,wall=0,u=0,v=0){
        levels.push(wall);directions.push(u,v);
        points.push(x,y,z);
        tints.push(c.r*t,c.g*t,c.b*t);
        return points.length/3-1;
    }
    function quad(i){faces.push(i,i+1,i+2,i,i+2,i+3);}
    function stripe(a,b,k,bridge){
        const x=b[0]-a[0],z=b[1]-a[1],d=Math.hypot(x,z);
        if(d<.02)return;
        const water=k>12;
        const width=.5*Math.max(widths[k],.54*minSize),dx=z*width/d,dz=-x*width/d;
        const lift=k===12?.36:k<=9?.26:water?.09:.18;
        const tint=palette[water?5:k===11?3:k===12?4:k<10?6:2];
        const steps=Math.max(1,Math.ceil(d/Math.max(6,half/85)));
        for(let i=0;i<=steps;i++){
            const t=i/steps,u=a[0]+x*t,v=a[1]+z*t;
            // A street can connect opposite banks without a bridge tag.
            // Separate that path from the water for legibility. This
            // drawing offset is not a surveyed bridge clearance.
            const wet=water?0:waterWeight(u,v);
            const y=at(u,v,true)+lift+(bridge?2.8:1.75*wet);
            // Carry road coordinates in the otherwise unused wall UVs.
            const road=style===3&&k>=8&&k<=10;
            const along=road?(10-k)*4096+Math.min(t*d,4095.9):0;
            const j=put(u-dx,y,v-dz,tint,1,0,along,road?-32-width:0);
            put(u+dx,y,v+dz,tint,1,0,along,road?-32+width:0);
            if(i)faces.push(j-2,j,j+1,j-2,j+1,j-1);
        }
        streets++;
    }
    function solid(rings,kind,base,top){
        const green=kind>=32,water=kind===13||green;
        const paths=rings.map(path=>path.map(p=>new T.Vector2(p[0],p[1])));
        const triangles=T.ShapeUtils.triangulateShape(paths[0],paths.slice(1));
        if(!triangles.length)return;
        // Face ranges support picking one structure in this merged mesh.
        const first=points.length/3,begin=faces.length/3;
        let x=0,z=0;
        for(const v of paths[0]){x+=v.x;z+=v.y;}
        x/=paths[0].length;z/=paths[0].length;
        const centre=water?0:at(x,z,true);
        const shade=water?1:.87+.13*Math.min(1,top/36);
        const roof=green?new T.Color(style===2?0x2a7759:kind===48?0x1e684f:kind===64?0x559860:0x5ea771):palette[water?5:1];
        for(const path of paths)for(const v of path)
            put(v.x,green?at(v.x,v.y)+.025:water?stage(v.x,v.y)+.075:centre,v.y,roof,shade,top);
        for(const [a,b,c] of triangles)faces.push(first+a,first+c,first+b);
        if(water){lakes++;return;}
        for(const path of rings){
            // Exterior is clockwise in Mercator screen coordinates.
            // The unbuffered tile edge bounds each clipped footprint.
            let offset=0;
            for(let i=0,j=path.length-1;i<path.length;j=i++){
                const [u,v]=path[j],[p,q]=path[i],d=Math.hypot(u-p,v-q);
                if(d<.002)continue;
                const low=base>0?base:-Math.min(4,top);
                const bottom=base?centre:Math.min(centre,at(u,v,true),at(p,q,true));
                const tint=color.copy(palette[0]).lerp(palette[1],.22*Math.min(1,top/40));
                const start=put(u,bottom,v,palette[7],.88,low,offset,low);
                put(u,centre,v,tint,shade,top,offset,top);
                put(p,centre,q,tint,shade,top,offset+d,top);
                put(p,bottom,q,palette[7],.88,low,offset+d,low);
                quad(start);offset+=d;
            }
        }
        records.push(begin,faces.length/3,kind,top,base);
        houses++;
    }
    visitTown(tiles,frame,half,minSize,solid,stripe);
    if(!points.length)return;
    return {points:new Float32Array(points),tints:new Float32Array(tints),
        faces:points.length>196602?new Uint32Array(faces):new Uint16Array(faces),
        levels:new Float32Array(levels),records:new Float32Array(records),
        directions:new Float32Array(directions),houses,streets,lakes,half,style};
}
export function townMesh(tiles,frame,half,at,style,minSize){
    return townObject(townGeometry(tiles,frame,half,at,style,minSize));
}
export function townObject(geometry){
    if(!geometry)return;
    const {points,tints,faces,levels,directions,records:ns,houses,streets,lakes,half,style}=geometry;
    const flight=style===3;
    const geom=new T.BufferGeometry();
    geom.setAttribute('position',new T.BufferAttribute(points,3));
    geom.setAttribute('color',new T.BufferAttribute(tints,3));
    geom.setAttribute('uv',new T.BufferAttribute(directions,2));
    geom.setIndex(new T.BufferAttribute(faces,1));
    // Keep only the ground exaggerated. Roof heights remain in true metres,
    // also during a zoom. Use the same positions for ray intersection.
    const pos=geom.attributes.position,unscaled=levels.map((_,k)=>points[k*3+1]);
    const settings={axle:{value:new T.Vector4()},lamp:{value:new T.Vector4()},limit:{value:half},centre:{value:new T.Vector2()},angle:{value:new T.Vector2(1,0)}};
    const material=new T.MeshLambertMaterial({vertexColors:true,side:T.DoubleSide});
    material.onBeforeCompile=shader=>{
        for(const name in settings)shader.uniforms['town_'+name]=settings[name];
        const header='varying vec3 townPoint;\nvarying vec2 facade;\n';
        shader.vertexShader=header+shader.vertexShader.replace('#include <begin_vertex>',
            '#include <begin_vertex>\n townPoint=position; facade=uv;');
        shader.fragmentShader=header+'uniform float town_limit;uniform vec2 town_centre,town_angle; uniform vec4 town_axle,town_lamp;\n'+
            shader.fragmentShader.replace('#include <color_fragment>',`
                #include <color_fragment>
                vec2 a=town_angle;
                vec2 d=mat2(a.x,a.y,-a.y,a.x)*townPoint.xz+town_centre;
                if(max(abs(d.x),abs(d.y))>town_limit)discard;
                ${flight?`
                if(facade.y< -12.){
                    float across=abs(facade.y+32.);
                    float longitudinal=facade.x;
                    float halfLane=longitudinal>=8192.?7.5:longitudinal>=4096.?4.5:2.7;
                    float along=mod(longitudinal,4096.);
                    float blurRoad=clamp(fwidth(across)*.7,.012,.34);
                    float centre=(1.-smoothstep(.064,.064+blurRoad,across))*step(3.,mod(along,7.));
                    float edge=1.-smoothstep(.088,.088+blurRoad,abs(across-halfLane+.22));
                    float wheel=exp(-pow(abs(across-.59*halfLane)*1.95,2.));
                    diffuseColor.rgb*=1.08-.21*wheel;
                    diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.69,.66,.57),
                        (.84*centre+.72*edge)*(1.-smoothstep(.09,.34,blurRoad)));
                    vec2 local=townPoint.xz-town_axle.xy;
                    vec2 pos=abs(vec2(dot(local,town_axle.zw),dot(local,vec2(-town_axle.w,town_axle.z))));
                    if(town_lamp.w>0.){
                        diffuseColor.rgb*=.37+.63*smoothstep(.72,1.35,max(pos.x/town_lamp.w,pos.y));
                        vec2 rim=vec2(max(0.,pos.x-town_lamp.w+.36),pos.y-.91);
                        diffuseColor.rgb+=town_lamp.rgb*1.74*exp(-4.75*dot(rim,rim));
                    }
                }else{
                vec2 cells=facade/vec2(3.35,3.10);
                vec2 blur=min(vec2(.6),fwidth(cells));
                vec2 t=abs(fract(cells)-.54);
                vec2 f=1.-smoothstep(vec2(.21)-blur*.3,vec2(.26)+blur*.45,t);
                float glass=f.x*f.y;
                float mean=.25*smoothstep(.04,.5,length(blur));
                diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.08,.15,.19),
                    .68*max(mean,glass*(1.-4.*mean))); }`:''}
            `);
    };
    material.customProgramCacheKey=()=>flight?'town-flight':'town-map';
    const obj=new T.Mesh(geom,material);
    const info=obj.userData={town:true,houses,streets,lakes,half,style,settings,
        hit(face){
            let i=0,j=ns.length/5;
            while(i<j){
                const m=(i+j)>>1,k=m*5;
                if(face<ns[k])j=m;
                else if(face>=ns[k+1])i=m+1;
                else return {source:heightSources[ns[k+2]&3],top:ns[k+3],base:ns[k+4]};
            }
        },
        reshape(amp){
            if(amp===info.amp)return;
            info.amp=amp;
            for(let k=0;k<levels.length;k++)pos.setY(k,unscaled[k]*amp+levels[k]);
            pos.needsUpdate=true;
            geom.computeVertexNormals();geom.computeBoundingSphere();
        }
    };
    info.reshape(1);
    return obj;
}

// Bilinear interpolation of the exact elevation samples used by the chart.
// Water streets and bridges use the surface elevation, not the bed.
export function levelAt(w,n,data,x,z,radius){
    const k=n+1;
    const u=Math.max(0,Math.min(n,(.5+x/w)*n)),v=Math.max(0,Math.min(n,(.5+z/w)*n));
    const i=Math.min(n-1,Math.floor(u)),j=Math.min(n-1,Math.floor(v)),a=j*k+i;
    const h=p=>data[p];
    return ((1+i-u)*h(a)+(u-i)*h(a+1))*(1+j-v)+((1+i-u)*h(a+k)+(u-i)*h(a+k+1))*(v-j)
        -(x*x+z*z)/(2*radius);
}
// A large harbour polygon is triangulated from vertices on shore.
// The closest dry cell can be a high bank. Estimate its water level
// only from wet samples and preserve a separate channel for the bed.
function shoreline(w,n,data,wet,x,z,radius){
    const u=(.5+x/w)*n,v=(.5+z/w)*n;
    let low=Infinity,best=Infinity,value;
    for(let j=Math.max(0,Math.ceil(v-2));j<=Math.min(n,v+2);j++){
        for(let i=Math.max(0,Math.ceil(u-2));i<=Math.min(n,u+2);i++){
            const k=j*(n+1)+i,d=(u-i)**2+(v-j)**2;
            if(d<=2.25)low=Math.min(low,data[k]);
            if(!wet[k]||d>=best)continue;
            best=d;value=data[k];
        }
    }
    return Math.min(value??low,low)-(x*x+z*z)/(2*radius);
}
// No scene graph, camera or live session object crosses the worker boundary.
// A superseded build is dropped. At most one waiting request is retained.
function generate(input){
    const {up,radius,east,w,n,samples,wet,style,minSize,tiles}=input;
    const frame=localTown(up,radius,east);
    const over=wet?(x,z)=>levelAt(w,n,wet,x,z,Infinity):undefined;
    const stage=wet?(x,z)=>shoreline(w,n,samples,wet,x,z,radius):undefined;
    return townGeometry(tiles,frame,w*.5,(x,z)=>levelAt(w,n,samples,x,z,radius),style,minSize,over,stage);
}
if(globalThis.location?.href===import.meta.url&&typeof document==='undefined'){
    self.onmessage=({data})=>{
        try{
            const m=generate(data);
            postMessage({m},m?[m.points.buffer,m.tints.buffer,m.faces.buffer,m.levels.buffer,
                m.records.buffer,m.directions.buffer]:[]);
        }catch{postMessage({error:true});}
    };
}
export function townBatch(){
    let worker,current,queue;
    const cancel=()=>{
        queue?.done();queue=null;current?.done();current=null;
        if(worker){worker.terminate();worker=null;}
    };
    function start(){
        if(current||!queue)return;
        current=queue;queue=null;
        try{
            if(!worker){
                worker=new Worker(import.meta.url,{type:'module'});
                worker.onmessage=({data})=>{
                    const job=current;
                    current=null;
                    if(!job)return;
                    if(data.error)job.fail(Error('Stadsgeometri'));
                    else job.done(data.m);
                    start();
                };
                worker.onerror=()=>{
                    current?.fail(Error('Stadsgeometri'));
                    cancel();
                };
            }
            worker.postMessage(current.input);
        }catch(e){current.fail(e);cancel();}
    }
    function run(input){
        input.tiles=Array.from(input.tiles).filter(Boolean).map(({x,y,n,layer,raw,data,info})=>
            ({x,y,n,layer,raw,data,info}));
        if(!input.tiles.length)return Promise.resolve();
        if(typeof Worker==='undefined')return Promise.resolve(generate(input));
        return new Promise((done,fail)=>{
            if(queue)queue.done();
            queue={input,done,fail};
            start();
        });
    }
    return {run,cancel};
}

export function release(m){
    if(!m)return;
    m.removeFromParent();m.geometry.dispose();m.material.dispose();
}
export function townChart(refresh){
    const area=cityWindow(refresh),batch=townBatch();
    let mesh=null,prev,version='',timer=0,request='',ready=false,building='',failed=false;
    const later=(key)=>{
        if(key===request)return;
        request=key;ready=false;
        clearTimeout(timer);
        timer=setTimeout(()=>{ready=true;refresh();},88);
    };
    function clear(){
        if(mesh||prev||request){
            release(mesh);mesh=null;prev=null;request=version=building='';clearTimeout(timer);batch.cancel();
        }
        area.update(0,0,0,1);
    }
    function prepare(frame){
        const {sc,w}=frame;
        if(!sc.surface||sc.body.name!=='jorden'||w>9200){clear();return 0;}
        const basis=localTown(sc.up,sc.body.radius);
        sc.urban=area;
        return area.update(basis.lon,basis.lat,Math.max(120,w*.72),basis.radius);
    }
    function draw(d,frame,world){
        const {sc,w,full,style,revision}=frame;
        if(!d||!sc.urban||w<7){if(mesh)mesh.visible=false;return;}
        const a=Math.atan2(sc.up[2],-sc.up[0]),east=[Math.sin(a),0,Math.cos(a)];
        const along=u=>u[0]*east[0]+u[2]*east[2];
        const e=[along(sc.localAxes[0]),along(sc.localAxes[2])];
        const basis=localTown(sc.up,sc.body.radius,e);
        const id=frame.townRevision;
        const signature=[style,revision,id,full].join(':');
        const center=prev?basis.point(prev.lon/360+.5,latTile(prev.lat,1),1):[0,0];
        const dx=Math.hypot(...center),dw=Math.abs(Math.log((prev?.w||w)/w));
        if(version!==signature||dw>.007||dx>Math.max(.05,w*.002)){
            later([signature,basis.lat.toFixed(7),basis.lon.toFixed(7),w.toPrecision(4)].join('/'));
            if(ready&&!area.pending&&building!==request){
                const key=building=request;
                const next={lon:basis.lon,lat:basis.lat,w,mid:d.mid,angle:Math.atan2(e[1],e[0])};
                // [2] is the bed in the relief chart. [4] stores the
                // corresponding stage, which can be above sea level.
                const samples=Float32Array.from(d.data,s=>(s[3]<0?s[4]:s[2])-d.mid);
                const wet=Uint8Array.from(d.data,s=>s[3]<0?1:0);
                batch.run({tiles:area.tiles,up:sc.up,radius:basis.radius,east:e,w,n:d.n,samples,wet,
                    style,minSize:w/(full?530:185)}).then(data=>{
                    if(key!==request)return;
                    const fresh=townObject(data);
                    release(mesh);mesh=fresh;
                    if(mesh)world.add(mesh);
                    prev=next;version=signature;failed=false;building='';refresh();
                }).catch(()=>{if(key===request){failed=true;refresh();}});
            }
        }
        if(failed)frame.urbanError=true;
        if(area.missing)frame.urbanError=true;
        if(!mesh)return;
        const delta=Math.atan2(e[1],e[0])-prev.angle;
        const [x,z]=center;
        const alpha=frame.tile*Math.min(1,(w-7)/19,(9200-w)/2300);
        mesh.visible=alpha>0&&Math.hypot(x,z)<.71*(prev.w+w)&&Math.abs(Math.log(prev.w/w))<2.1;
        if(!mesh.visible)return;
        const m=mesh.userData;
        m.settings.centre.value.set(x,z);m.settings.limit.value=w*.5;
        m.settings.angle.value.set(Math.cos(delta),Math.sin(delta));
        m.reshape(d.amp);
        mesh.scale.setScalar(1/w);mesh.rotation.y=-delta;
        mesh.position.set(x/w+frame.pan[0],frame.zero+(prev.mid-d.mid)*d.amp/w+frame.pan[1],z/w+frame.pan[2]);
        mesh.material.transparent=true;mesh.material.opacity=alpha;
        mesh.renderOrder=2;
        frame.urban=m;
    }
    function pick(ray,frame){
        if(!mesh?.visible||!frame.urban)return;
        const m=mesh.userData;
        for(const hit of ray.intersectObject(mesh,false)){
            const x=hit.point.x-frame.pan[0],z=hit.point.z-frame.pan[2];
            if(Math.abs(x)>.5||Math.abs(z)>.5)continue;
            const building=m.hit(hit.faceIndex);
            if(building)return {...hit,building};
            return;
        }
    }
    return {prepare,draw,clear,pick,close(){clear();area.close();}};
}
