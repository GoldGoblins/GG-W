import * as T from '../../knowledge-cell/vendor/three.module.js';
import {discColour,shelfSpectrum,sampleMaterial} from './RelationCloudRadiometry.js';
import {weatherGlobe,weatherMedium} from './RelationCloudWeatherGlobe.js';
import {readWindow,zeroHour,windowWeight,weatherAt} from './RelationCloudWeatherBoundary.js';
import {weatherPixels} from './RelationCloudHistory.js';
import {climate,meteorTrack} from './RelationCloudClimate.js';
import {wavePatch} from './RelationCloudHydrosphere.js';
import {wave,water,cloudColumn} from './RelationCloudMatter.js';
import {phaseSeed,modes,spectrumShader} from './RelationCloudSeaSpectrum.js';
import {plasmaData,plasmaShader} from './RelationCloudPlasma.js';
import {waterWindow,hydroRevision} from './RelationCloudHydroAtlas.js';
import {stellarTemperature,current,groundSite,earthSea,stellarLayer,geoFrame,bodyFrame,positionAt,planetOffset,starFor,starlight,groundRadius,surfaceRadius} from './RelationCloudCosmos.js';
import {terrain,envelope} from './RelationCloudSurface.js';
import {channelShader,strike} from './RelationCloudFields.js';
import {surfaceEdit} from './RelationCloudSediment.js';
import {stoneView} from './RelationCloudStoneView.js';
import {scaleMode} from './RelationCloudScale.js';
import {sampleView} from './RelationCloudSampleView.js';
import {cityView} from './RelationCloudCityView.js';

// Both the orbit camera and the surface camera sample this volume in
// body-fixed metres. The coarse cells integrate the same extinction.
export const earthVapour=`
    uniform float airGrid[91];
    uniform vec3 weatherDrift;
    uniform sampler2D synoptic;
    uniform vec4 cloudOverride;
    uniform vec4 stationWind,stationLayers,stationLocation;
    ${weatherMedium}
    uniform float airTime;
    float layerAt(int j,float height){
        float h=clamp(height/400.,0.,12.);
        int i=min(11,int(h));
        return mix(airGrid[13*j+i],airGrid[13*j+i+1],h-float(i));
    }
    float regionalDrop(vec3 metres,float h){
        float row=clamp(3.+3.*normalize(metres).y,0.,6.);
        int j=min(5,int(row));
        return mix(layerAt(j,h),layerAt(j+1,h),row-float(j));
    }
    uniform vec2 thermalTime;
    WeatherColumn earthField(vec3 n,float footprint){
        WeatherColumn w=regionalWeather(n,footprint);
        if(thermalTime.y<=0.)return w;
        float lat=asin(clamp(n.y,-1.,1.))*57.295779513;
        // Image rows go north to south. Pixel centres are displaced
        // by half of the 0.07 degree source increment in latitude.
        float y=(69.965-lat)/140.;
        float fade=smoothstep(0.,.006,min(y,1.-y));
        if(fade==0.)return w;
        vec2 st=vec2(.5+atan(n.z,-n.x)*.15915494309,y);
        vec4 tb=textureLod(synoptic,st,max(0.,log2(max(.001,footprint/15600.))));
        if(min(tb.z,tb.w)<.5)return w;
        float t=139.+255.*mix(tb.x/tb.z,tb.y/tb.w,thermalTime.x);
        float d=(w.water.w-t)*.05;
        // Same contrast regression as ThermalSky.correctedCover.
        float z=.36698+dot(w.cover,vec4(.91591,-.0961,-.1417,.12064))+
            .22294*log(1.+100.*w.water.x)-1.19129*clamp((w.water.w-280.)*.04,-1.,1.)+
            .92885*clamp(d,-1.,1.)-.08609*clamp(d-1.,0.,1.)+.24134*clamp(.5*d-1.,0.,1.);
        float old=w.cover.a;
        float c=mix(old,1./(1.+exp(-z)),.5*fade*thermalTime.y);
        // Keep the relative overlap of low, middle and high layers.
        // Changes of fractional area do not create condensate.
        w.cover=vec4(clamp(w.cover.rgb*c/max(.0039,old),0.,1.),c);
        return w;
    }
    float earthCloud(vec3 metres,float h,float extinction,float footprint){
        vec3 n=normalize(metres);
        float local=cloudOverride.y*(1.-smoothstep(.0,1.,length(n-stationLocation.xyz)*stationLocation.w));
        float stationBeta=0.;
        if(weatherSeries.z>.5||local>0.){
            WeatherColumn w=WeatherColumn(vec4(0.),vec4(0.),vec4(0.),vec4(0.));
            if(weatherSeries.z>.5)w=earthField(n,footprint);
            if(local>0.){
                float c=cloudOverride.x;
                vec3 layers=mix(c*vec3(.85,.25,.19),stationLayers.xyz,step(vec3(0.),stationLayers.xyz));
                if(dot(layers,vec3(1.))<.001)layers=vec3(c,0.,0.);
                float f=weatherSeries.z>.5?local:1.;
                w.cover=mix(w.cover,vec4(layers,c),f);
                w.water=mix(w.water,vec4(cloudOverride.w,cloudOverride.z,stationWind.z,stationWind.w),f);
                w.lower=mix(w.lower,stationWind.xyxy,f);
                if(weatherSeries.z<.5)w.upper=w.lower;
            }
            stationBeta=synopticBeta(metres,w,h,footprint);
        }
        // The climatology only gives one fractional area and mean rain.
        // Use the lifted parcel profile for liquid, separating in-cloud
        // extinction from unresolved transmission through clear areas.
        float climateBeta=0.;
        if(weatherSeries.z<.5&&extinction>0.&&h<4800.&&local<1.){
            vec2 st=vec2(atan(n.z,-n.x)/6.28318530718+1./96.,.5-asin(clamp(n.y,-1.,1.))/3.14159265*.984375);
            vec4 obs=textureLod(synoptic,st,0.);
            float remote=smoothstep(710.,7300.,footprint);
            float cover=obs.r;
            float cell=extinction*(.011+.014*obs.g)*(1.-smoothstep(2200.,4700.,h));
            float resolved=0.;
            if(remote<1.){
                vec2 wind=(obs.ba*255.-128.)*.125;
                float eddy=weatherNoise(metres,h,wind,footprint);
                float q=.5-.5*tanh(5.82*eddy);
                float blur=.083+.21*remote;
                float fraction=smoothstep(q-blur,q+blur,cover)*smoothstep(0.,.09,cover);
                resolved=cell*fraction;
            }
            float layer=2400.;
            climateBeta=mix(resolved,filteredTau(cover,layer*cell)/layer,remote);
        }
        return mix(climateBeta,stationBeta,weatherSeries.z>.5?1.:local);
    }
`;
let synoptic;
const globes=new WeakMap();
export function skyWeather(globe=weatherGlobe()){
    globes.set(globe.uniforms.weatherSeries,globe);
    if(!synoptic){
        const tex=new T.DataTexture(new Uint8Array(48*24*4),48,24);
        tex.wrapS=T.RepeatWrapping;
        tex.magFilter=tex.minFilter=T.LinearFilter;
        synoptic={tex,tick:null};
    }
    return {...globe.uniforms,thermalTime:globe.infrared.coordinates,synoptic:{value:synoptic.tex},airTime:{value:0},cloudOverride:{value:new T.Vector4()},
        stationWind:{value:new T.Vector4()},stationLayers:{value:new T.Vector4()},stationLocation:{value:new T.Vector4()}};
}
export function skyDate(u,space,time,air=null){
    const hour=zeroHour+(space.days??0)*24;
    const window=weatherAt(space,hour);
    const cutoff=space.physics?.projection?.from;
    const blocked=cutoff!=null&&space.days>=cutoff;
    const locked=!!window?.forecast||blocked;
    const tick=Math.floor((space.days??0)*4);
    if(synoptic.tick!==tick||synoptic.locked!==locked){
        weatherPixels(tick/4,synoptic.tex.image.data,locked);
        synoptic.tex.needsUpdate=true;synoptic.tick=tick;synoptic.locked=locked;
    }
    const weather=window&&!window.monthly?readWindow(window,hour):null;
    const age=window&&weather?3600*(hour-window.focus):13751*Math.sin(time/13751);
    // Forecast-only timelines must not sample a GFS analysis issued
    // later than the selected run.
    const model=window?.forecast&&!window.source.startsWith('gfs');
    const globe=globes.get(u.weatherSeries);
    globe?.date(blocked||model?NaN:hour,age,false,window?.source??'auto');
    // Climatology and GridSat are mutually exclusive in the shader. Use
    // the same sampler so the planet still fits a 16-sampler WebGL GPU.
    globe?.infrared.date(locked||window&&window.source!=='auto'?NaN:hour);
    u.synoptic.value=u.weatherSeries.value.z>.5&&u.thermalTime.value.y>0?
        globe.infrared.map.value:synoptic.tex;
    const mask=u.cloudOverride.value;
    mask.set(0,0,0,0);
    const anchor=(lon,lat,radius)=>{
        const x=lon*Math.PI/180,y=lat*Math.PI/180;
        u.stationLocation.value.set(-Math.cos(x)*Math.cos(y),Math.sin(y),Math.sin(x)*Math.cos(y),6371/radius);
    };
    if(space.storm||weather?.cover!=null||air?.history?.station||air?.history?.prediction){
        const storm=space.storm;
        const change=storm&&space.physics?.storms?.findLast(e=>e.t<=time);
        const here=weather?window:groundSite(space);
        const site=change||here;
        anchor(site.lon,site.lat,change?18:weather?window.radius:95);
        const c=storm?Number(storm.water>0):weather?.cover??air?.cloudFraction??0;
        const power=weather&&!storm?windowWeight(window,hour):1;
        const path=weather?.path>0?weather.path:c*(.065+.09*Math.min(1,(weather?.rain??0)/24));
        mask.set(c,power,weather?.visibility??60000,storm?.water??path);
        const base=weather?.ceiling??weather?.base??Math.max(80,2400*(1-(weather?.humidity??air?.humidity??.6)));
        u.stationWind.value.set(weather?.east??air?.wind??0,weather?.north??air?.cross??0,base,storm?.T??weather?.air??air?.temperature??280);
        u.stationLayers.value.set(weather?.low??-1,weather?.mid??-1,weather?.high??-1,0);
    }
    // A smooth bounded backtrace avoids a displacement jump at midnight.
    u.airTime.value=13751*Math.sin(time/13751);
}
export function updateAirGrid(grid,decl,flux,storm){
    const key=[decl,flux].join('/');
    if(grid.key!==key){
        for(let j=0;j<=6;j++){
            const air=climate('jorden',j/3-1,decl,flux,0);
            const column=cloudColumn(air);
            for(let i=0;i<13;i++)grid.value[j*13+i]=column[2*i].extinction;
        }
        grid.key=key;
    }
}
export const driftAt=(v,t)=>v.set((t*.00041)%1,(t*.000026)%1,(t*.00016)%1);

