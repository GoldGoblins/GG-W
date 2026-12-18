import {integratedLight} from './RelationCloudModelStars.js';
import {profiles} from './RelationCloudStellarFields.js';
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {splatRenderer} from './RelationCloudSkySplats.js';
import {survey,loadSurvey} from './RelationCloudSurvey.js';
import {bodies,landmarks,sources,starFor,relative,pc,equator,ly,observed,current,surveyEye,satellites,starlight,luminosity,positionAt,bodyFrame,au,observationFrame,lookup,localFields,modelHost} from './RelationCloudCosmos.js';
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
    uniform sampler2D irMap,uvMap,haMap,gammaMap;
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
        if(band==4)c=vec3(1.48,.21,.066)*pow(vec3(signal),vec3(1.4,2.,3.));
        if(band==5)c=vec3(.17,1.26,.77)*pow(vec3(signal),vec3(4.,2.55,3.2));
        if(band==6){
            vec2 uv=lonLat(g);
            float ir=texture2D(irMap,uv).r;
            float blue=texture2D(uvMap,lonLat(eq)).r;
            float ha=texture2D(haMap,uv).r;
            float gam=texture2D(gammaMap,uv).r;
            c+=vec3(.89,.38,.085)*ir+vec3(.07,.31,.95)*blue+
                vec3(.87,.014,.036)*ha+vec3(.12,.61,.26)*gam*gam*gam;
        }
        // Zero in IR and UV is an explicit coverage mask.
        if(band>=2&&band!=6&&signal<.002)c=vec3(.004);
        gl_FragColor=vec4(c,1.);
    }`;
// A tracer-density field in equatorial coordinates, not a reconstruction
// of missing survey regions. Cloud-in-cell deposition followed by the
// three separable [1 2 1] kernels approximates a Gaussian splat.
export function densityGrid(data,extent,n=112){
    const count=n*n*n,a=new Float32Array(count),b=new Float32Array(count);
    const out=new Uint8Array(count),s=(n-1)*.5;
    for(let i=0,k=0;i<data.n;i++,k+=7){
        const kind=data.words[k+5]&255;
        if(kind!==6&&kind!==9&&kind!==14&&kind!==22&&kind!==24)continue;
        const x=s*(1+data.f[k]/extent),y=s*(1+data.f[k+1]/extent),z=s*(1+data.f[k+2]/extent);
        if(Math.min(x,y,z)<2||Math.max(x,y,z)>=n-3)continue;
        const u=Math.floor(x),v=Math.floor(y),w=Math.floor(z);
        const dx=x-u,dy=y-v,dz=z-w;
        for(let l=0;l<8;l++){
            const cell=u+(l&1)+n*(v+((l>>1)&1)+n*(w+(l>>2)));
            a[cell]+=(kind===14?3:1)*(l&1?dx:1-dx)*(l&2?dy:1-dy)*(l&4?dz:1-dz);
        }
    }
    function blur(src,dst,h){
        for(let i=h;i<count-h;i++)dst[i]=.25*(src[i-h]+src[i+h])+.5*src[i];
    }
    blur(a,b,1);blur(b,a,n);blur(a,b,n*n);
    for(let i=0;i<count;i++)out[i]=Math.round(255*(1-1/(1+3.1*b[i])));
    return out;
}
const cosmicGas=common+`
    uniform highp sampler3D density;
    uniform highp sampler3D strata;
    uniform vec3 centre;
    uniform float intensity;
    void main(){
        vec3 direction=ray();
        float front=dot(centre,direction);
        vec3 offset=front*direction-centre;
        float halfSpan=sqrt(max(0.,1.-dot(offset,offset)));
        float start=max(-halfSpan,-front);
        float ds=max(0.,halfSpan-start)/96.;
        if(ds<=0.){gl_FragColor=vec4(0.);return;}
        vec3 stride=toEquator*direction*ds;
        vec3 p=toEquator*(offset+start*direction)+.5*stride;
        vec3 light=vec3(0.);
        float trans=1.;
        for(int i=0;i<96;i++){
            vec3 uv=p*.5+.5;
            float w=textureLod(density,uv,0.).x;
            if(w>.004){
                vec3 gas=textureLod(strata,p*4.8,0.).xyz-.5;
                vec3 pos=uv+gas*.009;
                float rho=textureLod(density,pos,0.).x;
                float shadow=textureLod(density,pos+vec3(.006,.009,-.007),0.).x;
                float fine=textureLod(strata,p.zxy*20.+.2*gas,0.).y;
                float mass=w*ds*intensity*max(0.,.9+gas.y*1.7+.75*(fine-.5))*
                    (1.-smoothstep(.75,1.,dot(p,p)));
                vec3 hue=mix(vec3(.045,.15,.46),vec3(.58,.14,.26),smoothstep(.15,.55,rho));
                hue=mix(hue,vec3(1.,.62,.27),smoothstep(.58,.93,rho));
                light+=trans*hue*mass*(.63+rho*2.7)*exp(-1.6*shadow);
                trans*=exp(-mass*(1.4+gas.z));
            }
            p+=stride;
        }
        gl_FragColor=vec4(light,1.-trans);
    }`;
const object=common+`
    uniform vec3 centre,albedo,illumination,shape;
    uniform mat3 toBody;
    uniform vec3 starOffset;
    uniform float starOpacity,irradiance,skyGain,reflected;
    uniform float t,tilt,axisRatio;
    uniform bool inMotion;
    uniform int kind,field;
    uniform mat3 toField;
    uniform vec4 plate;
    uniform sampler2D emissionMap;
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
        int samples=inMotion&&field<0&&kind!=6?12:24;
        float stepM=(chord-start)/float(samples);
        // Midpoints keep neighbouring rays coherent when magnified. A
        // screen-space dither here would be enlarged along with the gas.
        vec3 q=closest+d*(start+.5*stepM);
        vec3 colour=vec3(0.);
        float left=1.;
        mat2 turn=mat2(cos(tilt),sin(tilt),-sin(tilt),cos(tilt));
        vec3 stride=d*stepM;
        if(field>=0){
            q=toField*q;stride=toField*stride;
        }else if(galaxy){
            if(tilt==0.){
                q=galactic(toEquator*q).xzy;
                stride=galactic(toEquator*stride).xzy;
            }else{
                q=toField*q;stride=toField*stride;
                float s=axisRatio>0.?clamp(axisRatio,.08,.99):.4146;
                float c=sqrt(1.-s*s);
                mat2 inclined=mat2(c,s,-s,c);
                q.xy=turn*q.xy;stride.xy=turn*stride.xy;
                q.yz=inclined*q.yz;stride.yz=inclined*stride.yz;
            }
        }
        float exposure=tilt==0.?mix(.012,1.3,smoothstep(.87,2.1,length(centre))):1.;
        for(int i=0;i<samples;i++){
            vec3 p=q;
            q+=stride;
            float radius=length(p);
            float edge=1.-smoothstep(.45,1.,radius);
            if(field>=0){
                // The measured colours constrain projected emissivity. Depth,
                // clumping and absorption are inferred, fixed in object space.
                vec3 bank=textureLod(strata,p*1.77,0.).xyz-.5;
                vec3 fine=textureLod(strata,p.yzx*9.2+bank*.17,0.).xyz-.5;
                // Match the reference cone at the survey viewpoint (2.45 R).
                // Other sight lines cut different paths through the gas.
                vec2 plane=p.xy/(1.-(field==14?.047994:field==52?.01396:.39)*p.z);
                vec2 uv=plate.xy+plate.zw*(field==14?plane:plane+.018*bank.xy+.006*fine.xz);
                // Match alternate filters to the same three pillar tips.
                if(field==55||field==56)uv=plate.xy+plate.zw*p.xy;
                vec2 pivot=uv-.5;
                // M31 plate major axis 44.24°; sky major axis 128° in
                // west/north coordinates. Match at the solar viewpoint.
                if(field==5)uv=.5+mat2(.1087,.99407,-.99407,.1087)*(plate.zw*p.xy/(1.-.043307*p.z));
                if(field==49)uv=vec2(.676,.400)+mat2(.922,.441,-.601,.765)*pivot;
                if(field==50)uv=vec2(.630,.650)+mat2(1.133,.701,-.706,1.275)*pivot;
                if(field==15)uv=vec2(.492,.820)+mat2(1.781,-.182,.187,1.964)*pivot;
                if(field==48)uv=plate.xy+plate.zw*p.xy/(1.-.02182*p.z);
                // Continue unmeasured outskirts with a smoothly dying
                // turbulent envelope. No hard edge at the detector border.
                vec2 edgeUV=abs(uv-.5);
                float border=max(edgeUV.x,edgeUV.y);
                float wing=smoothstep(.22,.48,border);
                vec2 sampleUV=uv+wing*(.14*bank.xy+.057*fine.xz);
                sampleUV=.5+sign(sampleUV-.5)*min(abs(sampleUV-.5),vec2(.385)+.025*bank.yz);
                if(field==48||field==14||field==49||field==50||field==15)sampleUV=clamp(uv,vec2(.002),vec2(.998));
                vec2 tile=vec2(mod(float(field),8.),floor(float(field)/8.));
                vec3 light=textureLod(emissionMap,(tile+sampleUV)/vec2(8.,8.),0.).rgb;
                float lum=max(max(light.r,light.g),light.b);
                float ripple=bank.x+.45*fine.z;
                float depth=.24*ripple+.09*sin(p.x*7.+tilt)+.19*p.y;
                float width=galaxy?.105:.21;
                float height=(p.z-depth)/width;
                float column=exp(-height*height)*.565/width;
                if(field==5){
                    float disk=(p.z-4.33148*dot(vec2(.788011,.615661),p.xy)-.055*ripple)/.132;
                    column=4.2*exp(-disk*disk)+.15*column;
                }else if(field==14){
                    // Roman resolves a crowded stellar background through
                    // foreground dust. Separate their parallax. Never spawn
                    // individual fictional star positions from the pixels.
                    float bar=(p.z-.14*p.x+.024)/.108;
                    float lane=(p.z-.17-.145*ripple)/.077;
                    float dust=exp(-lane*lane)*(1.-smoothstep(.06,.52,lum));
                    float window=1.-smoothstep(.22,.51,mix(border,length(edgeUV),.67)+smoothstep(.18,.5,border)*(.15*bank.y+.06*fine.x));
                    float k=stepM*window*(1.-smoothstep(.72,1.,radius));
                    float starlight=exp(-bar*bar)*max(.18,1.+.93*ripple+.67*fine.x);
                    colour+=left*light*light*starlight*k*10.8;
                    left*=exp(-k*(dust*6.2+starlight*.5));
                    continue;
                }else if(field==56){
                    float across=.75*p.x-.66*p.y;
                    float disc=(p.z-.2*across-.08*ripple)/.116;
                    column=4.7*exp(-disc*disc)+.12*column;
                }else if(field==55){
                    float disk=(p.z-.11*p.x-.1*ripple)/.21;
                    column=2.7*exp(-disk*disk);
                }else if(field==53){
                    // Dust and star-forming clumps trail the inclined Virgo
                    // disk. Only the projected curvature is observed.
                    float disc=(p.z-.35*p.y-.08*bank.x)/.13;
                    float trail=(p.z+.27*p.y-.26*ripple)/.21;
                    column=3.6*exp(-disc*disc)+smoothstep(.0,.35,p.y)*exp(-trail*trail);
                }else if(field==52){
                    float front=(p.z-.11*ripple-.09*p.x)/.092;
                    float far=(p.z+.18-.15*bank.z)/.15;
                    column=4.4*exp(-front*front)+1.08*exp(-far*far);
                    light*=1.35;
                }else if(field==48){
                    // Dust scatters blue light in warped sheets near the
                    // Pleiades. Stars are drawn from their own astrometry.
                    float layer=(p.z-.083*ripple-.046*sin(8.*p.y))/.074;
                    float dust=stepM*6.8*exp(-layer*layer)*max(.1,1.+ripple+.48*fine.x);
                    float vignette=1.-smoothstep(.40,.50,border+.035*bank.x);
                    colour+=left*light*light*dust*vignette*vec3(.39,.81,1.73);
                    left*=exp(-dust*.08*vignette);
                    continue;
                }else if(field==8||field==15||field==49||field==50){
                    // MUSE / SOFIA depth ordering. P1a is behind the exciting
                    // stars. P1b, P2 and P3 are in front. Their relative
                    // depths are illustrative, not spectroscopic distances.
                    float x=plane.x-.23*plane.y;
                    float farTip=(1.-smoothstep(-.4,-.23,x))*smoothstep(-.16,.19,plane.y);
                    float nearTip=smoothstep(-.44,.55,plane.y);
                    float slab=.15+.22*nearTip-.67*farTip+.14*ripple;
                    float spine=(p.z-slab)/.133;
                    column=3.91*exp(-spine*spine)+.27*column;
                }else if(field==10||field==11){
                    // SMA CO kinematics favour a bright elliptical torus
                    // and a fainter, nearly orthogonal second ring.
                    vec2 a=mat2(.75,.6614,-.6614,.75)*p.xy;
                    float r=length(vec2(a.x,1.23*a.y));
                    float mainRing=length(vec2(r-.46,p.z-.38*a.y));
                    float polarRing=length(vec2(length(vec2(a.y,p.z))-.5,a.x));
                    column=.66*column+3.1*exp(-73.*mainRing*mainRing)+1.4*exp(-162.*polarRing*polarRing);
                }else if(kind==10||kind==11||field==12||field==7||field==34||field==35){
                    // Two walls of an expanding shell, including the far wall
                    // visible across the cavity after flying through the rim.
                    float shell=abs(abs(p.z)-.59*sqrt(max(0.,.61-dot(p.xy,p.xy)))-.15*ripple);
                    column=.24*column+1.79*exp(-49.*shell*shell);
                }
                float weight=1.-smoothstep(.78,1.,radius);
                if(field==0||field==1){
                    vec2 line=field==0?vec2(.246,.286):vec2(.19,.012);
                    float split=smoothstep(.15,.83,dot(uv-plate.xy,line)/dot(line,line)*(plate.x>.5?-1.:1.));
                    weight*=1.-split;
                }
                float taper=1.-smoothstep(.29,.61,border+wing*(.18*bank.z-.08*fine.x));
                taper*=1.-smoothstep(.4,.69,length(edgeUV)+.12*bank.y);
                light*=mix(1.,smoothstep(-.28,.32,ripple)*1.23,wing);
                if(field==54||field==43||field>=61)taper*=1.-smoothstep(.31,.50,border+.047*ripple);
                if(field==49||field==50||field==15)taper*=1.-smoothstep(.41,.5,border);
                float mass=weight*column*stepM*taper;
                float extinct=(.14+smoothstep(.02,.46,-bank.y)*.87)*smoothstep(.02,.3,lum);
                colour+=left*light*light*mass*(1.+lum*lum*1.25)*max(.12,1.+1.8*ripple+.67*fine.x);
                // MUSE mean Hα/Hβ 5.93 (case B 2.86) constrains relative
                // optical reddening. Spatial distribution is modelled.
                if(field==8||field==15)extinct+=log(5.93/2.86)*(1.-smoothstep(.04,.3,lum));
                left*=exp(-mass*extinct);
            }else if(kind==10||kind==11||(kind>=17&&kind<=21||kind==25)){
                float age=fract(.0625*t+tilt);
                float shock=kind<17?.57:mix(.1,.85,age);
                float turbulence=detail(p*2.7+tilt);
                float r=length(p*vec3(1.,kind==10?.74:1.,1.))+.18*turbulence;
                float shell=exp(-22.*abs(r-shock));
                float core=exp(-19.*radius);
                float jet=exp(-54.*length(p.xz))*edge;
                float glow=kind<17?1.:sin(age*3.14159);
                vec3 hue=mix(albedo,vec3(.31,.65,1.),smoothstep(-.25,.25,turbulence));
                vec3 outflow=(kind==21||kind==19||kind==25?jet*17.:0.)*vec3(.4,.6,1.);
                colour+=left*(hue*shell*(1.9+2.*glow)+vec3(5.+22.*glow)*core+glow*outflow)*stepM*edge;
                left*=exp(-shell*stepM*.83);
            }else if((kind>=12&&kind<=14)||kind==22){
                float scale=kind==13?10.:kind==22?7.:5.;
                float r=kind==22?length(p*vec3(1.,1.5,1.)):radius;
                float knots=smoothstep(.04,.44,detail(tilt+5.*p));
                float den=exp(-scale*r)*edge;
                colour+=left*albedo*stepM*den*(kind==22?6.:.63+9.*knots*knots);
            }else if(galaxy){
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
        }
        // Premultiplied emission and remaining transmission.
        float within=tilt==0.?1.:mix(.018,1.,smoothstep(.7,1.9,length(centre)));
        if(kind==14&&field<0)within*=smoothstep(.9,1.55,length(centre));
        if((galaxy&&tilt!=0.)||kind==22)within=mix(.055,1.,smoothstep(.62,1.9,length(centre)));
        if(field>=0)within=mix((galaxy||kind==22) ? .06 : .22,1.,smoothstep(.0,1.3,length(centre)));
        if(field==52||field==48||field==14)within=mix(.14,1.,smoothstep(.06,1.26,length(centre)));
        return vec4(colour,1.-left)*within;
    }
    void main(){
        vec3 d=ray();
        float front=dot(centre,d);
        vec3 p=front*d-centre;
        float b=length(p);
        if(kind==6||kind==7||(kind>=10&&kind<=14)||(kind>=17&&kind<=23||kind==25)){
            if(b>=1.||(front<0.&&length(centre)>1.))gl_FragColor=vec4(0.);
            else gl_FragColor=volume(p,d,sqrt(max(0.,1.-b*b)));
            return;
        }
        // Transform the eye and ray into a unit ellipsoid. Keep a
        // physical oblate silhouette even at grazing incidence.
        if(shape.x>0.){
            vec3 eye=toBody*centre/shape;
            d=normalize(toBody*d/shape);
            front=dot(eye,d);
            p=front*d-eye;
            b=length(p);
        }
        if(front<0.&&length(centre)>1.)discard;
        if(kind==15||kind==16){
            if(b>6.)discard;
            vec3 pole=normalize(vec3(.65*sin(t*1.7),1.,.65*cos(t*1.7)));
            float axial=abs(dot(p,pole));
            float beam=exp(-14.*length(cross(p,pole))/(.2+axial));
            float fieldLine=exp(-6.*abs(b-3.85*(1.-axial*axial/max(.01,b*b))));
            float glow=(.67*exp(-1.6*max(0.,b-1.))+beam*4.+(kind==16?fieldLine*.84:0.))*(1.-smoothstep(3.,6.,b));
            gl_FragColor=vec4((albedo*glow+vec3(3.)*step(b,1.))*skyGain,step(b,1.));return;
        }
        if(kind>=8){
            if(b>16.)discard;
            vec3 c=disc(p,d);
            float a=max(1.-smoothstep(2.52,2.7,b),min(1.,length(c)));
            gl_FragColor=vec4(c*skyGain,a);return;
        }
        // Phase-weighted integrated light survives the hand-off from a
        // resolved planet to a subpixel point. No expanded solid surface.
        float point=kind==1?0.:smoothstep(380.,950.,length(centre));
        vec3 planetPSF=vec3(0.);
        if(point>0.){
            float angle=b/length(centre);
            planetPSF=mix(albedo,vec3(1.),.64)*reflected*exp(-angle*angle*3.1e5);
            if(point>=1.||b>(kind==4?2.32:1.)){
                gl_FragColor=vec4(planetPSF*point,0.);return;
            }
        }
        float z=sqrt(max(0.,1.-b*b));
        if(kind==4){
            vec3 axis=shape.x>0.?vec3(0.,1.,0.):normalize(vec3(.18,1.,.34));
            float a=dot(d,axis);
            if(abs(a)>.0001){
                float s=-dot(p,axis)/a;
                float ring=length(p+s*d);
                if(ring>1.18&&ring<2.32&&s+front>0.&&(b>1.||s < -z)){
                    float band=.45+.061*sin(46.*ring)+.15*noise3(vec3(16.*ring));
                    band+=.08*sin(213.*ring)+.046*sin(593.*ring);
                    band*=.32+.68*smoothstep(1.48,1.59,ring);
                    band*=smoothstep(.024,.043,abs(ring-2.017))*smoothstep(.002,.009,abs(ring-2.292));
                    vec3 hit=p+s*d;
                    if(dot(hit,illumination)<0.&&length(cross(hit,illumination))<1.)band*=.15;
                    gl_FragColor=mix(vec4(albedo*band*irradiance,band*1.32),vec4(planetPSF,0.),point);return;
                }
            }
        }
        if(b>1.){
            if(point>0.){gl_FragColor=vec4(planetPSF*point,0.);return;}
            if(kind==1&&b<2.5){
                vec2 plume=textureLod(strata,normalize(p)*2.1+t*.006,0.).rg-.5;
                float glow=exp(-7.3*(b-1.))*(.55+plume.x+.41*plume.y);
                glow*=smoothstep(0.,.16,front);
                gl_FragColor=vec4(albedo*max(glow,.0)*irradiance*starOpacity,.0);return;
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
            // Expose the granulation on close approach. At ordinary
            // viewing distances the photosphere saturates the sensor.
            vec3 surface=hot*(1.9+1.35*convection+.59*f)*(1.-.86*spots);
            // Fine convection anchored to the stellar sphere. Fade out
            // frequencies once one footprint covers a group of cells.
            if(length(centre)<1.17){
                vec3 flow=textureLod(strata,n*39.+starOffset+t*.003,0.).xyz-.5;
                vec3 cell=n*172.+flow*.17+starOffset+t*.005;
                vec3 fine=textureLod(strata,cell,0.).xyz-.5;
                float granules=.71*fine.r+.52*fine.b+.4*noise3(cell*2.7+.23*fine);
                float lanes=smoothstep(-.21,.17,granules+.42*flow.y);
                float nearby=(1.-smoothstep(.005,.15,length(centre)-1.))*smoothstep(.02,.23,z);
                vec3 glow=mix(vec3(.32,.08,.019),vec3(1.81,1.05,.48),lanes);
                surface=mix(surface,glow*(1.+.95*flow.x+.6*granules)*mix(albedo,vec3(1.),.38)*(1.-.8*spots),nearby);
            }
            vec3 white=mix(albedo,vec3(1.),.86);
            gl_FragColor=vec4(irradiance*mix(surface,white*14.,smoothstep(12.,80.,length(centre))),1.)*starOpacity;return;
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
            if(length(centre)<1.24){
                vec3 shear=n*vec3(23.,138.,23.)+vec3(.009*t,0.,0.);
                vec3 storm=textureLod(strata,shear,0.).rgb-.5;
                vec3 wisp=n*148.+storm*1.1;
                float curl=noise3(wisp)+.54*noise3(2.61*wisp.zxy+storm);
                float density=smoothstep(-.37,.34,storm.r+.83*curl);
                float haze=(1.-smoothstep(.045,.23,length(centre)-1.))*smoothstep(.0,.21,z);
                vec3 cloud=mix(c*vec3(.46,.29,.29),mix(c,vec3(1.),.67),density);
                c=mix(c,cloud*(1.+.65*curl),haze);
            }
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
        if(shape.x>0.)n=normalize(n/shape);
        float key=dot(n,illumination);
        c*=.008+max(0.,key)*1.28;
        if(kind==4){
            vec3 axis=shape.x>0.?vec3(0.,1.,0.):normalize(vec3(.18,1.,.34));
            float h=-dot(n,axis)/dot(illumination,axis);
            float ring=length(n+h*illumination);
            if(h>0.&&ring>1.18&&ring<2.32)c*=.33+.53*(1.-smoothstep(.018,.04,abs(ring-2.017)));
        }
        if(kind==5||kind==0)c+=vec3(.053,.21,.65)*pow(1.-z,3.)*smoothstep(-.24,.5,key);
        gl_FragColor=mix(vec4(c*irradiance,1.),vec4(planetPSF,0.),point);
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

// Extra sensitivity to faint light. Use one multiplier per source to
// preserve its colour. Bright stars need almost no additional gain.
// Local tone mapping for deep-sky light. Measure separation from
// the bright limb in world space so the falloff follows the source
// across a pan. One shared curve for gas, splats and stellar points.
const telescope=`
    uniform vec4 glareAxis;
    uniform float periphery;
    float recovery(vec3 direction){
        if(periphery==0.)return 1.;
        float gap=length(direction-glareAxis.xyz)-glareAxis.w;
        return 1.+periphery*smoothstep(.20,1.30,gap);
    }
    const float parsecInLy=${pc/ly},solarInPc=${bodies[1].radius/pc};
    float stellarFlux(float luminosity, float parsecs){
        return min(10.,3.21*pow(luminosity/max(1.e-24,parsecs*parsecs),.5375));
    }
    float faintGain(float signal){
        return 1.+.82/(1.+18.*signal);
    }`;
// Cache integrated radiance and transmission, never stars or solid bodies.
// One projection per gas volume keeps depth ordering and lets a nearby
// nebula change without reintegrating the much more distant Milky Way.
function gasProjection(mesh,camera,format,fine=true){
    const material=mesh.material,u=material.uniforms;
    const column=new T.Mesh(mesh.geometry,new T.ShaderMaterial({
        uniforms:u,fragmentShader:material.fragmentShader,depthTest:false,depthWrite:false,blending:T.NoBlending,
        vertexShader:`
            uniform vec4 rect;
            varying vec2 uv0;
            void main(){
                uv0=rect.xy+position.xy*rect.zw;
                gl_Position=vec4(position.xy,0.,1.);
            }`
    }));
    column.frustumCulled=false;
    const width=fine?Math.min(480,Math.ceil(format.width*.55)):Math.min(128,Math.ceil(format.width/8));
    let lastID,lastTime,lastField,lastIntensity,preview=false;
    const target=new T.WebGLRenderTarget(width,fine?width:Math.round(width*9/16),{type:format.type,depthBuffer:false});
    material.vertexShader=rectVertex;
    const region={value:new T.Vector2()};
    // Exposure changes every frame independently of the cached column.
    material.uniforms={rect:u.rect,gas:{value:target.texture},region,gain:u.gain,skyGain:u.skyGain,glareAxis:u.glareAxis,periphery:u.periphery};
    material.fragmentShader=common+telescope+`
        uniform sampler2D gas;
        uniform float gain,skyGain;
        uniform vec2 region;
        uniform vec4 rect;
        void main(){
            vec2 pixel=.5/vec2(textureSize(gas,0));
            vec2 st=(.5+.5*(uv0-rect.xy)/rect.zw)*region;
            gl_FragColor=texture2D(gas,clamp(st,pixel,region-pixel));
            vec3 c=gl_FragColor.rgb;
            float response=gain*faintGain(max(c.r,max(c.g,c.b)));
            if(periphery>0.)response*=recovery(ray());
            gl_FragColor.rgb*=response;
            gl_FragColor.a*=min(1.,gain/max(1.e-20,skyGain));
        }`;
    const centre=new T.Vector3(Infinity,0,0),rotation=new T.Quaternion();
    const lastRect=new T.Vector4();
    return {u,column,project(renderer){
        if(!mesh.visible)return;
        // Error below a fraction of a gas texel. Rect size changes from
        // parallax are cheap to apply on the full-resolution composite.
        const animate=u.kind.value>=17&&u.kind.value<=21||u.kind.value===25;
        const sameLayer=lastID===mesh.userData.id&&lastField===u.field.value;
        const fixed=sameLayer&&lastIntensity===u.intensity?.value&&centre.distanceToSquared(u.centre.value)<1e-8&&
            Math.abs(rotation.dot(camera.quaternion))>1-1e-9&&
            Math.abs(lastRect.z-u.rect.value.z)<.0001&&Math.abs(lastRect.w-u.rect.value.w)<.0001;
        if(fixed&&!preview&&(!animate||lastTime===u.t.value))return;
        // During flight the point geometry stays at display resolution.
        // Reintegrate diffuse light at full precision on the first still frame.
        preview=sameLayer&&!fixed;
        lastID=mesh.userData.id;lastTime=u.t.value;lastField=u.field.value;lastIntensity=u.intensity?.value;
        u.inMotion.value=preview;
        // Match a moving cosmic-web pass to the 112-cell density grid.
        // Keep the 96 depth samples and reproject at full quality at rest.
        const scale=preview?(u.kind.value===26?112/format.width:fine?.108:.0625):(fine?.72:.25);
        const w=Math.min(target.width,Math.ceil(format.width*u.rect.value.z*scale)+2);
        const h=Math.min(target.height,Math.ceil(format.height*u.rect.value.w*scale)+2);
        target.viewport.set(0,0,w,h);
        region.value.set(w/target.width,h/target.height);
        renderer.setRenderTarget(target);
        renderer.render(column,camera);
        centre.copy(u.centre.value);rotation.copy(camera.quaternion);lastRect.copy(u.rect.value);
    }};
}
// Colour fields are fixed in space. Linked components use the same angular
// scale across their two centres, including the bridge between the galaxies.
const pairPartners=new Map();
const alternative=new Map([[60,59],[11,10],[18,19],[34,35],[46,47],[54,43]]);
function setProfile(o,u,spectrum){
    const [field,x=.5,y=.5,sx=.49,sy=-.49]=profiles.get(o.name)??[-1];
    const mode=Number(spectrum??0);
    const chosen=field===61?[61,63,62,63][mode]:field===8?[8,49,50,15][mode]:field===28?[28,36,51,36][mode]:
        mode%2?alternative.get(field)??field:field;
    u.field.value=survey?chosen:-1;
    u.axisRatio.value=o.value?o.value/1000:0;
    if(field<0){
        if(o.name==='vintergatan'){
            const galactic=new T.Matrix3().set(-.05487556,-.87343709,-.48383502,
                -.86766615,-.19807637,.45598378,.49410943,-.44482963,.74698224);
            u.toField.value.copy(galactic).multiply(u.toEquator.value);
        }else if(diffuse(o.type)){
            u.toField.value.set(...observationFrame(o).flat());
        }
        return;
    }
    if(chosen===19)u.plate.value.set(.5,.5,.5,-.72);
    else if(chosen===43)u.plate.value.set(.488,.578,.5,-1.12);
    else u.plate.value.set(x,y,sx,sy);
    u.toField.value.set(...observationFrame(o).flat());
    if(field<2){
        // Use the physical separation as the ruler for both overlapping plates.
        const partner=field===0?(o.name==='NGC2207'?'IC2163':'NGC2207'):
            (o.name==='NGC4676A'?'NGC4676B':'NGC4676A');
        if(!pairPartners.has(partner))pairPartners.set(partner,lookup(partner));
        const other=pairPartners.get(partner);
        if(!other)return;
        const sep=other.p.map((p,i)=>p-o.p[i]);
        const dx=Math.abs(sep.reduce((s,x,i)=>s+x*u.toField.value.elements[3*i],0));
        const w=(field===0?.246:.19)*o.radius/dx;
        u.plate.value.set(x,y,w,-w*(field===0?960/792:1134/530));
    }
}
const diffuse=k=>k===6||k===7||k>=10&&k<=14||k>=17&&k!==24;
// A vertex is exactly one selectable object. Keep geometry local and
// correct the last few stellar radii in double precision on the CPU.
function stellarPoints(scene,optics){
    const slots=[];
    function pointBuffers(count){
        const geometry=new T.BufferGeometry();
        geometry.setAttribute('position',new T.BufferAttribute(new Float32Array(count*3),3));
        geometry.setAttribute('light',new T.BufferAttribute(new Float32Array(count*3),3));
        return geometry;
    }
    function allocate(count){
        const geometry=pointBuffers(count);
        const uniforms={...optics,centre:{value:new T.Vector3()},closeRay:{value:new T.Vector3()},
            strength:{value:0},focus:{value:-1},time:{value:0},group:{value:false},photometric:{value:0}};
        const mesh=new T.Points(geometry,new T.ShaderMaterial({uniforms,transparent:true,
            blending:T.AdditiveBlending,depthTest:false,depthWrite:false,vertexShader:telescope+`
                uniform vec3 centre,closeRay;
                uniform int focus;
                uniform bool group;
                uniform float time,strength,skyGain,photometric;
                attribute vec3 light;
                varying vec3 colour;
                varying float wings;
                void main(){
                    vec3 ray=centre+position;
                    float dist=max(.00001,length(ray));
                    bool selected=gl_VertexID==focus;
                    vec3 direction=normalize(selected?closeRay:ray);
                    float power=light.y*strength;
                    if(group){
                        float size=light.z/dist;
                        power*=.92+min(1.7,30.*size);
                        power*=skyGain*recovery(direction)*faintGain(power);
                        gl_PointSize=photometric>0.?clamp(2.+size*175.,2.,8.):clamp(3.+size*450.,3.,15.);
                    }else{
                        // Photometric light.y is proportional to sqrt(L).
                        // Apply inverse-square flux before the display curve.
                        if(photometric>0.){
                            float amplitude=photometric*light.y/dist;
                            power=strength*min(6.,pow(amplitude*amplitude,.34));
                        }else power*=min(6.,.32/pow(.04+dist,1.17));
                        power*=1.+.043*sin(2.4*time+float(gl_VertexID)*.721);
                        if(selected){
                            float radii=length(closeRay);
                            // Resolve with exactly the Sun's photometric curve.
                            // light.z is R/Rsun, light.x is T/Tsun.
                            float pc=radii*light.z*solarInPc;
                            float rootL=light.z*light.x*light.x;
                            float flux=stellarFlux(rootL*rootL,pc);
                            power=mix(flux,power,smoothstep(.03,1.,pc))*smoothstep(230.,680.,radii);
                        }
                        power*=faintGain(power)*(selected?1.:skyGain*recovery(direction));
                        gl_PointSize=clamp(1.85+1.6*sqrt(power)+.52*power,1.8,13.);
                    }
                    vec3 warm=mix(vec3(1.,.34,.12),vec3(1.,.96,.89),smoothstep(.48,1.12,light.x));
                    colour=mix(warm,vec3(.31,.60,1.),smoothstep(1.,1.9,light.x))*power;
                    wings=group?.30:.085;
                    gl_Position=projectionMatrix*vec4(mat3(viewMatrix)*direction*500.,1.);
                }`,fragmentShader:`
                varying vec3 colour;
                varying float wings;
                void main(){
                    vec2 q=gl_PointCoord*2.-1.;
                    float r=dot(q,q);
                    gl_FragColor=vec4(colour*(exp(-r*6.8)+wings*exp(-r*2.7)),1.);
                }`}));
        mesh.frustumCulled=false;scene.add(mesh);
        return {geometry,mesh,uniforms};
    }
    return function draw(fields,space,t){
        for(const slot of slots)slot.mesh.visible=false;
        // Largest first keeps the two large LGGS buffers out of the small
        // fields. Retain at most as many slots as simultaneous layers.
        const ordered=fields.slice().sort((a,b)=>b.field.count-a.field.count);
        for(const {o,centre,field,weight} of ordered){
            let slot=slots.find(s=>!s.mesh.visible&&s.field===field);
            if(!slot){
                // Prefer a fitting free slot before growing another one.
                slot=slots.find(s=>!s.mesh.visible&&s.geometry.attributes.position.count>=field.count)
                    ??slots.find(s=>!s.mesh.visible);
                const count=Math.max(field.group?128:24576,field.count);
                if(!slot){
                    slot=allocate(count);slots.push(slot);
                }else if(slot.geometry.attributes.position.count<field.count){
                    slot.geometry.dispose();
                    slot.mesh.geometry=slot.geometry=pointBuffers(count);
                }
            }
            const {mesh,geometry,uniforms:u}=slot;
            if(slot.field!==field){
                const a=geometry.attributes;
                a.position.array.set(field.pos);
                a.light.array.set(field.light);
                for(const attr of [a.position,a.light]){
                    attr.clearUpdateRanges();
                    attr.addUpdateRange(0,field.count*3);
                    attr.needsUpdate=true;
                }
                geometry.setDrawRange(0,field.count);
                mesh.userData.parentIndex=o.index;
                slot.field=field;
            }
            const focus=current(space);
            u.focus.value=-1;
            if(focus.fieldIndex===o.index){
                u.closeRay.value.fromArray(relative(focus,space)).divideScalar(focus.radius);
                u.focus.value=focus.slot;
            }
            u.group.value=field.group;u.time.value=t;
            u.photometric.value=field.lggs?.46:field.model?.28:0;
            u.centre.value.fromArray(centre);
            u.strength.value=weight;
            // Composite after the host's diffuse emission, before solid surfaces.
            mesh.renderOrder=90-Math.log(o.radius/ly)+.002;
            mesh.visible=true;
        }
        // Do not pin a field after it has left the simulation's own cache.
        for(const slot of slots)if(!slot.mesh.visible)slot.field=null;
    };
}
// Fraction of a circular disc on the far side of a chord, in units of R.
function segment(x){
    if(x<=-1)return 1;
    if(x>=1)return 0;
    return (Math.acos(x)-x*Math.sqrt(1-x*x))/Math.PI;
}
// Signed angular distance to the viewport. Beyond two sides the nearest
// ray goes through a corner, even with the centre behind the observer.
function fieldEdge(ray){
    const x=Math.abs(ray.x),y=Math.abs(ray.y),z=-ray.z,s=.55*16/9,t=.55;
    if(x>s*(z+t*y)/(1+t*t)&&y>t*(z+s*x)/(1+s*s))
        return Math.acos(T.MathUtils.clamp((s*x+t*y+z)/Math.hypot(s,t,1),-1,1));
    return Math.asin(T.MathUtils.clamp(Math.max((x-z*s)/Math.hypot(1,s),(y-z*t)/Math.hypot(1,t)),-1,1));
}
// Meter the extended source against the nearest edge. A Gaussian wing
// models stray light from the last part of the limb. A hard cutoff here
// would amplify a subpixel turn by millions near a bright photosphere.
function meterDisc(edge,radius){
    const area=segment(edge/radius);
    const wing=Math.max(0,edge-radius+Math.min(.25*radius,.075))/.085;
    return area+(1-area)*Math.exp(-wing*wing);
}
// Angular-disc approximation. A small transiting moon can cover at most
// its own projected area, even when perfectly centred.
function uncovered(d,r,R){
    if(d>=r+R)return 1;
    if(d<=Math.abs(R-r))return R>=r?0:1-(R/r)**2;
    const chord=(d*d+(r-R)*(r+R))/(2*d);
    return T.MathUtils.clamp(1-segment(chord/r)-(R/r)**2*segment((d-chord)/R),0,1);
}
export function spaceView(strata,refresh,format){
    const skyLight=new T.WebGLRenderTarget(format.width,format.height,{type:format.type,depthBuffer:true});
    const scene=new T.Scene(),plane=new T.PlaneGeometry(2,2);
    const skyGain={value:1};
    const optics={skyGain,glareAxis:{value:new T.Vector4()},periphery:{value:0}};
    const splats=splatRenderer(scene,format,telescope,optics),drawStars=stellarPoints(scene,optics);
    const maps=[null,chart(bytes(microwave),1024),chart(bytes(infrared),512),chart(bytes(ultraviolet),512)];
    const commonUniforms={strata,emissionMap:{value:null},toEquator:{value:new T.Matrix3().set(...equator.flat()).transpose()},
        irMap:{value:maps[2]},uvMap:{value:maps[3]},haMap:{value:null},gammaMap:{value:null},
        survey:{value:maps[1]},band:{value:0},t:{value:0}};
    function layer(fragmentShader,extra){
        const material=new T.ShaderMaterial({uniforms:{...commonUniforms,...optics,gain:{value:1},irradiance:{value:1},reflected:{value:0},inMotion:{value:false},field:{value:-1},toField:{value:new T.Matrix3()},plate:{value:new T.Vector4()},rect:{value:new T.Vector4(0,0,1,1)},...extra},depthWrite:false,depthTest:false,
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
        light.setXY(o.point,luminosity(o),o.bv);
    }
    stars.setAttribute('position',positions);stars.setAttribute('flux',light);
    const points=new T.Points(stars,new T.ShaderMaterial({depthWrite:false,depthTest:false,transparent:true,
        blending:T.AdditiveBlending,uniforms:{starEye,resolved,blend,...optics,t:commonUniforms.t},vertexShader:telescope+`
            uniform float t;
            uniform vec3 starEye;
            uniform int resolved;
            uniform float blend,skyGain;
            attribute vec2 flux;
            varying vec2 photometry;
            void main(){
                vec3 ray=position-starEye;
                float r=max(1.e-12,length(ray));
                // Inverse-square flux first, then compress to display range.
                float power=stellarFlux(flux.x,r);
                // Small display shimmer only on unresolved stars. Positions
                // and photometric radii stay fixed.
                power*=1.+.035*sin(2.4*t+float(gl_VertexID)*.721);
                power*=faintGain(power)*(gl_VertexID==resolved?1.-blend:skyGain*recovery(ray/r));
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
    // Each GPU vertex is the same row used by the navigation tree.
    // Marker brightness is a display aid for unresolved extragalactic objects.
    const backgroundLight={value:1},markerEye={value:new T.Vector3()},anchorRow={value:-1},anchorRay={value:new T.Vector3()};
    let surveyPoints;
    if(typeof XMLHttpRequest!=='undefined')loadSurvey().then(data=>{if(data)refresh();});
    function createSurvey(){
        maps[4]=commonUniforms.haMap.value=chart(survey.alpha,512);
        maps[5]=commonUniforms.gammaMap.value=chart(survey.gamma,512);
        const map=new T.DataTexture(survey.profile,3072,2560,T.RGBAFormat);
        map.minFilter=map.magFilter=T.LinearFilter;map.needsUpdate=true;
        commonUniforms.emissionMap.value=map;
        const markers=new T.BufferGeometry();
        // Keep gl_VertexID equal to the original row by indexing, not
        // shuffling. Bound apparent power by the closest possible distance
        // for an observer anywhere inside each sphere. No visible row drops.
        // Use the local-range half as temporary bucket IDs. This avoids
        // three growable arrays and a concatenated copy of all row IDs.
        const indices=new Uint32Array(2*survey.n);
        let near=0,galactic=0;
        const pos=new T.BufferAttribute(new Float32Array(3*survey.n),3);
        const info=new T.BufferAttribute(new Float32Array(4*survey.n),4);
        const totals=integratedLight(survey,sources);
        for(let i=0,k=0;i<survey.n;i++,k+=7){
            const f=survey.f,code=survey.words[k+5];
            pos.setXYZ(i,f[k],f[k+1],f[k+2]);
            const ordinal=survey.ordinal[i];
            info.setXYZW(i,code&255,f[k+3]/ly,(code&255)===1?code>>>16:survey.hosts[i],
                ordinal<0?0:totals.power[ordinal]/totals.mean);
            const d=Math.hypot(f[k],f[k+1],f[k+2]),radius=f[k+3]/ly;
            const star=(code&255)===1;
            const luminous=1.46e8*radius*((code>>>16)/5772)**2;
            function possible(range){
                const r=d-range;
                if(r<=0)return true;
                if(star)return luminous>=.00099*r*(1+.003*r);
                return ((code&255)===18&&r<1.01e6)||(66*radius+65*survey.hosts[i])/r+.24/(1+.007*r)>=.00099;
            }
            const bucket=possible(2000)?0:possible(1.e7)?1:2;
            indices[survey.n+i]=bucket;
            if(bucket===0)near++;
            if(bucket===1)galactic++;
        }
        markers.setAttribute('position',pos);markers.setAttribute('info',info);
        const next=[0,near,near+galactic];
        for(let i=0;i<survey.n;i++)indices[next[indices[survey.n+i]]++]=i;
        markers.setIndex(new T.BufferAttribute(indices,1));
        // Bound power over an entire 100 Mly flight segment. Below
        // 630 Mly the overview term contributes at most 0.00046, so a
        // galaxy still needs at least 0.00054 to reach the 0.001 cutoff.
        const origin=new T.Vector3(Infinity,0,0);
        let count=0;
        markers.userData.localRange=eye=>{
            // Tighten the envelope inside the Local Group. At M31 this
            // excludes the Milky Way's unobservable individual stars.
            const margin=eye.length()<1e7?5e5:1e8;
            if(origin.distanceTo(eye)>margin||margin!==markers.userData.margin){
                markers.userData.margin=margin;
                origin.copy(eye);count=0;
                for(let i=0,k=0;i<survey.n;i++,k+=7){
                    const f=survey.f,code=survey.words[k+5],type=code&255;
                    const x=f[k]-eye.x,y=f[k+1]-eye.y,z=f[k+2]-eye.z;
                    const r=Math.sqrt(x*x+y*y+z*z)-margin;
                    if(r>0){
                        const radius=f[k+3]/ly;
                        if(type===1){
                            if(1.46e8*radius*((code>>>16)/5772)**2<.00099*r*(1+.003*r))continue;
                        }else if(!(type===18&&r<1.01e6)&&
                            (66*radius+65*survey.hosts[i])/r+.24/(1+.007*r)<.00050)continue;
                    }
                    indices[survey.n+count++]=i;
                }
                markers.index.needsUpdate=true;
            }
            markers.setDrawRange(survey.n,count);
        };
        markers.userData.near=near;markers.userData.galactic=near+galactic;
        const m=new T.Points(markers,new T.ShaderMaterial({depthWrite:false,depthTest:false,
            transparent:true,blending:T.AdditiveBlending,uniforms:{eye:markerEye,anchorRow,anchorRay,backgroundLight,showModel:{value:true},...optics,t:commonUniforms.t,
                fromEquator:{value:new T.Matrix3().set(...equator.flat())}},vertexShader:telescope+`
                uniform vec3 eye;
                uniform int anchorRow;
                uniform vec3 anchorRay;
                uniform float backgroundLight,skyGain;
                uniform bool showModel;
                uniform float t;
                uniform mat3 fromEquator;
                attribute vec4 info;
                varying vec3 colour;
                void main(){
                    // Navigation can rebase millions of light years
                    // before a light resolves. Keep that point visible.
                    vec3 off=gl_VertexID==anchorRow?anchorRay:position-eye;
                    float r=max(length(off),1.e-19);
                    float ratio=info.y/r;
                    bool star=info.x==1.;
                    float power;
                    if(star){
                        float temp=info.z/5772.;
                        colour=mix(vec3(1.,.51,.22),vec3(.39,.65,1.),smoothstep(.55,1.35,temp));
                        // Square-root display of flux proportional to R² T⁴ / d².
                        float amplitude=1.4e8*ratio*temp*temp;
                        power=min(6.,amplitude)/(1.+.003*r);
                        if(gl_VertexID==anchorRow){
                            float rootL=info.y*temp*temp/(solarInPc*parsecInLy);
                            power=mix(stellarFlux(rootL*rootL,r/parsecInLy),power,smoothstep(.03,1.,r/parsecInLy));
                        }
                        power*=1.+.035*sin(2.4*t+float(gl_VertexID)*.721);
                    }else{
                        colour=mix(vec3(.48,.72,1.),vec3(1.,.37,.1),smoothstep(4.e9,28.e9,length(position)));
                        float layer=smoothstep(5.e8,9.e9,length(eye));
                        // Survey tracer plus the integrated light of its
                        // model population, faded out as it resolves.
                        float aggregate=0.;
                        if(showModel&&info.w>0.){
                            float scale=6.8e10/max(r,1.e8);
                            float flux=info.w*scale*scale;
                            aggregate=min(.48,.138*pow(flux,.26))*smoothstep(3.2e8,6.4e8,r);
                        }
                        power=((info.w>0.?.053:.18)+aggregate)*layer*backgroundLight+min(.62,ratio*66.)+.24/(1.+r*.007);
                        if(info.z>0.)power+=min(.96,65.*info.z/r);
                    }
                    if(info.x==18.&&r<1.e6){
                        colour=vec3(.29,.54,1.);
                        power+=1.35*(1.-smoothstep(40000.,1.e6,r));
                    }
                    // Fade below the catalogue's sensitivity limit before
                    // metering, so exposure never toggles a whole star layer.
                    power*=smoothstep(.001,.003,power)*faintGain(power);
                    vec3 direction=fromEquator*(off/r);
                    if(!star||gl_VertexID!=anchorRow)power*=skyGain*recovery(direction);
                    power*=star&&gl_VertexID==anchorRow?smoothstep(230.,680.,1./max(1.e-19,ratio)):
                        1.-smoothstep(.001,.005,ratio);
                    colour*=power;
                    gl_Position=power<=0.?vec4(2.,2.,2.,1.):
                        projectionMatrix*vec4(mat3(viewMatrix)*direction*500.,1.);
                    gl_PointSize=clamp(1.6+power*2.,1.,7.);
                }`,fragmentShader:`
                varying vec3 colour;
                void main(){
                    vec2 q=gl_PointCoord*2.-1.;
                    gl_FragColor=vec4(colour*exp(-dot(q,q)*3.2),1.);
                }`}));
        m.frustumCulled=false;m.renderOrder=-1;scene.add(m);
        return m;
    }
    // Share a single resolved photosphere. All other stars remain in
    // one point draw, including the Sun when viewed from another system.
    const objects=landmarks.filter(o=>o.type!==1||o===bodies[1]);
    const makeLayer=(o,opacity)=>layer(object,{nara:{value:o.name==='nara'},venus:{value:o.name==='venus'},jupiter:{value:o.name==='jupiter'},mapped:{value:false},atlasMap:{value:null},kind:{value:o.type},centre:{value:new T.Vector3()},
        axisRatio:{value:0},toBody:{value:new T.Matrix3()},shape:{value:new T.Vector3()},starOpacity:opacity,starOffset:{value:new T.Vector3()},illumination:{value:new T.Vector3()},albedo:{value:new T.Color(o.colour)},tilt:{value:o.angle}});
    const layers=objects.map(o=>makeLayer(o,blend));
    const camera=new T.PerspectiveCamera(2*Math.atan(.55)*180/Math.PI,16/9,1,1000);
    const angles=new T.Euler(),basis=new T.Matrix4(),rotation=new T.Matrix4();
    const gas=layers.map((m,i)=>[6,7].includes(objects[i].type)?gasProjection(m,camera,format,objects[i].name!=='vintergatan'):null);
    const inverse=new T.Quaternion(),local=new T.Vector3(),v=new T.Vector3();
    const noon=new T.Vector3(),clock=new T.Quaternion();
    // Observer optics only. Keep the angular radius R/d for the actual
    // disc, and integrate the wings of the point spread function in angle.
    // Place them at the star's depth so intervening bodies still occult it.
    const halo=layer(common+`
        uniform vec3 beam,tint;
        uniform float intensity;
        void main(){
            float theta=length(ray()-beam);
            float x=theta/.007;
            float psf=(1.03/(1.+x*x)+.039*exp(-theta*34.))*exp(-theta*19.);
            gl_FragColor=vec4(tint*psf*intensity*(1.-smoothstep(.03,.145,theta)),0.);
        }`,{beam:{value:new T.Vector3()},tint:{value:new T.Color()},intensity:{value:0}});
    function expose(star,space){
        skyGain.value=1;optics.periphery.value=0;halo.visible=false;
        if(space.band)return;
        const u=halo.material.uniforms,ray=u.beam.value.fromArray(relative(star,space));
        const distance=ray.length(),radii=distance/star.radius;
        if(!distance)return;
        const flux=starlight(star,distance);
        if(flux<1e-10)return;
        ray.divideScalar(distance);
        local.copy(ray).applyQuaternion(inverse);
        const radius=Math.asin(Math.min(1,1/radii));
        let visible=meterDisc(fieldEdge(local),radius);
        if(visible*flux<1e-16)return;
        // A foreground limb can hide the primary even while the camera
        // faces it. Compare angular separation with both apparent radii.
        function eclipse(o){
            if(o.type===1||o.type>=6)return;
            v.fromArray(relative(o,space));
            const r=v.length();
            if(r<=o.radius||r>=distance||v.dot(ray)<=0)return;
            const separation=Math.asin(Math.min(1,v.divideScalar(r).cross(ray).length()));
            visible*=uncovered(separation,radius,Math.asin(o.radius/r));
        }
        for(const o of landmarks)eclipse(o);
        if(star.index<0)for(const o of satellites(star))eclipse(o);
        // Camera response and flare are display decisions, separate from
        // the physical inverse-square irradiance and the disc's solid angle.
        const load=flux*visible;
        // A weak compressed exposure retains faint stars beside the Sun.
        // Both responses vanish under extreme illumination, without a floor.
        const gain=1/(1+650*load);
        skyGain.value=gain+.0036*Math.pow(gain,.16)*(1-gain);
        optics.glareAxis.value.set(ray.x,ray.y,ray.z,2*Math.sin(.5*radius));
        optics.periphery.value=.72*(1-skyGain.value)*Math.pow(skyGain.value,-.65);
        u.intensity.value=1.6*Math.sqrt(load/(1+load))*T.MathUtils.smoothstep(radii,10,55);
        if(u.intensity.value<.0001)return;
        u.tint.value.setHex(star.colour).lerp(white,.51);
        halo.renderOrder=90-Math.log(distance/ly)+.0001;
        halo.visible=bounds(local,.15,u.rect.value);
    }
    const white=new T.Color(0xffffff);
    function lightObject(o,u,space){
        if(diffuse(o.type)){
            // Uncalibrated telescope composites are close inspection views.
            // Reduce their enhancement as the field shrinks. Integrated
            // radiance already includes path length and projected area.
            const far=Math.max(0,u.centre.value.length()-3);
            u.gain.value=skyGain.value/(1+.18*far*far);
            setProfile(o,u,space.spectrum);
        }else if(o.type===1){
            // Radiance per unit area relative to the Sun. Compress this
            // only for display. Metering above still uses the full flux.
            const surface=luminosity(o)*(bodies[1].radius/o.radius)**2;
            u.irradiance.value=T.MathUtils.clamp(surface**.25,.25,4);
        }else if(o.type<6){
            const host=starFor(o);
            const offset=o.offset?u.illumination.value.fromArray(o.offset).negate():
                u.illumination.value.fromArray(positionAt(host,space)).sub(v.fromArray(positionAt(o,space)));
            const incident=starlight(host,offset.length());
            u.irradiance.value=skyGain.value*Math.pow(incident,.38);
            offset.normalize();
            const r=Math.max(1,u.centre.value.length());
            const phase=Math.acos(T.MathUtils.clamp(-u.centre.value.dot(offset)/r,-1,1));
            const lambert=(Math.sin(phase)+(Math.PI-phase)*Math.cos(phase))/Math.PI;
            if(o.semiaxes){
                u.shape.value.fromArray(o.semiaxes).divideScalar(o.radius);
                u.toBody.value.set(...bodyFrame(o,space).flat());
                offset.applyMatrix3(u.toBody.value);
            }else u.shape.value.setScalar(0);
            const reflectance=.5*u.albedo.value.g+.15; // approximate geometric albedo from the palette
            const flux=incident*reflectance*lambert/(r*r);
            u.reflected.value=skyGain.value*Math.min(9,3.21*(flux*(pc/au)**2)**.5375);
        }
    }
    // Switch tracing scales continuously, leaving stellar neighbourhoods
    // free of the distant redshift-overlay glow.
    const webs=[{extent:3.8e10},{extent:5e9},{extent:6e8},{extent:7e7}];
    function drawWeb(space,eye,background){
        const r=Math.hypot(...eye);
        for(const [i,web] of webs.entries()){
            const {extent}=web;
            const fade=x=>T.MathUtils.smoothstep(r,.42*x,1.35*x);
            const intensity=space.band?0:background*[.31,1.3,1.55,2.1][i]*(i===0?1:1-fade(extent))*fade(webs[i+1]?.extent??4e6);
            if(intensity<=.0001){if(web.mesh)web.mesh.visible=false;continue;}
            if(!web.mesh){
                const tex=new T.Data3DTexture(densityGrid(survey,extent),112,112,112);
                tex.format=T.RedFormat;tex.minFilter=tex.magFilter=T.LinearFilter;tex.needsUpdate=true;
                web.mesh=layer(cosmicGas,{kind:{value:26},centre:{value:new T.Vector3()},
                    density:{value:tex},intensity:{value:0}});
                web.u=web.mesh.material.uniforms;
                gas.push(gasProjection(web.mesh,camera,format,true));
            }
            const {mesh,u}=web;
            u.intensity.value=intensity;
            u.gain.value=skyGain.value;
            u.centre.value.fromArray(relative(bodies[1],space)).divideScalar(extent*ly);
            mesh.visible=bounds(local.copy(u.centre.value).applyQuaternion(inverse),1,u.rect.value);
            mesh.renderOrder=90-Math.log(Math.max(extent,r));
        }
    }
    const quasarHost=modelHost(landmarks.find(o=>o.name==='kvasar'));
    const clouds=[],solids=[],screen=new T.Vector4();
    const eqToWorld=new T.Matrix3().set(...equator.flat());
    const candidates=[];
    function drawCatalog(space){
        for(const entry of [...clouds,...solids])entry.mesh.visible=false;
        const fields=localFields(space);
        drawStars(fields,space,commonUniforms.t.value);
        if(!survey)return;
        if(!surveyPoints)surveyPoints=createSurvey();
        surveyPoints.visible=!space.band;
        surveyPoints.material.uniforms.showModel.value=space.model!==false;
        const eye=surveyEye(space);
        const depth=fields.reduce((near,item)=>item.o.sector?near:Math.min(near,item.d),6);
        // Lower the survey overlay as the local sky takes over. The
        // angular light of resolved objects still follows their own range.
        backgroundLight.value=T.MathUtils.smoothstep(depth,3.8,6);
        drawWeb(space,eye,backgroundLight.value);
        if(space.band)return;
        markerEye.value.fromArray(eye);
        const target=current(space),root=target.root??target,primary=starFor(target);
        anchorRow.value=root.index<0&&root.index>=-survey.n?-root.index-1:-1;
        if(anchorRow.value>=0)anchorRay.value.fromArray(relative(root,space))
            .divideScalar(ly).applyMatrix3(commonUniforms.toEquator.value);
        const range=markerEye.value.length(),markers=surveyPoints.geometry;
        if(range>1e6&&(!backgroundLight.value||range<6.3e8))markers.userData.localRange(markerEye.value);
        else markers.setDrawRange(0,range<2000?markers.userData.near:range<1e7?markers.userData.galactic:survey.n);
        const visible=new Map();
        function consider(o){
            // Distinct destinations in one contiguous Gemini field.
            if(o?.name==='UGC12914'||o?.name==='UGC12915'){
                if(!pairPartners.has('taffy'))pairPartners.set('taffy',lookup('Taffy'));
                o=pairPartners.get('taffy');
            }
            if(o?.name==='NGC2736'){
                if(!pairPartners.has('pencil'))pairPartners.set('pencil',lookup('Pennans front'));
                o=pairPartners.get('pencil');
            }
            if(o&&(o.name==='NGC896'||o.name==='IC1795')){
                if(!pairPartners.has('fish'))pairPartners.set('fish',lookup('Fish Head'));
                o=pairPartners.get('fish');
            }
            if(!o||o.index>=0||o.index===primary.index||visible.has(o.index))return;
            if(o.name==='NGC3132'||o.name==='NGC2392'){
                const halo=o.name==='NGC3132'?'Södra ringens halo':'Lejonets halo';
                if(!pairPartners.has(halo))pairPartners.set(halo,lookup(halo));
                return consider(pairPartners.get(halo));
            }
            const size=[8,9,24].includes(o.type)?16:[15,16].includes(o.type)?6:o.type===1?2.5:1;
            const centre=new T.Vector3(...relative(o,space)).divideScalar(o.radius);
            const d=centre.length();
            // A cluster already has a light for every member. Give
            // nearby members their own volumes as they become resolved.
            if(o.member&&d>28)return;
            if(o.type===14&&(o.address||d<.9)&&!profiles.has(o.name)&&!space.splats)return;
            // Each virtual association already has its own resolved
            // Gaussian children. Do not layer a second generic cluster on
            // them. Their parent galaxy supplies the diffuse disc.
            if(o.address&&(o.type===12||o.type===13)&&!space.splats)return;
            if(d>size*1000||!bounds(local.copy(centre).applyQuaternion(inverse),size,screen))return;
            const priority=(o.index===space.anchor?10:0)+Math.min(1,size/Math.max(.001,d))*(profiles.has(o.name)?2:1);
            visible.set(o.index,{o,centre,d,rect:screen.clone(),priority});
        }
        consider(target);consider(target.host);consider(space.course);consider(space.guide);
        for(const {o,field} of fields){
            if(o.root)consider(o);
            for(const g of field.galaxies)consider(g);
        }
        consider(quasarHost);
        for(const planet of satellites(target))consider(planet);
        // Rank in the packed tree before decoding text. A nearby cluster
        // can otherwise cause thousands of UTF8 decodes on every frame.
        candidates.length=0;
        const f=survey.f;
        survey.query(eye,0,320,(i,ratio)=>{
            const k=i*7;
            local.set(f[k]-eye[0],f[k+1]-eye[1],f[k+2]-eye[2])
                .applyMatrix3(eqToWorld).applyQuaternion(inverse);
            if(!bounds(local,survey.hosts[i]||f[k+3]/ly,screen))return;
            if(candidates.length===18&&ratio<=candidates[17].ratio)return;
            let j=candidates.length;
            while(j>0&&ratio>candidates[j-1].ratio){candidates[j]=candidates[j-1];j--;}
            candidates[j]={i,ratio};
            if(candidates.length>18)candidates.length=18;
        },true);
        for(const candidate of candidates){
            const o=observed(candidate.i);
            consider(o);
            if(survey.hosts[candidate.i])consider(modelHost(o));
        }
        let ns=0,ng=0;
        for(const item of Array.from(visible.values()).sort((a,b)=>b.priority-a.priority)){
            const {o,d,centre,rect}=item,isGas=diffuse(o.type);
            const pool=isGas?clouds:solids,slot=isGas?ng++:ns++;
            if(slot>=(isGas?7:5))continue;
            if(!pool[slot]){
                const mesh=makeLayer(o,{value:1}),u=mesh.material.uniforms;
                if(isGas)gas.push(gasProjection(mesh,camera,format,slot<3));
                pool.push({mesh,u});
            }
            const {mesh,u}=pool[slot];
            mesh.visible=true;mesh.userData.id=o.index;
            mesh.renderOrder=90-Math.log(Math.max(d,1)*o.radius/ly);
            u.centre.value.copy(centre);u.rect.value.copy(rect);
            u.kind.value=o.type;u.tilt.value=o.angle;u.albedo.value.setHex(o.colour);
            u.starOffset.value.setScalar(o.angle);
            lightObject(o,u,space);
            if(isGas&&(!o.address||space.splats))splats.show(o,survey.profile,u,mesh,space.splats);
        }
    }
    function update(view,t,nearCamera,solarVector){
        const {space,frame}=view;
        if(nearCamera){
            // Rotate the observer with the local daylight clock. The Sun,
            // stars and interstellar volumes stay in the same inertial frame.
            noon.fromArray(bodies[1].p).sub(v.fromArray(positionAt(bodies[0],space))).normalize();
            clock.setFromUnitVectors(solarVector,noon);
            camera.quaternion.copy(clock).multiply(nearCamera.quaternion);
        }else{
            rotation.makeRotationFromEuler(angles.set(view.pitch,-view.yaw,0,'YXZ'));
            camera.quaternion.setFromRotationMatrix(basis.makeBasis(...frame.map(x=>new T.Vector3(...x))).multiply(rotation));
        }
        inverse.copy(camera.quaternion).invert();
        commonUniforms.band.value=space.band;
        commonUniforms.t.value=t;
        const eye=relative(bodies[1],space).map(x=>-x/pc);
        // All stellar populations use the same photosphere, halo and
        // exposure pass. The local origin carries the last metres.
        const primary=starFor(current(space));
        expose(primary,space);
        splats.begin();
        drawCatalog(space);
        commonUniforms.survey.value=maps[space.band]??maps[1];
        if(space.band>=4&&!survey)commonUniforms.band.value=0;
        points.visible=!space.band&&Math.hypot(...eye)<1e5;
        starEye.value.fromArray(eye);
        let homeInView=false;
        resolved.value=primary.point??-1;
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
                m.userData.id=o.index;
                if(o.point===undefined)u.starOffset.value.setScalar(o.angle);
                else u.starOffset.value.set((o.point*.7161)%1,(o.point*.3497)%1,(o.point*.9513)%1);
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
            const planet=o.type<6&&o.type!==1;
            const radius=o.type>=8?16:o.type===1?2.5:planet?Math.max((o.type===4?2.32:1)*(o.semiaxes?Math.max(...o.semiaxes)/o.radius:1),.006*d/o.radius):1;
            m.visible=(o.type===1?blend.value>0:d/o.radius<(o.naif?1.5e5:planet?2e6:o.type>=8?9000:2500))&&bounds(local,radius,u.rect.value);
            if(!m.visible)continue;
            lightObject(o,u,space);
            if(!m.userData.requested&&(o.name==='jorden'||o.name==='månen')&&d<o.radius*140){
                m.userData.requested=true;
                loadGlobe(o.name,u,refresh);
            }
            m.renderOrder=90-Math.log(Math.max(d,o.radius)/ly);
            if(diffuse(o.type))splats.show(o,survey?.profile,u,m,space.splats);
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
