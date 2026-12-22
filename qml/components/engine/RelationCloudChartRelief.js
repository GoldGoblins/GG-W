// The same dimensionless geometry is used in the pocket and full charts.
// Only height is exaggerated, by a labelled factor. Contours use unscaled
// signed heights, including the submerged bed. No sea-level clipping.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {surfaceSample,surfacePoint,surfaceTarget,miniatures,ramp,bound,chartStep,norm,unit,global,local,
    vadd,vmul,vdot,turn,xyz} from './RelationCloudChartSpace.js';
import {localCover,coverName,coverWindow,coverColour} from './RelationCloudLandCover.js';
import {townChart} from './RelationCloudTownView.js';
import {densityVolume} from './RelationCloudChartVolume.js';
import {ly,bodyFrame,surfaceRadius} from './RelationCloudCosmos.js';
import {microRelief,envelope} from './RelationCloudSurface.js';
import {leafView} from './RelationCloudLeafView.js';
import {materialAt} from './RelationCloudChartSample.js';

const vertexShader=`
attribute vec3 survey,landTint;
varying vec3 tint;
varying vec3 field,viewP;
void main(){
    field=survey;tint=landTint;
    vec4 p=modelViewMatrix*vec4(position,1.);
    viewP=p.xyz;
    gl_Position=projectionMatrix*p;
}`;
const fragmentShader=`
varying vec3 field,viewP;
uniform float style,opacity,layer,globe;
uniform vec3 matter;
varying vec3 tint;
float rule(float x){
    float d=abs(fract(x+.5)-.5);
    float w=max(.0001,fwidth(x));
    return (1.-smoothstep(.0,.85*w,d))*(1.-smoothstep(.42,.85,w))*smoothstep(.0001,.004,w);
}
void main(){
    vec3 n=normalize(cross(dFdx(viewP),dFdy(viewP)));
    float light=dot(n,normalize(vec3(-.5,.75,.45)))*.32+.76;
    float edge=pow(1.-abs(n.z),2.);
    float f=clamp(field.x,0.,1.);
    float m=field.z;
    float c=field.y;
    float line=rule(c)+.58*rule(c*.2);
    float land=step(-.5,m);
    float stone=step(1.5,m);
    vec3 sea=mix(vec3(.105),vec3(.36),pow(f,1.9));
    vec3 dry=mix(vec3(.39,.38,.35),vec3(.77,.74,.66),smoothstep(.1,.77,f));
    dry=mix(dry,vec3(.98,.81,.49),smoothstep(.72,1.,f));
    vec3 base=mix(sea,mix(dry,matter*(.65+.65*f),stone),land);
    vec3 ink=mix(vec3(.56,.54,.51),mix(vec3(.72,.58,.35),vec3(1.,.83,.5),f),land);
    if(style==1.){
        base=mix(mix(vec3(.09,.13,.16),vec3(.34,.52,.56),f),
            mix(mix(vec3(.27,.57,.40),vec3(.92,.89,.73),f),matter*(.57+.8*f),stone),land);
        ink=vec3(.93,.88,.77);
    }
    if(style==2.){
        base=mix(vec3(.07),vec3(.15,.13,.1),land);
        ink=mix(vec3(.54),mix(vec3(.68,.48,.21),vec3(1.,.9,.63),f),land);
    }
    if(style!=2.&&length(tint)>.01){
        float amount=style==1.?.84:.18;
        base=mix(base,tint*(.81+.29*f),amount*land);
    }
    if(layer>.5){
        base=mix(base,vec3(.08),.54);
        if(style==1.)base=mix(base,vec3(.22),.42);
    }
    float strength=style==1.?.2:style==2.?1.:.74;
    vec3 col=base*light*(style==0.?.57:1.)+ink*min(1.4,line)*strength;
    if(globe>.5)col+=vec3(.34,.31,.26)*edge;
    else col+=vec3(.16,.14,.12)*edge;
    gl_FragColor=vec4(col,opacity);
}`;
function surveyMesh(g,layer,style,globe,matter){
    const uniforms={style:{value:style},layer:{value:layer},globe:{value:Number(globe)},opacity:{value:1},
        matter:{value:new T.Vector3((matter>>16)/255,(matter>>8&255)/255,(matter&255)/255)}};
    const m=new T.ShaderMaterial({vertexShader,fragmentShader,uniforms,transparent:true,
        side:globe?T.FrontSide:T.DoubleSide});
    m.forceSinglePass=true;
    const mesh=new T.Mesh(g,m);
    mesh.renderOrder=layer;
    return mesh;
}
function addTint(tints,sc,u,coarse){
    const c=coverColour[localCover(sc.cover,u,null,coarse)]??0;
    tints.push((c>>16)/255,(c>>8&255)/255,(c&255)/255);
}
function geometry(points,fields,faces,tints=null){
    const g=new T.BufferGeometry();
    g.setAttribute('position',new T.Float32BufferAttribute(points,3));
    g.setAttribute('survey',new T.Float32BufferAttribute(fields,3));
    g.setAttribute('landTint',new T.Float32BufferAttribute(tints??new Float32Array(points.length),3));
    g.setIndex(faces);return g;
}
function plate(scene,w,style,n,extent){
    const {body:o}=scene,f=surfaceSample(scene),data=[],points=[],fields=[],faces=[],tints=[],k=n+1;
    const fine=ramp(.046,.005,w);
    const mat=fine?materialAt(scene,scene.focus?.extract):null;
    const sampled=mat&&!['unknown','star','gas','air'].includes(mat.type);
    const grain=sampled?mat.grain:0;
    const water=mat?.type==='water',centreHeight=sampled?f(scene.up,w/n,{}):0;
    const u0=vmul(scene.up,o.radius),seed=o.index*17+2;
    const base=sampled?microRelief(...u0,seed,w/n,grain):0;
    function profile(u,x,z){
        const h=f(u,w/n,info);
        if(!sampled)return h;
        // The global DEM and the coastal mesh have finite resolution.
        // At the selected point switch to a local material example.
        // Remove the coarse slope below the extent of the sample.
        const rough=microRelief(...vmul(u,o.radius),seed,w/n,grain)-base;
        const fluid=.014*w*Math.sin(13*x+4*z)*Math.cos(11*z);
        const delta=water?fluid:bound(rough,-.23*w,.23*w);
        return (h-centreHeight)*(1-fine)+centreHeight+fine*delta;
    }
    let top=-Infinity,bottom=Infinity;
    const info={};
    for(let i=0;i<=n;i++)for(let j=0;j<=n;j++){
        const x=(j/n-.5),z=(i/n-.5);
        const u=surfacePoint(scene,x*w,z*w);
        const h=profile(u,x,z);
        if(scene.cover&&!sampled)addTint(tints,scene,u,w>125000);
        const level=info.water?h-info.base:h;
        top=Math.max(h,top);bottom=Math.min(h,bottom);
        data.push([x,z,h,sampled?(water?-1:0):info.water?-1:o.index===0||o.name==='jorden'?0:2,level]);
    }
    const relief=Math.max(.0000001*w,top-bottom);
    const mid=data[n/2*k+n/2][2];
    const amp=extent||style===1?1:1+Math.min(11,Math.max(0,.204*w/relief-1))*ramp(.0004,.026,relief/w);
    const step=chartStep(Math.max(.004*w,relief),n>70?26:15),floor=Math.min((bottom-mid)*amp/w-.036,-.052);
    const curvature=(x,z)=>-w*(x*x+z*z)/(2*o.radius);
    function vertex(x,z,h){
        const height=(h-mid)*amp/w;
        if(!extent){points.push(x,height+curvature(x,z),z);return;}
        const angle=Math.hypot(x,z)*w/o.radius;
        const factor=(angle?Math.sin(angle)/angle:1)*(1+h/o.radius);
        points.push(x*factor,height-2*Math.sin(angle/2)**2*(o.radius+h)/w,z*factor);
    }
    for(const [x,z,h,kind] of data){
        vertex(x,z,h);
        fields.push((h-bottom)/relief,(h-mid)/step+(mid%step)/step,kind);
    }
    for(let i=0;i<n;i++)for(let j=0;j<n;j++){
        const b=i*k+j;
        faces.push(b,b+k,b+1,b+1,b+k,b+k+1);
    }
    const group=new T.Group();
    group.userData={mid,amp,step,floor,data,n,w,source:scene,grain:!!sampled};
    if(extent){
        // Continue the central regular grid with coarser rings. The first
        // strip shares its indices with the grid used by buildings and roads.
        // Sample along great circles out to the far side of the visible cap.
        const edge=[];
        for(let i=0;i<n;i++)edge.push(i);
        for(let i=0;i<n;i++)edge.push(i*k+n);
        for(let i=0;i<n;i++)edge.push(n*k+n-i);
        for(let i=0;i<n;i++)edge.push((n-i)*k);
        let last=edge;
        const far=Math.min(extent,2.1*o.radius/w);
        for(let ring=1;ring<=18;ring++){
            const next=[],t=(ring/18)**2;
            for(const index of edge){
                const [a,b]=data[index],d=Math.hypot(a,b);
                const r=1+(far/d-1)*t,x=a*r,z=b*r;
                const u=surfacePoint(scene,x*w,z*w);
                const h=profile(u,x,z);
                next.push(points.length/3);
                vertex(x,z,h);
                if(tints.length)addTint(tints,scene,u,w>125000);
                fields.push((h-bottom)/relief,(h-mid)/step+(mid%step)/step,
                    sampled?(water?-1:0):info.water?-1:o.index===0||o.name==='jorden'?0:2);
            }
            for(let i=0;i<edge.length;i++){
                const j=(i+1)%edge.length;
                faces.push(last[i],last[j],next[i],next[i],last[j],next[j]);
            }
            last=next;
        }
        group.add(surveyMesh(geometry(points,fields,faces,tints.length?tints:null),0,style,false,o.colour));
        return group;
    }
    const walls=[],wallFields=[],edges=[];
    for(let i=0;i<n;i++)for(const [a,b] of [[i,i+1],[n*k+i,n*k+i+1],[k*i,k*(i+1)],[k*i+n,k*(i+1)+n]]){
        const start=walls.length/3;
        for(const at of [a,b]){
            const [x,z,h,kind]=data[at];
            for(const y of [points[3*at+1],floor+curvature(x,z)]){
                walls.push(x,y,z);
                const r=(y-curvature(x,z))*w/amp;
                wallFields.push((r+mid-bottom)/relief,r/step+(mid%step)/step,kind);
            }
        }
        edges.push(start,start+2,start+1,start+1,start+2,start+3);
    }
    group.add(surveyMesh(geometry(walls,wallFields,edges),1,style,false,o.colour),
        surveyMesh(geometry(points,fields,faces,tints.length?tints:null),0,style,false,o.colour));
    return group;
}

