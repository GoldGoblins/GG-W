import * as T from '../../knowledge-cell/vendor/three.module.js';
import {data as nuclei} from './RelationCloudNuclei.js';
import {bodies,landmarks,sources,starFor,relative,pc,equator,world,ly,comoving} from './RelationCloudCosmos.js';
import {data as microwave} from './RelationCloudMicrowave.js';
import {data as infrared} from './RelationCloudInfrared.js';
import {data as ultraviolet} from './RelationCloudUltraviolet.js';

const bytes=data=>Uint8Array.from(atob(data),x=>x.charCodeAt(0));
function chart(a,w){
    const t=new T.DataTexture(a,w,w/2,T.RedFormat);
    t.wrapS=T.RepeatWrapping;t.magFilter=t.minFilter=T.LinearFilter;t.needsUpdate=true;
    return t;
}
const common=`
    varying vec2 uv0;
    uniform mat3 toEquator;
    uniform sampler2D survey;
    vec3 galactic(vec3 v){
        return v*mat3(-.05487556,-.87343709,-.48383502,
                       .49410943,-.44482963,.74698224,
                      -.86766615,-.19807637,.45598378);
    }
    vec2 lonLat(vec3 v){
        return vec2(atan(v.y,v.x)/6.2831853,.5+asin(clamp(v.z,-1.,1.))/3.14159265);
    }
    vec3 ray(){return normalize(vec3(uv0*vec2(.97777778,.55),-1.)*mat3(viewMatrix));}
`;
const sky=common+`
    uniform int band;
    void main(){
        if(band==0){gl_FragColor=vec4(.00037,.00066,.0015,1.);return;}
        vec3 eq=toEquator*ray();
        vec3 g=galactic(eq);
        float signal=texture2D(survey,lonLat(band==3?eq:g)).r;
        vec3 c=vec3(.00037,.00066,.0015);
        if(band==1){
            float t=(signal*255.-128.)/76.;
            c=mix(vec3(.82,.69,.38),t<0.?vec3(.012,.103,.58):vec3(.82,.049,.008),min(1.,abs(t)));
        }else if(band==2){
            signal=pow(signal,.59);
            c=vec3(1.43,.67,.28)*pow(vec3(signal),vec3(.86,1.9,3.8));
        }else if(band==3){
            c=vec3(.66,.62,1.5)*pow(vec3(signal),vec3(1.68,1.2,.69));
        }
        // Zero in IR and UV is an explicit coverage mask.
        if(band>=2&&signal<.002)c=vec3(.004);
        gl_FragColor=vec4(c,1.);
    }`;
