// A section through a model grass blade. Its local origin is a phosphate
// in the nucleus, not the centre of the leaf. The tissue and its packing
// are schematic. Positions inside the reference nucleosome come from 1KX5.
// All dimensions are local: µm for tissue and Å for the diffraction model.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {bandTransport} from './RelationCloudVolume.js';
import {nucleosome,localAtom} from './RelationCloudChromatin.js';
import {ramp,turn,bound} from './RelationCloudChartSpace.js';

function randomStream(){
    let seed=12749;
    return ()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
}
const V=(...p)=>new T.Vector3(...p);
const bladeSurface=bandTransport+`
varying vec3 localPos, n;
uniform float gain;
float hash(vec2 p){
    vec3 a=fract(p.xyx*vec3(.1131,.1271,.1313));
    a+=dot(a,a.yzx+21.15);return fract((a.x+a.y)*a.z);
}
void main(){
    vec2 p=localPos.xz;
    float dx=max(.001,length(fwidth(p)));
    float a=p.x+.000001*p.y*p.y+460.;
    float rib=abs(a)/167.;
    float trunk=exp(-rib*rib);
    float h=a/263.+.005*sin(.019*p.y);
    float lane=exp(-61.*pow(abs(fract(h+.5)-.5),2.));
    float thread=exp(-178.*pow(abs(fract(h+.5)-.5),2.));
    float fade=1.-smoothstep(8.,95.,dx);
    float fibres=.5+.5*cos(h*42.+.38*sin(p.y*.026)+.08*sin(p.y*.068));
    float clump=hash(vec2(floor(h*11.),floor(p.y/1500.)));
    float ray=sin(h*15.+.2*sin(a*.05));
    float band=mix(.41,hash(vec2(floor(h*3.),0.)),fade);
    float wrinkle=sin(p.x*.147+p.y*.014)*sin(p.y*.079+.1*sin(p.x*.44));
    vec2 c=vec2(a+.5*wrinkle,p.y)/vec2(19.,76.);
    float x=floor(c.x);
    c.y+=hash(vec2(x,21.));
    vec2 wall=abs(fract(c)-.5);
    float t=hash(floor(c));
    float cell=smoothstep(.417,.495,length(pow(wall*2.,vec2(6.)))*.5);
    float openings=step(.73,hash(vec2(x,-2.)))*step(.42,t);
    vec2 o=(fract(c)-.5)*vec2(1.7,4.4);
    float d=length(o);
    float guard=openings*exp(-48.*pow(abs(d-.57),2.));
    float mouth=openings*(1.-smoothstep(.15,.26,length(o*vec2(1.8,.72))));
    float fine=1.-smoothstep(1.2,12.,dx);
    float pigment=.66+.31*band+.36*(t-.5)*fine-.37*lane*fade+
        (.28*fibres+.14*clump-.21)*fade+.19*ray*fade;
    vec3 n1=normalize(n+vec3(.31*fade*ray+.23*wrinkle*fine,.3*fade*(fibres-.5),0.));
    float light=.34+.48*abs(dot(n1,normalize(vec3(-.72,.38,.77))));
    float vessel=clamp(.65*trunk+.74*thread*fade+fine*(.26*cell+.32*guard),0.,1.);
    BandLayer cuticle=bandLayer(vec3(.48,.82,.39)*light,vec3(.03+vessel*.98));
    BandLayer tissue=bandLayer(vec3(.031,.28,.018)*light,vec3(2.2,1.04,4.1)*pigment);
    vec3 transmitted=incoming(ordered(cuticle,tissue),vec3(.44,.95,.89)*light);
    vec3 colour=transmitted*(1.-.95*mouth*fine)*(1.+.21*wrinkle*fine+.21*(t-.5)*fine+.15*(clump-.5)*fade);
    gl_FragColor=vec4(colour,gain);
    #include <colorspace_fragment>
}`;
function blade(){
    const geo=new T.PlaneGeometry(1,1,160,40);
    const pos=geo.attributes.position;
    for(let i=0;i<pos.count;i++){
        const s=pos.getX(i),t=pos.getY(i);
        const z=68800*t;
        const lateral=s*4200*(1.-.2*t-3.59*t*t);
        const x=lateral-460-.000001*z*z;
        const rib=lateral/167;
        const y=68+Math.pow(lateral*.004,2)*.75+.00000088*z*z+
            77*Math.exp(-rib*rib)+6*Math.cos(lateral*(turn/263))+lateral*t*.23;
        pos.setXYZ(i,x,y,-z);
    }
    geo.computeVertexNormals();
    const surface=new T.Mesh(geo,new T.ShaderMaterial({transparent:true,side:T.DoubleSide,depthWrite:false,
        uniforms:{gain:{value:1}},vertexShader:`
        varying vec3 localPos,n;
        void main(){
            localPos=position;n=normalMatrix*normal;
            gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
        }`,fragmentShader:bladeSurface}));
    surface.renderOrder=1;return surface;
}

