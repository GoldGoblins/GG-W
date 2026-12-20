import * as T from '../../knowledge-cell/vendor/three.module.js';
import {thermalFrame,infraredPair,irWidth,irHeight} from './RelationCloudThermalSky.js';
import {opticalPair,selectWeather,referenceHour} from './RelationCloudForecastAtlas.js';

// Two adjacent forecast times in a single sampler. Keeping the UV wrap
// on longitude only avoids the field on one pole bleeding into the other.
function texture(data,w=1,h=1){
    const map=new T.DataArrayTexture(data,w,h,8);
    map.wrapS=T.RepeatWrapping;
    map.wrapT=T.ClampToEdgeWrapping;
    map.minFilter=T.LinearMipmapLinearFilter;
    map.magFilter=T.LinearFilter;
    map.generateMipmaps=true;
    map.needsUpdate=true;
    return map;
}

// The orbit and ground views share one infrared pair. Visible and
// missing samples remain separate when linearly filtered or mipmapped.
function orbitalIR(refresh){
    let ready=null,wanted=null,pending=false;
    const coordinates={value:new T.Vector2()},map={value:null};
    function project(){
        const p=wanted,r=ready;
        if(!p||!r||p.hour<r.a||p.hour>r.a+3){
            coordinates.value.set(0,0);return;
        }
        coordinates.value.set((p.hour-r.a)/3,p.weight);
    }
    async function prepare(){
        if(pending)return;
        pending=true;
        try{
            while(wanted&&wanted.a!==ready?.a){
                const p=wanted;
                const [l,r]=await Promise.all([thermalFrame(p.left),thermalFrame(p.right)]);
                if(wanted?.a!==p.a)continue;
                const data=new Uint8Array(4*l.length);
                for(let i=0,k=0;i<l.length;i++,k+=4){
                    data[k]=l[i];data[k+1]=r[i];
                    data[k+2]=l[i]?255:0;data[k+3]=r[i]?255:0;
                }
                const tex=new T.DataTexture(data,irWidth,irHeight);
                tex.wrapS=T.RepeatWrapping;
                tex.wrapT=T.ClampToEdgeWrapping;
                tex.minFilter=T.LinearMipmapLinearFilter;tex.magFilter=T.LinearFilter;
                tex.generateMipmaps=true;tex.needsUpdate=true;
                map.value?.dispose();map.value=tex;ready=p;
                project();refresh();
            }
        }catch(e){console.warn('GridSat-B1 · kunde inte läsa mätningen',e.message);}
        finally{pending=false;}
    }
    function date(hour){
        wanted=infraredPair(hour);project();
        if(wanted&&wanted.a!==ready?.a&&typeof XMLHttpRequest!=='undefined')void prepare();
    }
    return {map,coordinates,date};
}

export function weatherGlobe(refresh=()=>{}){
    const grid={value:texture(new Uint8Array(32))},series={value:new T.Vector4()};
    const uniforms={weatherGrid:grid,weatherSeries:series};
    let installed=null,loading,chosen=null,age=0;
    function project(){
        const p=chosen,q=installed;
        const t=p&&q?(p.hour-q.a)/(q.b-q.a):0;
        // Hold only a shared endpoint during asynchronous loading. When
        // a seek jumps to another run a stale texture is never valid.
        const match=p&&q&&(p.key===q.key||p.l===q.r||p.r===q.l);
        const mode=match?(q.analysis?2:q.handover?3:1):0;
        series.value.set(match?Math.min(1,Math.max(0,t)):0,match?3600*(q.b-q.a):0,mode,age);
    }
    async function prepare(){
        while(chosen&&chosen.key!==installed?.key){
            const p=chosen;
            try{
                const {width,height,data}=await opticalPair(p);
                if(chosen?.key!==p.key)continue;
                grid.value.dispose();
                grid.value=texture(data,width,height);
                installed=p;
                project();refresh();
            }catch(error){
                if(chosen?.key!==p.key)continue;
                console.warn('Väderfältet gick inte att läsa',error.message);
                break;
            }
        }
        loading=null;
    }
    function date(hour=referenceHour,drift=0,reference=false,source='auto'){
        const p=chosen=selectWeather(hour,reference,source);
        age=drift;
        project();
        if(!p||typeof XMLHttpRequest==='undefined'||p.key===installed?.key)return;
        // A fast timeline gesture can cross many years between two
        // decompressions. At most one pair and the last request survive.
        return loading??=prepare();
    }
    return {uniforms,date,infrared:orbitalIR(refresh)};
}

