// Life on the GG islands. Scene time is the sole clock for the two views,
// so pausing and opening the projection never restart an animal or a fire.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {spraySlots,waterField} from './RelationCloudSurf.js';

function share(scene,mirror,mesh){
    mesh.frustumCulled=false;
    scene.add(mesh);
    mirror.add(mesh.clone());
}

const passing=`
    uniform bool reflected;
    uniform float seaLevel,clockS;
    vec3 inView(vec3 p){
        if(reflected)p.y=2.*seaLevel-p.y;
        return p;
    }
`;

export function beachFire(scene,mirror,uniforms){
    // Integrate emissive density through a moving column in local space.
    // These small flames reuse the GG noise lattice, independently of the
    // interactive @eld solver, without advancing five extra WASM worlds.
    const material=new T.ShaderMaterial({uniforms,transparent:true,side:T.FrontSide,depthWrite:false,
        premultipliedAlpha:true,
        vertexShader:passing+`
            uniform vec4 flames[5];
            varying vec3 origin,edge;
            varying float seed;
            void main(){
                vec4 f=flames[gl_InstanceID];
                seed=float(gl_InstanceID);
                origin=(inView(cameraPosition)-f.xyz)/f.w;
                edge=position+vec3(0.,.61,0.);
                gl_Position=projectionMatrix*viewMatrix*vec4(inView(f.xyz+edge*f.w),1.);
            }`,
        fragmentShader:passing+`
            varying vec3 origin,edge;
            varying float seed;
            uniform sampler2D fibres;
            float vapour(vec3 p){
                vec3 k=floor(p),u=fract(p);
                u=u*u*(3.-2.*u);
                vec2 stepZ=vec2(19.,59.);
                vec2 at=(k.xy+u.xy+stepZ*k.z+.5)/512.;
                return mix(texture2D(fibres,at).r,texture2D(fibres,at+stepZ/512.).r,u.z);
            }
            void main(){
                vec3 dir=normalize(edge-origin);
                vec3 a=(vec3(-.72,-.09,-.72)-origin)/dir,b=(vec3(.72,1.31,.72)-origin)/dir;
                vec3 lo=min(a,b);
                float from=max(0.,max(lo.x,max(lo.y,lo.z)));
                vec3 hi=max(a,b);
                float stride=(min(hi.x,min(hi.y,hi.z))-from)/22.;
                if(stride<=0.)discard;
                vec3 p=origin+(from+.5*stride)*dir;
                float age=clockS+seed*3.13;
                vec3 col=vec3(0.);
                float transmission=1.;
                for(int i=0;i<22;i++){
                    float y=max(0.,p.y);
                    vec3 w=p;
                    w.x-=y*(.11+.12*sin(6.7*y-age*4.4));
                    w.z+=y*.11*sin(8.7*y-age*5.6);
                    vec3 eddy=w*vec3(5.,2.8,5.)-vec3(age*.56,age*3.65,0.);
                    float noise=vapour(eddy)+.44*vapour(eddy*2.52+age*.88)+.18*vapour(eddy*6.);
                    // Separate tongues lick around the logs. The pale core
                    // thins to a translucent amber sheet above the fuel.
                    float d=length(w.xz)+.21*y+.08*y*y;
                    vec2 offset=vec2(.121-.08*y,.061*sin(age*4.+y*4.));
                    float tongue=min(length(w.xz-offset),length(w.xz+offset));
                    float intensity=clamp(.97-2.51*d-1.42*tongue+1.35*(noise-.82),0.,1.);
                    intensity*=smoothstep(-.09,.04,p.y)*(1.-smoothstep(.72,1.27,y));
                    vec3 flame=mix(vec3(.94,.21,.023),vec3(1.,.94,.69),smoothstep(.03,.72,intensity));
                    float opacity=1.-exp(-intensity*stride*8.6);
                    col+=transmission*opacity*flame*1.41;
                    col+=vec3(.76,.19,.012)*exp(-6.*d)*stride*.49;
                    transmission*=1.-opacity;
                    p+=stride*dir;
                }
                gl_FragColor=vec4(col,1.-transmission);
            }`});
    const fire=new T.InstancedMesh(new T.BoxGeometry(1.44,1.40,1.44),material,5);
    share(scene,mirror,fire);
    const sparks=new T.BufferGeometry();
    sparks.setAttribute('position',new T.BufferAttribute(new Float32Array(5*36*3),3));
    share(scene,mirror,new T.Points(sparks,new T.ShaderMaterial({uniforms,transparent:true,depthWrite:false,
        blending:T.AdditiveBlending,
        vertexShader:passing+`
            uniform vec4 flames[5];
            varying float heat;
            void main(){
                vec4 f=flames[gl_VertexID/36];
                float n=float(gl_VertexID),a=n*2.39996;
                float age=fract(clockS*(.61+.28*sin(n*3.1))+n*.621);
                vec3 p=vec3(cos(a),0.,sin(a))*(.084+age*.13);
                p.x+=.16*age+.073*sin(11.*age+n);
                p.y=.12+age*(1.73+.54*sin(n))-.25*age*age;
                gl_Position=projectionMatrix*viewMatrix*vec4(inView(f.xyz+p*f.w),1.);
                heat=(1.-age)*smoothstep(.02,.18,age);
                gl_PointSize=clamp(f.w*7./max(.1,gl_Position.w),1.,5.);
            }`,
        fragmentShader:`varying float heat;
            void main(){vec2 v=gl_PointCoord*2.-1.;
                gl_FragColor=vec4(1.,.39,.054,heat*max(0.,1.-dot(v,v)));}`})));
}

