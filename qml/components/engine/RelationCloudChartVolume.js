// Volume view of the same four comoving density fields that cosmosAt()
// samples. Transfer is in local units of contrast; catalogue support
// affects colour only. A bright voxel is never a new address.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {equator,ly,surveyEye} from './RelationCloudCosmos.js';
import {cosmicField} from './RelationCloudCosmicWeb.js';
import {webLevels} from './RelationCloudWebData.js';
import {epochOf,expansion} from './RelationCloudCosmology.js';
import {global,ramp} from './RelationCloudChartSpace.js';

const vertexShader=`
out vec2 screen;
void main(){
    gl_Position=vec4(position.xy,0.,1.);screen=position.xy;
}`;
const fragmentShader=`
precision highp sampler3D;
in vec2 screen;
uniform vec3 origin,axisX,axisY,axisZ;
uniform vec2 size;
uniform float inverseEye;
uniform sampler3D density,flow;
uniform vec4 radius,refine;
uniform float growth,amount,steps,model;
out vec4 outPixel;
// Texel centres, not the edges of the packed slabs. Avoid filtering
// through the seam between two different physical volumes.
vec3 coord(vec3 p,float j,float n){
    vec3 uv=clamp(.5+.5*p,.5/n,1.-.5/n);
    return vec3(uv.xy,(j+uv.z)*.25);
}
vec2 layer(vec3 q,float j){
    vec4 sample4=texture(density,coord(q,j,80.));
    float movement=texture(flow,coord(q,j,16.)).r;
    float x=(255.*sample4.r-128.)/23.*growth+.45*(movement*255.-128.)/48.;
    return vec2(x,sample4.b);
}
vec2 field(vec3 p,float d){
    vec2 s=layer(p/radius.x,0.);
    for(int j=1;j<4;j++){
        float width=j==1?radius.y:j==2?radius.z:radius.w;
        float weight=j==1?refine.y:j==2?refine.z:refine.w;
        float r=d/width;
        if(r>=.985||weight<=0.)break;
        float wt=weight*(1.-smoothstep(.685,.985,r));
        s=mix(s,layer(p/width,float(j)),wt);
    }
    return s;
}
void main(){
    // One world unit is the width of the instrument. Clip against the
    // horizon and an isotropic inspection volume around the observer.
    vec3 offset=(screen.x*size.x)*axisX+(screen.y*size.y)*axisY;
    vec3 p=origin+offset,ray=normalize(axisZ-inverseEye*offset);
    float h=dot(p,ray);
    vec3 b=p-ray*h;
    float d2=radius.x*radius.x-dot(b,b);
    if(d2<=0.)discard;
    float extent=sqrt(d2),back=max(-.72,-h-extent),front=min(.72,-h+extent);
    if(front<=back)discard;
    float ds=(front-back)/steps;
    vec4 acc=vec4(0.);
    vec3 base=mix(vec3(.145,.31,.59),vec3(.04,.44,.53),model);
    for(int i=0;i<192;i++){
        if(float(i)>=steps||acc.a>.993)break;
        float t=front-ds*(float(i)+.5);
        vec3 q=p+ray*t;
        vec2 s=field(q,length(q));
        float a=s.x/max(.24,growth);
        float rho=max(a-.52,0.);
        float power=4.8*rho*rho+42.*rho*rho*rho;
        if(power<=.0001)continue;
        float cover=(1.-smoothstep(.56,.72,abs(t)))*amount;
        float alpha=1.-exp(-power*cover*ds);
        vec3 col=mix(base,vec3(.20,.83,.94),smoothstep(.76,2.4,a));
        col=mix(col,vec3(.98,.65,.29),s.y*.64);
        col=mix(col,vec3(1.,.945,.84),smoothstep(1.95,3.25,a)*.88);
        col*=.77+.43*t;
        acc+=(1.-acc.a)*alpha*vec4(col,1.);
    }
    // A premultiplied transparent layer keeps the axes and analysis
    // volume separate from the catalogue drawn by the 2D compositor.
    outPixel=acc;
}`;
function volumeTexture(data,width,red){
    const t=new T.Data3DTexture(data,width,width,4*width);
    t.format=red?T.RedFormat:T.RGBAFormat;
    t.minFilter=t.magFilter=T.LinearFilter;
    t.unpackAlignment=1;t.needsUpdate=true;
    return t;
}
export function densityVolume(){
    const m=cosmicField();
    const density=volumeTexture(m.texture,m.width,false),flow=volumeTexture(m.motion,16,true);
    const uniforms={density:{value:density},flow:{value:flow}};
    for(const k of ['origin','axisX','axisY','axisZ','size','inverseEye','radius','refine','growth','amount','steps','model'])
        uniforms[k]={value:null};
    const material=new T.ShaderMaterial({glslVersion:T.GLSL3,uniforms,vertexShader,fragmentShader,
        blending:T.NoBlending,depthWrite:false,depthTest:false});
    const mesh=new T.Mesh(new T.PlaneGeometry(2,2),material),camera=new T.Camera();
    mesh.frustumCulled=false;
    let last;
    return {draw(f,canvas,renderer){
        const {sc,px,axis,w,pan,W,H,full,style}=f;
        const q=epochOf(sc.space)??expansion();
        if(q.growth==null||q.z>1090)return;
        const span=w/ly;
        const toICRS=p=>global(equator,global(sc.basis,p));
        const eye=surveyEye(sc.space),offset=toICRS(pan);
        const ratio=f.primary?1:Math.min(1,(full?558:258)/Math.max(W,H));
        const x=Math.round(W*ratio),y=Math.round(H*ratio);
        if(canvas.width!==x||canvas.height!==y)renderer.setSize(x,y,false);
        if(last!==q.a){m.at(q.a);flow.needsUpdate=true;last=q.a;}
        const params={
            origin:eye.map((v,i)=>v/span-offset[i]),size:[W/(2*px),H/(2*px)],inverseEye:f.eye?1/f.eye:0,
            axisX:toICRS(axis[0]),axisY:toICRS(axis[1]),axisZ:toICRS(axis[2]),
            radius:webLevels.map(l=>l.extent/span),
            refine:webLevels.map(l=>ramp(.25,1.35,2*l.extent*px/(span*l.width))),
            growth:q.growth,amount:ramp(5e6,48e6,span)*(.18+.82*ramp(.002,.35,q.growth)),
            steps:full?188:104,model:style===2?1:0};
        for(const [key,value] of Object.entries(params))uniforms[key].value=value;
        if(!f.primary)canvas.hidden=false;
        renderer.render(mesh,camera);f.volume=true;
    },close(){density.dispose();flow.dispose();mesh.geometry.dispose();material.dispose();}};
}
