// A single display transform for the planet, including the submerged camera.
// Colour attachments hold scene light. Depth, coverage and packed data textures
// never receive the display transform.
import * as T from '../../knowledge-cell/vendor/three.module.js';

import {sunPosition,seaIntersection} from './RelationCloudWeather.js';
import {radius} from './RelationCloudPlanet.js';
import {stormAir} from './RelationCloudIslandClouds.js';

const screenVertex=`
    varying vec2 uv0;
    void main(){ uv0=uv; gl_Position=vec4(position.xy,0.,1.); }
`;
const common=`
    uniform highp sampler2D colour,zbuf;
    uniform vec2 lens,clipRange,pixel;
    varying vec2 uv0;
    float depthAt(vec2 uv){
        // Ray steps diverge at edges. Depth has only level zero.
        float d=textureLod(zbuf,uv,0.).x;
        // A clear texel is the sky. Do not lose the far-plane sentinel
        // to cancellation when near/far is of order 1e-7 during ascent.
        if(d>=1.)return clipRange.y;
        return clipRange.x/((1.-d)+d*(clipRange.x/clipRange.y));
    }
    vec3 surface(vec2 uv,float z){return vec3((2.*uv-1.)*lens,-1.)*z;}
    vec3 rgb(vec2 uv){return texture2D(colour,uv).rgb;}
    float luma(vec3 c){return dot(c,vec3(.2126,.7152,.0722));}
`;
// First-hit diffuse rays. Trace in view metres, projecting each segment into
// the eye depth and the sun's orthographic depth. The latter sees surfaces
// behind the camera. Neither buffer can recover a surface hidden from both.
const ambient=common+`
    uniform highp sampler2D shade,fluxMap;
    uniform mat4 viewToSun;
    uniform float sunSpan;
    uniform vec3 lightDir;
    uniform float mist;
    uniform float sunPower;
    #ifdef GROVE
    vec3 shafts(vec3 p){
        float dist=min(length(p),58.);
        vec3 ray=normalize(p);
        vec3 stride=(viewToSun*vec4(ray*dist,0.)).xyz*(.5/12.);
        vec3 q=viewToSun[3].xyz*.5+.5+stride*.5;
        float direct=0.;
        for(int i=0;i<12;i++){
            float vis=step(q.z-.0005,textureLod(shade,q.xy,0.).x);
            float border=max(abs(q.x-.5),abs(q.y-.5));
            direct+=vis*(1.-smoothstep(.42,.50,border));
            q+=stride;
        }
        float phase=.12+.88*pow(max(0.,dot(ray,lightDir)),5.);
        float path=mist*(1.-exp(-dist*.041));
        return path*vec3(1.,.823,.53)*phase*direct*.043;
    }
    #endif
    vec3 tangent(vec3 origin,vec2 uv,vec2 delta){
        vec2 a=uv-delta,b=uv+delta;
        vec3 left=origin-surface(a,depthAt(a)),right=surface(b,depthAt(b))-origin;
        return abs(left.z)<abs(right.z)?left:right;
    }
    vec4 traceDiffuse(vec3 origin, vec3 ray,float radius,float bias,vec3 sunOrigin){
        vec3 stepSun=(viewToSun*vec4(ray,0.)).xyz*.5;
        float prev=0.;
        bool clearPath=false;
        // The sun map stores one illuminated side. A ray starting behind
        // a wall cannot collect the colour from its lit face.
        bool sunRay=sunSpan>0.&&stepSun.z>0.;
        float previousGap=sunRay?(sunOrigin.z-textureLod(shade,sunOrigin.xy,0.).r)*sunSpan:0.;
        for(int j=1;j<=6;j++){
            float t=radius*float(j*j)/36.;
            vec3 q=origin+ray*t;
            float segment=t-prev;
            prev=t;
            vec2 tap=.5+.5*q.xy/(max(.001,-q.z)*lens);
            if(q.z<-clipRange.x&&all(lessThan(abs(tap-.5),vec2(.499)))){
                float gap=-q.z-depthAt(tap);
                if(clearPath&&gap>bias&&gap<bias*3.+segment*.85){
                    vec3 hit=textureLod(colour,tap,0.).rgb;
                    float fall=1.-.85*t/radius;
                    return vec4(hit*fall/max(1.,.60*luma(hit)),fall);
                }
                clearPath=gap<=bias;
            }
            if(sunRay){
                vec3 s=sunOrigin+stepSun*t;
                if(all(lessThan(abs(s-.5),vec3(.497)))){
                    float behind=(s.z-textureLod(shade,s.xy,0.).r)*sunSpan;
                    if(t>.072&&previousGap<-.002&&behind>=0.&&behind<.065+segment*stepSun.z*sunSpan){
                        vec3 hit=textureLod(fluxMap,s.xy,0.).rgb*sunPower;
                        float fall=1.-.78*t/radius;
                        return vec4(hit*fall,fall);
                    }
                    previousGap=behind;
                }
            }
        }
        return vec4(0.);
    }
    void main(){
        vec2 uv=uv0+.5*pixel;
        float z=depthAt(uv);
        if(z>105.){gl_FragColor=vec4(0.);return;}
        vec3 p=surface(uv,z);
        vec3 tx=tangent(p,uv,vec2(pixel.x,0.)),ty=tangent(p,uv,vec2(0.,pixel.y));
        vec3 crossN=cross(tx,ty);
        // Subpixel silhouettes can collapse both finite differences.
        // Never feed an undefined direction to the diffuse gather.
        if(dot(crossN,crossN)<1.e-19){gl_FragColor=vec4(0.);return;}
        vec3 n=normalize(crossN);
        vec3 x=normalize(tx),y=cross(n,x);
        float radius=min(4.4,.74+.132*z);
        float bias=.002+.00145*z;
        vec3 origin=p+n*bias*1.65;
        vec3 s=(viewToSun*vec4(origin,1.)).xyz*.5+.5;
        // Interleave four cosine-weighted directions per half-res pixel.
        // Screen-stable phases avoid temporal grain on stationary foliage.
        float angle=dot(mod(floor(gl_FragCoord.xy),2.),vec2(1.571,.7854));
        vec2 cs=vec2(cos(angle),sin(angle));
        vec4 total=vec4(0.);
        for(int i=0;i<4;i++){
            float u=(float(i)+.5)*.25;
            vec3 ray=n*sqrt(1.-u)+(cs.x*x+cs.y*y)*sqrt(u);
            total+=traceDiffuse(origin,ray,radius,bias,s);
            cs=mat2(-.73737,.67549,-.67549,-.73737)*cs;
        }
        total*=.25;
        #ifdef GROVE
            total.rgb+=shafts(p);
        #endif
        gl_FragColor=total*(1.-smoothstep(65.,105.,z));
    }
`;
// Optical diffusion, autofocus and a short camera shutter. Motion uses the
// previous camera transform, never a blend of stale colour frames.
const optics= `
    uniform mat4 previousClip;
    uniform float shutter,airAmount;
    uniform sampler2D meter;
    vec3 lensLight(float z){
        vec3 centre=rgb(uv0);
        if(film<.001)return centre;
        vec2 drag=vec2(0.);
        if(shutter>0.){
            vec4 last=previousClip*vec4(surface(uv0,z),1.);
            if(last.w>.01)drag=(.5*(last.xy/last.w+1.)-uv0)*shutter/pixel;
            drag*=min(1.,9./max(.001,length(drag)));
        }
        // Dioptres measure defocus consistently through close approaches.
        float focus=textureLod(meter,vec2(.5),0.).r;
        float gap=abs(focus-1./max(.06,z));
        float coc=min(4.5,max(0.,gap-.069)*min(3.2,6./max(1.,focus)));
        coc+=.9*smoothstep(23.,135.,z)*airAmount;
        float spread=coc+length(drag);
        if(spread<.32)return centre;
        vec3 sum=centre;
        float norm=1.;
        vec2 iris=vec2(.94,.342);
        for(int i=0;i<12;i++){
            float u=(float(i)+.5)/12.;
            vec2 tap=uv0+pixel*(iris*sqrt(u)*coc+drag*(u-.5));
            iris=mat2(-.73737,.67549,-.67549,-.73737)*iris;
            float s=depthAt(tap);
            float weight=smoothstep(.72,.99,s/max(z,.0001));
            // Prevent a distant bright patch from erasing a foreground edge.
            weight*=1.-.94*smoothstep(.15,.55,abs(z-s)/max(z,.001));
            vec3 c=textureLod(colour,tap,0.).rgb;
            if(any(isnan(c))||any(isinf(c)))continue;
            weight*=1.+min(1.6,.48*luma(c));
            sum+=weight*c;
            norm+=weight;
        }
        return mix(centre,sum/norm,smoothstep(.32,1.08,spread));
    }
`;
const autofocus=common+`
    uniform bool portrait;
    void main(){
        float d[9];
        for(int i=0;i<9;i++){
            vec2 delta=vec2(i%3-1,i/3-1)*vec2(.045,.054);
            float z=depthAt(.5+delta);
            // Third person is offset left of centre. Sample the shoulders
            // as well, so the far wall behind the player cannot steal focus.
            if(portrait)z=min(z,depthAt(vec2(.337,.54)+delta));
            d[i]=1./max(.06,z);
        }
        // A single twig crossing the centre cannot set the focal plane.
        for(int i=0;i<5;i++)for(int j=i+1;j<9;j++){
            float a=min(d[i],d[j]);
            d[j]=max(d[i],d[j]);d[i]=a;
        }
        gl_FragColor=vec4(d[4],0.,0.,1.);
    }`;