const object=common+`
    uniform vec3 centre,albedo,illumination;
    uniform vec3 starOffset;
    uniform float starOpacity;
    uniform float t,tilt;
    uniform int kind;
    uniform bool venus,jupiter,nara;
    uniform sampler2D atlasMap;
    uniform bool mapped;
    uniform highp sampler3D strata;
    float noise3(vec3 p){
        const mat3 turn=mat3(.8,.36,-.48,-.6,.48,-.64,0.,.8,.6);
        return textureLod(strata,turn*p,0.).x-.5;
    }
    float detail(vec3 p){
        return noise3(p)+.52*noise3(2.31*p.yzx)+.24*noise3(6.7*p.zxy)+.11*noise3(18.*p);
    }
    vec3 disc(vec3 p,vec3 d){
        // Pseudo-relativistic image. Disk rays bend around the photon ring.
        float b=length(p);
        vec3 axis=normalize(vec3(.16,.91,.32));
        float a=dot(axis,d);
        vec3 plane=p-d*dot(p,axis)/(abs(a)<.045?(a<0.?-.045:.045):a);
        float u=length(plane);
        float v=dot(p,axis);
        float arc=length(vec2(length(p-axis*v),v*1.25));
        float diskR=min(u,2.7+abs(arc-3.5)*3.6);
        float ring=exp(-19.*abs(b-2.6));
        float az=atan(p.y,p.x);
        float f=detail(vec3(diskR*1.8,az*.34-t*.02,diskR*.28));
        float power=(.85+.9*f)*(1.-smoothstep(4.,12.,diskR))*smoothstep(2.52,2.8,b);
        float beam=clamp(1.1-.71*p.x/max(b,.001),.32,2.);
        vec3 c=albedo*power*beam*3.5*(1.+.42*sin(diskR*18.+f*17.));
        c+=ring*vec3(6.,3.2,1.5);
        if(kind==9)c+=vec3(.26,.65,1.6)*exp(-9.*max(0.,b-abs(v)))*smoothstep(3.,5.,b)*(1.-smoothstep(8.,16.,b));
        return c;
    }
    vec4 volume(vec3 closest,vec3 d,float chord){
        bool galaxy=kind==6;
        float start=max(-chord,-dot(centre,d));
        float stepM=(chord-start)/24.;
        // Midpoints keep neighbouring rays coherent when magnified. A
        // screen-space dither here would be enlarged along with the gas.
        vec3 q=closest+d*(start+.5*stepM);
        vec3 colour=vec3(0.);
        float left=1.;
        mat2 turn=mat2(cos(tilt),sin(tilt),-sin(tilt),cos(tilt));
        vec3 stride=d*stepM;
        if(galaxy){
            if(tilt==0.){
                q=galactic(toEquator*q).xzy;
                stride=galactic(toEquator*stride).xzy;
            }else{
                mat2 inclined=mat2(.91,.4146,-.4146,.91);
                q.xy=turn*q.xy;stride.xy=turn*stride.xy;
                q.yz=inclined*q.yz;stride.yz=inclined*stride.yz;
            }
        }
        float exposure=tilt==0.?mix(.034,1.3,smoothstep(.87,2.1,length(centre))):1.;
        for(int i=0;i<24;i++){
            vec3 p=q;
            float radius=length(p);
            float edge=1.-smoothstep(.45,1.,radius);
            if(galaxy){
                float r=length(p.xz);
                float phi=atan(p.z,p.x)+4.8*log(.15+r);
                // The shared field already carries four noise octaves per channel.
                vec3 bank=textureLod(strata,p*3.1,0.).xyz-.5;
                vec2 fine=textureLod(strata,p.zxy*12.7,0.).xy-.5;
                float twist=.5+.5*cos(phi*2.+2.4*bank.x);
                float disc=exp(-abs(p.y)*29.-2.6*r)*edge;
                float field=bank.y+.49*fine.x;
                float knots=smoothstep(.02,.4,field+.33*twist);
                float dust=disc*smoothstep(-.21,.2,-field)*twist*8.;
                float core=exp(-10.*length(p*vec3(1.,2.,1.)));
                float clusters=pow(smoothstep(.10,.43,fine.y+field*.48),4.);
                vec3 stars=albedo*core*24.+disc*(1.+3.*clusters)*mix(vec3(.4,.42,.77),vec3(1.3,1.48,2.4),twist)*knots*7.;
                colour+=left*stars*stepM*exposure;
                left*=exp(-(dust+core*3.)*stepM);
            }else{
                vec3 knot=textureLod(strata,p*1.57,0.).rgb-.5;
                float puff=knot.x+.46*knot.z;
                float filaments=noise3(p*5.5+.34*knot.y)+.41*noise3(p.zxy*14.+.19*puff);
                float den=smoothstep(-.18,.39,puff+filaments*.39)*edge;
                float star=1./(.035+dot(p,p));
                float emission=den*star*(.12+max(.0,filaments)*1.9);
                vec3 gas=mix(albedo,vec3(.11,.61,1.),smoothstep(-.14,.36,filaments+.34*p.y));
                colour+=left*gas*emission*stepM;
                left*=exp(-den*stepM*(2.3+6.*smoothstep(.05,.4,-filaments)));
            }
            q+=stride;
        }
        // Premultiplied emission and remaining transmission.
        return vec4(colour,1.-left);
    }
    void main(){
        vec3 d=ray();
        float front=dot(centre,d);
        vec3 p=front*d-centre;
        float b=length(p);
        if(kind==6||kind==7){
            if(b>=1.||(front<0.&&length(centre)>1.))gl_FragColor=vec4(0.);
            else gl_FragColor=volume(p,d,sqrt(max(0.,1.-b*b)));
            return;
        }
        if(front<0.&&length(centre)>1.)discard;
        if(kind>=8){
            if(b>16.)discard;
            vec3 c=disc(p,d);
            float a=max(1.-smoothstep(2.52,2.7,b),min(1.,length(c)));
            gl_FragColor=vec4(c,a);return;
        }
        float z=sqrt(max(0.,1.-b*b));
        if(kind==4){
            vec3 axis=normalize(vec3(.18,1.,.34));
            float a=dot(d,axis);
            if(abs(a)>.0001){
                float s=-dot(p,axis)/a;
                float ring=length(p+s*d);
                if(ring>1.18&&ring<2.32&&s+front>0.&&(b>1.||s < -z)){
                    float band=.53+.13*sin(46.*ring)+.17*noise3(vec3(16.*ring));
                    band*=smoothstep(.019,.046,abs(ring-1.95));
                    vec3 hit=p+s*d;
                    if(dot(hit,illumination)<0.&&length(cross(hit,illumination))<1.)band*=.15;
                    gl_FragColor=vec4(albedo*band,band*1.32);return;
                }
            }
        }
        if(b>1.){
            if(kind==1&&b<2.5){
                vec2 plume=textureLod(strata,normalize(p)*2.1+t*.006,0.).rg-.5;
                float glow=exp(-7.3*(b-1.))*(.55+plume.x+.41*plume.y);
                gl_FragColor=vec4(albedo*max(glow,.0)*starOpacity,.0);return;
            }
            discard;
        }
        vec3 n=normalize(p-z*d);
        if(kind==1){
            float f=noise3(n*1.17+starOffset);
            vec3 cells=textureLod(strata,n*17.+t*.007+starOffset,0.).rgb-.5;
            float convection=cells.x+.54*cells.z;
            float spots=smoothstep(.19,.32,f-.17*abs(n.y)+convection*.21);
            vec3 hot=albedo*vec3(1.48,1.08,.82)*(.43+.57*z);
            gl_FragColor=vec4(hot*(1.9+1.35*convection+.59*f)*(1.-.86*spots),1.)*starOpacity;return;
        }
        float f=detail(n*1.17);
        vec3 c=albedo;
        if(mapped){
            // Unwrap derivatives explicitly at the longitude discontinuity.
            vec2 uv=vec2(atan(n.z,-n.x)/6.2831853+(kind==5?.628:.54),.5-asin(clamp(n.y,-1.,1.))/3.14159265);
            vec2 dx=dFdx(uv),dy=dFdy(uv);
            dx.x-=round(dx.x);dy.x-=round(dy.x);
            c=textureGrad(atlasMap,uv,dx,dy).rgb;
            c=c*c*(kind==5?1.16:.79);
            if(kind==5){
                float clouds=detail(n*3.4+f*.23);
                c=mix(c,vec3(.94,.97,1.),.78*smoothstep(.04,.31,clouds));
                c+=vec3(.34,.48,.61)*pow(max(0.,dot(reflect(d,n),illumination)),64.)*smoothstep(.0,.11,c.b-c.r);
            }
        }else if(venus){
            // Opaque cloud deck with a broad shear, without gas-giant stripes.
            float a=.86*n.y*n.y+.27*f;
            vec2 flow=mat2(cos(a),sin(a),-sin(a),cos(a))*n.xz;
            float haze=detail(vec3(flow*2.15,n.y*3.4+f*.42));
            c=mix(c,vec3(.99,.88,.65),.34+.42*haze)*(.98+.19*haze+.07*f);
        }else if(kind==3||kind==4){
            float y=n.y+.052*f;
            float turbulence=detail(vec3(n.x*1.3,7.*y,n.z*1.3));
            float bands=.21*sin(y*35.+turbulence*2.)+.105*cos(y*81.)+.59*turbulence;
            c*=1.+bands*vec3(.54,.87,1.12);
            if(jupiter){
                vec2 meridian=normalize(illumination.xz);
                vec2 vortex=vec2(dot(n.xz,vec2(-meridian.y,meridian.x)),n.y+.34);
                float oval=length(vortex*vec2(4.87,10.3))+2.*step(dot(n.xz,meridian),0.);
                c=mix(c,vec3(.71,.207,.086)*(.89+.27*sin(oval*13.+turbulence*5.)),1.-smoothstep(.59,1.18,oval));
            }
            c=mix(c,vec3(.88,.81,.65),.37*smoothstep(.0,.32,bands));
        }else if(kind==5||kind==0){
            float land=smoothstep(.005,.04,f+.05*noise3(n*5.2));
            if(kind==5)c=mix(c,mix(vec3(.046,.146,.069),vec3(.67,.46,.19),smoothstep(.03,.34,f)),land);
            if(nara)c=mix(vec3(.015,.09,.18),mix(vec3(.26,.073,.22),vec3(.39,.8,.78),smoothstep(.06,.3,f)),land);
            float cloud=detail(n*2.86+f*.42);
            c=mix(c,vec3(.89,.94,1.),smoothstep(.015,.34,cloud));
        }else{
            float rock=detail(n*7.3);
            c*=1.+f+.53*rock;
            n=normalize(n+.073*(textureLod(strata,n*6.5,0.).rgb-.5));
        }
        float key=dot(n,illumination);
        c*=.008+max(0.,key)*1.28;
        if(kind==5||kind==0)c+=vec3(.053,.21,.65)*pow(1.-z,3.)*smoothstep(-.24,.5,key);
        gl_FragColor=vec4(c,1.);
    }`;

