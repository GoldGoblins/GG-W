// A single display transform for the planet, including the submerged camera.
// Colour attachments hold scene light. Depth, coverage and packed data textures
// never receive the display transform.
import * as T from '../../knowledge-cell/vendor/three.module.js';

import {sunPosition,seaIntersection} from './RelationCloudWeather.js';
import {radius} from './RelationCloudPlanet.js';
import {stormAir} from './RelationCloudIslandClouds.js';
import {phaseFunction,transport,plume} from './RelationCloudVolume.js';

const screenVertex=`
    varying vec2 uv0;
    void main(){ uv0=uv; gl_Position=vec4(position.xy,0.,1.); }
`;
const common=`
    uniform highp sampler2D colour,zbuf;
    uniform vec2 lens,principal,clipRange,pixel;
    varying vec2 uv0;
    float depthAt(vec2 uv){
        // Ray steps diverge at edges. Depth has only level zero.
        float d=textureLod(zbuf,uv,0.).x;
        // A clear texel is the sky. Do not lose the far-plane sentinel
        // to cancellation when near/far is of order 1e-7 during ascent.
        if(d>=1.)return clipRange.y;
        return clipRange.x/((1.-d)+d*(clipRange.x/clipRange.y));
    }
    vec3 surface(vec2 uv,float z){return vec3((2.*uv-1.+principal)*lens,-1.)*z;}
    vec3 rgb(vec2 uv){return texture2D(colour,uv).rgb;}
    float luma(vec3 c){return dot(c,vec3(.2126,.7152,.0722));}
`;
// A split diffuse bounce across the eye and the sun. Both use the same
// 3D world. A surface hidden from both views cannot be recovered.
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
    // Each half-resolution receiver integrates a meridional slice of its
    // hemisphere in view metres. The eye and the reflected-sun atlas see
    // different geometry. Visible intervals consume solid angle first.
    layout(location=1) out highp vec4 distant;
    void receive(inout vec4 total,vec3 source,float mass,float distanceM){
        // A smooth partition of unity avoids a change of exposure when a
        // moving surface crosses a cascade radius. Only the contact term
        // attenuates with distance; source solid angle already shrinks.
        float outer=smoothstep(.08,.47,distanceM);
        vec4 transfer=vec4(source,.98-.78*outer)*mass;
        total+=transfer;
        distant+=transfer*outer;
    }
    void sunInterval(inout vec4 total,vec3 start,vec3 ray,float bias,float mass){
        vec3 delta=(viewToSun*vec4(ray,0.)).xyz*.5;
        float speed=delta.z*sunSpan;
        if(speed<.001||any(greaterThan(abs(start-.5),vec3(.497))))return;
        float gap=(textureLod(shade,start.xy,0.).x-start.z)*sunSpan;
        if(gap<.002)return;
        // Project short intervals into the light's view. Test a crossing
        // again at its inferred depth before accepting the lit side of a
        // surface. A ray that starts behind a wall carries no flux from it.
        float prior=0.;
        for(int i=0;i<8;i++){
            float t=.070*exp2(float(i));
            vec3 q=start+t*delta;
            if(any(greaterThan(abs(q-.5),vec3(.497))))break;
            float next=(textureLod(shade,q.xy,0.).x-q.z)*sunSpan;
            float hit=prior+gap/speed;
            if(hit>max(.055,2.*bias)&&hit<=t){
                vec3 j=start+delta*hit;
                float mismatch=(textureLod(shade,j.xy,0.).x-j.z)*sunSpan;
                if(abs(mismatch)<.035){
                    receive(total,textureLod(fluxMap,j.xy,0.).rgb*sunPower,mass,hit);
                    return;
                }
            }
            if(next<=0.){
                if(t>2.*bias&&-next<.035+(t-prior)*speed)
                    receive(total,textureLod(fluxMap,q.xy,0.).rgb*sunPower,mass,t);
                break;
            }
            gap=next;
            prior=t;
        }
    }
    // Twice the projected solid angle per radian in azimuth, from the
    // eye direction to g. Integrand is 2 (N.x cos g + N.y sin g) sin g.
    float solid(float g,vec2 N){
        float s=sin(g);
        return max(0.,N.x*s*s+N.y*(g-cos(g)*s));
    }
    bool eyeInterval(inout vec4 total,inout float horizon,inout float weight,
                     vec2 N,vec2 tap,vec3 origin,vec3 eye,vec3 tangentRay){
        float d=depthAt(tap);
        vec3 b=surface(tap,d)-origin;
        float t=dot(b,tangentRay),height=dot(b,eye);
        float squared=dot(b,b);
        if(t<.001||squared>81.||N.x*height+N.y*t<.001)return false;
        float g=atan(t,height);
        if(g>=horizon)return false;
        float next=solid(g,N);
        vec3 hit=textureLod(colour,tap,0.).rgb;
        receive(total,hit/max(1.,.60*luma(hit)),max(0.,weight-next),sqrt(squared));
        horizon=g;
        weight=next;
        return true;
    }
    void main(){
        gl_FragColor=distant=vec4(0.);
        vec2 uv=min(2.*floor(gl_FragCoord.xy)+1.5,1./pixel-.5)*pixel;
        float z=depthAt(uv);
        if(z>105.)return;
        vec3 p=surface(uv,z);
        vec3 tx=tangent(p,uv,vec2(pixel.x,0.)),ty=tangent(p,uv,vec2(0.,pixel.y));
        vec3 crossN=cross(tx,ty);
        if(dot(crossN,crossN)<1.e-22)return;
        vec3 n=normalize(crossN),eye=normalize(-p);
        if(dot(n,eye)<=0.)return;
        vec3 x=normalize(vec3(eye.z,0.,-eye.x)),y=cross(eye,x);
        float bias=.002+.00145*z;
        vec3 origin=p+n*bias*1.65;
        vec3 s=(viewToSun*vec4(origin,1.)).xyz*.5+.5;
        // Opposed directions at each receiver. Every 2x2 cluster covers
        // eight azimuths. A 4x4 cluster covers 32. Phase stays stable when
        // paused, with no samples carried over from a different viewpoint.
        vec2 c=mod(floor(gl_FragCoord.xy),4.);
        float phase=dot(mod(c,2.),vec2(.5,.25))+dot(floor(.5*c),vec2(.0625,.125));
        float k=fract(dot(floor(gl_FragCoord.xy*.25),vec2(.25,.6875)));
        float angle=3.141593*(phase+k*.0625);
        vec2 cs=vec2(cos(angle),sin(angle));
        vec4 total=vec4(0.);
        float d0=.015+.008*z;
        float ratio=exp2(log2(1.+10./d0)/31.);
        for(int i=0;i<2;i++){
            vec3 tangentRay=cs.x*x+cs.y*y;
            cs=-cs;
            vec2 N=vec2(max(.001,dot(eye,n)),dot(tangentRay,n));
            float horizon=1.570796+atan(N.y,N.x);
            float weight=solid(horizon,N);
            vec2 delta=(tangentRay.xy+tangentRay.z*p.xy/z)/max(vec2(.001),2.*lens*z);
            float jitter=fract(float(i)*.61803+phase*5.+k);
            float edge=0.,next=d0*pow(ratio,jitter);
            for(int j=0;j<31;j++){
                float r=next-d0;
                next*=ratio;
                vec2 tap=uv+r*delta;
                if(any(greaterThan(abs(tap-.5),vec2(.499))))break;
                if(eyeInterval(total,horizon,weight,N,tap,origin,eye,tangentRay))edge=r;
            }
            // Resolve the silhouette within its final interval. Without
            // this refinement, narrow occluders lose coverage at distance.
            if(edge>0.){
                float extent=(edge+d0)*(ratio-1.);
                for(int j=0;j<3;j++){
                    extent*=.5;
                    vec2 tap=uv+(edge+extent)*delta;
                    if(any(greaterThan(abs(tap-.5),vec2(.499))))continue;
                    if(eyeInterval(total,horizon,weight,N,tap,origin,eye,tangentRay))edge+=extent;
                }
            }
            if(sunSpan>0.&&weight>.001){
                // Invert the remaining projected solid angle. The sun
                // pass can only illuminate directions left unoccupied.
                float u=fract((.5+k*16.)/256.+phase*5.5+float(i)*.5);
                float theta=horizon*(.75*u+.125);
                for(int l=0;l<4;l++){
                    float a=sin(theta),b=cos(theta);
                    float F=N.x*a*a+N.y*(theta-a*b);
                    float d=2.*a*(N.x*b+N.y*a);
                    theta=clamp(theta+(u*weight-F)/max(d,.00001),.0001,horizon);
                }
                vec3 dir=cos(theta)*eye+sin(theta)*tangentRay;
                sunInterval(total,s,dir,bias,weight);
            }
        }
        float scale=.5*(1.-smoothstep(65.,105.,z));
        total*=scale;
        distant*=scale;
        #ifdef GROVE
            total.rgb+=shafts(p)*(scale*2.);
        #endif
        gl_FragColor=total;
    }