// The long axis is +X. Smooth cross sections form the melon, narrowing
// tail stock and paired flukes. Fin outlines have a rounded leading edge.
function marineBody(dolphin,ray){
    const points=[],indices=[],tints=[];
    function patch(nx,ny,position,rgb){
        const base=points.length/3;
        for(let j=0;j<=ny;j++)for(let i=0;i<=nx;i++){
            const s=i/nx,t=j/ny;
            points.push(...position(s,t));
            tints.push((rgb>>16)/255,((rgb>>8)&255)/255,(rgb&255)/255);
            if(!i||!j)continue;
            const k=base+j*(nx+1)+i;
            indices.push(k-nx-2,k-nx-1,k,k-nx-2,k,k-1);
        }
    }
    function bulb(x,y,z,a,b,c,rgb){
        patch(16,10,(s,t)=>{
            const theta=s*Math.PI*2,h=(t-.5)*Math.PI;
            return [x+a*Math.sin(h),y+b*Math.cos(h)*Math.cos(theta),z+c*Math.cos(h)*Math.sin(theta)];
        },rgb);
    }
    function fin(root,tip,width,curve,axis,rgb){
        patch(12,9,(s,t)=>{
            const a=s*2*Math.PI;
            const p=root.map((v,k)=>v+(tip[k]-v)*t);
            p[0]+=width*(1-t*t)*Math.cos(a)+curve*Math.sin(Math.PI*t);
            p[axis]+=.021*(1-t)*Math.sin(a);
            return p;
        },rgb);
    }
    if(ray){
        bulb(0,0,0,.49,.108,.26,0x354d65);
        for(const side of [-1,1]){
            fin([.06,0,.08*side],[-.27,.05,.91*side],.38,.05,1,0x38536b);
            fin([.29,.0,.13*side],[.56,.071,.18*side],.087,.014,1,0x84a4b7);
            bulb(.31,.059,.165*side,.036,.028,.034,0x111d22);
        }
        patch(8,12,(u,t)=>{
            const r=.024*(1-.83*t);
            return [-.36-.93*t,r*Math.cos(Math.PI*2*u)-.062*t,r*Math.sin(Math.PI*2*u)];
        },0x2a3943);
    }else if(dolphin){
        patch(28,38,(s,t)=>{
            const a=2*Math.PI*s;
            const size=.206*Math.pow(Math.sin(Math.PI*t),.41)*(.41+.87*t)+.026*(1-t);
            return [1.73*t-.89,size*Math.cos(a)+.045*Math.sin(t*3.14),.87*size*Math.sin(a)];
        },0x7895a3);
        bulb(.828,-.019,0,.203,.052,.061,0x92a9b1);
        bulb(.825,-.052,0,.18,.029,.056,0xd1dad9);
        fin([.014,.18,0],[-.206,.475,0],.166,.066,2,0x56798a);
        for(const side of [-1,1]){
            fin([.30,-.045,.136*side],[.038,-.247,.403*side],.096,.055,1,0x547381);
            fin([-.83,0,.009*side],[-1.056,-.084,.35*side],.123,.042,1,0x4d7180);
            bulb(.654,.029,.134*side,.026,.021,.015,0x101d29);
        }
    }else{
        bulb(0,0,0,.314,.144,.069,0xffcf34);
        fin([-.027,.088,0],[-.18,.181,0],.14,.026,2,0xff9b17);
        for(const side of [-1,1]){
            fin([-.252,0,0],[-.43,.144*side,0],.069,-.01,2,0xffb327);
            fin([.08,-.013,.044*side],[-.071,-.048,.13*side],.043,.021,1,0xffc836);
            bulb(.188,.032,.055*side,.029,.027,.014,0x172339);
        }
    }
    const geo=new T.BufferGeometry();
    geo.setIndex(indices);
    geo.setAttribute('position',new T.Float32BufferAttribute(points,3));
    geo.setAttribute('tintRGB',new T.Float32BufferAttribute(tints,3));
    geo.computeVertexNormals();
    return geo;
}

