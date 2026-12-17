import * as T from '../../knowledge-cell/vendor/three.module.js';
import {radius,siteOffset,seaFloor} from './RelationCloudPlanet.js';
import {flock} from './RelationCloudFlock.js';

// A shared, tapered body and a forked tail. Packet attributes advance once
// per 100 fish, so motion uploads are independent of the number of copies.
function swimmer(tuna){
    const geometry=new T.InstancedBufferGeometry(),pos=[],indices=[];
    const sides=tuna?12:5;
    const rings=tuna?[[-.4,.022],[-.26,.051],[-.08,.104],[.16,.135],[.31,.1],[.41,.054],[.46,.008]]:
        [[-.39,.012],[-.05,.069],[.25,.085],[.43,.012]];
    for(const [x,r] of rings)for(let i=0;i<sides;i++){
        const a=i*6.283185/sides;
        pos.push(x,Math.sin(a)*r,Math.cos(a)*r*.69);
        const j=pos.length/3-1,k=i===sides-1?j+1-sides:j+1;
        if(j>=sides)indices.push(j-sides,j,k,k,k-sides,j-sides);
    }
    function fin(a,b,c){
        const i=pos.length/3;pos.push(...a,...b,...c);indices.push(i,i+1,i+2);
    }
    for(const s of [-1,1]){
        fin([-.31,.01*s,0],[-.57,(tuna?.205:.12)*s,0],[-.46,0,0]);
        if(tuna)fin([.22,.025,.07*s],[-.12,-.068,.19*s],[.08,-.022,.052*s]);
    }
    if(tuna)fin([.18,.117,0],[.005,.224,0],[-.04,.094,0]);
    geometry.setAttribute('position',new T.Float32BufferAttribute(pos,3));
    geometry.setIndex(indices);geometry.computeVertexNormals();
    return geometry;
}

const vertexShader=`
    uniform float clockS,seaLevel;
    uniform sampler2D heights;
    uniform mat4 schoolFrame;
    attribute vec4 origin,motion;
    varying vec3 local,N,point;
    varying float flash;
    float rand(float x){return fract(sin(x)*4375.329);}
    void main(){
        float id=float(gl_InstanceID)+1.;
        float seed=rand(id*2.7),phase=clockS*(1.3+.38*seed)+seed*6.28;
        vec3 centre=origin.xyz;
        vec3 forward=normalize(motion.xyz+vec3(.0001,0.,0.));
        float angle=phase+centre.x*.58+centre.z*.27;
        #ifdef TUNA
            float size=1.42+.3*seed;
        #else
            float size=.122+.061*seed;
            vec3 spread=vec3(rand(id*.64),rand(id*.85),rand(id*1.77))-.5;
            centre+=spread*vec3(1.48,.57,.97);
            centre.y+=.051*sin(angle);
            forward=normalize(forward+.13*vec3(cos(phase),.72*sin(angle),sin(phase)));
        #endif
        #ifdef OPEN_SEA
        centre.y=max(-motion.w+size*.23,centre.y);
        #else
        vec2 code=texture2D(heights,centre.xz/144.+.5).rg;
        float bed=dot(code,vec2(256.,1.))*255./4096.-4.;
        centre.y=max(bed+size*.24,seaLevel+centre.y);
        #endif
        vec3 right=normalize(cross(forward,vec3(0.,1.,0.)));
        vec3 up=cross(right,forward);
        float bank=.22*sin(centre.x*.91-centre.z*.72+clockS*1.94)+.43*origin.w+.075*sin(phase);
        up=normalize(up+right*bank);
        mat3 basis=mat3(forward,up,cross(forward,up));
        local=position;
        float tail=sin(9.*position.x+clockS*(12.+5.*seed+origin.w*9.)+id);
        vec3 body=position;
        body.z+=tail*.18*pow(max(.0,.32-position.x),2.);
        point=centre+basis*body*size;
        point.y-=dot(point.xz,point.xz)/${2*radius}.;
        N=basis*normal;
        flash=seed;
        #ifdef OPEN_SEA
        point=(schoolFrame*vec4(point,1.)).xyz;
        N=mat3(schoolFrame)*N;
        gl_Position=projectionMatrix*viewMatrix*vec4(point,1.);
        if(centre.y>-.36||motion.w<.95)gl_Position=vec4(2.,2.,2.,1.);
        #else
        gl_Position=projectionMatrix*viewMatrix*vec4(point,1.);
        if(centre.y>seaLevel-size*.18)gl_Position=vec4(2.,2.,2.,1.);
        #endif
    }`;
