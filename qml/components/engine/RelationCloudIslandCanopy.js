// Oriented Gaussian leaf volumes. Procedural placement follows the actual
// branches, with the colour range of the inlet and granite beach references.
// This is an opaque foliage approximation, not a trained multiview capture.
import * as T from '../../knowledge-cell/vendor/three.module.js';

import {curvature} from './RelationCloudPlanetView.js';

export function canopyField(){
    const centers=[],radii=[],pigments=[];
    const shades=[0x152915,0x223d1c,0x305320,0x295a29,0x4d762a,0x69862c,0x899f32,0xadba44];
    let seed=873829;
    function jitter(){
        seed=(Math.imul(seed,1664525)+1013904223)>>>0;
        return seed/4294967296;
    }
    function spray(p,size){
        // Distribute tips throughout the volume, with brighter new growth
        // towards the top and the outside. A spray follows one branch.
        const orientation=6.283*jitter();
        for(let i=0;i<28;i++){
            const angle=orientation+i*2.399963,reach=size*(.35+.65*jitter());
            const height=jitter()*1.7-.81;
            const span=reach*Math.sqrt(1-height*height);
            centers.push(p.x+span*Math.cos(angle),p.y+height*size*.85,p.z+span*Math.sin(angle));
            const length=size*(.28+.27*jitter());
            radii.push(length,length*(.31+.18*jitter()),angle+.83*(jitter()-.5),height+.27*jitter());
            const rgb=shades[Math.min(7,Math.floor(2.19+height*2.1+3.4*jitter()))];
            pigments.push(rgb>>16,(rgb>>8)&255,rgb&255);
        }
    }
    function draw(scene,mirror,uniforms,projection){
        const mesh=new T.InstancedBufferGeometry();
        mesh.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3));
        mesh.setIndex([0,1,2,0,2,3]);
        mesh.instanceCount=centers.length/3;
        const attribute=(name,values,n,Type)=>{
            const a=new T.InstancedBufferAttribute(new Type(values),n,Type===Uint8Array);
            a.onUpload(function(){this.array=null;});
            mesh.setAttribute(name,a);
            values.length=0;
        };
        attribute('center3',centers,3,Float32Array);
        attribute('ellipse',radii,4,Float32Array);
        attribute('foliage',pigments,3,Uint8Array);
        const shader=new T.ShaderMaterial({uniforms,alphaToCoverage:true,
            vertexShader:projection+curvature+`
                attribute vec3 center3,foliage;
                attribute vec4 ellipse;
                uniform float clockS,seaLevel;
                uniform bool reflected;
                uniform sampler2D canopy;
                uniform vec2 phase;
                uniform vec4 windTrack,wetLayer;
                uniform float rainCloud;
                varying vec2 offset;
                varying vec3 leaf;
                varying vec2 seed;
                varying vec3 sheen;
                void main(){
                    vec3 p=center3;
                    seed=fract(p.xz*vec2(.71,.64)+p.y*.337);
                    vec2 flow=normalize(windTrack.zw+vec2(.001));
                    float front=dot(p.xz,flow);
                    float pulse=(.62+.38*sin(.78*clockS-front*.57))*min(2.4,.6+.24*length(windTrack.zw)+rainCloud*.74);
                    float sway=pulse*(.031*sin(1.64*clockS-front*1.77)+.012*sin(3.83*clockS-p.z*4.1));
                    p+=vec3(flow.x,.42,flow.y)*sway;
                    float h=texture2D(canopy,projectLight(p)).r*16.-2.;
                    float light=1.-.56*smoothstep(.04,.38,h-p.y);
                    vec3 axis=normalize(vec3(cos(ellipse.z),ellipse.w,sin(ellipse.z)));
                    vec3 side=vec3(-axis.z,0.,axis.x)/length(axis.xz);
                    vec3 up=cross(side,axis);
                    vec3 sun=normalize(vec3(shadowSlope.x,1.,shadowSlope.y));
                    float facing=dot(up,sun);
                    vec3 toEye=cameraPosition-bendPoint(p,seaLevel);
                    if(reflected)toEye.y=2.*seaLevel-cameraPosition.y-p.y;
                    float dist=length(toEye);
                    vec3 halfDir=normalize(toEye/max(dist,.001)+sun);
                    // The two sides of the fold catch the sky at different
                    // angles. Keep the specular lobe wide on distant leaves.
                    sheen=vec3(dot(halfDir,up),dot(halfDir,side),light*(1.-phase.x));
                    leaf=foliage*vec3(.98,1.,.9)*(.60+.62*abs(facing))*light;
                    leaf=mix(leaf*(1.-.24*wetLayer.x),vec3(.7,.82,.91)*light,wetLayer.w*smoothstep(.22,.85,up.y));
                    sheen.z*=1.+wetLayer.x*1.8;
                    leaf*=mix(mix(vec3(1.),vec3(1.,.68,.46),phase.y),vec3(.12,.225,.36),phase.x);
                    leaf=mix(leaf,vec3(.46,.69,.88)*(1.-.92*phase.x),smoothstep(18.,255.,dist)*.47);
                    vec3 flip=vec3(1.,reflected?-1.:1.,1.);
                    if(reflected)p.y=2.*seaLevel-p.y;
                    vec4 eye=viewMatrix*vec4(bendPoint(p,seaLevel),1.);
                    vec4 clip=projectionMatrix*eye;
                    if(clip.w<.04||abs(clip.x)>clip.w+.5||abs(clip.y)>clip.w+.5){
                        gl_Position=vec4(2.,2.,2.,1.);offset=vec2(0.);return;
                    }
                    // S contains the three principal radii in camera space.
                    // Project covariance J S S^T J^T and factor the 2D
                    // ellipse directly, including its nonzero depth axis.
                    float farLeaf=smoothstep(.55,3.8,dist);
                    mat3 S=mat3(viewMatrix)*mat3(axis*flip*ellipse.x,side*flip*ellipse.y,
                        up*flip*ellipse.y*(.072+.31*farLeaf));
                    vec2 slope=eye.xy/clip.w;
                    vec3 dx=vec3(1.,0.,slope.x)*S;
                    vec3 dy=vec3(0.,1.,slope.y)*S;
                    float a=sqrt(max(1.e-9,dot(dx,dx)));
                    float b=dot(dx,dy)/a;
                    float c=sqrt(max(1.e-9,dot(dy,dy)-b*b));
                    // Recover the long leaf axis in the unit disc so that
                    // its fold and veins rotate with the projected volume.
                    vec2 axis2=vec2(dx.x/a,(dy.x-b*dx.x/a)/c);
                    vec2 ridge=length(axis2)>.001?normalize(axis2):vec2(1.,0.);
                    offset=vec2(dot(position.xy,ridge),dot(position.xy,vec2(-ridge.y,ridge.x)));
                    vec2 delta=mat2(a,b,0.,c)*position.xy;
                    clip.xy+=delta*vec2(projectionMatrix[0][0],projectionMatrix[1][1]);
                    // Give nearby leaves perspective depth at each corner.
                    // The unit disc basis is shared across the transition.
                    float orientation=sign(dx.x*dy.y-dy.x*dx.y);
                    vec3 corner=eye.xyz+S*vec3(offset.x,orientation*offset.y,0.);
                    offset.y*=orientation;
                    gl_Position=mix(projectionMatrix*vec4(corner,1.),clip,farLeaf);
                }`,
            fragmentShader:`
                varying vec2 offset;
                varying vec3 leaf;
                varying vec2 seed;
                varying vec3 sheen;
                uniform vec4 observer;
                uniform sampler2D cloudPass;
                uniform vec2 sceneSize;
                uniform highp sampler2DArray botany;
                uniform sampler2D coastGrain;
                void main(){
                    float x=offset.x,y=offset.y+(.12+.18*seed.y)*(x*x-.48);
                    vec3 fleck=texture2D(coastGrain,seed+offset*vec2(.37,.14)).rgb-.5;
                    float r2=x*x+y*y*(1.+1.47*x*x-.31*x+.22*fleck.y);
                    float density=exp(-2.5*r2);
                    float aa=max(.005,fwidth(x)+fwidth(y));
                    float rib=1.-smoothstep(.0,.012+.48*aa,abs(y));
                    float path=x-.36*abs(y)-.15*y*y+.017*fleck.b;
                    float channel=fract((5.1+2.6*seed.x)*path+seed.y);
                    float vein=1.-smoothstep(.006,.064+aa,abs(channel-.5));
                    float micro=(.19*rib*(1.-x)+.105*vein*(1.-abs(y))+.34*fleck.x+.16*fleck.z)
                        *(1.-smoothstep(.023,.16,aa));
                    // Optical coverage for MSAA. The single-sample inset and
                    // mirror use the same depth-tested cut at the leaf edge.
                    vec4 blade=texture(botany,vec3(.5+.23*offset.y,.5+.41*offset.x,4.));
                    float tissue=blade.g-.55*blade.a;
                    if(density<.094)discard;
                    float roll=.29*y+.13*sign(y)+.11*x*(seed.y-.5)+.19*tissue;
                    float nh=abs(sheen.x+roll*sheen.y)*inversesqrt(1.+roll*roll);
                    float wax=smoothstep(.86,1.,nh);
                    vec3 color=leaf*(.82+.19*density+.19*x+.12*y+micro+.58*tissue);
                    color*=1.+.17*sign(y)*(seed.x-.5);
                    color+=vec3(.161,.176,.19)*wax*wax*sheen.z*(1.-smoothstep(.04,.31,aa));
                    color=max(color,vec3(0.));color*=color;
                    if(observer.w>105.){
                        vec4 cloud=texture2D(cloudPass,gl_FragCoord.xy/sceneSize);
                        color=color*cloud.a+2.*cloud.rgb;
                    }
                    gl_FragColor=vec4(color,
                        smoothstep(.094,.23,density));
                }`});
        for(const view of [scene,mirror]){
            const leaves=new T.Mesh(mesh,shader);
            leaves.frustumCulled=false;
            view.add(leaves);
        }
    }
    return {spray,draw};
}