// Open channel between the beach and reef. The centre of mass follows
// a free-flight arc at the breach. Ease back into the submerged orbit.
const tau=2*Math.PI,cycle=8.8;
export function podAt(out,t,i){
    const dt=t-(4.8+i*1.03);
    const age=dt-cycle*Math.round(dt/cycle);
    const scale=i%2===0?1:.79;
    const omega=tau/cycle,a=.72+omega*age;
    const x=(i<2?-7.90:30)+4.4*Math.sin(a),z=(i<2?-.65:-24)+1.50*Math.cos(a)-(i%2)*.56;
    const vx=4.4*omega*Math.cos(a),vz=-1.50*omega*Math.sin(a);
    const submerged=-.364-.044*Math.sin(t*2.7+i);
    const arc=1.13*scale-4.905*age*age;
    const y=Math.max(submerged,arc);
    const blend=Math.max(0,Math.min(1,(.82-Math.abs(age))/.37));
    out[0]=x;out[1]=y;out[2]=z;out[3]=Math.atan2(vz,vx);
    out[4]=blend*blend*(3-2*blend)*Math.atan2(-9.81*age,Math.hypot(vx,vz));
    out[5]=scale;
    out[6]=age;
    out[7]=Math.sqrt(1.13*scale/4.905);
    return out;
}

// One pose drives both the visible body and its water contacts.
const schools=[[-3.9,2.77],[-5.4,-1.23],[-8.97,5.55],[-15.53,-3.04],
    [-34,-28],[-12,-37],[22,-45],[35,-20],[32,9],[26,33],[-29,46],[-40,26]];
const fishCount=9*schools.length;
const rays=[[-12,3.8],[-34,-16],[27,22]];
export function fishAt(out,t,id,bottom){
    const group=Math.floor(id/9),member=id%9,[cx,cz]=schools[group];
    const speed=.53+.039*(group%4),a=t*speed+group*2.33+.13*member;
    const rx=1.33+.25*Math.sin(id*3),rz=.76+.31*Math.cos(id*2.1);
    const x=cx+rx*Math.sin(a)+.23*Math.cos(id*5),z=cz+rz*Math.cos(a)+.23*Math.sin(id*3);
    const dx=rx*Math.cos(a)*speed,dz=-rz*Math.sin(a)*speed;
    const depth=bottom(x,z),size=Math.max(0,Math.min(1,(depth-.13)/.12));
    const period=9.6+group*.91,offset=t-(1.4+group*1.63+member*.41);
    const age=offset-period*Math.round(offset/period);
    const swim=-Math.min(.37,depth*(.51+.16*Math.sin(a*2+id)));
    const arc=member%4===0?.194+.035*(group%4)-4.905*age*age:-1;
    const lift=Math.max(0,Math.min(1,(arc-swim)*5));
    out[0]=x;out[1]=Math.max(swim,arc);out[2]=z;out[3]=Math.atan2(dz,dx);
    out[4]=lift*Math.atan2(-9.81*age,Math.hypot(dx,dz));
    out[5]=(.29+.17*((id*.618)%1))*size*size*(3-2*size);
    return out;
}