`;
// Optical diffusion, autofocus and a short camera shutter. Motion uses the
// previous camera transform, never a blend of stale colour frames.
const optics= `
    uniform mat4 previousClip;
    uniform float shutter,airAmount,fNumber;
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
        // Thin tilted lens. q is the ray slope in the sensor frame (positive
        // y up), z is axial depth, never distance to the middle of the image.
        // On the Scheimpflug plane 1/z = D0 + gradient . (q - qCentre).
        // One aperture radius projects to f/(2N) * v * |defocus| in metres.
        vec4 plane=textureLod(meter,vec2(.5),0.);
        vec2 delta=(2.*uv0-1.)*lens;
        float miss=1./max(.025,z)-plane.z-dot(plane.xy,delta);
        float pupil=.5*plane.w/fNumber;
        float radius=pupil/(2.*lens.y*pixel.y)*abs(miss);
        // Bound very large discs smoothly to the real-time sampling budget.
        // The small-signal slope is one and there is no hard in-focus edge.
        float coc=radius*inversesqrt(1.+radius*radius/64.);
        coc+=.9*smoothstep(23.,135.,z)*airAmount;
        float spread=coc+length(drag);
        if(spread<.12)return centre;
        vec2 normal=plane.xy*plane.w;
        float k=1./(1.+sqrt(max(0.,1.-dot(normal,normal))));
        vec2 chief=delta+principal*lens;
        vec3 sum=centre;
        float norm=1.;
        vec2 iris=vec2(.94,.342);
        // Add an interleaved second spiral only on large bokeh discs.
        // Fade in the extra coverage so that zooming cannot pop the pattern.
        float extra=smoothstep(2.5,5.5,coc);
        for(int i=0;i<24;i++){
            if(i==12&&extra<=0.)break;
            float u=(float(i%12)+.5)/12.;
            // Project a circular tilted pupil. The blur ellipse shears off-axis.
            float axis=dot(iris,normal);
            vec2 disc=iris+axis*(chief-k*normal);
            vec2 tap=uv0+pixel*(disc*sqrt(u)*coc+drag*(u-.5));
            iris=mat2(-.73737,.67549,-.67549,-.73737)*iris;
            float s=depthAt(tap);
            float weight=i<12?1.:extra;
            // Keep a crisp foreground silhouette. Out-of-focus foreground
            // radiance can reach a background pixel inside its own disc.
            float separation=(z-s)/max(z,.0001);
            float reach=abs(1./max(.025,s)-plane.z-dot(plane.xy,(2.*tap-1.)*lens))*pupil/(2.*lens.y*pixel.y);
            float overlap=smoothstep(-.45,.45,reach-sqrt(u)*coc);
            float across=separation>0.?overlap:mix(.06,.68,smoothstep(.9,4.,coc));
            weight*=mix(1.,across,smoothstep(.08,.38,abs(separation)));
            vec3 c=textureLod(colour,tap,0.).rgb;
            if(any(isnan(c))||any(isinf(c)))continue;
            weight*=1.+min(1.6,.48*luma(c));
            sum+=weight*c;
            norm+=weight;
        }
        return mix(centre,sum/norm,smoothstep(.18,1.32,spread));
    }