// Solve ray/ellipsoid intervals in local coordinates for every view angle.
// The wall and interior are composed in physical order before the display
// conversion. Optical coefficients and false colours aid interpretation.
const skinVertex=`
varying vec3 eyeLocal, n, localPos, pigment, centre;
uniform vec3 toEye;
void main(){
    mat3 invM=inverse(mat3(instanceMatrix));
    localPos=position;
    eyeLocal=invM*toEye;
    n=normalMatrix*transpose(invM)*position;
    pigment=instanceColor;centre=instanceMatrix[3].xyz;
    gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);
}`;
const skinFragment=bandTransport+`
varying vec3 eyeLocal, n, localPos, pigment, centre;
uniform float gain;
uniform float detail;
void main(){
    vec3 normalView=normalize(n),p=normalize(localPos);
    vec3 d=normalize(eyeLocal);
    float h=max(.0,dot(p,d));
    float r2=max(.0,1.-h*h);
    float core=sqrt(max(0.,.929-r2));
    float ds=(h-core)/length(eyeLocal);
    float edge=pow(1.-clamp(normalView.z,0.,1.),1.8);
    float sun=clamp(.48+.58*dot(normalView,normalize(vec3(-.6,.47,.77))),.25,1.15);
    float glint=pow(max(0.,dot(normalView,normalize(vec3(-.3,.28,.96)))),22.);
    vec3 c=pigment*(.9*sun+.13);
    vec3 glow=mix(vec3(.36,.93,.67),pigment,.55);
    float grain=sin(43.*p.y+3.*p.x)*sin(9.*p.z+23.*p.x)*sin(29.*p.z);
    #if defined(PLASTID)
        float thickness=2.*core/length(eyeLocal);
        float grana=.73+.52*sin(37.*p.x+sin(11.*p.z))+.19*grain;
        sun*=.85+.22*grain+.21*sin(10.*p.z+sin(8.*p.y));
        vec3 pigmentDepth=vec3(1.48,.46,1.67)*thickness*(.44+grana);
        BandLayer wall=bandLayer(glow*sun,vec3(1.65*ds));
        BandLayer pigmentLayer=bandLayer(c*vec3(.28,.65,.16),pigmentDepth);
        vec3 transmitted=incoming(ordered(wall,ordered(pigmentLayer,wall)),vec3(.27,.77,.13)*sun);
        gl_FragColor=vec4(transmitted+.12*glint+.06*edge,gain);
    #else
        float opacity=1.-exp(-ds*detail);
        float a=clamp(.032+opacity*.67+.38*edge+.086*glint,0.,.92);
        gl_FragColor=vec4(c*(1.+grain*.065)+glint*.25+edge*.17,a*gain);
    #endif
    #include <colorspace_fragment>
}`;
function shells(root,rows,detail,order,plastid=false,res=18){
    const material=new T.ShaderMaterial({
        uniforms:{gain:{value:1},detail:{value:detail},toEye:{value:V(0,1,0)}},
        defines:plastid?{PLASTID:1}:{},transparent:true,depthWrite:false,
        vertexShader:skinVertex,fragmentShader:skinFragment
    });
    const m=new T.InstancedMesh(new T.SphereGeometry(1,res,Math.max(8,res*.66)),material,rows.length);
    instances(m,rows);m.renderOrder=order;root.add(m);return m;
}
function instances(m,rows){
    const transform=new T.Object3D();
    rows.forEach(([p,s,c,q],i)=>{
        transform.position.copy(p);
        if(Number.isFinite(s))transform.scale.setScalar(s);
        else transform.scale.copy(s);
        if(q)transform.quaternion.copy(q);
        else transform.quaternion.identity();
        transform.updateMatrix();
        m.setMatrixAt(i,transform.matrix);
        m.setColorAt(i,new T.Color(c));
    });
    // The thin optical windows already cull whole levels. Avoid costly
    // per-instance bounds in the UI thread.
    m.frustumCulled=false;
}