export function gullAt(out,t,i){
    const a=t*(.243+.016*i)+i*1.17+.28,r=5.8+.51*(i%5);
    // Skim the open channel at the low point of a banking turn.
    const u=Math.max(0,1-(1+Math.sin(a))/.072);
    const dip=u*u*(3-2*u);
    out[0]=(i<5?-8:i===5?-39:i===6?22:34)+r*Math.cos(a);
    out[2]=(i<5?-6:i===5?25:i===6?-32:24)-r*Math.sin(a);out[3]=a;
    out[1]=(3.1+.39*i+.56*Math.sin(1.7*a))*(1-dip)+.052*dip;
    return out;
}

const animals=waterField+`
    attribute vec3 tintRGB;
    varying vec3 paint,world,local,norm;
    varying float clearance;
    uniform vec4 pod[8];
    uniform vec4 shoalPose[${2*(fishCount+rays.length)}];
    uniform bool submergedPass;
    varying float variation;
    void main(){
        float id=float(gl_InstanceID);
        paint=tintRGB;local=position;variation=fract(id*.618);
        vec3 p=local,n=normal;
        #ifdef PORPOISE
            vec4 centre=pod[2*gl_InstanceID],motion=pod[2*gl_InstanceID+1];
            float tail=smoothstep(.04,1.04,-local.x);
            float air=1.-smoothstep(.42,.71,abs(motion.z));
            p.y+=tail*.18*sin(clockS*6.8+local.x*3.+id)*(1.-air)-air*.20*local.x*local.x;
            n.x+=n.y*air*.40*local.x;
            float bank=.27*sin(clockS*2.7+id);
            mat2 roll=mat2(cos(bank),sin(bank),-sin(bank),cos(bank));
            p.yz=roll*p.yz;n.yz=roll*n.yz;
            float b=motion.x;
            mat2 pitch=mat2(cos(b),sin(b),-sin(b),cos(b));
            p.xy=pitch*p.xy;n.xy=pitch*n.xy;
            float a=centre.w;
            mat2 yaw=mat2(cos(a),sin(a),-sin(a),cos(a));
            p.xz=yaw*p.xz;n.xz=yaw*n.xz;
            world=centre.xyz+p*motion.y+vec3(0.,seaLevel,0.);
        #else
            int slot=gl_InstanceID;
            #ifdef RAY
                slot+=${fishCount};
            #endif
            vec4 centre=shoalPose[2*slot],motion=shoalPose[2*slot+1];
            float a=centre.w,b=motion.x;
            mat2 turn=mat2(cos(a),sin(a),-sin(a),cos(a));
            mat2 pitch=mat2(cos(b),sin(b),-sin(b),cos(b));
            #ifdef RAY
                float wing=abs(local.z),phase=clockS*3.1+id+local.x*1.2;
                p.y+=wing*wing*.34*sin(phase);
                n.z-=n.y*.68*local.z*sin(phase);
                p.z+=smoothstep(.36,1.3,-p.x)*sin(phase)*.12;
            #else
                float tide=sin(10.*clockS+local.x*9.+id);
                p.z+=smoothstep(.04,.44,-p.x)*tide*.09;
            #endif
            p.xy=pitch*p.xy;n.xy=pitch*n.xy;
            p.xz=turn*p.xz;n.xz=turn*n.xz;
            world=centre.xyz+p*motion.y+vec3(0.,seaLevel,0.);
        #endif
        clearance=world.y-seaLevel-seaHeight(world.xz,clockS);
        norm=n;
        gl_Position=projectionMatrix*viewMatrix*vec4(inView(world),1.);
    }
`;
const skin=`
    uniform sampler2D fibres;
    varying vec3 paint,world,local,norm;
    varying float variation;
    varying float clearance;
    uniform vec2 phase;
    uniform bool submergedPass;
    void main(){
        if(submergedPass?clearance>.012:clearance<-.012)discard;
        vec3 v=normalize(inView(cameraPosition)-world);
        vec3 n=normalize(norm);
        if(dot(n,v)<0.)n=-n;
        vec3 sun=normalize(vec3(-.48,.34-.25*phase.y,-.85));
        float highlight=max(0.,dot(reflect(-sun,n),v));
        float rim=1.-clamp(dot(n,v),0.,1.);
        vec3 c=paint;
        #ifdef PORPOISE
            float belly=1.-smoothstep(-.116,-.024,local.y+.028*sin(6.*local.x));
            if(c.b>.28){
                vec2 skinUV=vec2(local.x,local.y+.35*abs(local.z));
                float fleck=texture2D(fibres,skinUV*.73).r;
                float mottling=texture2D(fibres,skinUV*.055).r;
                float cheek=length((skinUV-vec2(.61,.067))*vec2(4.5,23.));
                c=mix(c*vec3(.55,.69,.78),vec3(.87,.916,.906),belly);
                c*=.98+.10*(mottling-.5)+.058*(fleck-.5);
                c*=.67+.33*smoothstep(.15,1.14,cheek);
                float mouth=abs(local.y+.044+.053*(local.x-.95));
                c*=1.-.54*(1.-smoothstep(.002,.006,mouth))*smoothstep(.67,.84,local.x);
                float glaze=max(0.,reflect(-v,n).y);
                c+=vec3(.13,.21,.23)*pow(glaze,3.);
                c+=vec3(.6,.81,1.)*smoothstep(.86,.99,fleck)*glaze;
            }else{
                c+=vec3(.83,.94,1.)*smoothstep(.77,1.,n.y+.6*n.x);
            }
            c+=pow(rim,3.)*vec3(.27,.39,.45)+.39*pow(highlight,14.)+2.1*pow(highlight,183.);
        #else
            #ifdef RAY
            c+=.25*smoothstep(.72,.76,texture2D(fibres,local.xz*.08).r)*smoothstep(.06,.3,abs(local.z));
            c=mix(c,vec3(.78,.89,.91),1.-smoothstep(-.4,.02,n.y));
            #endif
            if(c.r>.4){
                float band=cos(34.*local.x+3.*sin(18.*local.y));
                if(variation>.53)c=c.brg*vec3(.84,.9,1.29);
                c=mix(c,vec3(.023,.126,.22),smoothstep(.48,.67,band)*smoothstep(-.31,-.15,local.x)*.91);
                vec2 scale=local.xy*vec2(53.,82.);
                scale.x+=.5*mod(floor(scale.y),2.);
                c+=.14*(1.-smoothstep(.03,.16,abs(length(fract(scale)-.5)-.39)));
            }
            c+=.68*pow(highlight,28.)+.13*rim;
        #endif
        c*=.77+.34*max(0.,dot(n,sun))+.14*n.y;
        if(submergedPass){
            float caustic=sin(world.x*24.+clockS*2.1)+sin(world.z*15.-clockS+local.y*9.);
            c+=.21*(1.-smoothstep(.02,.38,abs(caustic)));
        }else c*=mix(mix(vec3(1.),vec3(1.,.73,.54),phase.y),vec3(.21,.32,.49),phase.x);
        gl_FragColor=vec4(c,1.);
    }
`;