// Quarter-size optical scatter. Keep energy from ordinary bright surfaces
// as well as tiny specular highlights. Mip levels form progressively wider lobes.
const bright=common+`
    void main(){
        vec3 radiance=vec3(0.);
        for(int y=0;y<4;y++)for(int x=0;x<4;x++){
            vec3 c=rgb(uv0+pixel*(vec2(x,y)-1.5));
            if(any(isnan(c))||any(isinf(c)))continue;
            float peak=max(c.r,max(c.g,c.b));
            radiance+=c*(.21+.79*smoothstep(.21,1.08,peak))*min(1.,9./max(.001,peak));
        }
        gl_FragColor=vec4(radiance/16.,1.);
    }`;
const diffusion=common+`
    uniform sampler2D glareMap;
    vec3 tent(float level){
        vec2 h=pixel*(exp2(level)*2.65);
        vec3 a=textureLod(glareMap,uv0+h,level).rgb+textureLod(glareMap,uv0-h,level).rgb;
        h.x=-h.x;
        return .25*(a+textureLod(glareMap,uv0+h,level).rgb+textureLod(glareMap,uv0-h,level).rgb);
    }
    void main(){
        gl_FragColor=vec4(tent(0.)*.32+tent(1.)*.27+tent(2.)*.19+tent(3.)*.145+tent(4.)*.075,1.);
    }`;