`;
const autofocus=common+`
    uniform bool portrait;
    uniform vec2 control; // manual focus in m^-1 (0 autofocus), tilt in radians (2 auto)
    float middle(float a,float b,float c){
        return max(min(a,b),min(max(a,b),c));
    }
    void main(){
        float d[9];
        // On a plane, reciprocal *axial* depth is affine in sensor coordinates.
        // Measure the grade across three parallel lines. A pole, a shoulder
        // or a patch of sky should not be mistaken for the slope of the beach.
        const vec2 span=vec2(.096,.074);
        for(int i=0;i<9;i++){
            vec2 delta=vec2(i%3-1,i/3-1)*span;
            float z=depthAt(.5+delta);
            if(portrait)z=min(z,depthAt(vec2(.337,.54)+delta));
            d[i]=1./max(.025,z);
        }
        vec2 slope=vec2(middle(d[2]-d[0],d[5]-d[3],d[8]-d[6]),
                        middle(d[6]-d[0],d[7]-d[1],d[8]-d[2]))/(4.*span*lens);
        float residual=middle(abs(d[0]+d[6]-2.*d[3]),abs(d[1]+d[7]-2.*d[4]),abs(d[2]+d[8]-2.*d[5]))+
                       middle(abs(d[0]+d[2]-2.*d[1]),abs(d[3]+d[5]-2.*d[4]),abs(d[6]+d[8]-2.*d[7]));
        for(int i=0;i<5;i++)for(int j=i+1;j<9;j++){
            float a=min(d[i],d[j]);
            d[j]=max(d[i],d[j]);d[i]=a;
        }
        float focus=control.x>0.?control.x:d[4];
        // 36 mm wide gate. Keep the chosen field of view while focusing.
        // v is lens to sensor distance; n/f = (gradient, 1/v + Daxis).
        vec2 centre=principal*lens;
        float a=lens.x/.018+focus;
        vec2 grad;
        if(control.y>1.){
            float accept=(1.-smoothstep(.028,.22,residual/max(.015,d[4])))*smoothstep(.035,.45,d[4]);
            // Near subjects: follow the lateral grade and part of the receding
            // grade, leaving a broad strip. With a long lens the reverse tilt
            // isolates one row of a distant view. Portraits stay face-on.
            grad=slope*vec2(.94,.57)*accept;
            // Avoid following a shallow beach all the way to infinity:
            // preserve lateral sharpness without re-focusing the horizon.
            vec2 excursion=lens*grad/(vec2(.48,.28)*max(.03,focus));
            grad*=inversesqrt(1.+excursion*excursion);
            float zoom=.55/lens.y;
            grad.y+=.86*(1.-smoothstep(.1,.55,focus))*smoothstep(1.,2.8,zoom);
            grad*=min(1.,.125*a/max(.0001,length(grad)));
            if(portrait)grad=vec2(0.);
        }else{
            float s=sin(control.y);
            grad=vec2(0.,-s*a/(cos(control.y)-s*centre.y));
        }
        float f=1./length(vec3(grad,a-dot(centre,grad)));
        gl_FragColor=vec4(grad,focus,f);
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
const weatherVolume=common+airDepth+stormAir+phaseFunction+`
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
        float throughput=1.;
        vec3 scatter=vec3(0.);
        float rain=weatherFX.x,fog=weatherFX.y;
        vec3 direction=normalize(ray);
        float forwardLight=scatteringPhase(dot(direction,stormSun),.52);
        vec3 cloud=mix(vec3(.055,.083,.15),vec3(.817,.867,.921),daylight);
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
                float mass=bank*smoothstep(.41,.70,billow*.56+wisp*.32+torn*.12);
                float absorb=1.-exp(-ds*mass*.019*haze*(1.-.73*rain));
                float shade=.56*textureLod(density,(p+stormSun*17.)*.0029,0.).x+
                    .29*textureLod(density,(p+stormSun*42.)*.0029,0.).x+
                    .15*textureLod(density,(p+stormSun*81.)*.0029,0.).x;
                float depth=3.6*max(0.,shade-.41);
                float beam=exp(-depth)*(.55+.16*forwardLight)+.29*exp(-.39*depth);
                scatter+=throughput*absorb*cloud*cloud*mix(1.,beam,daylight);
                throughput*=1.-absorb;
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
                vec3 lit=vec3(.82,.83,.76)*beam*(.58+.18*forwardLight)*daylight;
                vec3 water=mix(tint+lit,vec3(.017,.027,.039)+daylight*(vec3(.25,.33,.41)+.31*lit),fog);
                scatter+=throughput*absorb*water;
                throughput*=1.-absorb;
            }
            point+=stride;
        }
        gl_FragColor=vec4(scatter,throughput);
    }
`;
const display=`
    uniform vec4 lampResponse;
    uniform float film;
    uniform float daylight;
    uniform float boltPower;
    uniform vec2 weatherFX;
    uniform sampler2D glareMap;
    // The palette was authored with a square-root transfer. Keep the
    // midtones stable, then roll off the peak without clipping the ratios.
    vec3 displayLight(vec3 light){
        light=max(light,vec3(0.));
        if(lampResponse.w>0.){
            // The monochromatic inspection mode must not add white to a
            // saturated line. Compress all channels by one common factor.
            vec3 q=light*lampResponse.rgb;
            float peak=max(q.r,max(q.g,q.b));
            q/=1.+.67*peak;
            return mix(12.92*q,1.055*pow(q,vec3(1./2.4))-.055,step(.0031308,q));
        }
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
// Join the two ranges on the receiving surface before the aperture,
// shutter, bloom and display transform. A point out of focus must blur
// together with the light it receives.
// Separable reconstruction at the probe rate. The outer kernel averages
// each phase modulo four with equal weight (1, 2, 3, 4, 3, 2, 1) / 16.
// The inner kernel preserves contact detail. Depth weights gate both.
const mergeIntervals=common+`
    uniform highp sampler2D bounceMap,farMap;
    #ifndef COLUMN
        layout(location=1) out highp vec4 outerLight;
    #endif
    void main(){
        gl_FragColor=vec4(0.);
        #ifndef COLUMN
            outerLight=vec4(0.);
        #endif
        ivec2 id=ivec2(gl_FragCoord.xy),extent=textureSize(bounceMap,0)-1;
        vec2 end=1./pixel-.5;
        float z=depthAt(min(2.*vec2(id)+1.5,end)*pixel);
        if(z>=105.)return;
        vec4 inner=vec4(0.),outer=vec4(0.);
        vec2 norm=vec2(0.);
        for(int i=-3;i<=3;i++){
            #ifdef COLUMN
                ivec2 tap=clamp(id+ivec2(0,i),ivec2(0),extent);
            #else
                ivec2 tap=clamp(id+ivec2(i,0),ivec2(0),extent);
            #endif
            float offset=float(abs(i));
            float diff=(z-depthAt(min(2.*vec2(tap)+1.5,end)*pixel))*82./(.35+z);
            vec2 w=vec2(max(0.,2.-offset),4.-offset)/(1.+diff*diff);
            vec4 r=texelFetch(farMap,tap,0);
            outer+=w.y*r;
            norm+=w;
            if(abs(i)<=1){
                vec4 t=texelFetch(bounceMap,tap,0);
                #ifndef COLUMN
                    t=max(t-r,vec4(0.));
                #endif
                inner+=w.x*t;
            }
        }
        #ifdef COLUMN
            gl_FragColor=inner/norm.x+outer/norm.y;
        #else
            gl_FragColor=inner/norm.x;
            outerLight=outer/norm.y;
        #endif
    }
`;
const illuminate=common+`
    uniform highp sampler2D irradiance;
    uniform float daylight;
    void main(){
        float z=depthAt(uv0);
        vec3 src=rgb(uv0);
        vec4 gi=vec4(0.);
        if(z<105.){
            vec2 cell=uv0/(2.*pixel)-.75,base=floor(cell);
            ivec2 extent=textureSize(irradiance,0)-1;
            float norm=.0001;
            for(int i=0;i<4;i++){
                vec2 ij=vec2(i%2,i/2);
                ivec2 id=clamp(ivec2(base+ij),ivec2(0),extent);
                vec2 a=min(2.*vec2(id)+1.5,1./pixel-.5)*pixel;
                vec2 weight=1.-abs(base+ij-cell);
                float diff=(z-depthAt(a))*88./(.35+z);
                float w=weight.x*weight.y/(1.+diff*diff);
                gi+=w*texelFetch(irradiance,id,0);
                norm+=w;
            }
            gi/=norm;
        }
        // Clamp the estimated diffuse reflectance of a lit RGB surface.
        // Specular highlights and emissive sources retain their contrast.
        float diffuse=1.-smoothstep(.18,.95,luma(src));
        float fill=.19*daylight*(1.-smoothstep(.018,.28,luma(src)));
        vec3 light=src*(1.+fill*vec3(.77,.94,1.08));
        light*=1.-.69*min(1.,gi.a)*diffuse;
        vec3 receiver=clamp(sqrt(max(src,vec3(0.)))*1.27,vec3(.105),vec3(.88));
        light+=gi.rgb*receiver*(.58+.32*daylight)*(.38+.62*diffuse);
        gl_FragColor=vec4(light,1.);
    }
`;
const resolve=common+display+optics+phaseFunction+transport+`
    ${airDepth}
    #ifdef HIGHLAND
    uniform highp sampler3D density;
    uniform vec3 stormSun,planetOrigin;
    uniform float time;
    uniform vec4 hearth;
${plume}
    // Clip a rising plume to the camera depth.
    vec3 inSmoke(vec3 src,vec3 ray,float distanceM){
        if(hearth.w<=0.)return src;
        vec3 eye=viewToGlobe[3].xyz-hearth.xyz;
        vec3 toCore=vec3(.48,2.38,.14)-eye;
        float mid=dot(ray,toCore);
        float span=2.74*2.74-dot(toCore,toCore)+mid*mid;
        if(span<=0.)return src;
        float start=max(0.,mid-sqrt(span)),end=min(distanceM,mid+sqrt(span));
        if(end<=start)return src;
        float ds=(end-start)/32.,trans=1.;
        vec3 radiance=vec3(0.);
        float phase=scatteringPhase(dot(ray,stormSun),.39);
        for(int i=0;i<32;i++){
            vec3 q=eye+ray*(start+(float(i)+.5)*ds);
            float tau=ds*hearth.w*soot(density,q,time,ds);
            if(tau<.00001)continue;
            float w=.109+.182*q.y;
            float cover=w*(.59*soot(density,q+stormSun*(.295*w),time,ds)+1.41*soot(density,q+stormSun*(1.295*w),time,ds));
            float shade=.86*exp(-cover)+.14*exp(-.36*cover);
            vec3 lit=mix(vec3(.015,.021,.036),vec3(.32,.35,.4)*(.68+.32*phase)*shade,daylight);
            float back=length(q)*.5*(soot(density,.25*q,time,ds)+soot(density,.75*q,time,ds));
            lit+=vec3(1.,.276,.053)*.21/(.22+dot(q,q))*exp(-back);
            transfer(radiance,trans,lit*tau,tau);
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
        vec3 light=lensLight(z);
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
            light+=boltPower*vec3(.16,.205,.29)*(.2+sqrt(max(light,vec3(0.))));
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
    const bounce=new T.WebGLRenderTarget(Math.ceil(width/2),Math.ceil(height/2),{type,count:2,depthBuffer:false});
    const illuminated=new T.WebGLRenderTarget(width,height,{type,depthBuffer:false});
    const glare=type===T.HalfFloatType?new T.WebGLRenderTarget(Math.ceil(width/4),Math.ceil(height/4),
        {type,depthBuffer:false,generateMipmaps:true,minFilter:T.LinearMipmapLinearFilter}):null;
    const spread=glare?new T.WebGLRenderTarget(glare.width,glare.height,{type,depthBuffer:false}):null;
    const meter=glare?new T.WebGLRenderTarget(1,1,{type,depthBuffer:false}):null;
    const previous=new T.Matrix4(),lastEye=new T.Vector3(),lastRotation=new T.Quaternion();
    let lastTime=-Infinity,previousScene=null;
    const uniforms={glareMap:{value:spread?.texture??null},meter:{value:meter?.texture??null},
        fluxMap:{value:null},sunSpan:{value:0},sunPower:{value:0},previousClip:{value:new T.Matrix4()},
        lampResponse:{value:new T.Vector4(1,1,1,0)},film:{value:0},airAmount:{value:0},portrait:{value:false},shutter:{value:0},colour:{value:target.texture},zbuf:{value:target.depthTexture},
        control:{value:new T.Vector2()},fNumber:{value:2.4},principal:{value:new T.Vector2()},
        lens:{value:new T.Vector2()},clipRange:{value:new T.Vector2()},pixel:{value:new T.Vector2(1/width,1/height)},
        hearth:{value:new T.Vector4(0,0,0,0)},weatherField:{value:null},stormSun:{value:new T.Vector3()},
        windTrack:{value:new T.Vector4()},planetOrigin:{value:new T.Vector3()},eyeOnPlanet:{value:new T.Vector4()},
        density:{value:null},viewToGlobe:{value:new T.Matrix4()},haze:{value:0},time:{value:0},
        shade:{value:null},viewToSun:{value:new T.Matrix4()},lightDir:{value:new T.Vector3()},mist:{value:0},
        bounceMap:{value:bounce.texture},farMap:{value:bounce.textures[1]},daylight:{value:1},boltPower:{value:0},weatherFX:{value:new T.Vector2()}};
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
    const gather=pass(ambient),join=pass(illuminate),combine=pass(resolve,flags),grove=pass(ambient,{GROVE:1});
    const veil=new T.WebGLRenderTarget(bounce.width,bounce.height,
        {type,depthBuffer:false,magFilter:T.NearestFilter,minFilter:T.NearestFilter});
    const rows=new T.WebGLRenderTarget(bounce.width,bounce.height,{count:2,type,depthBuffer:false});
    // The cloud pass starts after surface shading. Its attachment can
    // hold the merged intervals until the lit surface has been drawn.
    uniforms.irradiance={value:veil.texture};
    const row=pass(mergeIntervals),column=pass(mergeIntervals,{COLUMN:1},
        {...uniforms,bounceMap:{value:rows.texture},farMap:{value:rows.textures[1]}});
    uniforms.veilMap={value:veil.texture};uniforms.hasVeil={value:false};
    const hazePass=pass(weatherVolume);
    const highland=pass(resolve,{...flags,HIGHLAND:1}),space=pass(vacuum,flags);
    function glow(renderer,camera){
        renderer.setRenderTarget(glare);
        renderer.render(bloom,camera);
        renderer.setRenderTarget(spread);renderer.render(blur,camera);
    }
    // Only the RGB channels of the opaque light buffer carry radiance. Its
    // fourth channel stores the material before blur, glow and tone mapping.
    // Read one 3×3 neighbourhood on an explicit pick. No per-frame readback.
    let sample,patch;
    function inspect(renderer,camera,x,y){
        if(!Number.isFinite(x+y)||x<0||y<0||x>1||y>1)return null;
        if(!sample){
            patch=new T.WebGLRenderTarget(3,3,{depthBuffer:false});
            sample=pass(`
                uniform highp sampler2D colour,zbuf;
                uniform ivec2 ij;
                void main(){
                    ivec2 p=ij+ivec2(gl_FragCoord.xy)-1;
                    float depth=texelFetch(zbuf,p,0).x;
                    float d=round(depth*16777215.);
                    gl_FragColor=vec4(mod(d,256.),mod(floor(d/256.),256.),floor(d/65536.),
                        texelFetch(colour,p,0).a*255.)/255.;
                }`,{}, {ij:{value:new T.Vector2()},colour:uniforms.colour,zbuf:uniforms.zbuf});
        }
        const u=Math.max(1,Math.min(width-2,Math.floor(x*width)));
        const v=Math.max(1,Math.min(height-2,Math.floor((1-y)*height)));
        sample.material.uniforms.ij.value.set(u,v);
        const bytes=new Uint8Array(36),prior=renderer.getRenderTarget();
        try{
            renderer.setRenderTarget(patch);renderer.render(sample,camera);
            renderer.readRenderTargetPixels(patch,0,0,3,3,bytes);
        }finally{renderer.setRenderTarget(prior);}
        const id=bytes[19]/5,depth=(bytes[16]+256*bytes[17]+65536*bytes[18])/16777215;
        if(!Number.isInteger(id)||id<1||id>28||!(depth>0&&depth<1))return null;
        // Reject mixed-coverage IDs on anti-aliased edges.
        let support=0;
        for(let i=3;i<36;i+=4)if(bytes[i]===bytes[19])support++;
        if(support<3)return null;
        const p=new T.Vector3((2*u+1)/width-1,(2*v+1)/height-1,depth*2-1).unproject(camera);
        return {id,p:p.toArray(),support};
    }
    return {
        inspect,
        // Stars and gas are already integrated light, with no solid depth
        // attachment. Reuse the same optical scatter and display transform.
        drawSpace(renderer,texture,camera){
            previousScene=null;
            uniforms.colour.value=texture;
            uniforms.lampResponse.value.w=0;
            uniforms.film.value=0;
            if(bloom)glow(renderer,camera);
            renderer.setRenderTarget(null);renderer.render(space,camera);
            uniforms.colour.value=target.texture;
        },
        materials:[gather.material,combine.material,space.material,join.material,row.material,column.material,...(bloom?[bloom.material,blur.material,focus.material]:[])],
        draw(renderer,scene,camera,light,dive=null,motionTime=null){
            const proj=camera.projectionMatrix.elements;
            uniforms.lens.value.set(1/proj[0],1/proj[5]);
            uniforms.principal.value.set(proj[8],proj[9]);
            uniforms.clipRange.value.set(camera.near,camera.far);
            const weather=scene.userData.weatherFX;
            uniforms.boltPower.value=scene.userData.bolt?.z??0;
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
            const lamp=optics?.source;
            if(lamp)uniforms.lampResponse.value.set(...lamp,1);
            else uniforms.lampResponse.value.w=0;
            const lens=optics?.settings;
            uniforms.control.value.set(lens?.focus?1/lens.focus:0,lens?.tilt==null?2:lens.tilt*Math.PI/180);
            uniforms.fNumber.value=lens?.stop??2.4;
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
            if(film){renderer.setRenderTarget(meter);renderer.render(focus,camera);}
            const canopy=dive?null:scene.userData.canopy;
            const lit=canopy?.mist>0&&uniforms.daylight.value>.01;
            const fog=canopy?.haze>0&&canopy.volume?.value;
            const sky=dive?null:scene.userData.atmosphere;
            const fire=sky?.hearth;
            const smoke=fire&&sky.soot>0&&camera.position.distanceToSquared(fire)<120**2;
            const air=(smoke||weather?.x>0||weather?.y>0)&&sky?.field?.value&&sky.volume?.value;
            if(smoke)uniforms.hearth.value.set(fire.x,fire.y+sky.offset,fire.z,sky.soot);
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
            renderer.setRenderTarget(rows);renderer.render(row,camera);
            renderer.setRenderTarget(veil);renderer.render(column,camera);
            renderer.setRenderTarget(illuminated);renderer.render(join,camera);
            uniforms.colour.value=illuminated.texture;
            if(bloom)glow(renderer,camera);
            uniforms.hasVeil.value=Boolean(fog||air&&(weather.x>0||weather.y>0));
            if(uniforms.hasVeil.value){
                renderer.setRenderTarget(veil);renderer.render(hazePass,camera);
            }
            renderer.setRenderTarget(null);renderer.render(fog||air?highland:combine,camera);
            uniforms.colour.value=target.texture;
        }
    };
}