function droplets(scene,uniforms){
    const geometry=new T.BufferGeometry();
    geometry.setAttribute('position',new T.BufferAttribute(new Float32Array(spraySlots*80*3),3));
    const points=new T.Points(geometry,new T.ShaderMaterial({uniforms,transparent:true,depthWrite:false,
        vertexShader:`
            uniform vec4 impacts[${spraySlots}],jets[${spraySlots}];
            uniform float seaLevel,clockS;
            varying float level;
            void main(){
                vec4 hit=impacts[gl_VertexID/80],jet=jets[gl_VertexID/80];
                float n=float(gl_VertexID),a=2.39996*n;
                float age=clockS-hit.z-.061*fract(n*.48231);
                float rise=jet.z*(.32+.82*fract(n*.7329));
                if(jet.w<=0.||age<0.||age>rise/4.905||jet.w<.15*fract(n*.3247)){
                    gl_Position=vec4(2.,2.,2.,1.);gl_PointSize=1.;level=0.;return;
                }
                vec2 ring=vec2(cos(a),sin(a));
                vec2 x=hit.xy+ring*(jet.w+age*jet.z*(.24+.19*sin(n*3.1)))+jet.xy*age;
                float y=age*(rise-4.905*age);
                level=smoothstep(.0,.035,y);
                gl_Position=projectionMatrix*viewMatrix*vec4(x.x,seaLevel+hit.w+y,x.y,1.);
                gl_PointSize=clamp((12.+8.*sin(a))*min(1.,.34+4.*jet.w)/max(.1,gl_Position.w),1.,6.);
            }`,
        fragmentShader:`
            varying float level;
            uniform vec2 phase;
            void main(){
                vec2 q=gl_PointCoord*2.-1.;
                gl_FragColor=vec4(vec3(.91,.97,1.)*(1.-.7*phase.x),level*(1.-smoothstep(.12,1.,dot(q,q))));
            }`}));
    points.frustumCulled=false;scene.add(points);
}