// Store integrated radiance and transmission at half linear resolution.
// The close campfire plume and the rain streaks keep full resolution.
const airDepth=seaIntersection+`
    uniform vec4 eyeOnPlanet;
    uniform mat4 viewToGlobe;
    float airDistance(vec3 ray,float z){
        if(z<clipRange.y*.985)return z*length(ray);
        return seaRange(eyeOnPlanet,normalize(ray),${radius}.);
    }
`;
const weatherVolume=common+airDepth+stormAir+`
    uniform highp sampler3D density,weatherField;
    uniform vec3 stormSun,planetOrigin;
    uniform vec2 weatherFX;
    uniform float haze,time,daylight;
    void main(){
        vec3 ray=mat3(viewToGlobe)*surface(uv0,1.);
        float len=airDistance(ray,depthAt(uv0));
        float farM=len>0.?min(420.,len):420.;
        int steps=haze>0.||weatherFX.y>.01?12:8;
        float ds=farM/float(steps);
        vec3 stride=normalize(ray)*ds;
        vec3 point=viewToGlobe[3].xyz+.5*stride;
        float column=0.;
        float throughput=1.;
        vec3 scatter=vec3(0.);
        float rain=weatherFX.x,fog=weatherFX.y;
        vec3 direction=normalize(ray);
        float forwardLight=pow(max(0.,dot(direction,stormSun)),5.);
        for(int i=0;i<12;i++){
            if(i>=steps||throughput<.012)break;
            float altitude=length(point+planetOrigin)-${radius}.;
            vec3 p=point+vec3(-time*.72,0.,time*.4);
            float billow=textureLod(density,p*.0029,0.).x;
            float wisp=textureLod(density,p*.011,0.).z;
            if(haze>0.){
                float band=altitude-70.-(billow-.5)*118.;
                float bank=1.-smoothstep(5.,46.,abs(band));
                float torn=textureLod(density,p*.029,0.).y;
                column+=bank*smoothstep(.41,.70,billow*.56+wisp*.32+torn*.12);
            }
            if(rain+fog>.001){
                // Extinction and in-scattering between camera and actual
                // scene depth, including camera rays ending on the sky.
                float beam=deckBeam(weatherField,point+planetOrigin,stormSun,time);
                float low=1.-smoothstep(36.,156.,altitude);
                float veil=smoothstep(.22,.74,.65*billow+.35*wisp);
                float extinction=.00038+low*(.00074+.0032*veil);
                float mist=.0054+.024*veil*(.49+.51*low);
                float absorb=1.-exp(-ds*(rain*extinction+fog*mist)*(1.-smoothstep(125.,207.,altitude)));
                vec3 tint=mix(vec3(.006,.011,.022),vec3(.048,.092,.116),daylight);
                vec3 lit=vec3(.82,.83,.76)*beam*(.60+1.20*forwardLight)*daylight;
                vec3 water=mix(tint+lit,vec3(.017,.027,.039)+daylight*(vec3(.25,.33,.41)+.31*lit),fog);
                scatter+=throughput*absorb*water;
                throughput*=1.-absorb;
            }
            point+=stride;
        }
        float opticalDepth=column*ds*.019*haze*(1.-.73*rain);
        vec3 cloud=mix(vec3(.055,.083,.15),vec3(.817,.867,.921),daylight);
        float high=exp(-opticalDepth);
        gl_FragColor=vec4(mix(cloud*cloud,scatter,high),throughput*high);
    }
`;
const display=`
    uniform float film;
    uniform float daylight;
    uniform vec2 weatherFX;
    uniform sampler2D glareMap;
    // The palette was authored with a square-root transfer. Keep the
    // midtones stable, then roll off the peak without clipping the ratios.
    vec3 displayLight(vec3 light){
        light=max(light,vec3(0.));
        float peak=max(light.r,max(light.g,light.b));
        float excess=max(0.,peak-.59);
        float mapped=min(peak,.59)+.41*excess/(.41+excess);
        vec3 c=light*(mapped/max(peak,1.e-7));
        c=mix(c,vec3(mapped),.67*smoothstep(1.05,5.5,peak));
        c=sqrt(c);
        vec3 base=c+.085*c*(1.-c)*(2.*c-1.);
        float Y=luma(c);
        // Preserve the lagoon's cyan, but compress the yellow-green spike of sunlit leaves.
        float foliage=smoothstep(.03,.24,c.g-max(c.r,c.b));
        vec3 printColour=mix(vec3(Y),c,.887-.215*foliage);
        printColour*=mix(vec3(.94,.99,1.055),vec3(1.055,1.017,.948),smoothstep(.14,.72,Y));
        printColour+=.27*printColour*(1.-printColour)*(2.*printColour-1.);
        printColour+=vec3(.008,.012,.018)*(1.-smoothstep(.0,.27,Y));
        return mix(base,printColour,film);
    }
`;
const vacuum=common+display+`
    void main(){
        vec3 src=rgb(uv0);
        #ifdef BLOOM
            src+=.064*max(vec3(0.),texture2D(glareMap,uv0).rgb);
        #endif
        gl_FragColor=vec4(displayLight(src),1.);
    }`;