// A single low-poly crown per instance. The trunk and fronds are aligned
// with the sampled root and crown of the original island tree.
function crownGeometry(){
    const pos=[],faces=[];
    for(let i=0;i<13;i++){
        const a=i*2.4,age=1-i/12,r=(.56-.009*i)*(.61+.39*Math.sqrt(age));
        const start=pos.length/3;
        for(let j=0;j<=4;j++){
            const t=j/4,b=a+.2*t;
            const y=r*((.12+.59*(1-age))*Math.sin(2.14*t)-(.84*age+.06)*t*t);
            const c=Math.cos(b),s=Math.sin(b);
            for(const sign of [-1,0,1]){
                const z=sign*(.01+.08*Math.sin(t*Math.PI));
                pos.push(t*r*c-z*s,y-.48*Math.abs(z),t*r*s+z*c);
            }
            if(j)for(let k=0;k<2;k++){
                const m=start+3*j+k;faces.push(m-3,m-2,m,m,m-2,m+1);
            }
        }
    }
    const g=new T.BufferGeometry();
    g.setAttribute('position',new T.Float32BufferAttribute(pos,3));
    g.setIndex(faces);g.computeVertexNormals();return g;
}
function shape(name){
    if(name==='fronds')return crownGeometry();
    if(name==='stone'||name==='tree')return new T.IcosahedronGeometry(.52,name==='stone'?1:0);
    if(name==='sail'){
        const g=new T.BufferGeometry();
        g.setAttribute('position',new T.Float32BufferAttribute([0,0,0,1,0,.1,.51,0,.18,0,1,0],3));
        g.setIndex([0,2,3,2,1,3]);g.computeVertexNormals();return g;
    }
    if(name==='hull')return new T.SphereGeometry(.5,12,6);
    if(name==='roof')return new T.CylinderGeometry(.16,.5,1,4,1,false,Math.PI/4);
    if(name==='conic')return new T.CylinderGeometry(.04,.5,1,12);
    if(name==='tower')return new T.CylinderGeometry(.43,.5,1,16);
    if(name==='post')return new T.CylinderGeometry(.32,.5,1,7);
    if(name==='drum'||name==='light')return new T.CylinderGeometry(.5,.5,1,16);
    return new T.BoxGeometry();
}


