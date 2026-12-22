import {cosmicField,fieldRadius,localSurvey,webMode,lensChart} from './RelationCloudCosmicWeb.js';
import {epochOf} from './RelationCloudCosmology.js';
import {weatherGlobe} from './RelationCloudWeatherGlobe.js';
import {surfaceView,earthVapour,updateAirGrid,driftAt,skyDate,skyWeather} from './RelationCloudSurfaceView.js';
import {integratedLight} from './RelationCloudModelStars.js';
import {profiles} from './RelationCloudStellarFields.js';
import {phaseFunction,transport,advection} from './RelationCloudVolume.js';
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {projection,splatRenderer,complexes,mediumVolume,resolution} from './RelationCloudSkySplats.js';
import {survey,loadSurvey} from './RelationCloudSurvey.js';
import {gaiaCounts} from './RelationCloudGaiaCounts.js';
import {projectSky,skyStudy} from './RelationCloudSkyStudy.js';
import {spatialOrder} from './RelationCloudLabNumerics.js';
import {coronaState} from './RelationCloudFields.js';
import {discColour,blackbodyColour,illuminant} from './RelationCloudRadiometry.js';
import {stellarTemperature,compactBody,drift,planetOffset,asteroids,bodies,landmarks,sources,starFor,relative,pc,equator,ly,observed,current,surveyEye,satellites,starlight,luminosity,positionAt,bodyFrame,au,observationFrame,lookup,localFields,modelHost,dustOrbit,lightSpeed} from './RelationCloudCosmos.js';
import {skyMaps,associateFields,cloudAxes,cloudSize,orionVolume,warmOrion,forming,cloudCores,neighbourhood,
    construction,carving,visibility,scaffold,flowSpeed} from './RelationCloudNebula.js';
function chart(a,w){
    const t=new T.DataTexture(a,w,w/2,T.RedFormat);
    t.wrapS=T.RepeatWrapping;t.magFilter=t.minFilter=T.LinearFilter;t.needsUpdate=true;
    return t;
}
// Angular Gaia DR3 overlay, not an extra population of 3D emitters. This
// RA/Dec grid samples all order-7 cells. Store both densities and the signed
// test residual in a single texture so mode switches need no further upload.
function gaiaChart(weights,texture){
    const study=weights?skyStudy(weights):null,w=1152,h=w/2;
    const rgba=new Uint8ClampedArray(4*gaiaCounts.length),pixels=new Uint32Array(rgba.buffer);
    for(let i=0;i<gaiaCounts.length;i++){
        const observed=gaiaCounts[i],model=study?.held[i]?study.model[i]:observed;
        rgba[4*i]=85*(Math.log10(observed)-2.5);
        rgba[4*i+1]=85*(Math.log10(model)-2.5);
        if(study?.held[i]){
            const d=Math.log10(model/observed);
            rgba[4*i+(d>0?2:3)]=255*Math.sqrt(Math.abs(d)/.08);
        }
    }
    texture??=new T.DataTexture(new Uint8Array(4*w*h),w,h);
    const out=new Uint32Array(texture.image.data.buffer);
    projectSky(pixels,out,w,h);
    texture.wrapS=T.RepeatWrapping;
    texture.needsUpdate=true;
    return texture;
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
    uniform mat4 projectionMatrix;
    vec2 angularSize(){return 1./vec2(projectionMatrix[0][0],projectionMatrix[1][1]);}
    vec3 ray(){return normalize(vec3(uv0*angularSize(),-1.)*mat3(viewMatrix));}
`;
const sky=common+`
    uniform int band,gaiaView;
    uniform float skyGain;
    uniform vec4 thermalEra;
    uniform sampler2D irMap,uvMap,haMap,gammaMap;
    void main(){
        vec3 c=vec3(.00037,.00066,.0015);
        if(band==0){
            if(gaiaView!=0){
                vec4 atlas=texture2D(survey,lonLat(toEquator*ray()));
                float d=gaiaView==2?atlas.g:atlas.r;
                vec3 light=mix(vec3(.006,.041,.080),vec3(.100,.067,.039),smoothstep(.42,.93,d))*d*d;
                if(gaiaView==3)light=.13*light+vec3(.15,.040,.009)*atlas.b+vec3(.008,.093,.15)*atlas.a;
                c+=skyGain*light;
            }
            gl_FragColor=vec4(c,1.);return;
        }
        vec3 eq=toEquator*ray();
        vec3 g=galactic(eq);
        float signal=texture2D(survey,lonLat(band==3?eq:g)).r;
        if(band==8){
            // Comoving plasma, then a short overlay of the observed WMAP
            // angular variations at last scattering. No invented CMB depth.
            float t=clamp((signal*255.-128.)/76.,-1.,1.);
            c+=thermalEra.rgb;
            c+=thermalEra.a*mix(vec3(.29,.25,.13),t<0.?vec3(.01,.05,.31):vec3(.49,.062,.015),abs(t));
        }else if(band==7){
            float k=(signal*255.-128.)/85.;
            c+=mix(vec3(.018,.021,.036),k<0.?vec3(.025,.43,.98):vec3(1.,.51,.092),min(1.,abs(k)));
        }else if(band==1){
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
        if(band>=2&&band!=6&&band!=8&&signal<.002)c=vec3(.004);
        gl_FragColor=vec4(c,1.);
    }`;
// A tracer-density field in equatorial coordinates, not a reconstruction
// of missing survey regions. Cloud-in-cell deposition followed by the
// three separable [1 2 1] kernels approximates a Gaussian splat.
export function densityGrid(data,extent,n=112){
    const count=n*n*n,a=new Float32Array(count),b=new Float32Array(count);
    const out=new Uint8Array(count),s=(n-1)*.5;
    // On the large scales add the DR1 cell population, excluding direct
    // links (already in the tree), stars and rows without a usable depth.
    // Normalize to the direct sample's visual weight, not a mass estimate.
    const full=n===112&&extent===5e9&&data.redshifts?.grid?data.redshifts:null;
    if(full){
        const scale=full.counts[2]/3513017;
        const bins=Float32Array.from({length:256},(_,i)=>scale*Math.expm1(i/24));
        for(let i=0;i<count;i++)a[i]=bins[full.grid[i]];
    }
    function deposit(x,y,z,weight){
        if(Math.min(x,y,z)<2||Math.max(x,y,z)>=n-3)return;
        const u=Math.floor(x),v=Math.floor(y),w=Math.floor(z);
        const dx=x-u,dy=y-v,dz=z-w;
        for(let l=0;l<8;l++){
            const cell=u+(l&1)+n*(v+((l>>1)&1)+n*(w+(l>>2)));
            a[cell]+=weight*(l&1?dx:1-dx)*(l&2?dy:1-dy)*(l&4?dz:1-dz);
        }
    }
    if(data.dr1&&extent<=5e9){
        const {points}=localSurvey();
        for(let i=0;i<points.length;i+=3)if(points[i]||points[i+1]||points[i+2]){
            deposit(s*(1+points[i]/extent),s*(1+points[i+1]/extent),s*(1+points[i+2]/extent),1);
        }
    }
    if(data.dr1&&extent>=5e9){
        const {lat,count:population,stride,prefix}=data.dr1;
        const step=Math.PI/lat,cols=lat/2;
        const scale=data.redshifts.counts[2]/(prefix[stride*112]-prefix[0]);
        // Reuse the DR1 sky directions across shells without quantising
        // the angles or changing the order of the deposits.
        const longitude=new Float64Array(2*lat),latitude=new Float64Array(lat);
        for(let i=0;i<longitude.length;i++)longitude[i]=(i+.5)*step;
        for(let i=0;i<latitude.length;i++)latitude[i]=(i+.5)*step-Math.PI/2;
        const cosRA=longitude.map(x=>Math.cos(x)),sinRA=longitude.map(x=>Math.sin(x));
        const cosDec=latitude.map(x=>Math.cos(x)),sinDec=latitude.map(x=>Math.sin(x));
        for(let t=0;t<112*stride;t++){
            if(prefix[t+1]===prefix[t])continue;
            const shell=Math.floor(t/stride);
            const radius=shell<64?(shell+.5)*2.5e8:(shell-63.5)*32e9/48;
            if(radius>1.74*extent)continue;
            const r=s*radius/extent;
            for(let j=0;j<16;j++){
                const pop=population(16*t+j);
                if(!pop)continue;
                const ra=t%cols*4+j%4,dec=Math.floor(t%stride/cols)*4+Math.floor(j/4);
                const p=r*cosDec[dec];
                deposit(s+p*cosRA[ra],s+p*sinRA[ra],s+r*sinDec[dec],pop*scale);
            }
        }
    }
    for(let i=0,k=0;i<data.n;i++,k+=7){
        if(full&&i>=data.baseCount&&full.catalogue(i-data.baseCount)===2)continue;
        const kind=data.words[k+5]&255;
        if(kind!==6&&kind!==9&&kind!==14&&kind!==22&&kind!==24)continue;
        deposit(s*(1+data.f[k]/extent),s*(1+data.f[k+1]/extent),s*(1+data.f[k+2]/extent),kind===14?3:1);
    }
    function blur(src,dst,h){
        for(let i=h;i<count-h;i++)dst[i]=.25*(src[i-h]+src[i+h])+.5*src[i];
    }
    blur(a,b,1);blur(b,a,n);blur(a,b,n*n);
    for(let i=0;i<count;i++)out[i]=Math.round(255*(1-1/(1+3.1*b[i])));
    return out;
}
const cosmicGas=common+transport+phaseFunction+`
    uniform highp sampler3D density;
    uniform highp sampler3D strata;
    uniform vec3 centre;
    uniform float intensity;
    uniform float frequency;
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
                // Neighbouring survey levels share a physical octave.
                // The same strand stays put while the grid blends in.
                vec3 cell=p*frequency;
                float footprint=.289*ds*frequency;
                vec3 coarse=textureLod(strata,cell*.125,volumeLod(.125*footprint)).xyz-.5;
                vec3 gas=textureLod(strata,cell+.17*coarse,volumeLod(footprint)).xyz-.5;
                gas=.68*gas+.55*coarse;
                vec3 pos=uv+gas*.009;
                float rho=textureLod(density,pos,0.).x;
                // Neighbouring tracer gradients stand in for the direction
                // of the unresolved stellar light, not a measured gas field.
                vec3 h=vec3(1./112.,0.,0.);
                vec3 grad=vec3(textureLod(density,pos+h.xyz,0.).x-textureLod(density,pos-h.xyz,0.).x,
                    textureLod(density,pos+h.yxz,0.).x-textureLod(density,pos-h.yxz,0.).x,
                    textureLod(density,pos+h.yzx,0.).x-textureLod(density,pos-h.yzx,0.).x);
                vec3 toward=grad*inversesqrt(dot(grad,grad)+.0001);
                float shadow=.62*textureLod(density,pos+.009*toward,0.).x+.38*textureLod(density,pos+.023*toward,0.).x;
                float phase=scatteringPhase(dot(toEquator*direction,toward),.32);
                float fine=textureLod(strata,cell*8.+.17*gas,volumeLod(8.*footprint)).y;
                float mass=w*ds*intensity*max(0.,.9+gas.y*1.7+.75*(fine-.5))*
                    (1.-smoothstep(.75,1.,dot(p,p)));
                vec3 hue=mix(vec3(.045,.15,.46),vec3(.58,.14,.26),smoothstep(.15,.55,rho));
                hue=mix(hue,vec3(1.,.62,.27),smoothstep(.58,.93,rho));
                float illumination=(.58+.32*phase)*exp(-1.6*shadow)+.17*exp(-.51*shadow);
                transfer(light,trans,hue*mass*(.63+rho*2.7)*illumination,mass*(1.4+gas.z));
            }
            p+=stride;
        }
        gl_FragColor=vec4(light,1.-trans);
    }`;

// One ray, one density at each comoving position. Integrate the nested
// mesh front to back without summing a parent with its replacement.
// Detail selection depends on position in the universe, never on zoom.
const cosmicFlow=common+transport+`
    uniform highp sampler3D density,particles;
    uniform vec3 centre;
    uniform float intensity,flowEpoch,field,visibility;
    uniform bool inMotion;
    vec3 subcell(vec3 p,float depth){
        float s=exp2(3.*depth);
        vec3 u=.5+.5*p*s;
        vec3 d=clamp(u,vec3(.00625),vec3(.99375));
        d.z=(d.z+depth)*.25;
        vec4 sample4=textureLod(density,d,0.);
        vec3 b=clamp(u,vec3(.03125),vec3(.96875));
        b.z=(b.z+depth)*.25;
        float correction=(textureLod(particles,b,0.).x*255.-128.)/48.;
        return vec3((sample4.r*255.-128.)/23.*flowEpoch+.45*correction,
            sample4.b,sample4.a*(255./127.));
    }
    void main(){
        vec3 direction=ray();
        float front=dot(centre,direction);
        vec3 offset=front*direction-centre;
        float hi=sqrt(max(0.,1.-dot(offset,offset)));
        float z=max(-hi,-front);
        if(z>=hi){gl_FragColor=vec4(0.);return;}
        vec3 rayEq=toEquator*direction,foot=toEquator*offset;
        vec3 l=vec3(0.);
        float trans=1.;
        for(int i=0;i<448;i++){
            if(z>=hi||trans<.008)break;
            float radius=length(foot+z*rayEq);
            float j=radius<1./512.?3.:radius<1./64.?2.:radius<.125?1.:0.;
            float stepSize=exp2(-3.*j);
            float ds=min(hi-z,stepSize*(inMotion?.042:.020));
            // Never march past the inner volume with a coarse step.
            if(j<3.&&z<0.)ds=min(ds,max(.003*stepSize,.65*(radius-.125*stepSize)));
            vec3 p=foot+(z+.5*ds)*rayEq;
            z+=ds;
            float r=length(p);
            float q=r/stepSize;
            float w=j<.5?1.:1.-smoothstep(.685,.985,q);
            vec3 v=subcell(p,j);
            if(w<.99999)v=mix(subcell(p,j-1.),v,w);
            float weight=mix(stepSize*8.,stepSize,w);
            float positive=max(0.,v.x);
            float filament=smoothstep(-.05,2.6,positive);
            // Contrast in local rms units; this false-colour transfer
            // is not a map of absolute mass or of bolometric luminosity.
            float a=.00065+.036*filament+.78*filament*filament+1.25*pow(max(0.,positive-1.35),2.);
            vec3 hue=mix(vec3(.21,.56,1.52),vec3(1.47,.72,.24),smoothstep(.02,.82,v.y));
            hue=mix(hue,vec3(.82,.93,1.),.78*smoothstep(1.65,3.8,v.x));
            if(field>3.5){
                a=.09*v.y;hue=vec3(.35,.91,.94);
            }else if(field>2.5){
                hue=mix(vec3(.14,.08,.56),vec3(.36,.86,1.),filament);
            }else if(field>1.5){
                a=.03*clamp(v.z*v.z,0.,2.);
                hue=mix(vec3(.04,.21,.56),vec3(1.,.43,.08),smoothstep(.35,1.12,v.z));
            }
            float fade=(1.-smoothstep(.940,1.,r));
            float optical=visibility*fade*a*ds/weight;
            transfer(l,trans,hue*optical*intensity,2.*optical);
        }
        gl_FragColor=vec4(l,1.-trans);
    }`;
// One parsec-space integral through Orion A, including OMC-2. The grids
// overlap in *density*, not in screen-space colour or accumulated opacity.
const orionSample=`
    uniform highp sampler3D density,head,cores;
    uniform vec3 extent,nest;
    uniform vec2 widths;
    uniform float flowEpoch;
    vec3 physical(vec4 v){
        float rho=(exp2(18.*v.r)-1.)/16.;
        float residual=(255.*v.g-128.)/127.;
        return vec3(rho*mix(1.,(1.+residual)/max(.01,1.-residual),flowEpoch),v.ba);
    }
    vec3 gasAt(vec3 p){
        vec3 q=p-nest;
        float r=max(max(abs(q.x),abs(q.y)),abs(q.z));
        float a=smoothstep(.32,.49,r/widths.x);
        float b=smoothstep(.32,.49,r/widths.y);
        vec3 field=vec3(0.);
        if(a>0.)field=physical(textureLod(density,.5+p/extent,0.));
        if(a<1.&&b>0.)field=mix(physical(textureLod(head,.5+q/widths.x,0.)),field,a);
        if(b<1.)field=mix(physical(textureLod(cores,.5+q/widths.y,0.)),field,b);
        return field;
    }
    // Extinction per gas column is an illustrative opacity, not a
    // calibrated conversion between telescope bands.
    const float opacityPc=.0068;