// The same atmosphere model feeds the renderer and @fysik.
const common=`
    uniform highp sampler3D strata;
    uniform vec3 up,sun,tone,sky,origin,breeze;
    uniform float radius,altitude,clockS,depth,scaleHeight,light,alpha,flash;
    uniform int world;
    float noise3(vec3 p){return textureLod(strata,p,0.).x;}
    vec3 scatter(vec3 d){
        float day=smoothstep(-.17,.23,dot(sun,up));
        float nearSun=max(0.,dot(d,sun));
        vec3 c=mix(sky,vec3(1.,.73,.45),(1.-smoothstep(.0,.32,dot(up,sun)))*.58);
        return (c*(.69+.38*nearSun*nearSun)+vec3(1.,.85,.57)*pow(nearSun,48.)*.44)*day*light;
    }
    uniform vec3 eye;
    uniform mat3 toBody;
    uniform float dropExtinction[25];
    ${earthVapour}
    float skyTop(){
        return weatherSeries.z>.5||cloudOverride.y>0.?13200.:4800.;
    }
    float cloudBetaAt(vec3 p,float h,float footprint){
        vec3 metres=p*scaleHeight;
        float layer=clamp(h/200.,0.,24.);
        int i=min(23,int(layer));
        float local=mix(dropExtinction[i],dropExtinction[i+1],layer-float(i));
        float remote=smoothstep(12000.,48000.,length(metres-eye*scaleHeight));
        return earthCloud(metres,h,mix(local,regionalDrop(metres,h),remote),footprint);
    }
    float cloudBeta(vec3 p,float h){return cloudBetaAt(p,h,0.);
    }
    float cloudSun(vec3 p,float h){
        float mu=dot(sun,up);
        if(mu<=0.)return 0.;
        float ds=max(0.,skyTop()-h)/max(.15,mu)/6.;
        float tau=0.;
        for(int i=0;i<6;i++){
            float s=(float(i)+.5)*ds;
            tau+=ds*cloudBetaAt(p+(toBody*sun)*(s/scaleHeight),h+s*mu,.28*ds);
        }
        return exp(-tau);
    }
`;
const skyShader=common+plasmaShader+channelShader+`
    uniform mat4 projectionMatrix;
    uniform vec4 stroke;
    uniform mat3 stormFrame;
    uniform vec3 stormObserver;
    varying vec2 uv0;
    uniform vec4 meteor;
    uniform vec3 trail;
    void main(){
        vec2 slopes=1./vec2(projectionMatrix[0][0],projectionMatrix[1][1]);
        vec3 d=normalize(vec3(uv0*slopes,-1.)*mat3(viewMatrix));
        float h=dot(d,up);
        // Trace a spherical shell, including rays leaving it through the limb.
        float H=scaleHeight;
        float outer=world>=5?4.5:9.;
        float startR=radius+altitude;
        float impact=startR*h;
        float disc=impact*impact+(outer*H-altitude)*(2.*radius+outer*H+altitude);
        if(disc<=0.)discard;
        float lo=max(0.,-impact-sqrt(disc)),hi=max(0.,sqrt(disc)-impact);
        if(lo>=hi)discard;
        float bottom=impact*impact-altitude*(2.*radius+altitude);
        if(bottom>0.&&impact<0.)hi=min(hi,-impact-sqrt(bottom)+H*2.);
        float span=min(hi-lo,H*100.);
        bool low=world==1&&altitude<H;
        int steps=world==1?(low?150:104):32;
        float trans=1.,day=smoothstep(-.19,.25,dot(sun,up));
        vec3 colour=vec3(0.),haze=scatter(d);
        vec3 axis=toBody*d;
        float bias=fract(52.982*.999*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
        for(int i=0;i<150;i++){
            if(i>=steps)break;
            float a=float(i)/float(steps),b=float(i+1)/float(steps);
            // Integrate over actual segment lengths. Allocate extra
            // samples to the lower air without multiplying its mass.
            if(low){a*=a;b*=b;}
            float stepSize=(b-a)*span;
            float f=world==1?.3+.4*fract(bias+float(i)*.618034):.5;
            float s=lo+mix(a,b,f)*span;
            float sq=s*(s+2.*impact);
            float height=(altitude+sq/(sqrt(max(0.,startR*startR+sq))+startR))/H;
            vec3 p=eye+axis*(s/H);
            vec3 emit=haze;
            float tau=depth*exp(-max(0.,height))*stepSize/H;
            if(world>=5){
                if(world==6){
                    vec4 plasma=plasmaTransfer(p,height,stepSize/H);
                    emit=plasma.rgb*light; tau=plasma.a;
                }else{
                    vec3 flow=p*.25+breeze;
                    float plume=noise3(flow)+.54*noise3(flow*2.7)+.33*noise3(flow*7.);
                    float roof=-.51+1.40*(plume-.9);
                    float rho=exp(clamp((roof-height)*5.,-14.,2.));
                    tau=stepSize/H*rho*2.7;
                    float bands=sin((p.y+plume*2.)*.11);
                    float shade=exp(-2.2*noise3(flow+.57*toBody*sun)*min(1.,rho));
                    emit=tone*(.93+.37*bands)*(.23+.91*shade)*(.07+.93*day)*light*
                        mix(.41,1.92,smoothstep(.55,1.31,plume));
                }
            }else if(world==1&&height>0.&&height*H<skyTop()){
                if(cloudOverride.y>0.){
                    float fall=1.-smoothstep(0.,1.,length(normalize(p)-stationLocation.xyz)*stationLocation.w);
                    float fog=max(0.,2.99573227/max(10.,cloudOverride.z)-depth/H);
                    tau+=stepSize*fog*fall*cloudOverride.y*exp(-height*H/1200.);
                }
                float cloudDepth=cloudBetaAt(p,height*H,max(.289*stepSize,.001*s))*stepSize;
                if(cloudDepth>.00001){
                    float shadow=cloudSun(p,height*H);
                    tau+=cloudDepth;
                    emit=mix(haze,vec3(1.,.96,.9)*(.31+1.23*shadow)*day+
                        vec3(.71,.81,1.)*flash*4.,cloudDepth/tau);
                }
            }
            float opacity=1.-exp(-tau);
            colour+=trans*opacity*emit;trans*=1.-opacity;
            if(trans<.005)break;
        }
        if(world==1&&flash>.001){
            colour+=channelLight(stormObserver,stormFrame*axis,stroke)*(.4+.6*trans);
        }
        if(meteor.w>0.){
            vec3 q=d-meteor.xyz;
            float k=clamp(dot(q,trail)/max(1.e-12,dot(trail,trail)),0.,1.);
            vec3 off=q-k*trail;
            float core=exp(-dot(q,q)*34000.);
            float wake=exp(-dot(off,off)*170000.)*(1.-k);
            colour+=trans*meteor.w*(vec3(.42,.77,1.)*core+vec3(1.,.51,.19)*wake);
        }
        gl_FragColor=vec4(colour,1.-trans)*alpha;
    }`;