const resolve=common+display+optics+`
    uniform sampler2D bounceMap;
    ${airDepth}
    #ifdef HIGHLAND
    uniform highp sampler3D density;
    uniform vec3 stormSun,planetOrigin;
    uniform float time;
    uniform vec4 hearth;
    // Clip a rising plume to the camera depth. Its axis drifts with the
    // breeze, so the upwind and leeward edges move at different speeds.
    vec3 inSmoke(vec3 src,vec3 ray,float distanceM){
        if(hearth.w<=0.)return src;
        vec3 eye=viewToGlobe[3].xyz-hearth.xyz;
        vec3 toCore=vec3(.48,2.38,.14)-eye;
        float mid=dot(ray,toCore);
        float span=2.74*2.74-dot(toCore,toCore)+mid*mid;
        if(span<=0.)return src;
        float start=max(0.,mid-sqrt(span)),end=min(distanceM,mid+sqrt(span));
        if(end<=start)return src;
        float ds=(end-start)/22.,trans=1.;
        vec3 radiance=vec3(0.);
        for(int i=0;i<22;i++){
            vec3 q=eye+ray*(start+(float(i)+.5)*ds);
            float h=q.y;
            if(h<.24||h>4.9)continue;
            vec3 seed=(q-vec3(.18,.84,.042)*time)*.248;
            vec3 curl=textureLod(density,seed,0.).xyz-.5;
            float w=.105+.205*h;
            vec2 shift=vec2(.17,.043)*h+.37*w*vec2(sin(h*3.-time*2.4),cos(h*2.2-time*1.63));
            vec2 delta=(q.xz-shift)/w+1.57*curl.xy;
            float r2=dot(delta,delta);
            float eddy=textureLod(density,seed*2.47+.21*curl,0.).x;
            float smoke=exp(-1.48*r2)*smoothstep(.2,.68,eddy+.57*curl.z);
            smoke*=smoothstep(.24,.68,h)*(1.-smoothstep(1.77,4.9,h));
            float alpha=1.-exp(-ds*smoke*1.33/(.45+h));
            float edge=clamp(dot(vec3(delta.x,.2,delta.y),stormSun),0.,1.);
            vec3 lit=mix(vec3(.015,.021,.036),vec3(.27,.30,.34)+edge*.29,daylight);
            lit+=vec3(1.,.276,.053)*exp(-1.93*h);
            radiance+=trans*alpha*lit;
            trans*=1.-alpha;
        }
        return src*trans+radiance;
    }
    uniform highp sampler2D veilMap;
    uniform bool hasVeil;
    vec3 inCloud(vec3 src,float z){
        vec3 ray=mat3(viewToGlobe)*surface(uv0,1.);
        src=inSmoke(src,normalize(ray),z*length(ray));
        if(!hasVeil)return src;
        // Reconstruct from the four nearest ray endpoints. A bright sky
        // sample is a poor estimate for a dark branch in front of it.
        vec2 size=vec2(textureSize(veilMap,0));
        vec2 coord=uv0*size-.5;
        vec2 base=floor(coord);
        vec4 sum=vec4(0.);
        float norm=0.;
        for(int i=0;i<4;i++){
            vec2 sampleCell=base+vec2(i%2,i/2);
            vec2 tap=(sampleCell+.5)/size;
            float dz=abs(min(420.,depthAt(tap))-min(420.,z));
            float rel=dz/(1.+.085*min(420.,z));
            vec2 w=1.-abs(coord-sampleCell);
            float weight=w.x*w.y/(1.+rel*rel);
            sum+=textureLod(veilMap,tap,0.)*weight;
            norm+=weight;
        }
        // Thin near-field details may have no representative half-size
        // pixel. Leave their original contrast rather than mixing in sky.
        vec4 air=sum/max(.000001,norm);
        return mix(src,src*air.a+air.rgb,smoothstep(.0001,.014,norm));
    }
    #endif
    void main(){
        float z=depthAt(uv0);
        vec3 src=lensLight(z);

        vec4 gi=vec4(0.);
        float total=.001;
        if(z<105.){
            // Gather only taps from the receiving surface across depth edges.
            vec2 cell=uv0/(2.*pixel)-.5,base=floor(cell+.5);
            for(int i=0;i<9;i++){
                vec2 ij=vec2(i%3-1,i/3-1);
                vec2 a=(base+ij+.5)*2.*pixel;
                vec2 offset=base+ij-cell;
                float diff=abs(z-depthAt(a+pixel*.5));
                float fw=exp2(-1.04*dot(offset,offset))/(1.+diff*98./(.35+z));
                gi+=fw*textureLod(bounceMap,a,0.);
                total+=fw;
            }
            gi/=total;
        }
        // Contact blocks sky light. Glossy highlights and emissive surfaces
        // remain visible even where the low-resolution contact mask is high.
        float diffuse=1.-smoothstep(.18,.95,luma(src));
        float fill=.19*daylight*(1.-smoothstep(.018,.28,luma(src)));
        vec3 light=src*(1.+fill*vec3(.77,.94,1.08));
        light*=1.-.69*gi.a*diffuse;
        // Bound albedo reconstructed from already lit colour. The diffuse
        // response must stay visible inside a shadow, even at night.
        vec3 receiver=clamp(sqrt(max(src,vec3(0.)))*1.27,vec3(.105),vec3(.88));
        light+=gi.rgb*receiver*(.58+.32*daylight)*(.38+.62*diffuse);
        #ifdef HIGHLAND
            light=inCloud(light,z);
        #endif
        // The analytic ocean is drawn by the sky pass without a depth
        // write. Match its air path to the displaced lagoon mesh, keeping
        // the real depth buffer untouched for silhouettes and GI.
        float airRange=0.;
        if(airAmount>0.)airRange=airDistance(mat3(viewToGlobe)*surface(uv0,1.),z);
        if(airRange>0.){
            float len=airRange;
            float opacity=airAmount*(1.-.78*weatherFX.x)*(1.-exp(-.0027*max(0.,len-9.)));
            vec3 air=mix(vec3(.009,.016,.034),vec3(.37,.476,.58),daylight);
            light=mix(light,air,.78*opacity);
        }
        #ifdef BLOOM
            vec3 glow=max(vec3(0.),texture2D(glareMap,uv0).rgb);
            if(any(isnan(glow))||any(isinf(glow)))glow=vec3(0.);
            light=light*(1.-.046*film)+glow*mix(.07,.245,film);
        #endif
        float hazeM=0.;
        #ifndef HIGHLAND
            hazeM=weatherFX.y*.047+weatherFX.x*.014;
        #endif
        if(hazeM>0.){
            float len=length(surface(uv0,min(z,260.)));
            float trans=exp(-len*hazeM);
            // Rain streaks are translucent and don't write depth. Retain
            // some of their contrast against the distant cloud pass.
            trans=max(trans,.27*weatherFX.x);
            vec3 air=mix(vec3(.012,.024,.052),vec3(.432,.54,.634),daylight);
            light=mix(air,light*(1.-.39*weatherFX.x),trans);
        }
        if(any(isnan(light))||any(isinf(light)))light=textureLod(colour,uv0,0.).rgb;
        gl_FragColor=vec4(displayLight(light),1.);
    }
`;