`;
const molecular=common+transport+phaseFunction+orionSample+`
    uniform highp sampler3D strata;
    uniform vec3 centre,lamp,warmGas,coolGas;
    uniform vec4 lights[4];
    uniform float uvLevel,power;
    uniform mat3 axes;
    uniform bool inMotion,resolvedGas;
    void main(){
        vec3 dir=axes*toEquator*ray();
        vec3 eye=-axes*toEquator*centre;
        vec3 inv=1./mix(vec3(.000001),dir,greaterThan(abs(dir),vec3(.000001)));
        vec3 a=(-.5*extent-eye)*inv,b=(.5*extent-eye)*inv;
        vec3 lo=min(a,b),hi=max(a,b);
        float start=max(0.,max(lo.x,max(lo.y,lo.z))),stop=min(hi.x,min(hi.y,hi.z));
        if(stop<=start){gl_FragColor=vec4(0.);return;}
        // Concentrate samples around the closest approach to the nested
        // boxes, even when looking away from the centre or starting inside.
        int samples=inMotion?40:(resolvedGas?112:76);
        vec3 colour=vec3(0.);
        float trans=1.;
        float focus=clamp(dot(nest-eye,dir),start,stop);
        float support=.34+.34*length(eye+dir*focus-nest);
        float l=asinh((start-focus)/support),h=asinh((stop-focus)/support);
        float t=start;
        vec3 jitter=fract(vec3(gl_FragCoord.xyx)*.1031);
        jitter+=dot(jitter,jitter.yzx+33.33);
        float offset=fract((jitter.x+jitter.y)*jitter.z)-.5;
        for(int i=1;i<=samples;i++){
            float endT=focus+support*sinh(mix(l,h,float(i)/float(samples)));
            float ds=max(0.,endT-t);
            vec3 p=eye+dir*(t+ds*(.5+.48*smoothstep(.04,1.,ds)*offset));
            t=endT;
            vec3 field=gasAt(p);
            if(field.x<.0005)continue;
            // Continuous, band-limited texture BELOW the sampled scales.
            // No displacement of the catalogue ridge by random noise.
            float scale=max(.16*ds,t*(inMotion?.0017:.00043));
            vec3 q=p-nest;
            vec3 bulk=textureLod(strata,q*.081,volumeLod(scale*.081)).xyz-.5;
            vec3 eddy=textureLod(strata,q.yzx*.46+.23*bulk,volumeLod(scale*.46)).xyz-.5;
            vec3 fine=textureLod(strata,q.zxy*2.35+.32*eddy,volumeLod(scale*2.35)).xyz-.5;
            vec3 grain=textureLod(strata,q.xyz*9.85+.22*fine,volumeLod(scale*9.85)).xyz-.5;
            float wave=.85*bulk.x+.77*eddy.z+.59*fine.x+.29*grain.z;
            float wisp=exp(-19.*abs(wave+.24*fine.y+.14*grain.y));
            float clumping=clamp(exp(4.5*wave-.58)+.65*wisp,.08,6.);
            float rho=field.x*clumping;
            float tau=opacityPc*rho*ds;
            vec3 v=lamp-p;
            float r2=dot(v,v)+.0016;
            // Light from the embedded source samples the same density as
            // the eye. Estimate shielding with quadrature on the lamp ray.
            float shadow=gasAt(p+.5*v).x;
            if(!inMotion)shadow=(shadow*2.+gasAt(p+.125*v).x+gasAt(p+.875*v).x)*.25;
            float heat=power*exp(-opacityPc*(shadow*.86+rho*.14)*sqrt(r2))/r2;
            float local=0.;
            for(int j=0;j<4;j++){
                vec3 toStar=lights[j].xyz-p;
                float r=dot(toStar,toStar)+.0016;
                float phase=scatteringPhase(dot(dir,toStar)*inversesqrt(r),.43);
                local+=lights[j].w*(.44+.56*phase)/r;
            }
            // Relative transfer functions, not calibrated dust opacities.
            float ha=field.y,ir=field.z;
            float scatter=local/(local+25.);
            float hot=heat/(heat+1600.);
            float skin=exp(-.009*rho);
            float rim=skin*(.32+2.7*wisp+.81*fine.y+.5*grain.y);
            // Extinction in compact clumps suppresses scattered light.
            // Warm embedded dust and cooler illuminated skins have
            // different source functions, with a much fainter dark side.
            vec3 reflected=coolGas*vec3(.35,.91,1.58)*scatter*(.54+uvLevel)*skin;
            vec3 dust=warmGas*vec3(1.13,.91,.53)*ir*(.011+.27*hot+.23*pow(heat*.001,.77));
            vec3 line=vec3(.66,.042,.19)*ha*(.03+.7*hot)*skin;
            vec3 emission=(line+reflected)*rim+dust*(.24+1.85*wisp+.44*grain.z);
            transfer(colour,trans,emission*tau,tau);
            if(trans<.003)break;
        }
        gl_FragColor=vec4(colour,1.-trans);
    }`;
// One bounded pair of 3D GPU targets for the dominant medium. Resolve
// each slice on the GPU; the CPU never reads back or rebuilds camera data.
// Construction reference https://github.com/lovisdotio/cloud-lab/tree/main/engine
const lobeSpace=`
    const vec3 sizeR=vec3(5.6,4.,5.6);
    vec3 addressOf(vec3 p){return p/sizeR+.5;}
    float interior(vec3 p){
        vec3 a=abs(p/sizeR);
        return 1.-smoothstep(.404,.495,max(a.x,max(a.y,a.z)));
    }`;
function formationCache(strata,plane,camera){
    const raw=new T.Data3DTexture(null,...construction);
    raw.format=T.RedFormat;raw.minFilter=raw.magFilter=T.LinearFilter;
    function target(size,format){
        const out=new T.WebGL3DRenderTarget(...size,{depthBuffer:false});
        out.texture.format=format;
        out.texture.minFilter=out.texture.magFilter=T.LinearFilter;
        return out;
    }
    const carved=target(carving,T.RedFormat),lit=target(visibility,T.RGBAFormat);
    const u={strata,distances:{value:raw},slice:{value:0},seed:{value:new T.Vector3()},
        lamp:{value:new T.Vector3()},erosion:{value:0}};
    function pass(fragment,extra={}){
        const mesh=new T.Mesh(plane,new T.ShaderMaterial({uniforms:{...u,...extra},depthTest:false,depthWrite:false,
            vertexShader:`varying vec2 st;
                void main(){st=position.xy*.5+.5;gl_Position=vec4(position.xy,0.,1.);}`,
            fragmentShader:lobeSpace+`
                varying vec2 st;
                uniform highp sampler3D strata;
                uniform float slice,erosion;
                uniform vec3 lamp,seed;
                vec3 positionR(){return (vec3(st,slice)-.5)*sizeR;}
            `+fragment}));
        mesh.frustumCulled=false;
        return mesh;
    }
    const erode=pass(`
        uniform highp sampler3D distances;
        void main(){
            vec3 p=positionR();
            vec3 a=textureLod(strata,p*.63+seed,0.).xyz-.5;
            vec3 b=textureLod(strata,p*1.85+seed+.41*a,0.).xyz-.5;
            vec3 q=p+.43*a+.16*b;
            float dist=textureLod(distances,addressOf(q),0.).r-.502;
            vec3 c=textureLod(strata,4.32*q+seed,0.).xyz-.5;
            float wall=dist+.47*b.z+.28*c.y-.14*abs(c.x)-.24*erosion;
            float bank=smoothstep(-.28,.42,wall)*(.59+.39*a.y+.38*b.x+.23*c.z);
            gl_FragColor=vec4(interior(p)*bank,0.,0.,1.);
        }`);
    const illuminate=pass(`
        uniform highp sampler3D mass;
        float rho(vec3 p){return textureLod(mass,addressOf(p),0.).r;}
        void main(){
            vec3 p=positionR(),ray=lamp-p;
            float depth=0.,up=0.,down=0.;
            for(int i=0;i<14;i++)depth+=rho(p+ray*((float(i)+.5)/14.));
            depth*=length(ray)*.38;
            for(int i=0;i<6;i++){
                vec3 offset=vec3(.09*sin(float(i)*2.4),.065+.17*float(i),.09*cos(float(i)*2.4));
                up+=rho(p+offset);down+=rho(p-offset);
            }
            gl_FragColor=vec4(depth*.125,exp(-.51*up),exp(-.51*down),rho(p)*exp(-depth));
        }`,{mass:{value:carved.texture}});
    function bake(renderer,target,mesh){
        for(let z=0;z<target.depth;z++){
            u.slice.value=(z+.5)/target.depth;
            renderer.setRenderTarget(target,z);
            renderer.render(mesh,camera);
        }
    }
    let owner;
    return (renderer,id,entry)=>{
        if(owner!==id){
            u.lamp.value.copy(entry.lamp.value);
            u.seed.value.copy(entry.cloudSeed.value);
            u.erosion.value=entry.radiation.value.w;
            raw.image.data=scaffold(entry.formationSeed.value,entry.cores.value);
            raw.needsUpdate=true;
            bake(renderer,carved,erode);
            bake(renderer,lit,illuminate);
            owner=id;
        }
        entry.carved.value=carved.texture;
        entry.visibility.value=lit.texture;
    };
}
// Dust in AU around an individual young star. The gaps and overdensities
// are illustrative. No unseen planet is entered into the catalogue.
const circumstellar=common+transport+phaseFunction+`
    uniform vec3 centre;
    uniform mat3 toField;
    uniform float t,phase,rootL,sizeAU,jetPhase,windPhase;
    uniform bool taurus;
    uniform highp sampler3D strata;
    void main(){
        vec3 dir=toField*ray(),c=toField*centre/sizeAU;
        float s=dot(dir,c);
        vec3 nearest=s*dir-c;
        float halfSpan=sqrt(max(0.,3600.-dot(nearest,nearest)));
        float a=max(-s,-halfSpan),b=halfSpan;
        // Major-axis PA 122°, disc inclination 83° (JPL HH 30).
        vec3 normal=taurus?normalize(vec3(-.526,.842,.122)):
            normalize(vec3(.82*sin(phase),.82*cos(phase),.48));
        vec3 x=normalize(cross(normal,vec3(0.,0.,1.))),y=cross(normal,x);
        float k=dot(dir,normal),z=dot(nearest,normal);
        if(!taurus&&abs(k)>.001){
            float m=-z/k,h=7./abs(k);
            a=max(a,m-h);b=min(b,m+h);
        }
        float trans=1.,ds=max(0.,b-a)/52.;
        vec3 colour=vec3(0.);
        for(int i=0;i<52&&ds>0.;i++){
            vec3 p=nearest+dir*(a+(float(i)+.5)*ds);
            float height=dot(normal,p);
            vec2 q=vec2(dot(x,p),dot(y,p));
            float r=max(.06,length(q)),h=.19+.057*r;
            // Bipolar pulsed flow in AU. A narrower, one-sided 35°
            // molecular cone follows the slower measured CO component.
            float ax=abs(height)*sizeAU;
            float radius=r*sizeAU;
            float width=2.8+.016*ax;
            float arrival=(ax-jetPhase)*.118;
            float knot=pow(.5+.5*cos(arrival+.62*sin(arrival*.37)),6.);
            float jet=exp(-radius*radius/(width*width))*(.36+1.25*knot);
            float shell=(radius-.7002*ax)/max(3.,.073*ax);
            vec3 parcel=vec3(q*.17,(ax*1.221-windPhase)*.018);
            float turbulence=textureLod(strata,parcel*.46,0.).x+.51*textureLod(strata,parcel,0.).x;
            float wind=exp(-shell*shell)*smoothstep(.38,1.27,turbulence)*(.72+.28*cos((ax*1.221-windPhase)*.17));
            wind*=1.-smoothstep(70.,226.,ax);
            if(taurus&&height<0.)wind=0.;
            float edge=(1.-smoothstep(42.,60.,length(p)))*smoothstep(.2,3.,abs(height));
            vec3 tint=height>0.?vec3(.76,.97,1.45):vec3(1.3,.58,.34);
            transfer(colour,trans,(jet*tint*.58+wind*vec3(.023,.16,.28))*edge*ds,
                (.014*jet+.053*wind)*edge*ds);
            if(abs(height)>3.*h)continue;
            float angle=atan(q.y,q.x)-t/(radius*sqrt(radius));
            float clumps=textureLod(strata,vec3(r*cos(angle),r*sin(angle),height)*.026,0.).x;
            float solids=smoothstep(.04*rootL,.25*rootL+.1,r)*(1.-smoothstep(42.,55.,r));
            float gap=taurus?1.:1.-.84*exp(-.56*(r-18.)*(r-18.))-.71*exp(-.23*(r-34.)*(r-34.));
            float ring=taurus?.42+clumps:.45+.21*sin(2.26*r+.46*sin(angle))+.67*clumps;
            float tau=.56*solids*gap*ring*ds/h*exp(-height*height/(h*h));
            float flux=rootL*rootL/(r*r+.1);
            float phaseLight=scatteringPhase(-dot(dir,p)/max(.001,length(p)),.47);
            vec3 material=mix(vec3(.41,.44,.67),vec3(1.,.34,.075),smoothstep(.0008,.28,flux));
            float scatter=taurus?(.014+smoothstep(.45,1.5,abs(height)/h)*5.):1.;
            transfer(colour,trans,material*(.23+.62*phaseLight)*sqrt(flux)*tau*8.*scatter,tau);
        }
        gl_FragColor=vec4(colour,1.-trans);
    }`;
const object=common+transport+phaseFunction+advection+lobeSpace+`
    uniform vec3 centre,albedo,illumination,shape;
    uniform mat3 toBody;
    uniform vec3 starOffset;
    uniform float starOpacity,irradiance,skyGain,reflected;
    uniform float t,tilt,axisRatio;
    uniform bool inMotion;
    uniform vec3 lamp,cloudSeed,warmGas,coolGas;
    uniform vec4 radiation,cores[6];
    uniform highp sampler3D carved,visibility;
    uniform bool shaped;
    uniform mat3 strain;
    uniform float span,flowEpoch;
    uniform bool nursery,whiteHole,lensing,atHorizon;
    uniform sampler2D backgroundSky;
    uniform float plasmaTime;
    uniform vec4 activeRegion;
    uniform vec3 arcade; // cos and sin of longitude, dimensionless shear
    uniform bool resolvedGas;
    uniform int kind,field;
    uniform mat3 toField;
    uniform highp sampler3D medium;
    uniform bool resolvedMatter;
    uniform vec3 bandResponse;
    uniform bool venus,jupiter,nara,earthAir;
    uniform int rings;
    uniform bool rotating;
    uniform sampler2D atlasMap;
    uniform bool mapped;
    uniform highp sampler3D strata;
    float noise3(vec3 p){
        const mat3 turn=mat3(.8,.36,-.48,-.6,.48,-.64,0.,.8,.6);
        return textureLod(strata,turn*p,0.).x-.5;
    }
    ${earthVapour}
    float detail(vec3 p){
        return noise3(p)+.52*noise3(2.31*p.yzx)+.24*noise3(6.7*p.zxy)+.11*noise3(18.*p);
    }
    // Trace backwards from a static observer. In units Rs=1, c=1,
    // the planar Schwarzschild null orbit has acceleration -3 L² x / (2 r⁵).
    // Non-spinning metric, finite integration and a prescribed emitting flow.
    vec3 bend(vec3 x,float l2){
        float inv=1./max(.7,dot(x,x));
        return (-1.5*l2*inv*inv*sqrt(inv))*x;
    }
    vec4 accretion(vec3 closest,vec3 rayDir,float front){
        float observer=max(1.001,length(centre));
        float lapse=sqrt(1.-1./observer);
        float l2=dot(closest,closest)/(lapse*lapse);
        // Approach from the weak field without marching empty space.
        // Critical impact parameter 3 sqrt(3)/2. Below the photon
        // sphere only an outward cone can escape to infinity.
        bool captured=observer>=1.5?(front>=0.&&l2<6.75):(front>=0.||l2>=6.75);
        vec3 x=-centre;
        if(observer>64.)x=closest-rayDir*sqrt(max(0.,4096.-dot(closest,closest)));
        vec3 radial=normalize(x),normal=normalize(cross(radial,rayDir)+vec3(1.e-15));
        float r=length(x),vt=sqrt(l2)/max(1.,r);
        vec3 v=cross(normal,radial)*vt+radial*(front>=0.?-1.:1.)*
            sqrt(max(0.,1.-vt*vt*(1.-1./max(1.,r))));
        vec3 axis=normalize(illumination);
        vec3 east=normalize(cross(axis,vec3(0.,0.,1.))),north=cross(axis,east);
        float signFlow=whiteHole?-1.:1.;
        vec3 colour=vec3(0.),a=bend(x,l2);
        float trans=1.;
        for(int i=0;i<136;i++){
            if(captured&&r<=1.0001){
                // Optional illustration of an emitting inner boundary.
                if(whiteHole)colour+=trans*vec3(4.,6.,8.);
                trans=0.;break;
            }
            if(r>40.&&dot(x,v)>=0.)break;
            float ds=r*(r<3.1?.034:r<13.?.07:.17);
            vec3 next=x+ds*(v+.5*ds*a);
            vec3 p=.5*(x+next);
            vec3 nextA=bend(next,l2);
            v+=.5*ds*(a+nextA);a=nextA;x=next;r=length(x);
            float height=dot(axis,p),radius=length(cross(axis,p));
            if(kind==9&&abs(height)>3.){
                float jet=exp(-radius*radius*9.)*(1.-smoothstep(9.,15.,abs(height)));
                transfer(colour,trans,vec3(.24,.57,1.2)*ds*jet,ds*.12*jet);
            }
            if(radius<2.8||radius>13.||abs(height)>.38*radius)continue;
            float phi=atan(dot(north,p),dot(east,p));
            float phase=phi-signFlow*plasmaTime*inversesqrt(2.*radius*radius*radius);
            vec3 uvw=vec3(cos(phase),sin(phase),height)*.74;
            // Co-rotating 3-D density with differential shear.
            float dr=ds*abs(dot(v,p-axis*height))/max(radius,.01);
            vec3 q=uvw*vec3(1.7,1.7,1.)+radius*vec3(.39,-.32,.68);
            float fold=noise3(q+noise3(q*.41))+.53*noise3(q*2.7)*exp(-4.*dr*dr);
            float h=height/(radius*.085);
            float edge=smoothstep(3.,3.35,radius)*(1.-smoothstep(8.,13.,radius));
            float depth=ds*edge*exp(-h*h)*max(.035,.66+1.6*fold);
            // Frequency ratio for a circular emitter at r and static observer.
            float omega=inversesqrt(2.*radius*radius*radius);
            float shift=sqrt(1.-1.5/radius)/(lapse*max(.35,1.+signFlow*omega*dot(axis,cross(p,v))));
            // Thin-disc temperature profile with zero torque at 3 Rs.
            float heat=pow(3./radius,.75)*pow(max(.0001,1.-sqrt(3./radius)),.25)*1.76*shift;
            vec3 emission=mix(albedo*vec3(1.,.34,.1),vec3(1.,.93,.79),smoothstep(.21,1.12,heat));
            if(whiteHole)emission=mix(emission,vec3(.58,.8,1.),.78);
            transfer(colour,trans,emission*depth*min(12.,4.7*heat*heat*shift),depth);
            if(trans<.002)break;
        }
        if(captured){
            if(whiteHole)colour+=trans*vec3(4.,6.,8.);
            return vec4(colour,1.);
        }
        if(lensing){
            vec3 exitRay=mat3(viewMatrix)*normalize(v);
            vec2 ndc=exitRay.xy/(max(.0001,-exitRay.z)*angularSize());
            // Screen-space boundary. Off-camera light is unknown.
            float edge=1.-smoothstep(.93,1.,max(abs(ndc.x),abs(ndc.y)));
            vec3 bent=mix(vec3(.00037,.00066,.0015),texture2D(backgroundSky,.5+.5*ndc).rgb,edge);
            float wing=smoothstep(12.,16.,length(closest));
            vec3 sky=mix(bent,texture2D(backgroundSky,.5+.5*uv0).rgb,wing);
            return vec4(colour+trans*sky,1.);
        }
        return vec4(colour,1.-trans);
    }
    vec4 corona(vec3 p,vec3 d,float front,float b){
        // Optically thin streamers and loop footpoints. Integrate only
        // between the eye and the opaque photosphere on surface rays.
        float reach=sqrt(max(0.,6.25-b*b));
        float start=max(-front,-reach),endT=b<1.&&front>0.?-sqrt(1.-b*b):reach;
        // Most emission comes from the tangent region. Stretch steps
        // towards the outer vacuum instead of spending ~half the samples
        // on the optically negligible ends of the chord.
        float mid=clamp(0.,start,endT);
        float width=.38+max(0.,b-1.);
        float lo=asinh((start-mid)/width),hi=asinh((endT-mid)/width);
        vec3 colour=vec3(0.);
        float trans=1.;
        float t0=start;
        int steps=activeRegion.w>0.?40:8;
        for(int i=1;i<=40;i++){
            if(i>steps)break;
            float t1=mid+width*sinh(mix(lo,hi,float(i)/float(steps)));
            float ds=max(0.,t1-t0);
            vec3 q=p+d*(t0+.5*ds);
            t0=t1;
            float r=max(1.,length(q)),altitude=r-1.;
            if(altitude>1.21)continue;
            vec3 n=q/r;
            vec3 strand=textureLod(strata,n*1.64+starOffset+plasmaTime*.004,.0).xyz-.5;
            // Local force-free arcade in units of L. A = cos(x)exp(-kz),
            // B/B0 = (dA/dz,-shear*A,-dA/dx), k² + shear² = 1.
            // A and y - shear*x/k are constant along each flux tube.
            vec2 radial=vec2(dot(n.xz,arcade.xy),dot(n.xz,vec2(-arcade.y,arcade.x)));
            float k=sqrt(1.-arcade.z*arcade.z);
            vec3 local=vec3(n.y,radial.y,altitude)/.085;
            float across=local.y-arcade.z*local.x/k;
            float flux=cos(local.x)*exp(-k*local.z);
            vec3 bands=vec3(.21,.36,.57)+.018*sin(across*vec3(7.,11.,8.));
            vec3 delta=(flux-bands)/vec3(.026,.023,.032);
            float arch=dot(exp(-delta*delta),vec3(.75,1.,.88))*
                exp(-across*across*.78)*(1.-smoothstep(1.22,1.56,abs(local.x)))*step(0.,radial.x);
            float wave=.7+.3*cos(4.*local.x-3.*activeRegion.x);
            float loop=arch*wave*(.84+.16*cos(across*29.+flux*46.));
            float eject=0.;
            if(activeRegion.w>0.){
                float extent=activeRegion.y;
                float width=.022+.11*extent;
                float profile=(altitude-extent+.65*(n.y*n.y+n.z*n.z))/width;
                eject=activeRegion.z*exp(-profile*profile-(n.y*n.y+n.z*n.z)/(.016+.16*extent))*step(0.,n.x);
            }
            float filaments=strand.y;
            if(altitude<.71)filaments=noise3(5.2*n+starOffset+.15*strand);
            float gas=max(.04,.40+1.52*strand.x+.97*filaments+2.9*loop);
            float column=gas*ds*exp(-6.3*altitude)*(1.-smoothstep(.9,1.21,altitude));
            vec3 tint=mix(albedo,vec3(1.,.44,.13),.51*loop);
            vec3 event=vec3(1.,.38,.095)*(loop*(1.9+5.*activeRegion.z)+3.6*eject);
            transfer(colour,trans,(tint*column*(.51+.75*gas)+event*ds)/(r*r),.08*column);
        }
        return vec4(colour,1.-trans);
    }
    // Work in radii, with the same density and illumination for every
    // observer. Warp large folds before eroding their surfaces. A dust
    // lane casts a local shadow towards the side away from the source.
    float obscuration(vec3 p){
        vec3 n=textureLod(strata,p*1.77+cloudSeed,0.).xyz-.5;
        return smoothstep(.015,.39,n.x-n.y+.35*n.z)*(1.-smoothstep(.48,1.,length(p)));
    }
    float scattering(vec3 p,vec3 view,float density,float clump){
        vec3 delta=lamp-p;
        float r2=dot(delta,delta);
        vec3 toward=delta*inversesqrt(r2+.0001);
        float phase=scatteringPhase(dot(view,toward),.48);
        float distanceToLamp=min(.55,sqrt(r2));
        vec3 path=toward*distanceToLamp;
        float shade=obscuration(p+path*.095);
        if(resolvedGas){
            // Local optical depth along the incident light ray. Keep
            // the same samples in flight, avoiding pulsing silhouettes.
            shade=.24*shade+.33*obscuration(p+path*.395)+.43*obscuration(p+path*.785);
        }
        float shadow=exp(-6.8*distanceToLamp*shade-.66*density*max(0.,clump));
        return (.17+.83*shadow)*(.72+.28*phase)*.16/(.105+r2);
    }
    // The camera is never a noise input. Resolve extra folds at short
    // range but roll off detail below the angular footprint of the ray.
    float filigree(vec3 p,vec3 bank,vec3 fine,float range,float footprint){
        vec3 pos=p.zxy+bank.zxy*.067+fine*.013;
        vec3 w=textureLod(strata,pos*24.6+cloudSeed,volumeLod(24.6*footprint)).xyz-.5;
        float fibre=1.-smoothstep(.0,.105,abs(fine.y+.53*bank.z+.26*w.x));
        float curl=w.z+.45*w.y;
        if(resolvedGas&&!inMotion&&range<1.58){
            float close=1.-smoothstep(.22,1.58,range);
            curl+=.52*noise3(pos.yzx*79.+.2*w+cloudSeed)*close;
        }
        return .81*curl+.93*(fibre-.21);
    }
    // Corrugated interfaces between absorbing gas and ionised rims.
    vec2 dustFront(vec3 p,float range,float footprint){
        vec3 s=p+cloudSeed;
        vec3 fold=textureLod(strata,2.4*s,volumeLod(2.4*footprint)).xyz-.5;
        s+=.088*fold;
        vec3 cut=textureLod(strata,8.6*s,volumeLod(8.6*footprint)).xyz-.5;
        float grit=inMotion?0.:noise3(41.*(s+.019*cut));
        float boundary=fold.x+.58*cut.z+.24*grit;
        float blur=.011+.012*min(range,3.);
        float dark=smoothstep(.04,.31,boundary);
        float rim=exp(-abs(boundary-.046)/blur)*smoothstep(-.13,.14,fold.y);
        return vec2(dark,rim);
    }
    vec4 mediumAt(vec3 p){
        if(!resolvedMatter)return vec4(0.);
        float edge=max(abs(p.x),max(abs(p.y),abs(p.z)));
        return textureLod(medium,.5+p*.4,0.)*(1.-smoothstep(1.05,1.22,edge));
    }
    // The same transport law applies to all regions. Additional geometry
    // constraints are only used where observations support them.
    float structure(vec3 p,vec3 flow,float ripple){
        if(field==10||field==11){
            vec2 a=mat2(.75,.6614,-.6614,.75)*p.xy;
            float mainRing=length(vec2(length(vec2(a.x,1.23*a.y))-.46,p.z-.38*a.y));
            float polarRing=length(vec2(length(vec2(a.y,p.z))-.5,a.x));
            return .09+3.1*exp(-73.*mainRing*mainRing)+1.4*exp(-162.*polarRing*polarRing);
        }
        if(kind==10||kind==11||field==12||field==7||field==34||field==35){
            float shell=length(p*vec3(1.,kind==10?.74:1.,1.))-.71-.21*ripple;
            return .07+2.35*exp(-39.*shell*shell);
        }
        if(field==8||field==15||field==49||field==50){
            // MUSE / SOFIA ordering: P1a behind, P1b/P2/P3 in front.
            float x=p.x-.23*p.y;
            float farTip=(1.-smoothstep(-.4,-.23,x))*smoothstep(-.16,.19,p.y);
            float spine=p.z-.15-.22*smoothstep(-.44,.55,p.y)+.67*farTip-.21*ripple;
            return .19+2.6*exp(-23.*spine*spine);
        }
        if(field==52){
            float front=p.z-.17*ripple-.09*p.x;
            float far=p.z+.37-.26*flow.z;
            return .18+1.6*exp(-25.*front*front)+1.1*exp(-14.*far*far);
        }
        if(field==48)return .11+1.8*exp(-8.*abs(p.z-.12*ripple-.09*sin(8.*p.y)));
        return 1.;
    }
    vec4 cloudColumn(vec3 closest,vec3 d,float chord){
        float front=dot(centre,d);
        vec3 origin=toField*closest,dir=toField*d;
        int count=resolvedGas?(inMotion?24:64):(inMotion?12:32);
        // Uniform spacing in asinh(t) resolves the core and its extended
        // neighbourhood in the same integral, from either side or inside.
        float t=max(-chord,-front),lo=asinh(t*1.6),hi=asinh(chord*1.6);
        float trans=1.;
        vec3 colour=vec3(0.);
        for(int i=1;i<=count;i++){
            float endT=sinh(mix(lo,hi,float(i)/float(count)))*.625;
            float ds=max(0.,endT-t),mid=t+.5*ds;
            t=endT;
            vec3 p=origin+dir*mid;
            float range=max(0.,front+mid);
            // Advection at a signed simulation epoch. Apply the same
            // deformation to the light and density lookups. Keep the
            // catalogue centre fixed through a forward/backward jump.
            p=advect(p*3.1,flowEpoch*3.1,.72)/3.1;
            p-=strain*p;
            // A narrow ray can cross thin filaments, so smooth less across
            // the ray than along it. Retain the angular footprint in flight.
            float footprint=max(ds*.12,range*(inMotion?.0012:.00042));
            vec3 drift=textureLod(strata,p*.39+cloudSeed,volumeLod(.39*footprint)).xyz-.5;
            vec3 flow=textureLod(strata,p*1.53+.31*drift+cloudSeed,volumeLod(1.53*footprint)).xyz-.5;
            vec3 fine=textureLod(strata,p.yzx*6.41+.38*flow+cloudSeed,volumeLod(6.41*footprint)).xyz-.5;
            vec3 q=p+.52*drift+.145*flow;
            float radius=length(p);
            float envelope=1.-smoothstep(.61*span,span,radius);
            float dist2=dot(q,q);
            float core=exp(-1.35*dist2);
            float ridge=length(q.yz+vec2(.47*sin(1.8*q.x+cloudSeed.x*5.),.48*cos(q.x*1.15+cloudSeed.y*5.)));
            float braid=exp(-1.81*ridge*ridge-.23*q.x*q.x);
            float knots=0.,flux=0.;
            if(nursery&&radius<1.8){
                for(int j=0;j<6;j++){
                    vec3 off=p-cores[j].xyz+.093*flow;
                    float r2=dot(off,off);
                    knots+=cores[j].w*exp(-45.*r2);
                    flux+=max(0.,cores[j].w-1.)*.012/(.008+r2);
                }
            }
            float grains=filigree(p,flow,fine,range,footprint);
            float ripple=.68*flow.x+.57*fine.z+.39*drift.z;
            float gas=ripple+.63*flow.z+.19*grains+.24*knots;
            float ridgeLight=smoothstep(-.24,.42,gas);
            float folds=.039+1.73*ridgeLight*ridgeLight+.31*max(0.,grains);
            float shape=structure(p,flow,ripple);
            float base=(.27*exp(-.43*dist2)+.54*braid+.58*core+.28*knots)*shape;
            float density=envelope*base*folds;
            vec3 cell=addressOf(p+.068*flow+.019*fine);
            float sculpt=0.;
            vec4 cache=vec4(0.,1.,1.,0.);
            if(shaped){
                float mass=textureLod(carved,cell,.0).r;
                cache=textureLod(visibility,cell,.0);
                float cut=.43*fine.y+.092*grains+.53*flow.x;
                sculpt=smoothstep(.17,.57,mass+cut)*mass;
                density=.31*density+sculpt*(.51+.99*core+.39*grains+.56*ridgeLight)*shape;
            }
            vec4 material=mediumAt(p+.14*flow+.052*fine);
            float lum=material.a;
            density+=lum*(.28+1.24*ridgeLight+.28*sculpt)*shape;
            if(density<.0002)continue;
            float scatter=0.;
            if(shaped){
                vec3 l=lamp-p;
                float cosine=dot(l,dir)*inversesqrt(dot(l,l)+1.e-5);
                float depth=8.*cache.r;
                // In flight the existing light volume already contains
                // the path to the lamp. Avoid a second shadow march and
                // blur taps smaller than a preview pixel.
                if(inMotion){
                    scatter=(.72+.28*scatteringPhase(cosine,.48))*.16*
                        (.17+.83*exp(-depth))/(.105+dot(l,l));
                }else scatter=scattering(p,dir,density,ripple);
                // Broader phase lobes and shorter effective optical depth
                // for higher scattering orders. Include diffuse sky cones
                // and illuminated mass just outside the current shadow.
                float direct=scatteringPhase(cosine,.58)*exp(-depth);
                float indirect=scatteringPhase(cosine,.27)*exp(-.46*depth);
                float fill=.22*cache.g+.12*cache.b+.36*cache.a;
                if(inMotion)fill+=.58*cache.a;
                else{
                    vec3 halo=.029*flow+.019*vec3(.72,.5,-.4);
                    fill+=.29*(textureLod(visibility,cell+halo,.0).a+textureLod(visibility,cell-halo,.0).a);
                }
                scatter=.21*scatter+.71*(.41*direct+.33*indirect+.16*exp(-.19*depth)+fill);
            }else scatter=scattering(p,dir,density,ripple);
            vec2 frontLight=dustFront(p,range,footprint);
            float dust=smoothstep(.02,.51,flow.x-flow.y+.17*grains+.39*fine.x);
            float dustLoad=(.26+.89*radiation.x)*(dust+.81*frontLight.x+.17*knots);
            float tau=ds*density*(.22+sculpt*1.48+dustLoad*(2.49-.74*lum));
            if(kind==23)tau*=1.83;
            if(field==8||field==15)tau+=ds*density*log(5.93/2.86)*(1.-smoothstep(.04,.31,lum));
            float rim=exp(-12.*abs(gas-.043))+.84*frontLight.y;
            float excitation=smoothstep(-.11,.72,flow.y+.56*drift.y+.42*fine.y+.22*grains+
                .36*scatter+.23*flux+.31*radiation.y-.15*dust);
            vec3 warm=mix(warmGas,vec3(.85,.08,.105),.33*radiation.z);
            vec3 tint=mix(warm,coolGas,excitation);
            float spill=(.052+.09*radiation.z+.71*scatter+.37*flux);
            vec3 source=tint*spill*(.019+.19*core+(.87+.68*radiation.w)*rim+sculpt*.37);
            if(field<0)source*=1.45;
            if(kind==23)source*=.31;
            if(field==48)source*=vec3(.21,.56,1.42);
            // The local radiation field heats this parcel. Its source
            // function is attenuated again on the way to the observer.
            float cavity=smoothstep(-.23,.42,gas+.36*flow.y-.63*frontLight.x);
            vec3 heated=material.rgb*(.28+1.75*cavity);
            source=source*(1.-.49*lum)+heated*(.53+1.18*scatter+.59*flux);
            if(field>=0)source*=bandResponse;
            vec3 reddening=exp(-vec3(.18,.32,.49)*dustLoad);
            transfer(colour,trans,source*reddening*ds*density*exp(-1.68*cache.r),tau);
            if(trans<.002)break;
        }
        return vec4(colour,1.-trans);
    }
    vec4 volume(vec3 closest,vec3 d,float chord){
        bool galaxy=kind==6;
        bool cloud=kind==7; // broad stellar fields (Roman, Taffy and M77)
        float start=max(-chord,-dot(centre,d));
        int samples=resolvedGas?(inMotion?24:56):(inMotion&&field<0&&kind!=6?12:24);
        float ds=(chord-start)/float(samples);
        vec3 q=closest+d*start;
        vec3 colour=vec3(0.);
        float left=1.;
        mat2 turn=mat2(cos(tilt),sin(tilt),-sin(tilt),cos(tilt));
        vec3 stride=d;
        if(!galaxy||field==5){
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
        float focus=cloud?.65*(1.-smoothstep(.3,1.35,length(centre))):0.;
        float nearDistance=max(0.,start+dot(centre,d));
        for(int i=0;i<samples;i++){
            if(left<.002)break;
            // Quadratic partition. Integrate with each segment's actual
            // length, including the first segment when inside the cloud.
            float stepM=ds*(1.+focus*((2.*float(i)+1.)/float(samples)-1.));
            vec3 p=q+stride*(.5*stepM);
            q+=stride*stepM;
            float range=nearDistance+.5*stepM;
            nearDistance+=stepM;
            float radius=length(p);
            float edge=1.-smoothstep(.45,1.,radius);
            vec3 framePoint=toField*(closest+d*(range-dot(centre,d)));
            vec4 localGas=mediumAt(framePoint);
            if(resolvedMatter){
                vec3 gasLight=localGas.rgb*bandResponse;
                float dust=localGas.a;
                float k=galaxy||kind==22?1.49:kind==14?.63:2.6;
                transfer(colour,left,gasLight*(stepM*k*edge),stepM*dust*edge*1.21);
            }
            if(cloud){
                vec3 eddy=textureLod(strata,p*1.71+cloudSeed,volumeLod(.205*stepM)).xyz-.5;
                float dust=smoothstep(-.12,.39,eddy.x-eddy.y);
                vec3 bank=p+.18*eddy;
                float bar=exp(-6.*dot(bank*vec3(1.,1.4,1.9),bank*vec3(1.,1.4,1.9)));
                float material=(bar+.65*localGas.a)*edge;
                transfer(colour,left,vec3(.91,.53,.27)*material*stepM,dust*material*stepM*4.);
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
                transfer(colour,left,(hue*shell*(1.9+2.*glow)+vec3(5.+22.*glow)*core+glow*outflow)*stepM*edge,shell*stepM*.83);
            }else if(kind==22){
                float scale=length(p*vec3(1.,1.35,1.));
                float core=exp(-8.*scale),halo=exp(-3.8*scale);
                vec3 old=mix(vec3(.64,.50,.44),vec3(1.,.72,.47),core);
                transfer(colour,left,old*(core*13.+halo*.94)*stepM*edge,.21*halo*stepM);
            }else if(galaxy){
                if(field==5){
                    vec2 axes=vec2(dot(p.xy,vec2(-.615661,.788011)),dot(p.xy,vec2(.788011,.615661)));
                    p=vec3(axes.x,.22496*p.z-.97437*axes.y,.97437*p.z+.22496*axes.y);
                }
                float r=length(p.xz);
                float phi=atan(p.z,p.x)+4.8*log(.15+r);
                // The shared field already carries four noise octaves per channel.
                vec3 bank=textureLod(strata,p*3.1,volumeLod(.372*stepM)).xyz-.5;
                vec2 fine=textureLod(strata,p.zxy*12.7,volumeLod(1.524*stepM)).xy-.5;
                float arm=cos(phi*2.+1.27*bank.x);
                float twist=exp(2.4*(arm-1.));
                float lane=exp(4.7*(cos(phi*2.+.47+bank.x)-1.));
                float layer=p.y+.021*bank.z+.015*r*sin(phi*3.);
                float disc=exp(-abs(layer)*20.-2.15*r)*(1.-smoothstep(.76,1.,r));
                float eddy=bank.y+.62*fine.x;
                float knots=smoothstep(.04,.44,eddy+.22*twist);
                float dust=disc*smoothstep(-.25,.25,-eddy)*lane*34.;
                float core=exp(-10.*length(p*vec3(1.,1.64,1.)));
                vec3 old=vec3(1.,.63,.32)*(core*18.+disc*1.76);
                vec3 young=vec3(.24,.54,1.)*twist*(1.9+18.*knots);
                vec3 stars=old+disc*(young+vec3(1.,.11,.22)*knots*knots*2.7);
                transfer(colour,left,stars*stepM*exposure,(dust+core*3.)*stepM);
            }
        }
        // Premultiplied emission and remaining transmission.
        float within=tilt==0.?1.:mix(.018,1.,smoothstep(.7,1.9,length(centre)));
        if(kind==14&&field<0)within*=smoothstep(.9,1.55,length(centre));
        if((galaxy&&tilt!=0.)||kind==22)within=mix(.055,1.,smoothstep(.62,1.9,length(centre)));
        if(field>=0)within=mix((galaxy||kind==22) ? .06 : .22,1.,smoothstep(.0,1.3,length(centre)));
        if(field==14)within=mix(.14,1.,smoothstep(.06,1.26,length(centre)));
        if(cloud)within=mix(field<0?.36:.78,1.,smoothstep(.18,1.44,length(centre)));
        return vec4(colour,1.-left)*within;
    }
    void main(){
        vec3 d=ray();
        float front=dot(centre,d);
        vec3 p=front*d-centre;
        float b=length(p);
        if(span>1.){
            if(b>=span||(front<0.&&length(centre)>=span))gl_FragColor=vec4(0.);
            else gl_FragColor=cloudColumn(p,d,sqrt(max(0.,span*span-b*b)));
            return;
        }
        if(kind==6||kind==7||(kind>=10&&kind<=14)||(kind>=17&&kind<=23||kind==25)){
            if(b>=1.||(front<0.&&length(centre)>1.))gl_FragColor=vec4(0.);
            else gl_FragColor=volume(p,d,sqrt(max(0.,1.-b*b)));
            return;
        }
        // Transform the eye and ray into a unit ellipsoid. Keep a
        // physical oblate silhouette even at grazing incidence.
        if(rotating&&shape.x==0.){
            p=toBody*p;
            d=toBody*d;
        }
        if(shape.x>0.){
            vec3 eye=toBody*centre/shape;
            d=normalize(toBody*d/shape);
            front=dot(eye,d);
            p=front*d-eye;
            b=length(p);
        }
        float pixelCone=earthAir?max(length(dFdx(d)),length(dFdy(d))):0.;
        if(kind==8||kind==9||kind==24){
            if(atHorizon){gl_FragColor=vec4(0.,0.,0.,1.);return;}
            if(b>16.||(front<0.&&length(centre)>16.)){
                if(!lensing)discard;
                gl_FragColor=texture2D(backgroundSky,.5+.5*uv0);return;
            }
            gl_FragColor=accretion(p,d,front);return;
        }
        if(front<0.&&length(centre)>(kind==1?2.5:1.))discard;
        if(kind==15||kind==16){
            if(b>6.)discard;
            vec3 pole=normalize(vec3(.65*sin(t*1.7),1.,.65*cos(t*1.7)));
            float axial=abs(dot(p,pole));
            float beam=exp(-14.*length(cross(p,pole))/(.2+axial));
            float fieldLine=exp(-6.*abs(b-3.85*(1.-axial*axial/max(.01,b*b))));
            float glow=(.67*exp(-1.6*max(0.,b-1.))+beam*4.+(kind==16?fieldLine*.84:0.))*(1.-smoothstep(3.,6.,b));
            gl_FragColor=vec4((albedo*glow+vec3(3.)*step(b,1.))*skyGain,step(b,1.));return;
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
        if(rings>0){
            vec3 axis=shape.x>0.?vec3(0.,1.,0.):normalize(vec3(.18,1.,.34));
            float a=dot(d,axis);
            if(abs(a)>.0001){
                float s=-dot(p,axis)/a;
                float ring=length(p+s*d);
                if(rings!=2&&s+front>0.&&(b>1.||s < -z)){
                    // USGS ring radii in km. Integrate thin rings over a pixel.
                    float dist=ring*(rings==1?71492.:rings==3?25559.:24764.);
                    float w=max(1.,fwidth(dist));
                    vec3 centres=rings==1?vec3(114700.,125750.,155000.):
                        rings==3?vec3(44718.,47627.,51140.):vec3(41900.,53200.,62930.);
                    vec3 halfWidth=rings==1?vec3(7800.,3250.,26000.):
                        rings==3?vec3(5.,6.,50.):vec3(1000.,8.,25.);
                    vec3 bins=clamp((halfWidth-abs(dist-centres))/w+.5,0.,1.)*min(vec3(1.),2.*halfWidth/w);
                    float tau=dot(bins,rings==1?vec3(.014,.09,.009):vec3(.12,.48,.86));
                    if(tau>0.){
                        float opacity=1.-exp(-tau/max(.08,abs(a)));
                        gl_FragColor=vec4(vec3(.39,.34,.30)*irradiance,1.)*opacity;return;
                    }
                }
                if(kind==4&&ring>1.18&&ring<2.32&&s+front>0.&&(b>1.||s < -z)){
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
        if(kind==1&&(b>1.||front<0.)){
            if(b>=2.5)discard;
            vec4 plasma=corona(p,d,front,b);
            gl_FragColor=vec4(plasma.rgb*irradiance,plasma.a)*starOpacity;return;
        }
        if(b>1.){
            if(point>0.){gl_FragColor=vec4(planetPSF*point,0.);return;}
            discard;
        }
        vec3 n=normalize(p-z*d);
        if(kind==1){
            float f=noise3(n*1.17+starOffset);
            vec3 cells=textureLod(strata,n*17.+plasmaTime*.007+starOffset,0.).rgb-.5;
            float convection=cells.x+.54*cells.z;
            float spots=smoothstep(.19,.32,f-.17*abs(n.y)+convection*.21);
            vec3 hot=albedo*1.12*(.43+.57*z);
            // Expose the granulation on close approach. At ordinary
            // viewing distances the photosphere saturates the sensor.
            vec3 surface=hot*(1.9+1.35*convection+.59*f)*(1.-.86*spots);
            // Fine convection anchored to the stellar sphere. Fade out
            // frequencies once one footprint covers a group of cells.
            if(length(centre)<1.17){
                vec3 flow=textureLod(strata,n*39.+starOffset+plasmaTime*.003,0.).xyz-.5;
                vec3 cell=n*172.+flow*.17+starOffset+plasmaTime*.005;
                vec3 fine=textureLod(strata,cell,0.).xyz-.5;
                float granules=.71*fine.r+.52*fine.b+.4*noise3(cell*2.7+.23*fine);
                float lanes=smoothstep(-.21,.17,granules+.42*flow.y);
                float nearby=(1.-smoothstep(.005,.15,length(centre)-1.))*smoothstep(.02,.23,z);
                vec3 glow=mix(vec3(.32,.08,.019),vec3(1.81,1.05,.48),lanes);
                surface=mix(surface,glow*(1.+.95*flow.x+.6*granules)*mix(albedo,vec3(1.),.38)*(1.-.8*spots),nearby);
            }
            vec3 white=mix(albedo,vec3(1.),.86);
            vec4 plasma=corona(p,d,front,b);
            vec3 disc=mix(surface,white*14.,smoothstep(12.,80.,length(centre)));
            gl_FragColor=vec4(irradiance*(plasma.rgb+(1.-plasma.a)*disc),1.)*starOpacity;return;
        }
        float f=detail(n*1.17);
        vec3 c=albedo;
        if(mapped){
            // Unwrap derivatives explicitly at the longitude discontinuity.
            vec2 uv=vec2(atan(n.z,-n.x)/6.2831853+.5,.5-asin(clamp(n.y,-1.,1.))/3.14159265);
            vec2 dx=dFdx(uv),dy=dFdy(uv);
            dx.x-=round(dx.x);dy.x-=round(dy.x);
            c=textureGrad(atlasMap,uv,dx,dy).rgb;
            c=c*c*(kind==5?1.16:.79);
            if(kind==5){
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
        }else{
            float rock=detail(n*7.3);
            c*=1.+f+.53*rock;
            n=normalize(n+.073*(textureLod(strata,n*6.5,0.).rgb-.5));
        }
        if(earthAir){
            float hTop=weatherSeries.z>.5||cloudOverride.y>0.?13200.:4800.;
            float dz=hTop/6371000.;
            float top=sqrt(z*z+dz*(2.+dz));
            float tau=0.;
            // Sample equal height bands and integrate true chord lengths.
            float s0=z;
            int steps=length(centre)<2.5?38:14;
            for(int i=0;i<38;i++){
                if(i>=steps||tau>=7.)break;
                float u=float(i+1)/float(steps);
                float y=u*dz;
                float s1=sqrt(z*z+y*(2.+y));
                float s=.5*(s0+s1),ds=6371000.*(s1-s0);
                float h=6371000.*(s*s-z*z)/(sqrt(1.+s*s-z*z)+1.);
                vec3 metres=(p-s*d)*6371000.;
                tau+=ds*earthCloud(metres,h,regionalDrop(metres,h),max(.289*ds,abs(front-s)*6371000.*pixelCone));
                s0=s1;
            }
            // Direct transmission was integrated along the chord. A
            // conservative diffuse layer reflects tau/(tau+7.7) for
            // g=0.85 (Lacis–Hansen). Sum its repeated exchanges with
            // the surface instead of treating extinction as white paint.
            float mu=max(.12,z),area=1.,column=tau*mu;
            if(weatherSeries.z>.5){
                float cone=abs(front-.5*(s0+z))*6371000.*pixelCone;
                WeatherColumn w=earthField(normalize(p-.5*(s0+z)*d),cone);
                float remote=smoothstep(710.,7300.,cone);
                area=mix(area,w.cover.a,remote);
                column=mix(column,columnTau(w),remote);
            }
            float albedo=column/(7.7+column);
            vec3 reflected=vec3(albedo)+(1.-albedo)*(1.-albedo)*c/max(vec3(.05),1.-albedo*c);
            c=mix(c,reflected,min(area,1.-exp(-tau)));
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
    if(typeof XMLHttpRequest==='undefined')return;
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
function projectedBounds(v,r,box,zoom){
    const z=-v.z,x=v.x,y=v.y;
    if(z<=-r)return false;
    const sy=.55/zoom,sx=sy*16/9;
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
function starColour(o){
    return o===bodies[1]?illuminant('sol').white:blackbodyColour(stellarTemperature(o));
}
// One small log-temperature lookup, shared between resolved and streaming
// catalogues. Preserve the existing intrinsic luminosity and distance law.
function photoTable(){
    const a=new Uint8Array(257*4);
    for(let i=0;i<257;i++){
        const rgb=blackbodyColour(2**(9+i/32));
        a.set([...rgb.map(v=>Math.round(v*255)),255],i*4);
    }
    const texture=new T.DataTexture(a,257,1,T.RGBAFormat);
    texture.magFilter=texture.minFilter=T.LinearFilter;
    texture.needsUpdate=true;
    return texture;
}
const telescope=`
    uniform sampler2D planckMap;
    vec3 thermalLight(float kelvin){
        float index=clamp((log2(max(1.,kelvin))-9.)*32.,0.,256.);
        return texture2D(planckMap,vec2((index+.5)/257.,.5)).rgb;
    }
    uniform vec4 glareAxis;
    uniform float pointScale;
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
    const tileRect={value:new T.Vector4(0,0,1,1)};
    const column=new T.Mesh(mesh.geometry,new T.ShaderMaterial({
        uniforms:{...u,tileRect},fragmentShader:material.fragmentShader,depthTest:false,depthWrite:false,blending:T.NoBlending,
        vertexShader:`
            uniform vec4 rect,tileRect;
            varying vec2 uv0;
            void main(){
                uv0=rect.xy+(tileRect.xy+position.xy*tileRect.zw)*rect.zw;
                gl_Position=vec4(position.xy,0.,1.);
            }`
    }));
    column.frustumCulled=false;
    const width=fine?Math.min(480,Math.ceil(format.width*.55)):Math.min(128,Math.ceil(format.width/8));
    let lastZoom,lastID,lastTime,lastField,lastIntensity,lastEpoch,lastMedium,preview=false,lastFocus=false,part=0;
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
    return {u,column,invalidate(){
        material.uniforms.gas.value=target.texture;
        lastField=undefined;lastFocus=false;part=0;
    },priority(anchor){
        if(!mesh.visible)return 0;
        const k=u.kind.value,r=u.centre.value.length();
        if(k===26||k===28||k>=17&&k<=21||k===25||k===14||k===6&&u.tilt.value===0&&r<.6)return 0;
        const rect=u.rect.value;
        const area=rect.z*rect.w;
        if(area<.012)return 0;
        return Math.sqrt(area)*(u.field.value>=0?4:1)*(anchor===mesh.userData.id?3:1)/(1+r);
    },project(renderer,focus,prepareCloud){
        if(!mesh.visible)return;
        // Error below a fraction of a gas texel. Rect size changes from
        // parallax are cheap to apply on the full-resolution composite.
        const animate=u.kind.value>=17&&u.kind.value<=21||u.kind.value===25||u.kind.value===28;
        const mediumVersion=u.resolvedMatter?.value?u.medium.value.version:0;
        const sameLayer=lastID===mesh.userData.id&&lastField===u.field.value&&lastMedium===mediumVersion;
        lastMedium=mediumVersion;
        const rect=u.rect.value;
        const translation=centre.distanceToSquared(u.centre.value);
        const turn=Math.max(0,1-Math.abs(rotation.dot(camera.quaternion)));
        const fixed=sameLayer&&lastZoom===camera.zoom&&lastFocus===focus&&lastIntensity===u.intensity?.value&&lastEpoch===u.flowEpoch?.value&&
            translation<(focus?1e-11:1e-8)&&turn<(focus?1e-12:1e-9)&&
            Math.max(Math.abs(lastRect.x-rect.x),Math.abs(lastRect.y-rect.y),
                Math.abs(lastRect.z-rect.z),Math.abs(lastRect.w-rect.w))<(focus?.000003:.0001);
        if(fixed&&!preview&&!part&&(!animate||lastTime===u.t.value))return;
        // During flight the point geometry stays at display resolution.
        // Reintegrate diffuse light at full precision on the first still frame.
        if(!fixed)part=0;
        preview=(!!focus||sameLayer)&&!fixed;
        lastZoom=camera.zoom;lastFocus=focus;lastEpoch=u.flowEpoch?.value;
        lastID=mesh.userData.id;lastTime=u.t.value;lastField=u.field.value;lastIntensity=u.intensity?.value;
        u.inMotion.value=preview;
        if(u.resolvedGas)u.resolvedGas.value=!!focus;
        if(u.shaped){
            u.shaped.value=!!focus&&u.span.value>1&&!!renderer.isWebGLRenderer;
            if(u.shaped.value)prepareCloud(renderer,mesh.userData.id,u);
        }
        // A single native-resolution cache is shared across all clouds.
        // Keep displaying the moving pass until every tile is complete.
        // A change of pose, field, filter or owner invalidates the batch.
        const high=focus&&!preview;
        const out=high?focus.native:focus?.moving??target;
        // A displacement of 1% of the cloud radius already moves fine
        // structure by many pixels. Spend the samples on slower approaches.
        // Vary the viewport only, never reallocate a texture mid-flight.
        const motion=sameLayer?T.MathUtils.smoothstep(translation+8*turn,1e-6,1e-4):0;
        const flightScale=focus?.moving ? .5625-.31*motion : focus ? .31 : fine ? .15 : .0625;
        const scale=preview?(u.kind.value===26?144/format.width:flightScale):(fine?.72:.25);
        const w=high?Math.max(1,Math.ceil(out.width*rect.z)):Math.min(out.width,Math.ceil(format.width*rect.z*scale)+2);
        const h=high?Math.max(1,Math.ceil(out.height*rect.w)):Math.min(out.height,Math.ceil(format.height*rect.w*scale)+2);
        const cols=high?Math.ceil(w/960):1,rows=high?Math.ceil(h/540):1;
        const x=part%cols,y=Math.floor(part/cols);
        const left=Math.floor(w*x/cols),bottom=Math.floor(h*y/rows);
        const dx=Math.floor(w*(x+1)/cols)-left,dy=Math.floor(h*(y+1)/rows)-bottom;
        out.viewport.set(left,bottom,dx,dy);
        out.scissor.copy(out.viewport);out.scissorTest=true;
        tileRect.value.set((2*left+dx)/w-1,(2*bottom+dy)/h-1,dx/w,dy/h);
        renderer.setRenderTarget(out);
        renderer.render(column,camera);
        if(!part){centre.copy(u.centre.value);rotation.copy(camera.quaternion);lastRect.copy(rect);}
        if(++part<cols*rows)return true;
        part=0;
        region.value.set(w/out.width,h/out.height);
        material.uniforms.gas.value=out.texture;
        return !!focus&&preview;
    }};
}
// Colour fields are fixed in space. Linked components use the same angular
// scale across their two centres, including the bridge between the galaxies.
const pairPartners=new Map();
// Sample linear-light colours and a projected centre of illumination
// once per original atlas tile. Never move a lamp when switching filters.
// The volume follows a reusable render slot, not the catalogue. It never
// retains a star buffer or a survey row once the slot has been reassigned.
function prepareMedium(o,u,members){
    const plate=profiles.get(o.name);
    const stars=members&&(o.type===6||o.type===22||o.type===14||o.address&&o.type===12)?members:null;
    const active=!!survey&&!!(plate||stars)&&u.centre.value.length()<40;
    u.resolvedMatter.value=active;
    u.bandResponse.value.setScalar(1);
    if(!active)return;
    const tex=u.medium.value??=new T.Data3DTexture(new Uint8Array(4*resolution**3),resolution,resolution,resolution);
    const last=tex.userData;
    if(last.id!==o.index||last.count!==(stars?.count??0)||last.atlas!==survey){
        const cells=plate?complexes(survey.profile,[plate[0],...u.plate.value.toArray()],cloudCores(o,profiles)):[];
        mediumVolume(cells,stars,u.toField.value,tex.image.data);
        tex.magFilter=tex.minFilter=T.LinearFilter;
        tex.userData={id:o.index,cells,count:stars?.count??0,atlas:survey};
        tex.needsUpdate=true;
    }
    if(plate&&u.field.value!==plate[0]){
        const tiles=associateFields(profiles).tiles,ref=tiles[plate[0]],other=tiles[u.field.value];
        for(let i=0;i<3;i++){
            const channel=t=>.025+(t.cool[i]+t.warm[i])*(.12+Math.sqrt(t.mean));
            u.bandResponse.value.setComponent(i,T.MathUtils.clamp(channel(other)/channel(ref),.36,2.4));
        }
    }
}
const illuminated=new WeakMap();
function gasSpan(type,tile){
    if(type===7&&tile!==14&&tile!==56&&tile!==46)return 3.6;
    return type===10||type===11||type===23||tile===48?2.45:1;
}
function directionOf(o){
    return o.xyz??new T.Vector3().fromArray(o.p).sub(new T.Vector3().fromArray(bodies[1].p))
        .applyMatrix3(new T.Matrix3().set(...equator.flat()).transpose()).divideScalar(ly).toArray();
}
const virtualGas=o=>o.address&&(o.type===12||o.birthCloud);
function illuminateCloud(o,u,children){
    const field=profiles.get(o.name)?.[0]??-1;
    const previous=illuminated.get(u);
    if(previous?.id===o.index&&previous?.atlas===survey&&previous.resolved===!!children)return;
    illuminated.set(u,{id:o.index,atlas:survey,resolved:!!children});
    u.span.value=virtualGas(o)?2.45:gasSpan(o.type,field);
    u.nursery.value=forming(o);
    u.strain.value.set(0,0,0,0,0,0,0,0,0);
    for(const v of u.cores.value)v.setScalar(0);
    const seed=u.cloudSeed.value,light=u.lamp.value;
    seed.setScalar(0);
    if(u.span.value===1)return;
    const n=typeof o.index==='string'?Number(BigInt(o.index.replace('-',''))%65521n):Math.abs(o.index)%65521;
    u.formationSeed.value=n;
    seed.set((n*.618034)%1,(n*.414214)%1,(n*.732051)%1);
    const warm=u.warmGas.value.set(.94,.28,.11),cool=u.coolGas.value.set(.11,.47,1.);
    light.set(.22*seed.x-.11,.28*seed.y-.14,-.11);
    if(survey){
        const library=associateFields(profiles);
        const xyz=directionOf(o),local=library.estimate(o,xyz,field);
        warm.fromArray(local.warm);cool.fromArray(local.cool);
        u.radiation.value.fromArray(local.response);
        if(virtualGas(o)){
            const richness=T.MathUtils.clamp(o.richness??0,0,1);
            u.radiation.value.set(.31+.32*richness,.28,.19+.42*richness,local.response[3]);
            if(children?.knots?.length){
                u.nursery.value=true;
                let best=0;
                const centre=new T.Vector3();
                children.knots.forEach((slot,i)=>{
                    const k=3*slot;
                    centre.fromArray(children.pos,k).applyMatrix3(u.toField.value);
                    const power=children.light[k+1];
                    u.cores.value[i].set(centre.x,centre.y,centre.z,Math.min(4,1+Math.log1p(power)));
                    if(power>best){light.copy(centre);best=power;}
                });
            }
        }else if(u.nursery.value){
            const knots=cloudCores(o,profiles);
            u.cores.value.forEach((v,i)=>{
                const c=knots[i];
                if(c)v.set(c.x,c.y,c.z,Math.min(4,c.ratio));else v.setScalar(0);
            });
        }
        if(field>=0){
            const palette=library.tiles[field];
            const [,cx=.5,cy=.5,sx=.49,sy=-.49]=profiles.get(o.name);
            const [x,y]=projection(field,[cx,cy,sx,sy]).local(palette.u,palette.v);
            light.set(x,y,.19*y).clampLength(0,.7);
        }
        const env=neighbourhood(xyz,o.radius/ly);
        if(env.strength>0){
            // ½ G dt² ∂g/∂x with the gradient stored in M_sun/ly³.
            // Use one estimated free-fall time, at most 1 Myr. Limit the
            // strain where linearisation ceases to be a good approximation.
            const years=Math.min(1e6,...cloudCores(o,profiles).map(k=>k.years));
            const scale=.5*1.3271244e20*(years*31557600)**2/ly**3;
            const rotation=u.toField.value.clone().multiply(u.toEquator.value.clone().transpose());
            const tensor=u.strain.value.fromArray(env.gradient).premultiply(rotation).multiply(rotation.transpose());
            tensor.multiplyScalar(scale/(1+scale*Math.hypot(...env.gradient)/.20));
        }
        if(env.flux>0)light.fromArray(env.light).applyMatrix3(u.toEquator.value.clone().transpose())
            .applyMatrix3(u.toField.value);
        if(env.flux>0)return;
    }
    // Dominant local illuminator by absolute magnitude and separation.
    // Keep an inferred centre for distant fields beyond the star sample.
    if(Math.hypot(...o.p)>1e5*ly||!(o.radius>0))return;
    const offset=new T.Vector3(),centre=new T.Vector3().fromArray(o.p);
    let best=0;
    for(const star of sources){
        offset.fromArray(star.p).sub(centre).divideScalar(o.radius);
        const r2=offset.lengthSq();
        if(r2>1||star===o)continue;
        const flux=luminosity(star)/(.025+r2);
        if(flux>best){best=flux;light.copy(offset).applyMatrix3(u.toField.value);}
    }
}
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
    u.plate.value.set(x,y,sx,sy);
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
    function allocate(count,cloud){
        const geometry=pointBuffers(count);
        const uniforms={...optics,centre:{value:new T.Vector3()},closeRay:{value:new T.Vector3()},
            strength:{value:0},focus:{value:-1},time:{value:0},group:{value:false},aggregate:{value:false},photometric:{value:0}};
        // Only embedded members need the extra vertex texture reads.
        // Integrate to each star, not through material behind the star.
        if(cloud){
            for(const k of ['density','head','cores','extent','nest','widths','flowEpoch'])uniforms[k]=cloud[k];
            uniforms.parsecBasis={value:cloud.axes.value.clone().multiply(cloud.toEquator.value)
                .multiplyScalar(orionVolume().cloud.radius/pc)};
        }
        const attenuation=cloud?orionSample+`
            uniform mat3 parsecBasis;
            float transmission(vec3 ray){
                vec3 stride=parsecBasis*ray/32.;
                vec3 p=nest+parsecBasis*position-.5*stride;
                float column=0.;
                for(int i=0;i<32;i++,p-=stride)column+=gasAt(p).x;
                return exp(-opacityPc*length(stride)*column);
            }`:'';
        const mesh=new T.Points(geometry,new T.ShaderMaterial({uniforms,transparent:true,
            blending:T.AdditiveBlending,depthTest:false,depthWrite:false,vertexShader:telescope+attenuation+`
                uniform vec3 centre,closeRay;
                uniform int focus;
                uniform bool group,aggregate;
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
                        if(aggregate){
                            // The finite cross section of each association is
                            // resolved as the observer approaches it. Conserve
                            // flux as the projected Gaussian gets wider.
                            float area=size*size;
                            float flux=light.y*light.y*area;
                            float diameter=clamp(1.45+size*280.,1.45,12.);
                            float coverage=1./(1.+.105*diameter*diameter);
                            power=strength*coverage*pow(11.*flux,.41);
                            power*=1.-smoothstep(.20,.46,size);
                            gl_PointSize=pointScale*diameter;
                        }else{
                            power*=.92+min(1.7,30.*size);
                            gl_PointSize=pointScale*(photometric>0.?clamp(2.+size*175.,2.,8.):clamp(3.+size*450.,3.,15.));
                        }
                        power*=skyGain*recovery(direction)*faintGain(power);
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
                        ${cloud?'power*=transmission(ray);':''}
                        power*=faintGain(power)*(selected?1.:skyGain*recovery(direction));
                        gl_PointSize=pointScale*clamp(1.85+1.6*sqrt(power)+.52*power,1.8,13.);
                    }
                    colour=thermalLight(5772.*light.x)*power;
                    wings=group?(aggregate?.17:.30):.085;
                    gl_Position=projectionMatrix*vec4(mat3(viewMatrix)*direction*500.,1.);
                }`,fragmentShader:`
                varying vec3 colour;
                varying float wings;
                void main(){
                    vec2 q=gl_PointCoord*2.-1.;
                    float r=dot(q,q);
                    gl_FragColor=vec4(colour*(exp(-r*6.8)+wings*exp(-r*2.7))*(1.-smoothstep(.64,1.,r)),1.);
                }`}));
        mesh.frustumCulled=false;scene.add(mesh);
        return {geometry,mesh,uniforms,embedded:!!cloud};
    }
    return function draw(fields,space,t,region){
        for(const slot of slots)slot.mesh.visible=false;
        // Largest first keeps the two large LGGS buffers out of the small
        // fields. Retain at most as many slots as simultaneous layers.
        const ordered=fields.slice().sort((a,b)=>b.field.count-a.field.count);
        for(const {o,centre,field,weight} of ordered){
            const cloud=o.name==='OMC-2'?region?.u:null;
            const free=s=>!s.mesh.visible&&s.embedded===!!cloud;
            let slot=slots.find(s=>free(s)&&s.field===field);
            if(!slot){
                // Prefer a fitting free slot before growing another one.
                slot=slots.find(s=>free(s)&&s.geometry.attributes.position.count>=field.count)
                    ??slots.find(free);
                const count=Math.max(field.group?128:24576,field.count);
                if(!slot){
                    slot=allocate(count,cloud);slots.push(slot);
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
            u.aggregate.value=!!(field.model&&field.group);
            u.photometric.value=field.lggs?.46:field.dr1?(field.group?.28:.28/(o.radius/ly)):field.model?.28:0;
            u.centre.value.fromArray(centre);
            // A distant LGGS source is also included in the unresolved
            // radiance. Fade its marker by projected area to avoid counting
            // crowded survey footprints twice. The focus still resolves.
            const area=centre[0]**2+centre[1]**2+centre[2]**2;
            u.strength.value=field.lggs?weight/(1+4*area):weight;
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
function projectedEdge(ray,zoom){
    const x=Math.abs(ray.x),y=Math.abs(ray.y),z=-ray.z,t=.55/zoom,s=t*16/9;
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
    const optics={skyGain,planckMap:{value:photoTable()},glareAxis:{value:new T.Vector4()},periphery:{value:0},pointScale:{value:1}};
    const splats=splatRenderer(scene,format,telescope,optics),drawStars=stellarPoints(scene,optics);
    const [cmb,ir,uv]=skyMaps();
    const maps=[null,chart(cmb,1024),chart(ir,512),chart(uv,512)];
    const commonUniforms={strata,toEquator:{value:new T.Matrix3().set(...equator.flat()).transpose()},
        irMap:{value:maps[2]},uvMap:{value:maps[3]},haMap:{value:null},gammaMap:{value:null},
        survey:{value:maps[1]},band:{value:0},thermalEra:{value:new T.Vector4()},t:{value:0}};
    function layer(fragmentShader,extra){
        const material=new T.ShaderMaterial({uniforms:{...commonUniforms,...optics,gain:{value:1},irradiance:{value:1},reflected:{value:0},inMotion:{value:false},field:{value:-1},toField:{value:new T.Matrix3()},plate:{value:new T.Vector4()},rect:{value:new T.Vector4(0,0,1,1)},...extra},depthWrite:false,depthTest:false,
            transparent:true,premultipliedAlpha:true,fragmentShader,
            vertexShader:rectVertex});
        const m=new T.Mesh(plane,material);
        m.frustumCulled=false;scene.add(m);return m;
    }
    const gaiaView={value:0},skyMap={value:maps[1]};
    let gaiaTexture,gaiaFit;
    layer(sky,{gaiaView,survey:skyMap}).renderOrder=-2;
    const stars=new T.BufferGeometry(),n=sources.length;
    const positions=new T.BufferAttribute(new Float32Array(3*n),3);
    const light=new T.BufferAttribute(new Float32Array(2*n),2);
    const velocity=new T.BufferAttribute(new Float32Array(3*n),3),years={value:0};
    // HYG velocities are Sun-relative. The same offset is used by the
    // CPU for picking a moving star and by the shader for its light.
    const starEye={value:new T.Vector3()},resolved={value:-1},blend={value:0};
    for(const o of sources){
        positions.setXYZ(o.point,...o.p.map((x,j)=>(x-bodies[1].p[j])/pc));
        light.setXY(o.point,luminosity(o),stellarTemperature(o));
        if(o.motion)velocity.setXYZ(o.point,...o.motion.map(x=>365.25*x/pc));
    }
    stars.setAttribute('position',positions);stars.setAttribute('flux',light);
    stars.setAttribute('velocity',velocity);
    const points=new T.Points(stars,new T.ShaderMaterial({depthWrite:false,depthTest:false,transparent:true,
        blending:T.AdditiveBlending,uniforms:{starEye,resolved,blend,years,...optics,t:commonUniforms.t},vertexShader:telescope+`
            uniform float t;
            uniform vec3 starEye;
            attribute vec3 velocity;
            uniform float years;
            uniform int resolved;
            uniform float blend,skyGain;
            attribute vec2 flux;
            varying vec4 photometry;
            void main(){
                vec3 ray=position+velocity*years-starEye;
                float r=max(1.e-12,length(ray));
                // Inverse-square flux first, then compress to display range.
                float power=stellarFlux(flux.x,r);
                // Small display shimmer only on unresolved stars. Positions
                // and photometric radii stay fixed.
                power*=1.+.035*sin(2.4*t+float(gl_VertexID)*.721);
                power*=faintGain(power)*(gl_VertexID==resolved?1.-blend:skyGain*recovery(ray/r));
                photometry=vec4(power,thermalLight(flux.y));
                gl_Position=projectionMatrix*vec4(mat3(viewMatrix)*(ray/r)*500.,1.);
                gl_PointSize=pointScale*clamp(2.+photometry.x*1.4,1.,8.);
            }`,fragmentShader:`
            varying vec4 photometry;
            void main(){
                vec2 q=gl_PointCoord*2.-1.;
                vec3 c=photometry.yzw;
                float r=dot(q,q);
                float core=exp(-4.*r);
                // A narrower core and a diffuse wing for bright sources,
                // conserving the integrated Gaussian flux.
                float sharp=2.1*exp(-12.*r)+.24*exp(-3.2*r);
                gl_FragColor=vec4(c*photometry.x*mix(core,sharp,smoothstep(.42,2.,photometry.x))*
                    (1.-smoothstep(.64,1.,dot(q,q))),1.);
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
        const markers=new T.BufferGeometry();
        // Keep gl_VertexID equal to the original row by indexing, not
        // shuffling. Bound apparent power by the closest possible distance
        // for an observer anywhere inside each sphere. No visible row drops.
        // Use the local-range half as temporary bucket IDs. This avoids
        // three growable arrays and a concatenated copy of all row IDs.
        const indices=new Uint32Array(2*survey.n);
        let near=0,galactic=0;
        const pos=new T.BufferAttribute(new Float32Array(3*survey.n),3);
        // All radii are positive. Their sign distinguishes transients.
        // Negative first components hold exact integer stellar temperatures,
        // nonnegative ones hold the original host radius. No XYZ rounding.
        const info=new T.BufferAttribute(new Float32Array(3*survey.n),3);
        const totals=integratedLight(survey,sources);
        for(let i=0,k=0;i<survey.n;i++,k+=7){
            const f=survey.f,code=survey.words[k+5];
            pos.setXYZ(i,f[k],f[k+1],f[k+2]);
            const ordinal=survey.ordinal[i];
            info.setXYZ(i,(code&255)===1?-(1+(code>>>16)):survey.hosts[i],(code&255)===18?-f[k+3]/ly:f[k+3]/ly,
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
        // Only the second half of the index changes. The first is a lossless
        // fallback on a jump, a different scale or a failed proposal.
        function upload(n){
            markers.index.clearUpdateRanges();
            if(n)markers.index.addUpdateRange(survey.n,n);
            markers.index.needsUpdate=true;
        }
        const previous=new T.Vector3(),speeds=[],centre=new T.Vector3();
        let trial=null;
        markers.userData.refine=(eye,limit,cut)=>{
            markers.setDrawRange(0,limit);
            if(!Number.isFinite(cut)||Math.abs(cut)>=1){
                trial=null;speeds.length=0;return;
            }
            // Rank recent observer displacements in thousandths of a dex
            // with the comparison learned from the lab's own XYZ pairs.
            const d=eye.distanceTo(previous);
            previous.copy(eye);
            speeds.push(Math.round(1000*Math.log10(Math.max(1e-8,d))));
            if(speeds.length>16)speeds.shift();
            if(trial&&(trial.limit!==limit||centre.distanceTo(eye)>trial.margin)){
                trial=null;speeds.length=0;return;
            }
            if(!trial){
                if(speeds.length<16)return;
                const sorted=speeds.slice().sort((a,b)=>spatialOrder(cut,a,b));
                const margin=Math.max(1,128*10**(sorted[14]/1000));
                if(margin>=(limit===near?2000:1e7))return;
                trial={limit,margin,at:0,kept:0};
                centre.copy(eye);
                origin.x=Infinity; // invalidate the shared long-flight range
            }
            // A learned estimate only chooses the reuse radius. Independently
            // prove a conservative flux bound for every omitted row over the
            // entire sphere. Keep original order and actual gl_VertexID.
            if(trial.at<limit){
                const end=Math.min(limit,trial.at+8192),f=survey.f;
                for(;trial.at<end;trial.at++){
                    const i=indices[trial.at],k=i*7,code=survey.words[k+5];
                    const x=f[k]-centre.x,y=f[k+1]-centre.y,z=f[k+2]-centre.z;
                    const r=Math.sqrt(x*x+y*y+z*z)-trial.margin,radius=f[k+3]/ly;
                    if(r>0&&((code&255)===1?1.46e8*radius*((code>>>16)/5772)**2<.00099*r*(1+.003*r):
                        !((code&255)===18&&r<1.01e6)&&(66*radius+65*survey.hosts[i])/r+.24/(1+.007*r)<.00099))continue;
                    indices[survey.n+trial.kept++]=i;
                }
                if(trial.at===limit&&trial.kept<limit)upload(trial.kept);
            }
            if(trial.at===limit&&trial.kept<limit)markers.setDrawRange(survey.n,trial.kept);
        };
        markers.userData.reduction=()=>trial&&trial.at===trial.limit?trial.limit-trial.kept:0;
        markers.userData.localRange=eye=>{
            trial=null;speeds.length=0;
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
                upload(count);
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
                attribute vec3 info;
                varying vec3 colour;
                void main(){
                    // Navigation can rebase millions of light years
                    // before a light resolves. Keep that point visible.
                    vec3 off=gl_VertexID==anchorRow?anchorRay:position-eye;
                    float r=max(length(off),1.e-19);
                    float ratio=abs(info.y)/r;
                    bool star=info.x<0.;
                    float power;
                    if(star){
                        float temp=(-info.x-1.)/5772.;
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
                        if(showModel&&info.z>0.){
                            float scale=6.8e10/max(r,1.e8);
                            float flux=info.z*scale*scale;
                            aggregate=min(.48,.138*pow(flux,.26))*smoothstep(3.2e8,6.4e8,r);
                        }
                        power=((info.z>0.?.053:.18)+aggregate)*layer*backgroundLight+min(.62,ratio*66.)+.24/(1.+r*.007);
                        if(info.x>0.)power+=min(.96,65.*info.x/r);
                    }
                    if(info.y<0.&&r<1.e6){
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
                    gl_PointSize=pointScale*clamp(1.6+power*2.,1.,7.);
                }`,fragmentShader:`
                varying vec3 colour;
                void main(){
                    vec2 q=gl_PointCoord*2.-1.;
                    float r=dot(q,q);
                    float hot=smoothstep(.45,2.,max(colour.r,max(colour.g,colour.b)));
                    float profile=mix(exp(-3.2*r),2.52*exp(-11.52*r)+.3*exp(-3.2*r),hot);
                    gl_FragColor=vec4(colour*profile*(1.-smoothstep(.64,1.,r)),1.);
                }`}));
        m.frustumCulled=false;m.renderOrder=-1;scene.add(m);
        return m;
    }
    // Share a single resolved photosphere. All other stars remain in
    // one point draw, including the Sun when viewed from another system.
    const objects=landmarks.filter(o=>o.type!==1||o===bodies[1]);
    const globe=weatherGlobe(refresh);
    const surface=surfaceView(strata,plane,refresh,optics.planckMap,globe);
    let lens=null,backdrop=null,atHorizon=false;
    const minor=new T.BufferGeometry();
    const centres=new T.BufferAttribute(new Float32Array(asteroids.length*3),3);
    const strength=new T.BufferAttribute(new Float32Array(asteroids.length),1);
    minor.setAttribute('position',centres);minor.setAttribute('strength',strength);
    const beltPoints=new T.Points(minor,new T.ShaderMaterial({
        uniforms:{skyGain},depthWrite:false,depthTest:false,transparent:true,blending:T.AdditiveBlending,
        vertexShader:`attribute float strength;varying float flux;uniform float skyGain;
        void main(){flux=strength*skyGain;gl_PointSize=2.;
            gl_Position=projectionMatrix*viewMatrix*vec4(30.*normalize(position),1.);}`,
        fragmentShader:`varying float flux;void main(){vec2 p=gl_PointCoord-.5;
            gl_FragColor=vec4(vec3(.93,.87,.79)*flux,exp(-14.*dot(p,p)));}`}));
    beltPoints.frustumCulled=false;scene.add(beltPoints);
    const makeLayer=(o,opacity)=>layer(object,{
        ...skyWeather(globe),earthAir:{value:o.name==='jorden'},airGrid:{value:new Float32Array(91)},weatherDrift:{value:new T.Vector3()},
        nara:{value:o.name==='nara'},venus:{value:o.name==='venus'},jupiter:{value:o.name==='jupiter'},mapped:{value:false},atlasMap:{value:null},kind:{value:o.type},centre:{value:new T.Vector3()},
        rings:{value:['jupiter','saturnus','uranus','neptunus'].indexOf(o.name)+1},rotating:{value:false},
        lamp:{value:new T.Vector3()},cloudSeed:{value:new T.Vector3()},resolvedGas:{value:false},
        radiation:{value:new T.Vector4(.3,.25,.3,.4)},span:{value:1},nursery:{value:false},
        medium:{value:null},resolvedMatter:{value:false},bandResponse:{value:new T.Vector3(1,1,1)},
        carved:{value:null},visibility:{value:null},shaped:{value:false},
        formationSeed:{value:0},strain:{value:new T.Matrix3()},flowEpoch:{value:0},
        whiteHole:{value:false},plasmaTime:{value:0},activeRegion:{value:new T.Vector4()},arcade:{value:new T.Vector3()},
        lensing:{value:false},atHorizon:{value:false},backgroundSky:{value:null},
        cores:{value:Array.from({length:6},()=>new T.Vector4(0,0,0,0))},
        warmGas:{value:new T.Vector3()},coolGas:{value:new T.Vector3()},
        axisRatio:{value:0},toBody:{value:new T.Matrix3()},shape:{value:new T.Vector3()},starOpacity:opacity,starOffset:{value:new T.Vector3()},illumination:{value:new T.Vector3()},albedo:{value:new T.Color(o.colour)},tilt:{value:o.angle}});
    const rock=makeLayer(asteroids[0],blend);
    function drawBelt(space){
        rock.visible=false;
        beltPoints.visible=!space.band&&Math.hypot(...relative(bodies[1],space))<9*au;
        if(!beltPoints.visible)return;
        let nearest=null,ratio=0;
        for(const [i,o] of asteroids.entries()){
            const v=relative(o,space),dist=Math.max(o.radius,Math.hypot(...v));
            centres.setXYZ(i,...v);
            const size=o.radius/dist;
            const solar=Math.hypot(...positionAt(o,space).map((x,j)=>x-bodies[1].p[j]))/au;
            strength.setX(i,Math.min(.6,Math.pow(2e5*size/solar,1.1)));
            if(size>ratio){nearest=o;ratio=size;}
        }
        centres.needsUpdate=strength.needsUpdate=true;
        if(!nearest||ratio<.00012)return;
        const u=rock.material.uniforms;
        rock.userData.id=nearest.index;
        u.centre.value.fromArray(relative(nearest,space)).divideScalar(nearest.radius);
        rock.visible=bounds(local.copy(u.centre.value).applyQuaternion(inverse),1.02,u.rect.value);
        rock.renderOrder=90-Math.log(1/ratio*nearest.radius/ly);
        lightObject(nearest,u,space);
    }
    const layers=objects.map(o=>{
        if(o.satellite)return null;
        const mesh=makeLayer(o,blend);
        mesh.userData.id=o.index;
        return mesh;
    });
    const camera=new T.PerspectiveCamera(2*Math.atan(.55)*180/Math.PI,16/9,1,1000);
    const bounds=(v,r,box)=>projectedBounds(v,r,box,camera.zoom);
    const fieldEdge=v=>projectedEdge(v,camera.zoom);
    const angles=new T.Euler(),basis=new T.Matrix4(),rotation=new T.Matrix4();
    const gas=layers.map((m,i)=>diffuse(objects[i].type)?gasProjection(m,camera,format,objects[i].name!=='vintergatan'):null);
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
        // Meter a resolved inner disc separately from the stellar PSF.
        // Its display contrast is a prior, not a measured accretion rate.
        const target=current(space);
        if([8,9,24].includes(target.type)){
            local.fromArray(relative(target,space)).divideScalar(target.radius);
            const distance=Math.max(1,local.length());
            const angle=Math.asin(Math.min(1,7/distance));
            const visible=meterDisc(fieldEdge(local.normalize().applyQuaternion(inverse)),angle);
            skyGain.value=1/(1+visible*220/(distance*distance));
            return;
        }
        const u=halo.material.uniforms,ray=u.beam.value.fromArray(relative(star,space));
        const distance=ray.length(),radii=distance/star.radius;
        if(!distance)return;
        const flux=starlight(star,distance,space);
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
        u.tint.value.fromArray(starColour(star)).lerp(white,.51);
        halo.renderOrder=90-Math.log(distance/ly)+.0001;
        halo.visible=bounds(local,.15,u.rect.value);
    }
    const white=new T.Color(0xffffff);
    function lightObject(o,u,space,children){
        if(diffuse(o.type)){
            // Map the integrated surface brightness onto the display.
            // Reduce their enhancement as the field shrinks. Integrated
            // radiance already includes path length and projected area.
            const far=Math.max(0,u.centre.value.length()-3);
            u.gain.value=skyGain.value/(1+.18*far*far);
            setProfile(o,u,space.spectrum);
            illuminateCloud(o,u,children);
            prepareMedium(o,u,children);
            // Assumed speeds in m/s, separate from the real-time wall clock.
            const speed=u.span.value>1?flowSpeed(o,profiles):0;
            u.flowEpoch.value=u.span.value>1?(space.days??0)*86400*speed/o.radius:0;
        }else if(o.type===1){
            // Radiance per unit area relative to the Sun. Compress this
            // only for display. Metering above still uses the full flux.
            u.albedo.value.fromArray(starColour(o));
            const surface=luminosity(o)*(bodies[1].radius/o.radius)**2;
            u.irradiance.value=T.MathUtils.clamp(surface**.25,.25,4);
            u.plasmaTime.value=space.days==null?u.t.value:space.days;
            const active=!!space.solarStorm&&o.index===1;
            const model=coronaState(o.radius);
            const longitude=o.index===1?0:o.angle||0;
            u.arcade.value.set(Math.cos(longitude),Math.sin(longitude),model.shear);
            const seconds=space.days==null?u.t.value*(active?60:1):space.days*86400;
            const age=T.MathUtils.euclideanModulo(seconds,1.45*o.radius/model.outflow);
            const front=age*model.outflow/o.radius;
            const release=active?T.MathUtils.smoothstep(front,0,.06)*(1-T.MathUtils.smoothstep(front,.32,1.32)):0;
            u.activeRegion.value.set(seconds/model.crossing%(2*Math.PI),front,release,active?1:0);
        }else if(o.type===8||o.type===9||o.type===24){
            u.whiteHole.value=!!space.whiteHole&&o.name==='sgr'&&current(space)===o;
            const rotation=o.angle||o.index*2.399963;
            u.illumination.value.set(.31*Math.sin(rotation),1,.40+.23*Math.cos(rotation));
            u.plasmaTime.value=(space.days==null?u.t.value:space.days*86400)*lightSpeed/o.radius;
        }else if(o.type<6){
            const host=starFor(o);
            const offset=o.offset?u.illumination.value.fromArray(planetOffset(o,space)).negate():
                u.illumination.value.fromArray(positionAt(host,space)).sub(v.fromArray(positionAt(o,space)));
            const incident=starlight(host,offset.length(),space);
            u.irradiance.value=skyGain.value*Math.pow(incident,.38);
            offset.normalize();
            const r=Math.max(1,u.centre.value.length());
            const phase=Math.acos(T.MathUtils.clamp(-u.centre.value.dot(offset)/r,-1,1));
            const lambert=(Math.sin(phase)+(Math.PI-phase)*Math.cos(phase))/Math.PI;
            const frame=bodyFrame(o,space);
            u.rotating.value=!!frame;
            if(frame){
                u.toBody.value.set(...frame.flat());
                offset.applyMatrix3(u.toBody.value);
            }
            if(o.name==='jorden'){
                updateAirGrid(u.airGrid,offset.y,incident,space.storm);
                skyDate(u,space,space.days==null?u.t.value:space.days*86400);
                driftAt(u.weatherDrift.value,space.days==null?u.t.value:space.days*86400);
            }
            if(o.semiaxes){
                u.shape.value.fromArray(o.semiaxes).divideScalar(o.radius);
            }else u.shape.value.setScalar(0);
            // The measured spectrum describes the full disc. Keep local
            // maps as spatial detail and use its Y-weighted geometric
            // albedo for the flux of the unresolved object.
            const disc=discColour(o.name);
            if(disc)u.albedo.value.fromArray(disc.rgb);
            const reflectance=disc?.albedo??(.5*u.albedo.value.g+.15);
            const flux=incident*reflectance*lambert/(r*r);
            u.reflected.value=skyGain.value*Math.min(9,3.21*(flux*(pc/au)**2)**.5375);
        }
    }
    // Switch tracing scales continuously, leaving stellar neighbourhoods
    // free of the distant redshift-overlay glow.
    const webs=[{extent:3.8e10},{extent:5e9},{extent:6e8},{extent:7e7}];
    let region,regionPending=false;
    const regionCentre=new T.Vector3();
    function drawRegion(space,eye){
        regionCentre.fromArray(cloudAxes[2]).multiplyScalar(420)
            .addScaledVector(local.fromArray(eye),-ly/pc).applyMatrix3(eqToWorld);
        const range=regionCentre.length();
        if(region)region.mesh.visible=false;
        if(space.band||range>=1400||!bounds(local.copy(regionCentre).applyQuaternion(inverse),87,screen))return;
        if(regionPending)return;
        if(!region)installRegion(orionVolume());
        const {mesh,u}=region;
        const field=space.spectrum%2?43:54;
        const palette=associateFields(profiles).tiles[field];
        u.field.value=field;
        u.warmGas.value.fromArray(palette.warm);
        u.coolGas.value.fromArray(palette.cool);
        // Replay the single prediction from its stored endpoints. Outside
        // the interval there is no evidence for extrapolating the flow.
        u.flowEpoch.value=1-Math.min(1,Math.max(0,.75+(space.days??0)/(365.25*48000)))**2;
        u.centre.value.copy(regionCentre);u.rect.value.copy(screen);
        u.gain.value=skyGain.value*(1+1.4*T.MathUtils.smoothstep(range,50,128))*
            (1-T.MathUtils.smoothstep(range,520,1400));
        mesh.visible=true;
        mesh.renderOrder=90-Math.log(Math.max(range,30)*pc/ly);
    }
    function installRegion({levels,cloud,stars,centre,emitter,knots}){
        const [density,head,cores]=levels.map(({grid,size})=>{
            const tex=new T.Data3DTexture(grid,...size);
            tex.minFilter=tex.magFilter=T.LinearFilter;tex.needsUpdate=true;
            return {value:tex};
        });
        const lights=Array.from({length:4},(_,i)=>stars[i]?
            new T.Vector4(...stars[i].p,stars[i].L):new T.Vector4(0,0,0,0));
        const width=i=>levels[i].size[0]*levels[i].step;
        const mesh=layer(molecular,{kind:{value:27},centre:{value:new T.Vector3()},
            axes:{value:new T.Matrix3().set(...cloudAxes.flat())},extent:{value:new T.Vector3(...cloudSize)},
            nest:{value:new T.Vector3(...centre)},widths:{value:new T.Vector2(width(1),width(2))},
            lamp:{value:new T.Vector3(...emitter.p)},power:{value:emitter.L},lights:{value:lights},
            warmGas:{value:new T.Vector3()},coolGas:{value:new T.Vector3()},
            uvLevel:{value:knots.reduce((s,k)=>s+(k.bands.uv??0),0)/knots.length},
            resolvedGas:{value:false},flowEpoch:{value:0},density,head,cores});
        const u=mesh.material.uniforms;
        mesh.userData.id=cloud.index;
        gas.push(gasProjection(mesh,camera,format,true));
        region={mesh,u};
        mesh.visible=false;
        return gas[gas.length-1];
    }
    let flowVolume;
    function drawWeb(space,eye,background){
        const mode=webMode(space),epoch=epochOf(space);
        const history=space.band===8;
        const observe=mode===1&&!history;
        drawObservation(space,eye,observe?background:0);
        const r=Math.hypot(...eye);
        const fade=history?1:background*T.MathUtils.smoothstep(r,3e6,8e6);
        const visibility=epoch?1-T.MathUtils.smoothstep(epoch.z??2e4,850,1090):1;
        if(observe||space.band&&!history||fade<.0001||visibility<=0){
            if(flowVolume)flowVolume.mesh.visible=false;
            return;
        }
        if(!flowVolume){
            const m=cosmicField();
            const volume=(a,w,format)=>{
                const tex=new T.Data3DTexture(a,w,w,a.length/(w*w*(format===T.RGBAFormat?4:1)));
                tex.format=format;tex.minFilter=tex.magFilter=T.LinearFilter;tex.needsUpdate=true;
                return tex;
            };
            const mesh=layer(cosmicFlow,{kind:{value:26},centre:{value:new T.Vector3()},
                density:{value:volume(m.texture,m.width,T.RGBAFormat)},
                particles:{value:volume(m.motion,m.width/5,T.RedFormat)},visibility:{value:1},
                intensity:{value:1},flowEpoch:{value:1}});
            flowVolume={mesh,u:mesh.material.uniforms,m};
            gas.push(gasProjection(mesh,camera,format,true));
        }
        const {mesh,u,m}=flowVolume;
        const a=epoch?.a??1;
        if(flowVolume.a!==a||m.at.last!==a){
            m.at(a);u.particles.value.needsUpdate=true;flowVolume.a=a;
        }
        u.field.value=mode;
        u.flowEpoch.value=epoch?.growth??1;
        u.visibility.value=visibility;
        u.intensity.value=2.3*fade*visibility;
        u.gain.value=skyGain.value;
        u.centre.value.fromArray(relative(bodies[1],space)).divideScalar(fieldRadius*ly);
        mesh.visible=bounds(local.copy(u.centre.value).applyQuaternion(inverse),1,u.rect.value);
        mesh.renderOrder=90-Math.log(Math.max(fieldRadius,r));
    }
    function drawObservation(space,eye,background){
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
                    density:{value:tex},intensity:{value:0},frequency:{value:4.8*8**i*extent/3.8e10}});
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
    let disc;
    function drawDisc(space,star){
        if(disc)disc.mesh.visible=false;
        if(!star.young)return;
        local.fromArray(relative(star,space)).divideScalar(au);
        const distance=local.length();
        const sizeAU=star.name==='hh30'?210/55:1;
        if(distance>6000||!bounds(local.applyQuaternion(inverse),60*sizeAU,screen))return;
        if(!disc){
            const mesh=layer(circumstellar,{kind:{value:28},centre:{value:new T.Vector3()},
                phase:{value:0},rootL:{value:1},t:{value:0},sizeAU:{value:1},taurus:{value:false},
                jetPhase:{value:0},windPhase:{value:0}});
            disc={mesh,u:mesh.material.uniforms};
            gas.push(gasProjection(mesh,camera,format,true));
        }
        const {mesh,u}=disc;
        mesh.visible=true;mesh.userData.id='dust:'+star.index;
        mesh.renderOrder=90-Math.log(Math.max(distance,60)*au/ly)-.01;
        u.centre.value.fromArray(relative(star,space)).divideScalar(au);
        u.rect.value.copy(screen);
        u.phase.value=star.angle;u.rootL.value=Math.sqrt(luminosity(star));
        u.toField.value.set(...observationFrame(star).flat());
        const seconds=space.days==null?commonUniforms.t.value:space.days*86400;
        u.t.value=dustOrbit(star,seconds/86400);
        u.taurus.value=star.name==='hh30';u.sizeAU.value=sizeAU;
        u.jetPhase.value=seconds*150000/au;u.windPhase.value=seconds*9300/au;
        u.gain.value=skyGain.value*(1-T.MathUtils.smoothstep(distance,1200,6000));
    }
    const clouds=[],solids=[],screen=new T.Vector4();
    const eqToWorld=new T.Matrix3().set(...equator.flat());
    const candidates=[];
    let activeFields=[];
    function drawCatalog(space){
        for(const entry of [...clouds,...solids])entry.mesh.visible=false;
        const fields=localFields(space);
        activeFields=fields;
        const eye=surveyEye(space);
        if(survey)drawRegion(space,eye);
        drawStars(fields,space,commonUniforms.t.value,region);
        if(!survey){drawWeb(space,eye,space.cosmicMap?1:0);return;}
        if(!surveyPoints)surveyPoints=createSurvey();
        surveyPoints.visible=!space.band;
        surveyPoints.material.uniforms.showModel.value=space.model!==false;
        const depth=fields.reduce((near,item)=>item.o.sector||item.o.drTile?near:Math.min(near,item.d),6);
        // Lower the survey overlay as the local sky takes over. The
        // angular light of resolved objects still follows their own range.
        backgroundLight.value=T.MathUtils.smoothstep(depth,3.8,6);
        drawWeb(space,eye,backgroundLight.value);
        if(webMode(space)!==1){
            // A tracer catalogue has a selection function. Projecting it
            // again on top of a selection-corrected field doubles the signal
            // inside its footprint. Keep direct points for nearby flybys.
            backgroundLight.value*=1-T.MathUtils.smoothstep(Math.hypot(...eye),1.e8,7.e8);
            if(webMode(space)>1&&Math.hypot(...eye)>8e6)surveyPoints.visible=false;
        }
        drawDisc(space,starFor(current(space)));
        if(space.band)return;
        markerEye.value.fromArray(eye);
        const target=current(space),root=target.root??target,primary=starFor(target);
        anchorRow.value=root.index<0&&root.index>=-survey.n?-root.index-1:-1;
        if(anchorRow.value>=0)anchorRay.value.fromArray(relative(root,space))
            .divideScalar(ly).applyMatrix3(commonUniforms.toEquator.value);
        const range=markerEye.value.length(),markers=surveyPoints.geometry;
        if(range>1e6&&(!backgroundLight.value||range<6.3e8))markers.userData.localRange(markerEye.value);
        else markers.userData.refine(markerEye.value,range<2000?markers.userData.near:range<1e7?markers.userData.galactic:survey.n,
            range<=1e6?space.labOrder:null);
        const visible=new Map();
        function consider(o){
            // Distinct destinations in one contiguous Gemini field.
            // Orion A already includes the OMC-2 nest in one ray integral.
            if(o?.name==='OMC-2')return;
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
            const size=[8,9,24].includes(o.type)?16:[15,16].includes(o.type)?6:o.type===1?2.5:virtualGas(o)?2.45:
                gasSpan(o.type,profiles.get(o.name)?.[0]);
            const centre=new T.Vector3(...relative(o,space)).divideScalar(o.radius);
            const d=centre.length();
            // A cluster already has a light for every member. Give
            // nearby members their own volumes as they become resolved.
            if(o.member&&d>28)return;
            // A cluster without measured nebulosity emits via its members.
            if((o.type===12||o.type===13)&&!virtualGas(o)&&!profiles.has(o.name)&&!space.splats)return;
            if(o.type===14&&!profiles.has(o.name)&&!fields.some(f=>f.o.index===o.index)&&!space.splats)return;
            // Modelled stellar associations retain their individual
            // particles. Only the young fields receive a diffuse medium.
            if(o.address&&o.type===13&&!o.birthCloud&&!space.splats)return;
            if(d>size*1000||!bounds(local.copy(centre).applyQuaternion(inverse),size,screen))return;
            const priority=(o.index===space.anchor?10:0)+Math.min(1,size/Math.max(.001,d))*(profiles.has(o.name)?2:1);
            visible.set(o.index,{o,centre,d,rect:screen.clone(),priority});
        }
        consider(target);consider(target.host);consider(space.course);consider(space.guide);
        for(const {o,field} of fields){
            if(o.root)consider(o);
            for(const g of field.galaxies)consider(g);
        }
        for(const candidate of [target,space.course,space.guide]){
            const parent=candidate?.root??candidate;
            if(parent?.dr1){consider(parent);consider(modelHost(parent));}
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
            if(!bounds(local,survey.hosts[i]||f[k+3]/ly*gasSpan(survey.words[k+5]&255),screen))return;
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
            lightObject(o,u,space,isGas?fields.find(f=>f.o.index===o.index)?.field:null);
            if(isGas&&(!o.address||space.splats))splats.show(o,survey.profile,u,mesh,space.splats);
        }
    }
    function update(view,t,nearCamera,solarVector,life){
        const {frame}=view;
        const zoom=nearCamera?.zoom??view.photo?.zoom??1;
        if(camera.zoom!==zoom){
            camera.zoom=zoom;
            camera.updateProjectionMatrix();
        }
        // On Earth the player stays at the contact point. Shift only the
        // rendering origin to the chase camera, never the navigation state.
        if(view.actor?.ride==='car'&&!nearCamera){
            const a=view.actor,s=view.space,d=a.distance*(1.43+.002*Math.abs(a.velocity));
            const pitch=view.pitch-.215,back=d*Math.cos(pitch),rise=-d*Math.sin(pitch)-.48;
            const delta=s.delta.map((v,i)=>v+rise*frame[1][i]+back*(Math.cos(view.yaw)*frame[2][i]-Math.sin(view.yaw)*frame[0][i]));
            view={...view,pitch,space:{...s,delta}};
        }
        const epoch=epochOf(view.space);
        const space=epoch&&!view.space.band?{...view.space,band:8}:view.space;
        if(space.band===8){
            const T=epoch.T??0;
            const glow=1-Math.exp(-Math.pow(T/3500,2));
            const continuum=blackbodyColour(T);
            const shell=epoch.z==null?0:Math.exp(-((epoch.z-1089)**2)/16000);
            commonUniforms.thermalEra.value.set(...continuum.map(v=>.31*v*glow),shell);
        }
        if(space.band===7)maps[7]??=chart(lensChart(),512);
        anchor=space.anchor;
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
        const motion=drift(space);
        const eye=relative(bodies[1],space).map((x,i)=>(motion[i]-x)/pc);
        // All stellar populations use the same photosphere, halo and
        // exposure pass. The local origin carries the last metres.
        const primary=starFor(current(space));
        expose(primary,space);
        splats.begin();
        drawCatalog(space);
        drawBelt(space);
        commonUniforms.survey.value=maps[space.band]??maps[1];
        const mode=space.gaiaMode,weights=space.gaiaWeights;
        gaiaView.value=space.band?0:mode==='observed'?1:!weights?0:mode==='model'?2:mode==='error'?3:0;
        if(gaiaView.value&&(!gaiaTexture||gaiaView.value!==1&&!gaiaFit?.every((v,i)=>v===weights[i]))){
            gaiaTexture=gaiaChart(weights,gaiaTexture);
            gaiaFit=weights&&Array.from(weights);
        }
        skyMap.value=gaiaView.value?gaiaTexture:commonUniforms.survey.value;
        if(space.band>=4&&space.band<=6&&!survey)commonUniforms.band.value=0;
        points.visible=!space.band&&Math.hypot(...eye)<1e5;
        years.value=(space.days??0)/365.25;
        starEye.value.fromArray(relative(bodies[1],space)).divideScalar(-pc);
        let homeInView=false;
        resolved.value=primary.point??-1;
        blend.value=0;
        for(const [i,base] of objects.entries()){
            const o=base.type===1?primary:base;
            let m=layers[i];
            if(space.band||(nearCamera&&i===0)){if(m)m.visible=false;continue;}
            const relativeCentre=relative(o,space);
            const d=Math.hypot(...relativeCentre);
            if(o.satellite&&d/o.radius>=1.5e5){if(m)m.visible=false;continue;}
            if(!m){
                m=layers[i]=makeLayer(o,blend);
                m.userData.id=o.index;
            }
            const u=gas[i]?.u??m.material.uniforms;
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
            const radius=o.type>=8?16:o.type===1?2.5:planet?Math.max((u.rings.value?2.62:1)*(o.semiaxes?Math.max(...o.semiaxes)/o.radius:1),.006*d/o.radius):
                gasSpan(o.type,profiles.get(o.name)?.[0]);
            m.visible=(o.type===1?blend.value>0:d/o.radius<(o.satellite?1.5e5:planet?2e6:o.type>=8?9000:2500))&&bounds(local,radius,u.rect.value);
            if(!m.visible)continue;
            lightObject(o,u,space,diffuse(o.type)?activeFields.find(f=>f.o.index===o.index)?.field:null);
            if(!m.userData.requested&&(o.name==='jorden'||o.name==='månen')&&d<o.radius*140){
                m.userData.requested=true;
                loadGlobe(o.name,u,refresh);
            }
            m.renderOrder=90-Math.log(Math.max(d,o.radius)/ly);
            if(diffuse(o.type))splats.show(o,survey?.profile,u,m,space.splats);
        }
        const here=current(space);
        const disc=rock.visible&&rock.userData.id===here.index?rock:
            layers.find(m=>m?.userData.id===here.index)??solids.find(e=>e.mesh.userData.id===here.index)?.mesh;
        const ground=surface.update(space,t,disc?.material.uniforms,life);
        if(ground&&disc)disc.visible=false;
        lens=disc&&compactBody(here)&&!space.band&&(space.captured||
            disc.visible&&Math.hypot(...space.delta)<100*here.radius)?disc:null;
        atHorizon=!!space.captured;
        return homeInView;
    }
    let focus=null,owner=null,anchor,buildCloud;
    function prepareCloud(renderer,id,u){
        buildCloud??=formationCache(strata,plane,camera);
        buildCloud(renderer,id,u);
    }
    function resize(width,height){
        if(skyLight.width!==width||skyLight.height!==height){
            skyLight.setSize(width,height);
            owner?.invalidate();focus?.native.dispose();focus?.moving?.dispose();focus=owner=null;
        }
    }
    function render(renderer,drawPilot=null){
        const {width,height}=renderer.domElement??format;
        resize(width,height);
        if(surface.inspecting){
            renderer.setRenderTarget(skyLight);
            try{surface.render(renderer,camera);}finally{renderer.setRenderTarget(null);}
            return;
        }
        optics.pointScale.value=Math.max(1,height/720);
        splats.resize(width,height);
        let best=.024,primary=null;
        for(const field of gas){
            const weight=field?.priority(anchor)??0;
            if(weight>best){best=weight;primary=field;}
        }
        if(owner!==primary){
            // A hidden volume may still refer to the former owner's texture.
            if(owner)owner.invalidate();
            owner=primary;
        }
        if(primary&&!focus){
            const options={type:format.type,depthBuffer:false};
            focus={native:new T.WebGLRenderTarget(width,height,options),
                moving:height>720?new T.WebGLRenderTarget(720,405,options):null};
        }
        for(const field of gas)if(field&&field.project(renderer,field===primary?focus:null,prepareCloud))refresh();
        if(lens&&renderer.isWebGLRenderer){
            // Resolve the entire background first, excluding the compact
            // object. Its deflected rays read a separate colour attachment.
            backdrop??=new T.WebGLRenderTarget(width,height,{type:format.type,depthBuffer:false});
            backdrop.setSize(width,height);
            const u=lens.material.uniforms,rect=u.rect.value.clone(),visible=lens.visible;
            try{
                lens.visible=false;
                renderer.setRenderTarget(backdrop);renderer.render(scene,camera);
                lens.visible=true;
                u.backgroundSky.value=backdrop.texture;
                u.lensing.value=true;u.atHorizon.value=atHorizon;
                u.rect.value.set(0,0,1,1);
                renderer.setRenderTarget(skyLight);renderer.render(lens,camera);
            }finally{
                lens.visible=visible;u.backgroundSky.value=null;u.lensing.value=u.atHorizon.value=false;
                u.rect.value.copy(rect);
            }
        }else{
            if(backdrop){backdrop.dispose();backdrop=null;}
            renderer.setRenderTarget(skyLight);renderer.render(scene,camera);
        }
        surface.render(renderer,camera);
        if(!atHorizon)drawPilot?.(renderer);
        renderer.setRenderTarget(null);
    }
    function prepare(renderer){
        // Queue the common material variants alongside the coast programs,
        // before any motion can cross the top of the atmosphere.
        renderer.compile(scene,camera);
        renderer.compile(gas.find(Boolean).column,camera);
        // Turning towards the Sun can reveal Orion for the first time.
        // Prepare its independent ray integration shader and density
        // hierarchy during flight, outside the first visible frame.
        if(!region&&!regionPending&&typeof XMLHttpRequest!=='undefined'){
            regionPending=true;
            loadSurvey().then(data=>data?warmOrion():null).then(env=>{
                regionPending=false;
                if(!env)return;
                const projection=installRegion(env);
                renderer.compile(projection.column,camera);
                for(const key of ['density','head','cores'])renderer.initTexture(region.u[key].value);
                refresh();
            });
        }
    }
    return {scene,camera,prepare,update,render,resize,texture:skyLight.texture,
        reduction:()=>surveyPoints?.visible?surveyPoints.geometry.userData.reduction():0};
}