// Construct solid landmarks, roofs and streets as batches, not as one
// draw call per house. Keep the vertical exaggeration out of wall heights.
function models(group,style){
    const {w,amp,mid,source:sc}=group.userData;
    if(w<.075)return;
    const batches=new Map(),xform=new T.Object3D();
    const pos=p=>[p[0]/w,(p[1]+sc.alt-mid)*amp/w,p[2]/w];
    const add=(name,p,dx,dy,dz,yaw,colour)=>{
        xform.position.set(...p);
        if(typeof yaw==='number')xform.rotation.set(0,yaw,0);else xform.quaternion.copy(yaw);
        xform.scale.set(dx,dy,dz);xform.updateMatrix();
        if(!batches.has(name))batches.set(name,[]);
        batches.get(name).push([xform.matrix.clone(),new T.Color(colour)]);
    };
    const wood=style===1?0xb39a75:0xa69374,stone=style===1?0xfff4dd:style===2?0xffc167:0xe8e3d6;
    const roof=style===1?0xd4ad72:style===2?0x996733:0x94794f;
    const vertical=new T.Vector3(0,1,0),dir=new T.Vector3();
    miniatures(sc,w,(p,a,b,h,yaw,kind,detail)=>{
        const [x,y,z]=pos(p),d=h/w,u=a/w,v=b/w;
        if(Math.max(Math.abs(x)+u*.45,Math.abs(z)+v*.45)>.52||Math.max(u,d)<.0012)return;
        const top=(name,bottom,h,width,paint,depth=width)=>add(name,[x,y+(bottom+.5*h)/w,z],width/w,h/w,depth/w,yaw,paint);
        if(kind==='palm'){
            if(u<.006)return;
            dir.fromArray(detail).multiplyScalar(1/w);
            const end=[x+dir.x,y+dir.y,z+dir.z],centre=[x+dir.x*.5,y+dir.y*.5,z+dir.z*.5];
            const length=dir.length(),align=new T.Quaternion().setFromUnitVectors(vertical,dir.normalize());
            add('post',centre,.089*u,length,.089*u,align,wood);
            add('fronds',end,u,u,u,yaw,style===1?0x589853:style===2?0xc6af62:0x9a9d77);
        }else if(kind==='sten'){
            if(u>.004)add('stone',[x,y,z],u,d,v,yaw,style===1?0xdcd6c8:0x85827b);
        }else if(kind==='parasoll'){
            top('post',0,h,.082,wood);
            top('conic',.78*h,.22*h,a,0xf5a567);
        }else if(kind==='fyr'){
            const {foot,wall,gallery,top:height}=detail;
            top('drum',-1,1.3,foot*2,wood);
            const step=(gallery-.3)/5;
            for(let i=0;i<5;i++){
                const at=.3+i*step;
                top('tower',at,step,wall(at)*2,i%2?0x514839:stone);
            }
            top('drum',gallery,.42,3.8,0x46423c);
            top('drum',gallery+.42,.7,2.4,stone);
            top('light',gallery+1.12,1.65,2.1,0xffd66a);
            top('conic',gallery+2.77,.94,2.9,0x594e3c);
            top('post',gallery+3.68,height-gallery-3.68,.125,wood);
        }else if(kind==='båt'){
            const m=detail.scale;
            top('hull',-.235*m,.556*m,a,wood,b);
            top('post',0,h,.118*m,stone);
            add('sail',[x,y+.43*m/w,z],1.14*m/w,2.43*m/w,m/w,yaw+Math.PI,0xfed272);
            add('sail',[x,y+.465*m/w,z],m/w,2.1*m/w,m/w,yaw,0xfff2d5);
        }else if(kind==='brygga'){
            top('block',0,h,a,wood,b);
            for(let i=-3;i<=3;i++)for(const j of [-1,1]){
                const tx=a*i/6.25,tz=j*b*.46,c=Math.cos(yaw),s=Math.sin(yaw);
                add('post',[x+(c*tx+s*tz)/w,y-.38/w,z+(c*tz-s*tx)/w],.16/w,1.82/w,.16/w,0,stone);
            }
        }else if(kind==='hydda'){
            top('drum',-.29,h+.47,a,stone);
            top('drum',.03,.15,a*1.26,wood);
            top('conic',h-.04,1.24,a*1.36,roof);
        }else if(kind==='lund'){
            add('tree',[x,y+.42*d,z],u*.83,d*1.38,v*.83,yaw,0x83a96b);
        }else {
            top('block',-.08*h,h*1.08,a,stone,b);
            if(kind==='hus'||kind==='hall')
                add('roof',[x,y+1.13*d,z],u*1.55,d*.32,v*1.55,yaw,roof);
        }
    },(a,b,width)=>{
        const [x,y,z]=pos(a),[i,j,k]=pos(b);
        const t=Math.hypot(i-x,k-z);
        if(Math.max(Math.abs(x),Math.abs(z),Math.abs(i),Math.abs(k))>.5)return;
        add('block',[(i+x)/2,(y+j)/2+.001,(z+k)/2],t,.0012,width/w,-Math.atan2(k-z,i-x),style===1?0xe7d9bb:0xe5cc92);
    });
    for(const [name,batch] of batches){
        const g=shape(name);
        const material=name==='light'?new T.MeshBasicMaterial():
            new T.MeshLambertMaterial({flatShading:true,side:name==='fronds'||name==='sail'?T.DoubleSide:T.FrontSide});
        const mesh=new T.InstancedMesh(g,material,batch.length);
        for(let i=0;i<batch.length;i++){
            mesh.setMatrixAt(i,batch[i][0]);mesh.setColorAt(i,batch[i][1]);
        }
        mesh.renderOrder=2;
        group.add(mesh);
    }
}
function globe(sc,style,n){
    const {body:o}=sc,points=[],fields=[],faces=[],tints=[],k=n+1;
    const f=surfaceSample(sc),info={},hScale=o.name==='jorden'||o.index===0?5500:Math.min(8000,o.radius*.03);
    for(let i=0;i<=n/2;i++)for(let j=0;j<=n;j++){
        const angle=j*turn/n,b=turn*(i/n-.25),l=Math.cos(b);
        const u=[l*Math.sin(angle),Math.sin(b),l*Math.cos(angle)];
        const h=f(u,o.radius*turn/n,info);
        if(sc.cover)addTint(tints,sc,u,true);
        const v=local(sc.localAxes,u);
        const r=surfaceRadius(o,global(sc.axes,u),sc.space)/o.radius;
        points.push(...vmul(v,r+h/o.radius));
        const water=!!info.water;
        fields.push(bound(water?1+h/(1.36*hScale):.27+.79*h/hScale),h/hScale*7,
            water?-1:o.index===0||o.name==='jorden'?0:2);
        if(i<n/2&&j<n){
            const a=i*k+j;
            faces.push(a,a+1,a+k,a+1,a+k+1,a+k);
        }
    }
    const group=new T.Group();
    group.add(surveyMesh(geometry(points,fields,faces,tints.length?tints:null),0,style,true,o.colour));
    group.userData={source:sc};
    return group;
}
function dispose(root){
    root?.traverse(m=>{
        if(m.isInstancedMesh)m.dispose();
        m.geometry?.dispose();m.material?.dispose();
    });
    root?.removeFromParent();
}
export function chartCamera(frame,perspective,orthographic){
    const {W,H,px,axis,eye}=frame;
    const camera=frame.full?perspective:orthographic;
    if(frame.full){
        camera.aspect=W/H;
        camera.fov=2*Math.atan(H/(2*px*eye))*180/Math.PI;
    }else{
        const sx=W/(2*px),sy=H/(2*px);
        Object.assign(camera,{left:-sx,right:sx,top:sy,bottom:-sy});
    }
    camera.position.set(...vmul(axis[2],frame.full?eye:8));camera.up.set(...axis[1]);
    camera.lookAt(0,0,0);camera.updateProjectionMatrix();camera.updateMatrixWorld();
    return camera;
}