const sea=spectrumShader(true)+`
    uniform float inspection;
    varying vec3 mineralTint;
    uniform vec4 ripples[64];
    uniform vec3 localEast,localNorth;
    vec2 tangentPlane(vec3 p){return vec2(dot(p,localEast),dot(p,localNorth));}
    // .x is height relative to the centre, .yz is the horizontal gradient.
    vec3 surfaceRipples(vec2 x){
        vec3 delta=vec3(0.);
        for(int i=0;i<64;i++){
            vec4 r=ripples[i];
            float d=dot(x,r.xy);
            delta+=r.w*vec3(2.*sin(.5*d)*cos(r.z+.5*d),r.xy*cos(r.z+d));
        }
        return delta;
    }
    uniform vec4 seaMotion;
    uniform vec4 phaseState;
    uniform vec3 longU,longV,longWindow;
    uniform sampler2D hydraulicMap;
    vec4 floodAt(vec3 p){
        if(longWindow.z<=0.)return vec4(0.);
        vec2 q=(vec2(dot(p,longU),dot(p,longV))+longWindow.xy)/longWindow.z;
        if(abs(q.x)>=12.||abs(q.y)>=6.)return vec4(0.);
        vec2 xy=q+vec2(11.5,5.5);
        ivec2 ij=ivec2(floor(xy));
        vec2 f=fract(xy);
        vec4 a=texelFetch(hydraulicMap,clamp(ij,ivec2(0),ivec2(23,11)),0);
        vec4 b=texelFetch(hydraulicMap,clamp(ij+ivec2(1,0),ivec2(0),ivec2(23,11)),0);
        vec4 c=texelFetch(hydraulicMap,clamp(ij+ivec2(0,1),ivec2(0),ivec2(23,11)),0);
        vec4 d=texelFetch(hydraulicMap,clamp(ij+ivec2(1),ivec2(0),ivec2(23,11)),0);
        return mix(mix(a,b,f.x),mix(c,d,f.x),f.y)*(1.-smoothstep(.82,1.,max(abs(q.x)/12.,abs(q.y)/6.)));
    }
    uniform vec4 capillary;
    const mat2 shortAxes=mat2(.912,-.410,.982,.189);
    vec2 seaPlane(vec3 p){return p.xz+vec2(.32,.43)*p.y;}
`;
const landShader=common+sea+`
    varying vec3 localPos,geo,smoothNormal,restPos;
    uniform vec3 waterDensity,iceRadiance;
    uniform sampler2D seaLight;
    uniform vec3 chipOrigin;
    uniform float grainSize;
    // Nearest mineral cell in body coordinates. The origin is split on
    // the CPU, keeping even the fine regolith stable as the lens narrows.
    vec4 chip(vec3 p){
        vec3 base=floor(p),f=fract(p);
        vec3 offset=vec3(0.);
        float closest=5.,tint=0.;
        for(int i=0;i<8;i++){
            vec3 j=vec3(i&1,(i>>1)&1,(i>>2)&1);
            vec3 q=mod(base+j,128.);
            vec3 rand=fract(sin(vec3(dot(q,vec3(12.9,68.3,25.1)),dot(q,vec3(45.3,22.1,81.7)),
                dot(q,vec3(7.7,91.1,39.2))))*9237.);
            vec3 r=f-j-.62*(rand-.5);
            float d=dot(r,r);
            if(d<closest){closest=d;offset=r;tint=rand.x;}
        }
        return vec4(offset,tint);
    }
    uniform bool mapped;
    uniform sampler2D globe;
    void main(){
        vec3 ray=inspection>0.?-up:normalize(localPos);
        vec3 n=normalize(smoothNormal);
        if(dot(n,up)<0.)n=-n;
        vec3 p=toBody*(localPos+up*(2.*inspection))+origin;
        float range=length(localPos);
        float fine=(noise3(p*.014)-.5)*exp(-range*.00032)
                 +.56*(noise3(p*.153)-.5)*exp(-range*.003)
                 +.31*(noise3(p*1.3)-.5)*exp(-range*.025);
        vec3 c=tone;
        if(mapped){
            vec2 uv=geo.xy;
            vec3 plate=texture2D(globe,uv).rgb;
            c=plate*plate;
        }
        float direct=1.;
        if(world==1){
            direct=cloudSun(eye+(toBody*(localPos+up*(2.*inspection)))/scaleHeight,max(0.,geo.z));
            if(geo.z<=0.){
                float footprint=max(length(dFdx(localPos)),length(dFdy(localPos)));
                vec2 patchXZ=seaPlane(toBody*restPos);
                vec4 seaState=swellSpectrum(patchXZ,clockS,footprint);
                vec2 slope=seaState.yz*seaMotion.x;
                vec4 flood=floodAt(toBody*restPos);
                // Two wind ripples. Suppress wavelengths smaller than a
                // pixel before adding their slopes to the large swell.
                vec2 phase=(patchXZ*shortAxes)*vec2(180.,310.)+capillary.xy;
                vec2 filtered=capillary.zw*(1.-smoothstep(vec2(.6),vec2(3.),footprint*vec2(180.,310.)));
                slope+=shortAxes*(cos(phase)*filtered);
                if(inspection>0.){
                    // Signed slope display. Keep both axes visible at night.
                    vec2 central=swellSpectrum(vec2(0.),clockS,footprint).yz*seaMotion.x;
                    vec2 variation=slope-central-shortAxes*(cos(capillary.xy)*filtered);
                    vec2 detail=surfaceRipples(tangentPlane(restPos)).yz;
                    vec2 tilt=tanh(variation*min(2300.,52./inspection)+detail*seaMotion.w+flood.yz*9.);
                    if(phaseState.z>.01){
                        vec3 frost=vec3(.42,.64,.78)*(.92+fine*.45);
                        gl_FragColor=vec4(frost,1.);return;
                    }
                    gl_FragColor=vec4(vec3(.015,.13,.21)+vec3(.09,.24,.21)*(1.+tilt.y)
                        +vec3(.16,.095,.074)*(1.+tilt.x),1.);
                    return;
                }
                vec3 gradient=vec3(slope.x,dot(slope,vec2(.32,.43)),slope.y)*toBody;
                gradient+=(longU*flood.y+longV*flood.z)*toBody;
                vec2 flow=-clockS*phaseState.xy;
                vec3 wave=vec3(noise3(p*.068+flow.xyy),noise3(p*.096-flow.yxx),noise3(p*.123+flow.yxy))-.5;
                n=normalize(normalize(up+localPos/radius)-gradient+wave*.18*exp(-footprint*.15)*(1.-phaseState.z));
                vec3 transmitted=refract(ray,n,1./seaMotion.z);
                // Piecewise mass columns along refracted light paths.
                // Below the reference section (200 m) the bed is dark.
                vec3 layers=clamp(-geo.z-vec3(0.,12.,60.),vec3(0.),vec3(12.,48.,140.));
                vec3 incident=refract(-sun,n,1./seaMotion.z);
                float path=dot(waterDensity,layers)*(1./max(.1,-dot(up,transmitted))+
                    1./max(.1,-dot(up,incident)));
                float bin=sqrt(clamp(path/800.,0.,1.))*256.;
                c=texture2D(seaLight,vec2((bin+.5)/257.,.5)).rgb;
                vec3 skyRay=reflect(ray,n);
                float ci=clamp(-dot(ray,n),0.,1.),eta=max(1.0001,seaMotion.z);
                float ct=sqrt(max(0.,1.-(1.-ci*ci)/(eta*eta)));
                vec2 amp=vec2(ci-eta*ct,ct-eta*ci)/vec2(ci+eta*ct,ct+eta*ci);
                float fresnel=.5*dot(amp,amp);
                c=mix(c,scatter(skyRay),fresnel);
                c+=direct*vec3(3.2,2.7,1.9)*pow(max(0.,dot(skyRay,sun)),310.);
                c=mix(c,vec3(.88),smoothstep(.085,.163,seaState.w)*smoothstep(.08,.14,length(slope)));
                c=mix(c,vec3(.22,.14,.08),min(.68,max(0.,flood.w*4.)));
                vec3 frost=iceRadiance*mix(.48,1.,noise3(p*.32));
                c=mix(c,frost,smoothstep(.0,.8,phaseState.z));
                c=mix(c,vec3(.63,.75,.80),phaseState.w*(.52+.45*noise3(p*.13+clockS*.34)));
            }else{
                vec3 land=mix(vec3(.084,.128,.045),vec3(.43,.34,.21),smoothstep(100.,2300.,geo.z));
                land=mix(land,vec3(.88,.9,.93),smoothstep(3300.,4900.,geo.z));
                c=mix(land,c,mapped?.35:0.);
            }
        }
        if(world!=1||geo.z>0.){
            float nearGround=1.-smoothstep(2.,85.,range);
            c=mix(c,mineralTint*mineralTint,inspection>0.?1.:.54*nearGround);
            if(inspection>0.&&inspection<grainSize*450.){
                vec3 rel=toBody*(localPos+up*(2.*inspection))/grainSize;
                vec4 grain=chip(rel+chipOrigin);
                float blend=1.-smoothstep(.2,.8,max(length(dFdx(rel)),length(dFdy(rel))));
                n=normalize(n+blend*.82*(grain.xyz*toBody));
                c*=mix(1.,(.64+.88*grain.w)*(1.12-.45*smoothstep(.15,.55,dot(grain.xyz,grain.xyz))),blend);
            }
        }
        c*=max(.15,1.+fine*1.32);
        float facing=max(0.,dot(n,sun));
        float day=smoothstep(-.075,.075,dot(up,sun));
        vec3 lit=c*(.022+light*(.15*day+1.23*facing*day*(.32+.68*direct)));
        // Grazing inspection light reveals actual mesh normals on the night side.
        if(inspection>0.){
            vec3 lamp=normalize(vec3(.91,.42,.19)*mat3(viewMatrix));
            lit=c*(.31+2.25*max(dot(lamp,n),0.));
        }
        float fog=1.-exp(-depth*min(range/scaleHeight,32.)*exp(-.55*altitude/scaleHeight));
        gl_FragColor=vec4(mix(lit,scatter(ray),inspection>0.?0.:fog),1.)*alpha;
    }`;