function cells(){
    const root=new T.Group(),random=randomStream();
    const walls=[],water=[],green=[],near=[],nuclei=[];
    const up=V(0,1,0),q=new T.Quaternion();
    const shift=V(0,-1.34,-.4);
    for(let i=-5;i<=5;i++)for(let j=-4;j<=4;j++){
        const focus=i===0&&j===0;
        const center=V(-10.2+36*i+(j%2)*18,focus?0:(random()-.5)*8,51*j);
        const size=V(18.1,13.3+random()*1.8,28.6);
        const nucleus=focus?shift:center.clone().add(V(7*(random()>.5?1:-1),0,-5));
        walls.push([center,size,0x83efac]);
        water.push([center.clone().add(V(nucleus.x>center.x?-4.1:4.1,0,1)),V(10.85,9.8,22.4),0x29849d]);
        nuclei.push([nucleus,V(3.55,3.2,3.31),0x42cfe7]);
        // Flattened chloroplasts lie against the inside of the cell wall.
        const n=28+Math.floor(random()*9),phase=turn*random();
        for(let l=0;l<n;l++){
            const t=l*2.39996323+phase;
            const y=2*(l+.5)/n-1,r=Math.sqrt(1-y*y),u=V(r*Math.cos(t),y,r*Math.sin(t));
            const loc=u.clone().multiply(size).multiplyScalar(.866).add(center);
            if(loc.distanceTo(nucleus)<5.4)continue;
            const norm=u.divide(size).normalize();
            q.setFromUnitVectors(up,norm);
            q.multiply(new T.Quaternion().setFromAxisAngle(up,random()*turn));
            const s=.84+random()*.33;
            (loc.length()<42?near:green).push([loc,V(3.05*s,1.05,2.1*s),random()>.39?0x93d130:0x5bc742,q.clone()]);
        }
    }
    shells(root,walls,.21,6,false,24);
    shells(root,water,.19,4);
    shells(root,green,0,2,true,12);
    shells(root,near,0,2,true,32);
    shells(root,nuclei,3.3,5,false,42).userData.envelope=true;
    return root;
}
function solid(root,rows,res,order,shine=.05){
    const material=new T.MeshPhongMaterial({transparent:true,shininess:28,
        specular:0x344a43,emissive:0x12313a,emissiveIntensity:shine});
    const mesh=new T.InstancedMesh(new T.SphereGeometry(1,res,Math.max(5,Math.round(res*.66))),
        material,rows.length);
    instances(mesh,rows);mesh.renderOrder=order;root.add(mesh);return mesh;
}
function tubes(root,paths,radius,steps,sides,order){
    const material=new T.MeshPhongMaterial({vertexColors:true,transparent:true,shininess:35,
        emissive:0x052133,specular:0x655569});
    const xyz=[],normals=[],index=[],colour=[];
    for(const [points,tint] of paths){
        const colourOf=new T.Color(tint);
        const tube=new T.TubeGeometry(new T.CatmullRomCurve3(points),steps,radius,sides,false);
        const {position,normal}=tube.attributes,start=xyz.length/3;
        for(let j=0;j<position.count;j++){
            xyz.push(position.getX(j),position.getY(j),position.getZ(j));
            normals.push(normal.getX(j),normal.getY(j),normal.getZ(j));
            colour.push(colourOf.r,colourOf.g,colourOf.b);
        }
        for(const i of tube.index.array)index.push(i+start);
        tube.dispose();
    }
    const geo=new T.BufferGeometry();
    geo.setIndex(index);
    for(const [name,data] of [['position',xyz],['normal',normals],['color',colour]])
        geo.setAttribute(name,new T.Float32BufferAttribute(data,3));
    const mesh=new T.Mesh(geo,material);mesh.renderOrder=order;root.add(mesh);return mesh;
}
function nucleus(){
    const root=new T.Group(),random=randomStream();
    const paths=[],pores=[];
    const centre=V(0,-1.34,-.4);
    // Nuclear envelope and pores, one eccentric nucleolus.
    for(let j=0;j<163;j++){
        const y=2*(j+.5)/163-1,r=Math.sqrt(1-y*y),a=2.39996323*j;
        const d=V(r*Math.cos(a),y,r*Math.sin(a));
        const loc=d.clone().multiply(V(3.54,3.21,3.32)).add(centre);
        pores.push([loc,V(.068,.028,.068),0x70e2ff,new T.Quaternion().setFromUnitVectors(V(0,1,0),d)]);
    }
    solid(root,pores,9,3);
    solid(root,[[V(-.52,-1.78,-.16),.83,0xc66575]],32,2);
    for(let i=0;i<32;i++){
        const line=[],phase=random()*turn;
        let p=V(0,0,0).copy(centre);
        for(let j=0;j<78;j++){
            const t=j*.157;
            const target=V(2*Math.cos(t*2.7+phase),
                2.4*Math.sin(t*.8+phase),2.1*Math.sin(t*1.78+i)).add(centre);
            p.lerp(target,.33).add(V(random()-.5,random()-.5,random()-.5).multiplyScalar(.88));
            if(p.distanceTo(centre)>2.98)p.sub(centre).setLength(2.98).add(centre);
            line.push(p.clone());
        }
        paths.push([line,i%3===0?0xfdc765:i%3===1?0xda8271:0x50caca]);
    }
    tubes(root,paths,.022,285,5,3);
    return root;
}
function strandBundle(){
    const root=new T.Group(),paths=[],beads=[],main=[];
    const vein=t=>V(1.05*t,.061*Math.sin(t*19)+.034*Math.sin(t*46),
        .113*Math.sin(t*11)+.038*Math.sin(t*37));
    for(let b=0;b<14;b++){
        const a=turn*b/13,r=b?.142+.085*(b%3):0;
        const points=[];
        for(let j=-75;j<=75;j++){
            const t=.023*j;
            const p=vein(t).add(V(0,r*Math.sin(a+t*3),r*Math.cos(a+t*3)));
            if(b) p.y+=Math.sin(a+t*11)*.057;
            points.push(p);
        }
        paths.push([points,b===0?0xffdd85:0x5cbab2]);
        const arc=new T.CatmullRomCurve3(points);
        arc.arcLengthDivisions=1024;
        const n=Math.floor(arc.getLength()/.017/2);
        // Retain a gap for the measured structure as it comes into view.
        for(let j=0;j<=2*n;j++){
            const loc=arc.getPointAt(j/(2*n));
            if(b===0&&loc.length()<.009)continue;
            (b||loc.length()>.12?beads:main).push([loc,V(.0054,.0032,.0054),b===0?0xdf7444:0x308ca7,
                new T.Quaternion().setFromEuler(new T.Euler(.97*j,a,.28*j))]);
        }
    }
    tubes(root,paths,.00118,560,7,2);solid(root,beads,8,2);solid(root,main,26,2);return root;
}
function structure(){
    const root=new T.Group(),{strand,atoms}=nucleosome();
    // Highlight the phosphate backbone, sharing the same transform as
    // individual atoms and their picking map.
    const wire=tubes(root,strand.map((p,j)=>[p.map(q=>V(...q)),j?0x47d5d9:0xffbe55]),2.04,420,9,2);
    wire.userData.backbone=true;
    const cpk={C:0x96aab6,N:0x4695ed,O:0xff6759,P:0xffbb27,S:0xffea61};
    const sizes={C:1.55,N:1.46,O:1.42,P:1.81,S:1.78};
    const rows=atoms.map(a=>[V(...a.p),sizes[a.s],a.group<2?cpk[a.s]:
        a.group%2?0xa38bcc:0x7568b9]);
    solid(root,rows,8,1,.4);
    return root;
}