export function cartography(canvas,refresh=()=>{},sharedRenderer=null){
    const town=townChart(refresh),cover=coverWindow(refresh),leaf=leafView();
    const renderer=sharedRenderer??new T.WebGLRenderer({canvas,alpha:true,antialias:true,preserveDrawingBuffer:true});
    const mini=new T.OrthographicCamera(-1,1,1,-1,.1,18),world=new T.Scene();
    const perspective=new T.PerspectiveCamera(45,1,.01,64);
    let camera;
    const key=new T.DirectionalLight(0xfff7ea,2.4);
    key.position.set(-2,4,3);
    world.add(key,new T.HemisphereLight(0xfff8ec,0x56514a,1.65));
    let tile,planet,volume,lastKey='',planetKey='';
    const ray=new T.Raycaster(),uv=new T.Vector2();
    return {
        draw(frame){
            const {sc,w,style,full,px,W,H,axis,pan,mode,revision}=frame;
            const o=sc.body,ratio=w/o.radius;
            if(w>5e6*ly){
                town.clear();
                if(!sharedRenderer)canvas.hidden=true;
                (volume??=densityVolume()).draw(frame,canvas,renderer);
                return;
            }
            if(o.name==='jorden'&&ratio<84){
                const lat=Math.asin(bound(sc.up[1],-1,1))*360/turn;
                const lon=Math.atan2(sc.up[2],-sc.up[0])*360/turn;
                cover.update(lon,lat,sc.surface&&w<150000?Math.max(800,w*.78):-1,true);
                sc.cover=cover;
                if(sc.surface&&w<=125000){
                    const meta={},k=localCover(cover,sc.up,meta);
                    if(k&&meta.valid){
                        frame.cover=k;
                        frame.coverLabel=coverName(k)+' · CGLS 2019'+(meta.coarse?' · översikt':'');
                    }
                }
            }
            if(w<.1)frame.sampleMaterial=materialAt(sc,sc.focus?.extract);
            frame.leafView=frame.sampleMaterial?.type==='leaf'&&w>1.44e-9;
            const visibility=frame.leafView?ramp(.009,.089,w):ramp(1.48e-6,9.5e-6,w);
            const plateWeight=sc.surface?ramp(.83,.37,ratio)*visibility:0;
            const globeWeight=(!sc.surface||ratio>.37)&&o.type<=5&&!envelope(o)&&sc.dist<o.radius*7?
                (1-plateWeight)*ramp(84,19,ratio)*ramp(.52,1.4,w/Math.max(1,sc.dist-o.radius)):0;
            const hidden=!(globeWeight||plateWeight||frame.leafView);
            if(!sharedRenderer)canvas.hidden=hidden;
            if(hidden){town.clear();return;}
            if(canvas.width!==W||canvas.height!==H)renderer.setSize(W,H,false);
            camera=chartCamera(frame,perspective,mini);
            const extent=full?Math.max(5,2*W/px,2*H/px):0;
            frame.townRevision=town.prepare(frame);
            const signature=[o.index,style,full,extent,revision,sc.cover?.revision,frame.townRevision,sc.focus?.extract?.kind,sc.scenery?.length,sc.soil?.revision,
                sc.boat?.x,sc.boat?.z,sc.boat?.yaw].join('/');
            const drifted=(g,tol)=>!g||norm(vadd(sc.up,g.userData.source.up,-1))*o.radius>tol;
            if(plateWeight){
                if(lastKey!==signature||drifted(tile,w*.0003)||Math.abs(tile.userData.w/w-1)>.0005){
                    dispose(tile);
                    tile=plate(sc,w,style,full?108:56,extent);models(tile,style);
                    world.add(tile);lastKey=signature;
                }
                const d=tile.userData;
                frame.relief=d;frame.grain=d.grain;
                const y=(d.mid-sc.alt)/w;
                frame.zero=y*ramp(2,7,w/Math.max(Math.abs(d.mid-sc.alt),1e-10));
                tile.position.set(pan[0],pan[1]+frame.zero,pan[2]);
                tile.traverse(m=>{
                    if(!m.material)return;
                    m.material.transparent=true;
                    m.material.depthWrite=!frame.leafView;
                    if(m.material.uniforms)m.material.uniforms.opacity.value=plateWeight;
                    else m.material.opacity=plateWeight;
                });
            }
            if(globeWeight){
                if(planetKey!==signature||drifted(planet,.00002*o.radius)){
                    dispose(planet);
                    planet=globe(sc,style,full?196:96);world.add(planet);planetKey=signature;
                }
                planet.position.set(pan[0],pan[1]-sc.dist/w,pan[2]);planet.scale.setScalar(1/ratio);
                planet.children[0].material.uniforms.opacity.value=globeWeight;
            }
            if(tile)tile.visible=plateWeight>0;
            if(planet)planet.visible=globeWeight>0;
            frame.planet=globeWeight;frame.tile=plateWeight;
            town.draw(plateWeight?tile.userData:null,frame,world);
            leaf.draw(frame,world);
            renderer.render(world,camera);
        },
        pick(frame,x,y){
            if(canvas.hidden)return;
            const {sc,planet:g,tile:t}=frame;
            const group=t>.5?tile:g>.05?planet:null;
            if(!group)return;
            ray.setFromCamera(uv.set(2*x-1,1-2*y),camera);
            const ground=ray.intersectObjects(group.children,false)[0];
            const city=town.pick(ray,frame);
            const hit=city&&(!ground||city.distance<=ground.distance)?city:ground;
            if(!hit)return;
            const p=group.worldToLocal(hit.point);
            if(group===tile&&frame.full)p.y+=(sc.body.radius+tile.userData.mid)/frame.w;
            const u=group===tile&&!frame.full?surfacePoint(sc,p.x*frame.w,p.z*frame.w):unit(global(sc.localAxes,p.toArray()));
            const h=surfaceSample(sc)(u,Math.max(.0001,frame.w/100));
            const building=!!hit.building||hit.object.isInstancedMesh;
            const travel=surfaceTarget(sc.body,u);
            const structure=hit.building;
            const name=structure?'Hus · '+Number(structure.top.toFixed(1)).toString().replace('.',',')+' m':building?'Byggnad':oName(sc,u);
            return {body:sc.body,up:u,h,name,building,travel,heightSource:structure?.source};
        },
        close(){cover.clear();town.close();leaf.close();volume?.close();dispose(tile);dispose(planet);
            if(!sharedRenderer){renderer.dispose();renderer.forceContextLoss();}}
    };
}
const oName=(sc,u)=>sc.body.index===0?'Terrängpunkt':
    ((180/Math.PI)*Math.asin(bound(u[1],-1,1))).toFixed(3)+'°  '+(180/Math.PI*Math.atan2(u[2],-u[0])).toFixed(3)+'°';