// A bounded polar mesh. Vertex positions stay in metres relative to the
// eye until the last conversion to Float32. Horizon curvature is geometric.
const rings=100,sectors=144,count=(rings+1)*sectors;
const sin=Array.from({length:sectors},(_,i)=>Math.sin(i*Math.PI*2/sectors));
const cos=Array.from({length:sectors},(_,i)=>Math.cos(i*Math.PI*2/sectors));
function patch(u){
    const geometry=new T.BufferGeometry(),indices=[];
    const position=new T.BufferAttribute(new Float32Array(count*3),3);
    const geo=new T.BufferAttribute(new Float32Array(count*3),3);
    const mineral=new T.BufferAttribute(new Uint8Array(count*3),3,true),flat=[];
    for(let i=0;i<rings*sectors;i++){
        const j=(i+1)%sectors===0?i+1-sectors:i+1;
        indices.push(i,j,i+sectors,j,j+sectors,i+sectors);
        if(j>i)flat.push(i,j,i+sectors,j,j+sectors,i+sectors);
    }
    const discIndex=new T.Uint16BufferAttribute(indices,1),gridIndex=new T.Uint16BufferAttribute(flat,1);
    geometry.setAttribute('pigment',mineral);
    geometry.setIndex(discIndex);geometry.setAttribute('position',position);geometry.setAttribute('coords',geo);
    const mesh=new T.Mesh(geometry,new T.ShaderMaterial({uniforms:u,transparent:true,premultipliedAlpha:true,
        side:T.DoubleSide,forceSinglePass:true,vertexShader:sea+`
        attribute vec3 coords,pigment;
        uniform mat3 toBody;
        uniform vec3 up;
        uniform int world;
        uniform float clockS;
        varying vec3 localPos,geo,smoothNormal,restPos;
        void main(){
            smoothNormal=normal;mineralTint=pigment;
            localPos=position;geo=coords;
            restPos=position+up*(2.*inspection);
            if(world==1&&coords.z<0.){
                vec2 xy=seaPlane(toBody*restPos);
                float spacing=inspection>0.?inspection/100.:length(position)*.03;
                vec4 waves=swellSpectrum(xy,clockS,spacing);
                float rise=seaMotion.y+seaMotion.x*waves.x;
                if(inspection>0.){
                    // Follow the centre of the moving sea. Use its tangent
                    // for tiny spans so metre-scale heights do not cancel.
                    vec4 mid=swellSpectrum(vec2(0.),clockS,spacing);
                    rise=seaMotion.x*mix(dot(mid.yz,xy),waves.x-mid.x,smoothstep(.002,.01,inspection));
                    vec2 k=vec2(180.,310.),d=.5*k*(xy*shortAxes);
                    vec2 amp=capillary.zw/k*(1.-smoothstep(vec2(.6),vec2(3.),spacing*k));
                    rise+=dot(amp,2.*sin(d)*cos(capillary.xy+d))+surfaceRipples(tangentPlane(restPos)).x;
                }
                vec4 front=floodAt(toBody*restPos);
                rise*=smoothstep(0.,6.,-coords.z);
                rise+=front.x;
                if(inspection>0.)rise-=floodAt(vec3(0.)).x;
                localPos+=up*rise;
            }
            gl_Position=projectionMatrix*viewMatrix*vec4(localPos,1.);
        }`,fragmentShader:landShader}));
    mesh.frustumCulled=false;
    const a=new T.Vector3(),b=new T.Vector3(),q=new T.Vector3(),v=new T.Vector3(),info={};
    function rebuild(o,space,up,axes,h,localAtlas){
        const width=u.inspection.value;
        const R=o.radius,r=width?groundRadius(o,space.delta,space):Math.hypot(...space.delta),sample=terrain(o,space,localAtlas);
        const far=Math.min(1.47,Math.acos(Math.min(1,R/(R+Math.max(0,h))))+.24);
        const near=Math.max(.15,h*.03),span=Math.log1p(far*R/near);
        const shape=o.semiaxes,soil=space.soil?.body===o.name?space.soil:null;
        a.set(0,1,0);if(Math.abs(up.y)>.97)a.set(0,0,1);
        a.cross(up).normalize();b.crossVectors(up,a);
        geometry.setIndex(width?gridIndex:discIndex);
        for(let i=0,k=0;i<=rings;i++){
            const arc=near*Math.expm1(i*span/rings);
            const spacing=width?width/(sectors-2):Math.max(arc*2*Math.PI/sectors,(arc+near)*span/rings);
            const cosine=Math.cos(arc/R),sine=Math.sin(arc/R);
            for(let j=0;j<sectors;j++,k++){
                // Orthographic inspection uses a uniform metric lattice.
                // Keep both the centre and the edges equally well sampled.
                const dx=width?(j-72)*spacing/R:sine*cos[j],dy=width?(i-50)*spacing/R:sine*sin[j];
                const c=width?Math.sqrt(1-dx*dx-dy*dy):cosine;
                q.copy(up).multiplyScalar(c).addScaledVector(a,dx).addScaledVector(b,dy);
                v.copy(q).applyMatrix3(axes);
                const base=shape?1/Math.hypot(v.x/shape[0],v.y/shape[1],v.z/shape[2]):R;
                const d=base+sample(v.x,v.y,v.z,info,spacing)+(soil?surfaceEdit(soil,v.x,v.y,v.z):0);
                // Subtract radii in double precision before the GPU sees
                // the offset. Retain the tangential displacement separately.
                const rise=d-r-2*width+d*(c-1);
                q.copy(a).multiplyScalar(dx*d).addScaledVector(b,dy*d).addScaledVector(up,rise);
                const colour=info.material?.rgb??o.colour;
                mineral.array[3*k]=colour>>16;mineral.array[3*k+1]=colour>>8;mineral.array[3*k+2]=colour;
                position.setXYZ(k,q.x,q.y,q.z);
                geo.setXYZ(k,info.u,info.v,info.base);
            }
        }
        geometry.computeVertexNormals();
        mineral.needsUpdate=geo.needsUpdate=position.needsUpdate=true;
    }
    return {mesh,rebuild};
}