// The maximum for fixed-point colour can exceed the float or depth limit.
// Request only counts supported by both renderbuffers, including on ANGLE.
export function lightFormat(gl,requested){
    if(!gl.getExtension('EXT_color_buffer_float')&&!gl.getExtension('EXT_color_buffer_half_float'))
        return {type:T.UnsignedByteType,samples:requested};
    let samples=0;
    if(requested){
        const counts=format=>gl.getInternalformatParameter(gl.RENDERBUFFER,format,gl.SAMPLES)??[];
        const depth=counts(gl.DEPTH_COMPONENT24);
        for(const count of counts(gl.RGBA16F))
            if(count<=requested&&depth.includes(count))samples=Math.max(samples,count);
    }
    return {type:T.HalfFloatType,samples};
}

export function lightPass(width,height,samples,type=T.UnsignedByteType){
    const target=new T.WebGLRenderTarget(width,height,{samples,type,depthTexture:new T.DepthTexture(width,height)});
    const bounce=new T.WebGLRenderTarget(Math.ceil(width/2),Math.ceil(height/2),{type,depthBuffer:false});
    const glare=type===T.HalfFloatType?new T.WebGLRenderTarget(Math.ceil(width/4),Math.ceil(height/4),
        {type,depthBuffer:false,generateMipmaps:true,minFilter:T.LinearMipmapLinearFilter}):null;
    const spread=glare?new T.WebGLRenderTarget(glare.width,glare.height,{type,depthBuffer:false}):null;
    const meter=glare?new T.WebGLRenderTarget(1,1,{type,depthBuffer:false}):null;
    const previous=new T.Matrix4(),lastEye=new T.Vector3(),lastRotation=new T.Quaternion();
    let lastTime=-Infinity,previousScene=null;
    const uniforms={glareMap:{value:spread?.texture??null},meter:{value:meter?.texture??null},
        fluxMap:{value:null},sunSpan:{value:0},sunPower:{value:0},previousClip:{value:new T.Matrix4()},
        film:{value:0},airAmount:{value:0},portrait:{value:false},shutter:{value:0},colour:{value:target.texture},zbuf:{value:target.depthTexture},
        lens:{value:new T.Vector2()},clipRange:{value:new T.Vector2()},pixel:{value:new T.Vector2(1/width,1/height)},
        hearth:{value:new T.Vector4(0,0,0,0)},weatherField:{value:null},stormSun:{value:new T.Vector3()},
        windTrack:{value:new T.Vector4()},planetOrigin:{value:new T.Vector3()},eyeOnPlanet:{value:new T.Vector4()},
        density:{value:null},viewToGlobe:{value:new T.Matrix4()},haze:{value:0},time:{value:0},
        shade:{value:null},viewToSun:{value:new T.Matrix4()},lightDir:{value:new T.Vector3()},mist:{value:0},
        bounceMap:{value:bounce.texture},daylight:{value:1},weatherFX:{value:new T.Vector2()}};
    const quad=new T.PlaneGeometry(2,2);
    function pass(fragmentShader,defines={},params=uniforms){
        const m=new T.Mesh(quad,new T.ShaderMaterial({vertexShader:screenVertex,fragmentShader,uniforms:params,defines,
            depthTest:false,depthWrite:false,blending:T.NoBlending}));
        m.frustumCulled=false;
        return m;
    }
    const bloom=glare?pass(bright):null,flags=bloom?{BLOOM:1}:{};
    const focus=glare?pass(autofocus):null;
    const blur=glare?pass(diffusion,{}, {...uniforms,glareMap:{value:glare.texture}}):null;
    const gather=pass(ambient),combine=pass(resolve,flags),grove=pass(ambient,{GROVE:1});
    const veil=new T.WebGLRenderTarget(bounce.width,bounce.height,
        {type,depthBuffer:false,magFilter:T.NearestFilter,minFilter:T.NearestFilter});
    uniforms.veilMap={value:veil.texture};uniforms.hasVeil={value:false};
    const hazePass=pass(weatherVolume);
    const highland=pass(resolve,{...flags,HIGHLAND:1}),space=pass(vacuum,flags);
    function glow(renderer,camera){
        renderer.setRenderTarget(glare);
        renderer.render(bloom,camera);
        renderer.setRenderTarget(spread);renderer.render(blur,camera);
    }
    return {
        // Stars and gas are already integrated light, with no solid depth
        // attachment. Reuse the same optical scatter and display transform.
        drawSpace(renderer,texture,camera){
            previousScene=null;
            uniforms.colour.value=texture;
            uniforms.film.value=0;
            if(bloom)glow(renderer,camera);
            renderer.setRenderTarget(null);renderer.render(space,camera);
            uniforms.colour.value=target.texture;
        },
        materials:[gather.material,combine.material,space.material,...(bloom?[bloom.material,blur.material,focus.material]:[])],
        draw(renderer,scene,camera,light,dive=null,motionTime=null){
            const proj=camera.projectionMatrix.elements;
            uniforms.lens.value.set(1/proj[0],1/proj[5]);
            uniforms.clipRange.value.set(camera.near,camera.far);
            const weather=scene.userData.weatherFX;
            uniforms.weatherFX.value.set(weather?.x??0,weather?.y??0);
            uniforms.daylight.value=1-(light?.night??0);
            renderer.setRenderTarget(target);
            if(dive)scene.userData.dive(renderer,camera,dive);
            else{
                renderer.render(scene,camera);
                scene.userData.drawPilot?.(renderer);
            }
            // The survey maps and deep sky keep a neutral response.
            const optics=scene.userData.optics;
            uniforms.portrait.value=!!optics?.portrait;
            const elapsed=motionTime-lastTime;
            const flight=optics?.flight??0;
            const film=!!optics&&!!bloom&&flight<1;
            uniforms.daylight.value*=1-flight;
            const shutter=film&&motionTime!==null&&scene===previousScene&&elapsed>0&&elapsed<110&&
                lastEye.distanceToSquared(camera.position)<9&&lastRotation.angleTo(camera.quaternion)<.24;
            uniforms.shutter.value=shutter?Math.min(.46,7.5/elapsed):0;
            uniforms.previousClip.value.multiplyMatrices(previous,camera.matrixWorld);
            previous.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse);
            lastEye.copy(camera.position);lastRotation.copy(camera.quaternion);
            lastTime=motionTime??-Infinity;previousScene=scene;
            uniforms.film.value=film?1-flight:0;
            uniforms.airAmount.value=film&&!dive?optics.air:0;
            if(bloom){
                if(film){
                    renderer.setRenderTarget(meter);renderer.render(focus,camera);
                }
                glow(renderer,camera);
            }
            const canopy=dive?null:scene.userData.canopy;
            const lit=canopy?.mist>0&&uniforms.daylight.value>.01;
            const fog=canopy?.haze>0&&canopy.volume?.value;
            const sky=dive?null:scene.userData.atmosphere;
            const fire=sky?.hearth;
            const smoke=fire&&camera.position.distanceToSquared(fire)<120**2;
            const air=(smoke||weather?.x>0||weather?.y>0)&&sky?.field?.value&&sky.volume?.value;
            if(smoke)uniforms.hearth.value.set(fire.x,fire.y+sky.offset,fire.z,1);
            else uniforms.hearth.value.w=0;
            if(lit||fog||sky)uniforms.viewToGlobe.value.makeTranslation(0,sky?sky.offset:canopy.offset,0).multiply(camera.matrixWorld);
            if(sky?.observer)uniforms.eyeOnPlanet.value.copy(sky.observer);
            if(fog||air){
                if(sky?.wind)uniforms.windTrack.value.copy(sky.wind);
                if(sky?.chart||canopy?.chart)uniforms.planetOrigin.value.copy(sky?.chart??canopy.chart);
                const bank=air?sky:canopy;
                uniforms.haze.value=fog?canopy.haze:0;
                uniforms.time.value=bank.clock.value;
                uniforms.density.value=bank.volume.value;
                uniforms.weatherField.value=air?sky.field.value:bank.volume.value;
                const direction=sky?.sun?.value??canopy?.sun;
                if(direction)uniforms.stormSun.value.copy(direction);
                else sunPosition(uniforms.stormSun.value,sky?.phase?.value);
            }
            const source=dive?null:scene.userData.incident;
            uniforms.sunSpan.value=source?.span??0;
            uniforms.fluxMap.value=source?.flux??null;
            uniforms.sunPower.value=source?.energy??0;
            uniforms.shade.value=source?.depth??null;
            if(source)uniforms.viewToSun.value.multiplyMatrices(source.projection,camera.matrixWorld);
            if(lit){
                uniforms.viewToSun.value.multiplyMatrices(canopy.pv,uniforms.viewToGlobe.value);
                uniforms.lightDir.value.copy(canopy.sun).transformDirection(camera.matrixWorldInverse);
                uniforms.mist.value=canopy.mist;
                uniforms.shade.value=canopy.shadow;
            }
            renderer.setRenderTarget(bounce);renderer.render(lit?grove:gather,camera);
            uniforms.hasVeil.value=Boolean(fog||air&&(weather.x>0||weather.y>0));
            if(uniforms.hasVeil.value){
                renderer.setRenderTarget(veil);renderer.render(hazePass,camera);
            }
            renderer.setRenderTarget(null);renderer.render(fog||air?highland:combine,camera);
        }
    };
}