const fragmentShader=`
    uniform float clockS;
    uniform vec2 phase;
    varying vec3 local,N,point;
    varying float flash;
    void main(){
        vec3 n=normalize(N),v=normalize(cameraPosition-point);
        if(dot(n,v)<0.)n=-n;
        vec3 sun=normalize(vec3(-.48,.81,-.4));
        float reflection=max(0.,dot(reflect(-sun,n),v));
        float rim=1.-abs(dot(n,v));
        float glint=pow(reflection,16.)*(1.5+flash);
        float lens=.5+.5*sin(point.x*5.+sin(3.2*point.z+clockS)-clockS*2.4);
        #ifdef TUNA
            vec3 back=vec3(.021,.071,.128);
            float stripe=smoothstep(-.046,.048,local.y);
            vec3 color=mix(vec3(.69,.78,.8),back,stripe);
            color+=vec3(.73,.58,.21)*exp(-abs(local.y+.01)*390.);
            if(local.x<-.39)color*=vec3(1.,.88,.47);
        #else
            vec3 color=mix(vec3(.81,.94,.98),vec3(.03,.169,.241),smoothstep(.0,.055,local.y));
            color+=.29*exp(-abs(local.y)*95.);
        #endif
        float eye=length(local.xy-vec2(.325,.014));
        color*=.64+.35*n.y+.23*lens;
        color+=.24*rim+glint;
        color=mix(vec3(.012,.025,.047),color,smoothstep(.011,.018,eye));
        float fog=1.-exp(-.066*length(cameraPosition-point));
        vec3 lit=mix(color,vec3(.028,.39,.51),fog)*(1.-.78*phase.x);
        gl_FragColor=vec4(lit*lit,1.);
    }`;

export function baitBall(shoal,uniforms,remote=false){
    const life=uniforms.life;
    const chart=new T.Matrix4(),centre=new T.Vector3(),eye=new T.Vector3();
    let habitat,sound;
    if(remote)uniforms={...uniforms,schoolFrame:{value:chart}};
    const count=remote?48:200,school=flock(count,3,471,{speed:.46});
    const batches=[];
    for(const tuna of [false,true]){
        const geometry=swimmer(tuna),n=tuna?3:count,packet=tuna?1:remote?12:100;
        geometry.instanceCount=n*packet;
        const buffer=name=>{
            const attr=new T.InstancedBufferAttribute(new Float32Array(4*n),4,false,packet);
            attr.setUsage(T.DynamicDrawUsage);geometry.setAttribute(name,attr);
            return attr;
        };
        const origin=buffer('origin'),motion=buffer('motion');
        const mesh=new T.Mesh(geometry,new T.ShaderMaterial({uniforms,vertexShader,fragmentShader,
            defines:{...(tuna?{TUNA:1}:{}),...(remote?{OPEN_SEA:1}:{})},side:T.DoubleSide}));
        if(remote)mesh.frustumCulled=false;
        geometry.boundingSphere=new T.Sphere(new T.Vector3(16,-1.5,32),9.2);
        shoal.add(mesh);
        batches.push({mesh,origin,motion,offset:tuna?count:0});
    }
    const look=new T.Vector3(),offset=new T.Vector3();
    function update(camera,view){
        const p=camera.position;
        if(remote){
            const [east,up,south]=view.frame;
            eye.fromArray(up).multiplyScalar(radius);
            if(!habitat||eye.distanceToSquared(centre)>46**2){
                const origin=siteOffset({east,up,south},0,-8);
                habitat={east,up:origin,south};
                centre.fromArray(origin).multiplyScalar(radius);
                sound=Math.max(2,Math.min(4.5,-seaFloor(origin)*.48));
                chart.makeBasis(new T.Vector3(...east),new T.Vector3(...origin),new T.Vector3(...south));
            }
            const anchor=uniforms.chartOrigin.value;
            chart.setPosition(centre.x-anchor.x,centre.y+uniforms.seaLevel.value-anchor.y,centre.z-anchor.z);
        }
        offset.set(16-p.x,-1.42-p.y,32-p.z);
        const visible=remote||offset.lengthSq()<37**2&&(!camera.getWorldDirection||
            camera.getWorldDirection(look).dot(offset)>-9.2);
        if(visible){
            const t=uniforms.clockS.value;
            school.advance(t,life,2);
            if(remote||uniforms.submergedPass?.value)life?.samples?.observe(2,t,
                school.pos[0]*6.85,school.pos[1],school.pos[2]*3.26,habitat??'shoal');
        }
        for(const {mesh,origin,motion,offset} of batches){
            mesh.visible=visible;
            if(!visible)continue;
            for(let i=0;i<origin.count;i++){
                const k=i+offset,j=3*k;
                const x=6.85*school.pos[j],z=3.26*school.pos[j+2];
                const depth=remote?-seaFloor(siteOffset(habitat,x,z)):0;
                origin.setXYZW(i,remote?x:16+x,(remote?-sound:-1.42)+school.pos[j+1],remote?z:32+z,school.panic[k]??0);
                motion.setXYZW(i,6.85*school.vel[j],school.vel[j+1],3.26*school.vel[j+2],depth);
            }
            origin.needsUpdate=motion.needsUpdate=true;
        }
    }
    return update;
}