// Fetch a packaged mosaic only when its angular size warrants the cost.
// The source JPEG/PNG is stored in its original projection and colour space.
function loadGlobe(name,uniforms,refresh){
    const req=new XMLHttpRequest();
    const file=name==='jorden'?'RelationCloudEarth.png':'RelationCloudMoon.jpg';
    req.open('GET',new URL('./'+file,import.meta.url).href);
    req.responseType='blob';
    req.onload=async()=>{
        try{
            const bitmap=await createImageBitmap(req.response,{colorSpaceConversion:'none'});
            const map=new T.Texture(bitmap);
            map.flipY=false;map.wrapS=T.RepeatWrapping;
            map.onUpdate=()=>bitmap.close();
            map.needsUpdate=true;
            uniforms.atlasMap.value=map;uniforms.mapped.value=true;refresh();
        }catch{console.warn('Planetary mosaic unavailable');}
    };
    req.send();
}
// A sphere clipped by the view frustum only needs the rectangle of its
// perspective tangents. Use radii as units so even distant bodies stay precise.
function bounds(v,r,box){
    const z=-v.z,x=v.x,y=v.y;
    if(z<=-r)return false;
    const sx=.55*16/9,sy=.55;
    if(Math.abs(x)>z*sx+r*Math.hypot(1,sx)||Math.abs(y)>z*sy+r*Math.hypot(1,sy))return false;
    if(z<=r){box.set(0,0,1,1);return true;}
    const h=(z-r)*(z+r);
    const a=r*Math.sqrt(x*x+h),b=r*Math.sqrt(y*y+h);
    const left=Math.max(-1,(x*z-a)/(h*sx)),right=Math.min(1,(x*z+a)/(h*sx));
    const low=Math.max(-1,(y*z-b)/(h*sy)),high=Math.min(1,(y*z+b)/(h*sy));
    if(left>=right||low>=high)return false;
    box.set(.5*(left+right),.5*(low+high),.5*(right-left),.5*(high-low));
    return true;
}
const rectVertex=`
    uniform vec4 rect;
    varying vec2 uv0;
    void main(){
        uv0=rect.xy+position.xy*rect.zw;
        gl_Position=vec4(uv0,0.,1.);
    }`;