export function lagoonLife(scene,mirror,uniforms,bottom){
    const shoal=new T.Scene(),pod=new Float32Array(4*8),birds=new Float32Array(8*4);
    const fish=new Float32Array((fishCount+rays.length)*8);
    const target=new T.WebGLRenderTarget(640,360);
    uniforms.pod={value:pod};
    uniforms.shoalPose={value:fish};
    uniforms.gullPose={value:birds};
    uniforms.submergedPass={value:false};
    uniforms.underwater={value:target.texture};
    for(const [dolphin,ray,count] of [[true,false,4],[false,false,fishCount],[false,true,rays.length]]){
        const body=new T.InstancedMesh(marineBody(dolphin,ray),new T.ShaderMaterial({
            uniforms,defines:dolphin?{PORPOISE:1}:ray?{RAY:1}:{},side:T.DoubleSide,
            vertexShader:passing+animals,fragmentShader:passing+skin
        }),count);
        body.frustumCulled=false;
        shoal.add(body);
        share(scene,mirror,body.clone());
    }
    droplets(scene,uniforms);
    const pair=Array.from({length:4},(_,i)=>pod.subarray(8*i,8*i+8));
    const school=Array.from({length:fishCount},(_,i)=>fish.subarray(8*i,8*i+8));
    const gulls=Array.from({length:8},(_,i)=>birds.subarray(4*i,4*i+4));
    function move(t,touch){
        for(let i=0;i<pair.length;i++){
            const row=podAt(pair[i],t,i);
            if(touch)for(let j=-1;j<=1;j++){
                const along=j*.54*row[5],d=along*Math.cos(row[4]);
                touch(3*i+j+1,row[0]+d*Math.cos(row[3]),row[1]+along*Math.sin(row[4]),
                    row[2]+d*Math.sin(row[3]),(j===0?.20:.126)*row[5]);
            }
        }
        for(let i=0;i<school.length;i++){
            const p=fishAt(school[i],t,i,bottom);
            if(touch)touch(12+i,p[0],p[1],p[2],.155*p[5]);
        }
        for(let i=0;i<rays.length;i++){
            const [cx,cz]=rays[i],a=t*(.44+.04*i)+i*2;
            const x=cx+2.2*Math.sin(a),z=cz+.95*Math.cos(a);
            const y=-.39+.10*Math.sin(1.55*t+i),angle=Math.atan2(-.95*Math.sin(a),2.2*Math.cos(a));
            const k=8*(fishCount+i);
            fish[k]=x;fish[k+1]=y;fish[k+2]=z;fish[k+3]=angle;fish[k+5]=.94;
            if(touch){
                touch(160+3*i,x,y,z,.22,.115);
                for(const sign of [-1,1]){
                    const side=sign*.63;
                    touch(160+3*i+(sign<0?1:2),x-side*Math.sin(angle),
                        y+.135*Math.sin(t*3.1+i),z+side*Math.cos(angle),.135,.045);
                }
            }
        }
        for(let i=0;i<gulls.length;i++){
            const p=gullAt(gulls[i],t,i);
            if(touch)touch(150+i,p[0],p[1]-.075,p[2],.073,.022);
        }
    }
    function draw(renderer,camera){
        uniforms.submergedPass.value=true;
        const alpha=renderer.getClearAlpha();
        renderer.setRenderTarget(target);
        renderer.setClearAlpha(0);
        renderer.render(shoal,camera);
        renderer.setClearAlpha(alpha);
        uniforms.submergedPass.value=false;
    }
    return {move,draw};
}