export function surfaceView(strata,plane,refresh,planckMap,globe=weatherGlobe(refresh)){
    const shelf=new T.DataTexture(Uint16Array.from(shelfSpectrum(),v=>T.DataUtils.toHalfFloat(v)),257,1,T.RGBAFormat,T.HalfFloatType);
    shelf.magFilter=shelf.minFilter=T.LinearFilter;shelf.needsUpdate=true;
    const iceLight=sampleMaterial('is','sol',2).linear;
    const vec=()=>({value:new T.Vector3()});
    const map=new T.DataTexture(new Float32Array(24*12*4),24,12,T.RGBAFormat,T.FloatType);
    map.minFilter=map.magFilter=T.NearestFilter;map.needsUpdate=true;
    const u={strata,planckMap,thermalRef:{value:5772},seaLight:{value:shelf},iceRadiance:{value:new T.Vector3(...iceLight)},
        phaseState:{value:new T.Vector4()},hydraulicMap:{value:map},longU:vec(),longV:vec(),longWindow:vec(),
        trail:vec(),meteor:{value:new T.Vector4()},thermal:{value:null},patchScale:{value:0},cycle:{value:0},
        ...skyWeather(globe),airGrid:{value:new Float32Array(91)},weatherDrift:vec(),
        dropExtinction:{value:new Float32Array(25)},waterDensity:vec(),
        chipOrigin:vec(),grainSize:{value:1},localEast:vec(),localNorth:vec(),ripples:{value:Array.from({length:64},()=>new T.Vector4())},
        inspection:{value:0},seaMotion:{value:new T.Vector4()},capillary:{value:new T.Vector4()},
        seaPhase:{value:Array.from({length:3},()=>new T.Vector4())},up:vec(),sun:vec(),eye:vec(),origin:vec(),breeze:vec(),
        sky:{value:new T.Color()},tone:{value:new T.Color()},toBody:{value:new T.Matrix3()},
        globe:{value:null},mapped:{value:false},radius:{value:1},altitude:{value:0},light:{value:1},
        stroke:{value:new T.Vector4()},stormFrame:{value:new T.Matrix3()},stormObserver:vec(),
        flash:{value:0},clockS:{value:0},scaleHeight:{value:1},depth:{value:0},world:{value:0},alpha:{value:1}};
    const shell=new T.Mesh(plane,new T.ShaderMaterial({transparent:true,depthTest:false,depthWrite:false,
        uniforms:u,premultipliedAlpha:true,fragmentShader:skyShader,vertexShader:`
        varying vec2 uv0;
        void main(){uv0=position.xy;gl_Position=vec4(position.xy,0.,1.);}`}));
    shell.frustumCulled=false;
    const camera=new T.PerspectiveCamera(2*Math.atan(.55)*180/Math.PI,16/9,.05,1e8);
    const terrainScene=new T.Scene(),v=new T.Vector3();
    let plasmaPending=false,hydroTile='';
    function installPlasma({data,n,depth,frames}){
        const map=new T.Data3DTexture(data,n,n,depth*frames);
        map.format=T.RGBAFormat;map.type=T.UnsignedByteType;
        map.minFilter=map.magFilter=T.LinearFilter;
        map.wrapS=map.wrapT=map.wrapR=T.RepeatWrapping;
        map.needsUpdate=true;u.thermal.value=map;
        refresh();
    }
    const lens=new T.OrthographicCamera();
    let stones,ground,urban,entry,previous='',enabled=false,probe;
    let mode='';
    function update(space,t,globe,life){
        const o=current(space),r=Math.hypot(...space.delta);
        enabled=false;
        mode=scaleMode(space);
        u.inspection.value=0;
        if(mode&&mode!=='land'&&mode!=='sea'){
            probe??=sampleView(plane);
            probe.update(mode,space,t);
            enabled=true;
            return true;
        }
        if(o.type===1&&!space.band&&r<100*o.radius&&!plasmaPending){
            plasmaPending=true;
            plasmaData().then(installPlasma);
        }
        if(o.type===1&&!u.thermal.value)return false;
        if(space.band||o.type<1||o.type>5||!r||r>1.55*o.radius)return false;
        const up=u.up.value.fromArray(space.delta).normalize();
        const altitude=r-groundRadius(o,space.delta,space);
        const gas=envelope(o),star=o.type===1,R=surfaceRadius(o,space.delta,space);
        const alpha=1-T.MathUtils.smoothstep(altitude/R,.012,.036);
        if(!alpha)return false;
        enabled=true;
        const axis=bodyFrame(o,space),axes=u.toBody.value;
        if(axis)axes.set(...axis.flat());else axes.identity();
        u.radius.value=R;u.altitude.value=Math.max(.1,altitude);u.alpha.value=alpha;
        const time=space.days==null?t:space.days*86400;
        u.clockS.value=time%100000;
        const storm=o.name==='jorden'?space.storm:null;
        u.flash.value=strike(u.stroke.value,storm,time).z;
        if(storm?.frame){
            u.stormFrame.value.set(...storm.frame.flat());
            u.stormObserver.value.copy(up).applyMatrix3(axes).applyMatrix3(u.stormFrame.value).multiplyScalar(R);
            u.stormObserver.value.y+=altitude-R;
            const falloff=1-T.MathUtils.smoothstep(u.stormObserver.value.length(),5000,15000);
            u.flash.value*=falloff;
            u.stroke.value.z=u.flash.value;
        }
        if(star){
            const layer=stellarLayer(o);
            u.cycle.value=(time%layer.period)/layer.period;
            u.patchScale.value=T.MathUtils.clamp(R/(4e6*layer.lengthScale),2,1800);
        }
        u.world.value=star?6:gas?5:o.name==='jorden'?1:0;
        const disc=!star&&discColour(o.name);
        if(disc)u.tone.value.fromArray(disc.rgb);
        else u.tone.value.setHex(o.colour);
        if(star)u.thermalRef.value=stellarTemperature(o);
        const sun=u.sun.value;
        let flux=1;
        if(star){sun.copy(up);u.light.value=globe?.irradiance.value??1;}
        else{
            if(o.offset)sun.fromArray(planetOffset(o,space)).negate();
            else sun.fromArray(positionAt(starFor(o),space)).sub(v.fromArray(positionAt(o,space)));
            flux=starlight(starFor(o),sun.length(),space);
            u.light.value=T.MathUtils.clamp(flux**.33,.17,2);
            sun.normalize();
        }
        const lat=v.copy(up).applyMatrix3(axes).y,decl=v.copy(sun).applyMatrix3(axes).y;
        const weather=climate(o.name,lat,decl,flux,altitude,sun.dot(up));
        const H=gas?R*.0015:weather?.H??8000,depth=weather?.depth??0;
        u.scaleHeight.value=H;u.sky.value.setHex(weather?.tint??0);u.depth.value=depth;
        u.eye.value.fromArray(space.delta).applyMatrix3(axes).divideScalar(H);
        u.meteor.value.w=0;
        if(space.site==='Meteor'){
            entry??=meteorTrack();
            const j=Math.floor(T.MathUtils.euclideanModulo(time,12)/entry.step);
            const head=entry.path[j];
            if(head){
                const [east,vertical,south]=geoFrame(o,space,174,-12);
                const project=p=>new T.Vector3(...east.map((x,i)=>x*p.x+vertical[i]*(R+p.y)+
                    south[i]*-100000-space.delta[i])).normalize();
                const ray=project(head);
                u.meteor.value.set(ray.x,ray.y,ray.z,Math.min(18,head.power/2e7));
                u.trail.value.copy(project(entry.path[Math.max(0,j-34)])).sub(ray);
            }
        }
        u.origin.value.fromArray(space.delta).applyMatrix3(axes);
        if(o.name==='jorden'&&altitude<16000&&typeof XMLHttpRequest!=='undefined'){
            const q=u.origin.value,lon=Math.atan2(q.z,-q.x)*180/Math.PI;
            const y=Math.atan2(q.y,Math.hypot(q.x,q.z))*180/Math.PI;
            const tile=Math.round(lon*12)+','+Math.round(y*12);
            if(tile!==hydroTile){
                hydroTile=tile;
                waterWindow(lon,y,32).then(ready=>{if(ready&&tile===hydroTile)refresh();},()=>{});
            }
        }
        if(mode){
            const w=space.span;
            u.inspection.value=w;
            u.origin.value.setLength(groundRadius(o,space.delta,space));
            u.eye.value.copy(u.origin.value).divideScalar(H);
            const size=groundSite(space).material.grain;
            u.grainSize.value=size;
            for(const k of ['x','y','z'])u.chipOrigin.value[k]=(u.origin.value[k]/size)%128;
            lens.left=-w/2;lens.right=w/2;lens.top=w*9/32;lens.bottom=-lens.top;
            lens.near=.001*w;lens.far=5*w;
            lens.up.set(0,1,0);if(Math.abs(up.y)>.97)lens.up.set(0,0,1);
            lens.lookAt(-up.x,-up.y,-up.z);
            lens.updateProjectionMatrix();
            u.localEast.value.set(1,0,0).applyQuaternion(lens.quaternion);
            u.localNorth.value.set(0,1,0).applyQuaternion(lens.quaternion);
        }
        let wind=weather?.wind??(star?1800:gas?110:0),side=weather?.cross??0;
        if(o.name==='jorden'){
            const {x,y,z}=u.origin.value;
            updateAirGrid(u.airGrid,decl,flux,storm);
            driftAt(u.weatherDrift.value,time);
            const state=earthSea(space);
            const {velocity,cross,liquid,height,clouds,reach}=state;
            const config=space.physics?.wave;
            u.longWindow.value.set(0,0,0);u.longU.value.set(0,0,0);u.longV.value.set(0,0,0);
            const patch=reach?.moving&&config&&wavePatch(config,time);
            if(patch){
                const a=config.lon*Math.PI/180,b=config.lat*Math.PI/180;
                const e=new T.Vector3(Math.sin(a),0,Math.cos(a));
                const n=new T.Vector3(Math.cos(a)*Math.sin(b),Math.cos(b),-Math.sin(a)*Math.sin(b));
                u.longU.value.copy(e).multiplyScalar(config.east).addScaledVector(n,config.north);
                u.longV.value.copy(n).multiplyScalar(config.east).addScaledVector(e,-config.north);
                const x=u.origin.value.dot(u.longU.value),y=u.origin.value.dot(u.longV.value);
                if(Math.hypot(x,y)<5000&&u.origin.value.y*Math.sin(b)+Math.cos(b)*
                    (-u.origin.value.x*Math.cos(a)+u.origin.value.z*Math.sin(a))>0){
                    u.longWindow.value.set(x,y,patch.dx);
                    const {pixel}=patch,tex=map.image.data;
                    for(let i=0;i<288;i++){
                        const l=i%24>0?i-1:i,r=i%24<23?i+1:i;
                        const d=i>=24?i-24:i,h=i<264?i+24:i;
                        tex[i*4]=pixel[i*4];
                        tex[i*4+1]=(pixel[r*4]-pixel[l*4])/((r-l)*patch.dx);
                        tex[i*4+2]=(pixel[h*4]-pixel[d*4])*24/((h-d)*patch.dx);
                        tex[i*4+3]=pixel[i*4+3];
                    }
                    map.needsUpdate=true;
                }
            }
            skyDate(u,space,time,state.air);
            wind=state.offshore?state.wind:state.air.wind;
            side=state.offshore?state.lateral:state.air.cross;
            for(let i=0;i<clouds.length;i++){
                u.dropExtinction.value[i]=storm?storm.extinction[i]:clouds[i].extinction;
            }
            const speed=Math.hypot(state.wind,state.lateral);
            // Long swell persists in calm water. Wind stress adds a
            // shorter local sea. The shear velocity advects the phase.
            const wet=reach?.moving??1,waterDepth=Math.max(.001,reach?.depth??200);
            const swell=reach&&!reach.ocean?(reach.lake?.12:.025):.66;
            u.seaMotion.value.set(wet*(swell+.59*(1-Math.exp(-speed*speed/9))),height,liquid.index,0);
            u.phaseState.value.set(velocity[0],cross[0],reach?.material.ice??0,reach?.material.vapour??0);
            for(let i=0;i<3;i++){
                const l=state.section[0][i],r=state.section[1][i];
                u.waterDensity.value.setComponent(i,(water(l.T,l.S).density+water(r.T,r.S).density)/2000);
            }
            const a=x+.32*y,b=z+.43*y,cx=velocity[0],cz=cross[0];
            const small=wave(180,waterDepth,liquid,.912*cx-.410*cz),fine=wave(310,waterDepth,liquid,.982*cx+.189*cz);
            const strength=.06*wet*(1-Math.exp(-speed*speed/8));
            u.capillary.value.set(((.912*a-.410*b)*180-small.omega*time)%(2*Math.PI),
                ((.982*a+.189*b)*310-fine.omega*time)%(2*Math.PI),
                strength*Math.exp(-small.decay*2),strength*Math.exp(-fine.decay*2));
            if(mode==='sea'){
                const width=space.span;
                let variance=0;
                // Overlapping log bins. A band has zero weight when it
                // enters or leaves the working set, including on rewind.
                const bin=.26,first=Math.max(0,Math.floor(Math.log(.24/width)/bin));
                for(const [i,r] of u.ripples.value.entries()){
                    const band=first+(i>>2),j=4*band+i%4;
                    const length=.24*Math.exp(-bin*(band+.93*phaseSeed(1400+j)));
                    const k=2*Math.PI/length;
                    const angle=Math.PI*(phaseSeed(3600+band)+.25*((i%4)+.94*phaseSeed(720+j)))+
                        (phaseSeed(1800+j)>.5?Math.PI:0);
                    const fade=T.MathUtils.smoothstep(width/length,1.3,2.4)*
                        (1-T.MathUtils.smoothstep(width/length,15,32));
                    const varianceK=1.380649e-23*(273.15+liquid.T)*bin/
                        (2*Math.PI*(liquid.tension+liquid.density*9.81/(k*k)));
                    const {omega,decay}=wave(k,waterDepth,liquid);
                    const amp=.5*fade*wet*(Math.sqrt(2*varianceK)+strength*Math.sqrt(bin)*Math.exp(-decay*.02)/k);
                    const phase=(phaseSeed(2600+j)*2*Math.PI-time*omega/(1+omega/(2+4*phaseSeed(1600+j))))%(2*Math.PI);
                    r.set(k*Math.cos(angle),k*Math.sin(angle),phase,amp);
                    variance+=amp*amp*k*k;
                }
                u.seaMotion.value.w=1.22/Math.max(1e-10,Math.sqrt(variance));
            }
            for(const [i,m] of modes.entries()){
                const k=Math.hypot(m.kx,m.kz);
                const shear=(m.kx*cx+m.kz*cz)/k;
                const phase=m.kx*a+m.kz*b+m.phase-wave(k,waterDepth,liquid,shear).omega*time;
                u.seaPhase.value[i>>2].setComponent(i%4,phase%(2*Math.PI));
            }
        }
        for(const k of ['x','y','z'])u.origin.value[k]%=10000;
        u.breeze.value.set((time*wind/H)%1,(time*.21*wind/H)%1,(time*(.33*wind+side)/H)%1);
        shell.visible=gas||depth>0;
        if(ground)ground.mesh.visible=!gas;
        if(stones||space.soil){
            stones??=stoneView(terrainScene);
            stones(!gas&&space.soil?.body===o.name?space.soil:null,axes,up,mode?r-altitude+2*space.span:r);
        }
        if(urban)urban.group.visible=false;
        if(!gas){
            if(!ground){ground=patch(u);terrainScene.add(ground.mesh);}
            u.globe.value=globe?.atlasMap.value??null;u.mapped.value=!!u.globe.value;
            const inTown=!mode&&o.name==='jorden'&&altitude<18000;
            if(inTown){
                if(!urban){urban=cityView(refresh);terrainScene.add(urban.group);}
                urban.update(o,space,t,sun,up,axes,altitude,life);
            }
            const key=[o.index,hydroRevision(),inTown?urban.revision:-1,u.inspection.value,space.soil?.revision??0,
                space.physics?.water?.map(r=>r.time).join(),...space.delta,...axes.elements].join(',');
            if(previous!==key){ground.rebuild(o,space,up,axes,altitude,inTown?urban.area:null);previous=key;}
        }
        camera.near=Math.max(.05,altitude*.001);
        camera.far=Math.max(10000,R*2);
        camera.updateProjectionMatrix();
        return !gas&&alpha===1;
    }
    function render(renderer,base){
        if(!enabled)return;
        if(mode){
            if(u.inspection.value)renderer.render(terrainScene,lens);
            else probe.render(renderer);
            return;
        }
        if(camera.zoom!==base.zoom){camera.zoom=base.zoom;camera.updateProjectionMatrix();}
        camera.quaternion.copy(base.quaternion);
        const clear=renderer.autoClear;
        renderer.autoClear=false;
        try{
            renderer.clearDepth();
            if(shell.visible)renderer.render(shell,camera);
            if(ground?.mesh.visible)renderer.render(terrainScene,camera);
        }finally{renderer.autoClear=clear;}
    }
    return {update,render,get inspecting(){return enabled&&!!mode;}};
}