// A forecast grid describes AREA fractions, not the fraction of a
// fully opaque grey surface at every sample. Reconstruct in 3D below
// the grid scale. Average *transmittance* at unresolved footprints.
export const weatherMedium=`
    uniform highp sampler2DArray weatherGrid;
    // time fraction, seconds, source (0 pending, 1 forecast, 2 analysis, 3 mixed), drift
    uniform vec4 weatherSeries;
    struct WeatherColumn{
        vec4 cover;
        vec4 water;
        vec4 lower;
        vec4 upper;
    };
    vec3 geoPole(){
        #ifdef ISLAND
        return vec3(.868243,0.,-.496139);
        #else
        return vec3(0.,1.,0.);
        #endif
    }
    vec2 meridian(vec3 n){
        #ifdef ISLAND
        // The authored archipelago borrows an equatorial Pacific climate.
        // This is a fixed rotation, independent of the camera or zoom.
        return vec2(dot(n,vec3(.496139,0.,.868243)),n.y);
        #else
        return vec2(n.z,-n.x);
        #endif
    }
    vec3 geoEast(vec3 n){
        vec3 east=cross(geoPole(),n);
        return east*inversesqrt(max(1.e-10,dot(east,east)));
    }
    vec2 weatherCoord(vec3 n){
        vec2 l=meridian(n);
        vec2 size=vec2(textureSize(weatherGrid,0).xy);
        float lon=dot(l,l)<1.e-16?0.:atan(l.x,l.y)*.15915494309;
        #ifdef ISLAND
        lon-=155./360.;
        #endif
        float lat=asin(clamp(dot(n,geoPole()),-1.,1.));
        return vec2(lon+.5/size.x,.5-lat*.31830988618*(1.-1./size.y));
    }
    vec4 readPressure(vec2 uv,float level,float lod){
        vec4 a=textureLod(weatherGrid,vec3(uv,level),lod);
        vec4 b=textureLod(weatherGrid,vec3(uv,4.+level),lod);
        // Unpack nonlinear fields on each side before time interpolation.
        // Leave the spatial hardware filtering in the encoded domain.
        if(level==1.){
            a*=255.;b*=255.;
            a=vec4(a.x*a.x*.0001,100.*(exp2(a.y/31.)-1.),a.z*a.z/3.24,
                   weatherSeries.z>1.5?168.+a.w/1.4:199.+a.w/1.8);
            b=vec4(b.x*b.x*.0001,100.*(exp2(b.y/31.)-1.),b.z*b.z/3.24,
                   abs(weatherSeries.z-2.)<.5?168.+b.w/1.4:199.+b.w/1.8);
        }
        return mix(a,b,weatherSeries.x);
    }
    WeatherColumn regionalWeather(vec3 n,float footprint){
        vec2 uv=weatherCoord(n);
        float lod=max(0.,log2(max(.001,footprint*float(textureSize(weatherGrid,0).x)/40030000.)));
        vec4 lower=(readPressure(uv,2.,lod)*255.-128.)*vec4(1./3.,1./3.,.5,.5);
        vec4 upper=(readPressure(uv,3.,lod)*255.-128.)*vec4(.8,.8,1.,1.);
        vec4 water=readPressure(uv,1.,lod);
        return WeatherColumn(readPressure(uv,0.,lod),water,lower,upper);
    }
    // Cloud optical depth = 3 * condensate path / (2 * density * effective
    // radius). Radius 12 micrometres for droplets, 35 for ice. Grid path is
    // per grid area, so divide by cloud fraction only within cloudy air.
    float columnTau(WeatherColumn w){
        float cover=max(.0039,w.cover.a);
        float ice=w.cover.b/max(.0039,dot(w.cover.rgb,vec3(1.)));
        return min(100.,w.water.x*mix(125.,46.75,ice)/cover);
    }
    float filteredTau(float fraction,float tau){
        return -log(max(1.e-5,1.-fraction*(1.-exp(-tau))));
    }
    float regionalTransmission(WeatherColumn w,float mu){
        return 1.-w.cover.a*(1.-exp(-columnTau(w)/max(.10,mu)));
    }
    // Smooth unit-area beta functions. Their integrals over vertical
    // distance equal one. No flat plane inserted at a cloud boundary.
    vec3 verticalWeather(WeatherColumn w,float h){
        float warm=smoothstep(247.,304.,w.water.w);
        float ceilM=mix(clamp(w.water.z,45.,2010.),310.+1030.*warm,
                        smoothstep(2500.,5300.,w.water.z));
        float thickness=900.+1250.*smoothstep(.012,.35,w.water.x);
        vec3 extent=vec3(thickness,3730.,4030.);
        vec3 base=vec3(ceilM,1510.+1440.*warm,4620.+3840.*warm);
        vec3 q=clamp((h-base)/extent,0.,1.);
        return 6.*q*(1.-q)/extent;
    }
    vec2 levelWind(WeatherColumn w,float h){
        vec2 wind=mix(w.lower.xy,w.lower.zw,smoothstep(10.,1500.,h));
        wind=mix(wind,w.upper.xy,smoothstep(1500.,5500.,h));
        return mix(wind,w.upper.zw,smoothstep(5500.,9200.,h));
    }
    float weatherNoise(vec3 metres,float h,vec2 wind,float footprint){
        vec3 n=normalize(metres),east=geoEast(n);
        vec3 push=wind.x*east+wind.y*cross(n,east);
        // Keep the eddy frame continuous across UTC midnight. Clip at
        // the adjacent forecasts rather than wrapping a distance modulus.
        vec3 q=metres-push*weatherSeries.w;
        #ifdef ISLAND
        if(coastWeather.x>0.){
            float local=1.-smoothstep(26000.,89000.,length(metres-vec3(0.,globeR,0.)));
            local*=1.-smoothstep(1500.,5500.,h);
            q=mix(q,metres-vec3(windTrack.x,0.,windTrack.y),local);
        }
        #endif
        const mat3 turn=mat3(.8,.36,-.48, -.6,.48,-.64, 0.,.8,.6);
        float lod=log2(max(.001,footprint*64.));
        // Use different, non-axis-aligned frames on the planet. When a
        // long sightline follows a coordinate axis it must not traverse
        // the same volume cell every few kilometres. Deform the frame
        // with the weather at the next larger length scale.
        const mat3 bankFrame=mat3(.36,.8,-.48, -.92,.24,-.31, -.132,.55,.83);
        vec3 weather=textureLod(strata,bankFrame*q*.0000032,max(0.,lod-18.25)).xyz-.5;
        vec3 swell=textureLod(strata,turn*q*.0000213+.41*weather,max(0.,lod-15.519)).rgb-.5;
        vec3 broadQ=bankFrame*(turn*q);
        float broad=textureLod(strata,broadQ*.000063+.25*swell,max(0.,lod-13.95)).y-.5;
        vec3 bank=textureLod(strata,bankFrame*q*.000173+.22*swell,max(0.,lod-12.5)).rgb-.5;
        float roll=textureLod(strata,turn*broadQ*.000519+.25*bank,max(0.,lod-10.91)).r-.5;
        return (.67*swell.x+.42*broad+.49*bank.y+.25*roll);
    }
    float synopticBeta(vec3 metres,WeatherColumn w,float h,float footprint){
        vec3 layers=w.cover.rgb;
        float sum=dot(layers,vec3(1.));
        if(w.cover.a<.0005||w.water.x<.000001||sum<.0005)return 0.;
        float remote=smoothstep(710.,7300.,footprint);
        // A 1/4 degree ceiling is an area statistic. Resolve subgrid
        // variations of the lifting condensation level below this scale.
        float dz=0.;
        if(remote<1.){
            vec3 q=mat3(.36,.8,-.48, -.92,.24,-.31, -.132,.55,.83)*metres;
            vec2 roll=textureLod(strata,q*.000038,max(0.,log2(max(.001,footprint*.00243)))).rg-.5;
            dz=(1.-remote)*min(550.,.58*w.water.z)*(1.12*roll.x+.54*roll.y);
        }
        vec3 profile=verticalWeather(w,h-dz);
        if(dot(layers,profile)<1.e-10)return 0.;
        float tau=columnTau(w);
        float bulk=dot(profile,layers/sum)*filteredTau(w.cover.a,tau);
        if(remote>=1.)return bulk;
        float eddy=weatherNoise(metres,h,levelWind(w,h),footprint);
        // Approximate normal CDF for the filtered eddy density. Use
        // a common quantile for layers that overlap vertically.
        float quantile=.5-.5*tanh(5.82*eddy);
        float blur=.083+.21*remote;
        vec3 fill=smoothstep(vec3(quantile-blur),vec3(quantile+blur),layers);
        fill*=smoothstep(vec3(0.),vec3(.09),layers);
        float area=max(.001,dot(min(layers,vec3(w.cover.a)),vec3(1.)));
        float resolved=tau*w.cover.a*dot(fill,profile)/area;
        return mix(resolved,bulk,remote);
    }
`;