// Logarithmic viewing width in metres. Only initialise neighbourhoods
// that the user actually visits. Never accumulate transforms over frames.
const views=[
    [blade,1e-6,-1.05,-1.86,-3.39,-3.94],
    [cells,1e-6,-3.27,-3.87,-4.95,-5.58],
    [nucleus,1e-6,-4.61,-4.99,-5.41,-6.46],
    [strandBundle,1e-6,-5.23,-5.92,-7.23,-7.72],
    [structure,1e-10,-6.88,-7.55,-8.39,-8.84]
];
export function leafView(){
    const roots=[];
    function draw(frame,world){
        const {axis,pan,w,chosen}=frame;
        const log=Math.log10(w);
        for(let i=0;i<views.length;i++){
            const [factory,unit,outer,near,inside,inner]=views[i];
            const gain=frame.leafView?ramp(outer,near,log)*ramp(inner,inside,log):0;
            if(gain<=0){if(roots[i])roots[i].visible=false;continue;}
            if(!roots[i]){
                roots[i]=factory();
                world.add(roots[i]);
            }
            const group=roots[i],scale=unit/w;
            group.visible=true;group.scale.setScalar(scale);group.position.set(...pan);
            if(i===4){
                const element=chosen?.material==='leaf'?chosen.atom:'P';
                const p=nucleosome().atoms[localAtom(chosen,element)].p;
                group.position.addScaledVector(V(...p),-scale);
            }
            group.traverse(mesh=>{
                const m=mesh.material;
                if(!m)return;
                if(m.uniforms){
                    m.uniforms.gain.value=i===1&&!mesh.userData.envelope?
                        gain*ramp(-5.09,-4.55,log):gain;
                    m.uniforms.toEye?.value.set(...axis[2]);
                }else m.opacity=mesh.userData.backbone?gain*ramp(-7.74,-8.42,log):gain;
            });
        }
    }
    function close(){
        for(const root of roots){
            root?.traverse(m=>{
                if(m.isInstancedMesh)m.dispose();
                m.geometry?.dispose();m.material?.dispose();
            });
            root?.removeFromParent();
        }
        roots.length=0;
    }
    return {draw,close};
}