// Cache integrated radiance and transmission, never stars or solid bodies.
// One projection per gas volume keeps depth ordering and lets a nearby
// nebula change without reintegrating the much more distant Milky Way.
function gasProjection(mesh,camera,format){
    const material=mesh.material,u=material.uniforms;
    const column=new T.Mesh(mesh.geometry,new T.ShaderMaterial({
        uniforms:u,fragmentShader:object,depthTest:false,depthWrite:false,blending:T.NoBlending,
        vertexShader:`
            uniform vec4 rect;
            varying vec2 uv0;
            void main(){
                uv0=rect.xy+position.xy*rect.zw;
                gl_Position=vec4(position.xy,0.,1.);
            }`
    }));
    column.frustumCulled=false;
    const width=Math.min(128,Math.ceil(format.width/8));
    const target=new T.WebGLRenderTarget(width,Math.round(width*9/16),{type:format.type,depthBuffer:false});
    material.vertexShader=rectVertex;
    const region={value:new T.Vector2()};
    material.uniforms={rect:u.rect,gas:{value:target.texture},region};
    material.fragmentShader=`
        uniform sampler2D gas;
        uniform vec2 region;
        uniform vec4 rect;
        varying vec2 uv0;
        void main(){
            vec2 pixel=.5/vec2(textureSize(gas,0));
            vec2 st=(.5+.5*(uv0-rect.xy)/rect.zw)*region;
            gl_FragColor=texture2D(gas,clamp(st,pixel,region-pixel));
        }`;
    const centre=new T.Vector3(Infinity,0,0),rotation=new T.Quaternion();
    const lastRect=new T.Vector4();
    return {u,column,project(renderer){
        if(!mesh.visible)return;
        // Error below a fraction of a gas texel. Rect size changes from
        // parallax are cheap to apply on the full-resolution composite.
        if(centre.distanceToSquared(u.centre.value)<1e-8&&
            Math.abs(rotation.dot(camera.quaternion))>1-1e-9&&
            Math.abs(lastRect.z-u.rect.value.z)<.0001&&Math.abs(lastRect.w-u.rect.value.w)<.0001)return;
        const w=Math.min(target.width,Math.ceil(format.width*u.rect.value.z*.25)+2);
        const h=Math.min(target.height,Math.ceil(format.height*u.rect.value.w*.25)+2);
        target.viewport.set(0,0,w,h);
        region.value.set(w/target.width,h/target.height);
        renderer.setRenderTarget(target);
        renderer.render(column,camera);
        centre.copy(u.centre.value);rotation.copy(camera.quaternion);lastRect.copy(u.rect.value);
    }};
}
export function spaceView(strata,refresh,format){
    const skyLight=new T.WebGLRenderTarget(format.width,format.height,{type:format.type,depthBuffer:true});
    const scene=new T.Scene(),plane=new T.PlaneGeometry(2,2);
    const maps=[null,chart(bytes(microwave),1024),chart(bytes(infrared),512),chart(bytes(ultraviolet),512)];
    const commonUniforms={strata,toEquator:{value:new T.Matrix3().set(...equator.flat()).transpose()},
        survey:{value:maps[1]},band:{value:0},t:{value:0}};
    function layer(fragmentShader,extra){
        const material=new T.ShaderMaterial({uniforms:{...commonUniforms,rect:{value:new T.Vector4(0,0,1,1)},...extra},depthWrite:false,depthTest:false,
            transparent:true,premultipliedAlpha:true,fragmentShader,
            vertexShader:rectVertex});
        const m=new T.Mesh(plane,material);
        m.frustumCulled=false;scene.add(m);return m;
    }
    layer(sky,{}).renderOrder=-2;
    const stars=new T.BufferGeometry(),n=sources.length;
    const positions=new T.BufferAttribute(new Float32Array(3*n),3);
    const light=new T.BufferAttribute(new Float32Array(2*n),2);
    // Parsecs and absolute magnitudes are static. Only the observer moves.
    const starEye={value:new T.Vector3()},resolved={value:-1},blend={value:0};
    for(const o of sources){
        positions.setXYZ(o.point,...o.p.map((x,j)=>(x-bodies[1].p[j])/pc));
        light.setXY(o.point,10**(-.215*(o.magnitude-6)),o.bv);
    }
    stars.setAttribute('position',positions);stars.setAttribute('flux',light);
    const points=new T.Points(stars,new T.ShaderMaterial({depthWrite:false,depthTest:false,transparent:true,
        blending:T.AdditiveBlending,uniforms:{starEye,resolved,blend},vertexShader:`
            uniform vec3 starEye;
            uniform int resolved;
            uniform float blend;
            attribute vec2 flux;
            varying vec2 photometry;
            void main(){
                vec3 ray=position-starEye;
                float r=max(1.e-12,length(ray));
                float power=min(10.,1.8*flux.x*pow(r,-1.075));
                if(gl_VertexID==resolved)power*=1.-blend;
                photometry=vec2(power,flux.y);
                gl_Position=projectionMatrix*vec4(mat3(viewMatrix)*(ray/r)*500.,1.);
                gl_PointSize=clamp(2.+photometry.x*1.4,1.,8.);
            }`,fragmentShader:`
            varying vec2 photometry;
            void main(){
                vec2 q=gl_PointCoord*2.-1.;
                vec3 c=mix(vec3(.58,.75,1.),vec3(1.,.62,.31),smoothstep(-.09,1.4,photometry.y));
                gl_FragColor=vec4(c*photometry.x*exp(-dot(q,q)*4.),1.);
            }`}));
    points.frustumCulled=false;points.renderOrder=-1;scene.add(points);
    // Survey markers are a scale-dependent visualization. They preserve
    // redshift-survey gaps and are not inflated into visible-light stars.
    const markers=new T.BufferGeometry();
    const markerEye={value:new T.Vector3()};
    let surveyPoints;
    function redshiftSurvey(){
        const src=new Float32Array(bytes(nuclei).buffer);
        const pos=new Float32Array(src.length);
        for(let i=0;i<src.length;i+=3){
            const a=src[i]*Math.PI/180,b=src[i+1]*Math.PI/180,d=comoving(src[i+2])/(1e9*ly);
            pos.set(world([Math.cos(a)*Math.cos(b)*d,Math.sin(a)*Math.cos(b)*d,Math.sin(b)*d]),i);
        }
        markers.setAttribute('position',new T.BufferAttribute(pos,3));
        const points=new T.Points(markers,new T.ShaderMaterial({depthWrite:false,depthTest:false,
            transparent:true,blending:T.AdditiveBlending,uniforms:{eye:markerEye},vertexShader:`
                uniform vec3 eye;
                varying vec3 colour;
                void main(){
                    vec3 off=position-eye;
                    float r=length(off);
                    gl_Position=projectionMatrix*vec4(mat3(viewMatrix)*normalize(off)*500.,1.);
                    gl_PointSize=clamp(1.48+23./(.5+r),1.,5.);
                    colour=mix(vec3(.44,.67,1.),vec3(1.,.36,.092),smoothstep(4.,28.,length(position)));
                    colour*=smoothstep(.0,.07,length(eye))*.47;
                }`,fragmentShader:`
                varying vec3 colour;
                void main(){
                    vec2 q=gl_PointCoord*2.-1.;
                    gl_FragColor=vec4(colour*exp(-dot(q,q)*3.2),1.);
                }`}));
        points.frustumCulled=false;points.renderOrder=-1;scene.add(points);
        return points;
    }
    // Share a single resolved photosphere. All other stars remain in
    // one point draw, including the Sun when viewed from another system.
    const objects=landmarks.filter(o=>o.type!==1||o===bodies[1]);
    const layers=objects.map(o=>layer(object,{nara:{value:o.name==='nara'},venus:{value:o.name==='venus'},jupiter:{value:o.name==='jupiter'},mapped:{value:false},atlasMap:{value:null},kind:{value:o.type},centre:{value:new T.Vector3()},
        starOpacity:blend,starOffset:{value:new T.Vector3()},illumination:{value:new T.Vector3()},albedo:{value:new T.Color(o.colour)},tilt:{value:o.angle}}));
    const camera=new T.PerspectiveCamera(2*Math.atan(.55)*180/Math.PI,16/9,1,1000);
    const angles=new T.Euler(),basis=new T.Matrix4(),rotation=new T.Matrix4();
    const gas=layers.map((m,i)=>[6,7].includes(objects[i].type)?gasProjection(m,camera,format):null);
    const inverse=new T.Quaternion(),local=new T.Vector3(),v=new T.Vector3();
    const noon=new T.Vector3(...bodies[1].p).normalize(),clock=new T.Quaternion();
    function update(view,t,nearCamera,solarVector){
        const {space,frame}=view;
        if(nearCamera){
            // Rotate the observer with the local daylight clock. The Sun,
            // stars and interstellar volumes stay in the same inertial frame.
            clock.setFromUnitVectors(solarVector,noon);
            camera.quaternion.copy(clock).multiply(nearCamera.quaternion);
        }else{
            rotation.makeRotationFromEuler(angles.set(view.pitch,-view.yaw,0,'YXZ'));
            camera.quaternion.setFromRotationMatrix(basis.makeBasis(...frame.map(x=>new T.Vector3(...x))).multiply(rotation));
        }
        inverse.copy(camera.quaternion).invert();
        commonUniforms.band.value=space.band;
        commonUniforms.survey.value=maps[space.band||1];
        commonUniforms.t.value=t;
        const eye=relative(bodies[1],space).map(x=>-x/pc);
        markerEye.value.fromArray(eye).multiplyScalar(pc/(1e9*ly));
        const surveyVisible=!space.band&&markerEye.value.length()>.0001;
        if(surveyVisible&&!surveyPoints)surveyPoints=redshiftSurvey();
        if(surveyPoints)surveyPoints.visible=surveyVisible;
        points.visible=!space.band&&Math.hypot(...eye)<1e5;
        starEye.value.fromArray(eye);
        let homeInView=false;
        const primary=starFor(bodies[space.anchor]);
        resolved.value=primary.point;
        blend.value=0;
        for(const [i,base] of objects.entries()){
            const o=base.type===1?primary:base;
            const m=layers[i],u=gas[i]?.u??m.material.uniforms;
            if(space.band||(nearCamera&&i===0)){m.visible=false;continue;}
            const relativeCentre=relative(o,space);
            const d=Math.hypot(...relativeCentre);
            if(o.type===1){
                blend.value=1-T.MathUtils.smoothstep(d/o.radius,230,680);
                u.albedo.value.setHex(o.colour);
                u.starOffset.value.set((o.point*.7161)%1,(o.point*.3497)%1,(o.point*.9513)%1);
            }
            u.centre.value.fromArray(relativeCentre).divideScalar(o.radius);
            local.copy(u.centre.value).applyQuaternion(inverse);
            // Use the real terrain, atmosphere and clouds while the home
            // world still spans more than five pixels at 720p. Crossing the
            // floating-origin boundary is a navigation detail only.
            if(i===0&&d/o.radius<256){
                homeInView=bounds(local,1.31,u.rect.value);
                m.visible=false;
                continue;
            }
            const radius=o.type>=8?16:o.type===1?2.5:o.type===4?2.32:1;
            m.visible=(o.type===1?blend.value>0:d/o.radius<(o.type>=8?9000:2500))&&bounds(local,radius,u.rect.value);
            if(!m.visible)continue;
            if(!m.userData.requested&&(o.name==='jorden'||o.name==='månen')&&d<o.radius*140){
                m.userData.requested=true;
                loadGlobe(o.name,u,refresh);
            }
            u.illumination.value.fromArray(starFor(o).p).sub(v.fromArray(o.p)).normalize();
            m.renderOrder=90-Math.log(Math.max(d,o.radius)/ly);
        }
        return homeInView;
    }
    function render(renderer,drawPilot=null){
        for(const field of gas)field?.project(renderer);
        renderer.setRenderTarget(skyLight);
        renderer.render(scene,camera);
        drawPilot?.(renderer);
        renderer.setRenderTarget(null);
    }
    function prepare(renderer){
        // Queue the common material variants alongside the coast programs,
        // before any motion can cross the top of the atmosphere.
        renderer.compile(scene,camera);
        renderer.compile(gas.find(Boolean).column,camera);
    }
    return {scene,camera,prepare,update,render,texture:skyLight.texture};
}
