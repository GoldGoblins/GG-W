// Planet-fixed cloud shell and the high-resolution coastal parcel solution.
import {weatherGlobe,weatherMedium} from './RelationCloudWeatherGlobe.js';
import {referenceHour} from './RelationCloudForecastAtlas.js';
import {transport,phaseFunction,advection} from './RelationCloudVolume.js';
import {parcel,saturation} from './RelationCloudMatter.js';
import {radius} from './RelationCloudPlanet.js';
import * as T from '../../knowledge-cell/vendor/three.module.js';

const side=128,levels=24,plane=side*side,span=16384,base=240,depth=3168;
export const cloudLayerBase=base;
const wrap=side-1;
const clamp=x=>Math.min(1,Math.max(0,x));

// Finite-volume spin-up of a condensate tracer. Positive buoyancy lifts
// moist cells, horizontal diffusion entrains their neighbours. A single
// face flux is subtracted and added once. Closed top/bottom, periodic sides.
// This is a reduced cloud model, not an observed meteorological forecast.
export function liftCondensate(shape,steps=6){
    const shift=new Float32Array(shape.length);
    const dt=6,dy=depth/levels,dx=span/side;
    const mixing=dt*36/(dx*dx);
    for(let n=0;n<steps;n++){
        shift.fill(0);
        for(let y=1;y<levels-1;y++)for(let z=0;z<side;z++){
            const row=y*plane+z*side,across=y*plane+((z+1)&wrap)*side;
            for(let x=0;x<side;x++){
                const k=row+x,u=row+((x+1)&wrap),v=across+x;
                const m=shape[k];
                const a=mixing*(m-shape[u]),b=mixing*(m-shape[v]);
                shift[u]+=a;shift[v]+=b;shift[k]-=a+b;
                if(m<=0||y===levels-2)continue;
                // Buoyant parcel with an assumed virtual temperature
                // excess up to 2 K and a mixing length of one vertical cell.
                const buoyancy=9.81*(2/285)*m*(1-y/(levels-1));
                const rise=dt*Math.sqrt(2*dy*buoyancy)/dy;
                const flux=m*Math.min(.42,rise)*Math.max(0,1-shape[k+plane]);
                shift[k]-=flux;shift[k+plane]+=flux;
            }
        }
        for(let k=plane;k<shape.length-plane;k++)shape[k]+=shift[k];
    }
}

// The boundary conditions belong to the weather system, never the camera.
// Thermal plumes transport moisture. The noise sets their mixing fraction,
// not opacity or a silhouette. Precompute the parcel solution per level.
export const fairAir={T:293,low:1009,high:1016,rh:69};
const rainAir={T:293,low:997,high:1016,rh:87};
export function cloudVolume(air=fairAir){
    const data=new Uint8Array(plane*levels*4);
    const shape=new Float32Array(plane*levels);
    const {T:temperature,low,high,rh}=air;
    const H=287.05*temperature/9.81;
    const bins=256,lut=new Float32Array(levels*(bins+1));
    for(let i=0;i<=bins;i++){
        const f=i/bins;
        const p=100*(high+(low-high)*f);
        const water=.01*rh*saturation(temperature,p)*Math.min(1.02,.52+.62*f);
        for(let y=1;y<levels-1;y++){
            const h=base+(y+.5)*depth/levels;
            const mixed=water*Math.exp(-h*(.00009+.00032*(1-f))-.0000024*Math.max(0,h-1800-600*f)**2);
            const dry=temperature-h*(9.81/1005-.0025*(1-f));
            const state=parcel(dry,p*Math.exp(-h/H),mixed);
            // Sub-grid entrainment and removal of condensate by fallout.
            lut[y*(bins+1)+i]=1-Math.exp(-state.liquid/.00093);
        }
    }
    const noise=new Float32Array(plane);
    let seed=5011;
    for(let j=0;j<plane;j++)noise[j]=(seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296;
    function flow(x,z,n){
        const u=x*n/side,v=z*n/side;
        const a=Math.floor(u),b=Math.floor(v),dx=u-a,dz=v-b;
        const r=dx*dx*(3-2*dx),s=dz*dz*(3-2*dz);
        const i=(a+n)%n,j=(a+1+n)%n,y=((b+n)%n)*side,w=((b+1+n)%n)*side;
        return (1-s)*((1-r)*noise[y+i]+r*noise[y+j])+s*((1-r)*noise[w+i]+r*noise[w+j]);
    }
    for(let z=0;z<side;z++)for(let x=0;x<side;x++){
        const a=x+6*flow(x,z,7),b=z+8*flow(z+71,x+12,9);
        const buoyancy=.55*flow(a,b,11)+.31*flow(b+33,a,21)+.14*flow(x,z,39);
        for(let y=1;y<levels-1;y++){
            const mix=buoyancy+.18*(flow(a+y*.94,b-y*.48,33)-.5);
            const i=Math.round(bins*clamp(.54+1.43*(mix-.5)));
            shape[y*plane+z*side+x]=lut[y*(bins+1)+i];
        }
    }
    liftCondensate(shape);
    for(let i=0;i<shape.length;i++)data[4*i]=Math.round(255*clamp(shape[i]));
    // Sweep from the top towards the base. Each cell inherits the optical
    // transmittance one layer closer to the sun. Bilinear transport keeps
    // the two light paths continuous through the sides of the volume.
    function illuminate(channel,elevation){
        const step=(depth/levels)/elevation;
        const dx=-.48*step*side/span,dz=-.85*step*side/span;
        const u=Math.floor(dx),v=Math.floor(dz),a=dx-u,b=dz-v;
        const fade=new Float32Array(256);
        for(let j=0;j<256;j++)fade[j]=Math.exp(-.021*step*clamp((j/255-.26)*1.6));
        for(let y=levels-1;y>=0;y--)for(let z=0;z<side;z++){
            const row=(y+1)*plane;
            const m=row+((z+v)&wrap)*side,n=row+((z+v+1)&wrap)*side;
            for(let x=0;x<side;x++){
                const i=4*(y*plane+z*side+x);
                const l=(x+u)&wrap,r=(x+u+1)&wrap;
                const light=y===levels-1?255:
                    (1-b)*((1-a)*data[4*(m+l)+channel]+a*data[4*(m+r)+channel])+
                    b*((1-a)*data[4*(n+l)+channel]+a*data[4*(n+r)+channel]);
                data[i+channel]=Math.round(light*fade[data[i]]);
            }
        }
    }
    illuminate(1,.51);
    illuminate(2,.14);
    // Rain and shadows use the condensate column of this volume.
    for(let i=0;i<plane;i++){
        let water=0;
        for(let y=1;y<levels;y++)water+=shape[i+y*plane];
        data[4*i+3]=Math.round(255*(1-Math.exp(-water*.14)));
    }
    // The alpha plane at ground level is the storm map. Above it, cache a
    // conservative empty-space estimate. A face step is at most the shortest
    // cell edge. Divide Manhattan distance by sqrt(3), then leave a cell
    // margin for interpolation. No jump depends on the turbulent erosion.
    const empty=new Uint8Array(plane*levels);
    for(let i=0;i<empty.length;i++)empty[i]=data[i*4]>10?0:16;
    for(let pass=0;pass<16;pass++){
        for(let y=1;y<levels-1;y++)for(let z=0;z<side;z++){
            const row=y*plane+z*side,a=y*plane+((z-1)&wrap)*side,b=y*plane+((z+1)&wrap)*side;
            for(let x=0;x<side;x++){
                const k=row+x;
                empty[k]=Math.min(empty[k],1+Math.min(empty[k-plane],empty[k+plane],empty[a+x],empty[b+x],
                    empty[row+((x+1)&wrap)],empty[row+((x-1)&wrap)]));
            }
        }
    }
    for(let k=plane;k<empty.length;k++)data[4*k+3]=empty[k]*15;
    const map=new T.Data3DTexture(data,side,side,levels);
    map.wrapS=map.wrapT=T.RepeatWrapping;
    map.wrapR=T.ClampToEdgeWrapping;
    map.magFilter=T.LinearFilter;
    map.minFilter=T.LinearMipmapLinearFilter;
    map.generateMipmaps=true;
    map.onUpdate=()=>{map.image.data=null;};
    map.needsUpdate=true;
    return map;
}

export function weatherVolume(uniforms,refresh=null){
    const globe=weatherGlobe(refresh??undefined);
    Object.assign(uniforms,globe.uniforms);
    const site=uniforms.coastWeather={value:new T.Vector4(-1,0,0,0)};
    const layer=uniforms.coastLayers={value:new T.Vector4()};
    uniforms.cloudPixel={value:.0034};
    let key='';
    uniforms.cloudField={value:null};
    uniforms.airState={value:new T.Vector4()};
    function update(weather,c,t=0){
        const measured=c?.meteo;
        const hour=measured?.hour??referenceHour;
        const localRun=measured?.forecast&&!measured.source.startsWith('gfs');
        if(refresh)globe.date(localRun?NaN:hour,measured?.age??t,!measured,measured?.source??'auto');
        const cover=measured?.cover??(weather==='klart'?0:-1);
        site.value.set(cover,measured?.base??-1,measured?.top??-1,measured?.path??-1);
        layer.value.set(measured?.low??-1,measured?.mid??-1,measured?.high??-1,measured?.rain??0);
        const air=c??(weather==='snö'?{T:268,low:997,high:1016,rh:91}:weather==='regn'?rainAir:fairAir);
        const {T,low,high,rh}=air;
        const p=50*(low+high);
        uniforms.airState.value.set(T,p,.01*rh*saturation(T,p),287.05*T/9.81);
        // The station column replaces the entrainment texture. Keep
        // the cached fair-weather field until local controls resume.
        if(measured)return;
        const signature=[T,low,high,rh].join('/');
        if(signature===key)return;
        key=signature;
        const field=uniforms.cloudField;
        field.value?.dispose();
        field.value=cloudVolume(air);
    }
    update();
    if(refresh)update.ready=globe.date(referenceHour,0,true);
    return update;
}

// The same drifting banks attenuate the sky, terrain, water and mist.
// Coordinates stay in the planet frame, including in the reflected pass.
export const stormAir=`
    uniform vec4 windTrack;
    float deckCover(highp sampler3D field,vec3 point,float timeS){
        vec3 p=point-vec3(windTrack.x,${radius}.,windTrack.y)*vec3(1.8,1.,1.8);
        vec2 st=vec2(dot(p,vec3(.86,.43,-.29)),dot(p,vec3(.14,.55,.88)));
        return textureLod(field,vec3(st/${span}.,0.),0.).a;
    }
    float deckBeam(highp sampler3D field,vec3 point,vec3 sun,float timeS){
        // Intersect sunlight with the middle of the low storm deck.
        float b=dot(point,sun);
        const float deckRadius=${radius+base+512}.;
        float h=deckRadius*deckRadius-dot(point,point);
        if(h<=0.||b<=0.)return 1.;
        vec3 hit=point+sun*(h/(sqrt(b*b+h)+b));
        return exp(-2.95*smoothstep(.357,.60,deckCover(field,hit,timeS)));
    }
`;

export const atmosphere=stormAir+`
    uniform float rainCloud;
    uniform vec4 airState;
    uniform vec4 bolt;
    uniform highp sampler3D cloudField;
    uniform vec4 coastWeather;
    uniform vec4 coastLayers;
    uniform float cloudPixel;
    ${weatherMedium}
    const float cloudBase=${base}.;
    const float cloudDepth=${depth}.;
    vec2 weatherUV(vec2 x){
        return .5+(x-windTrack.xy)/${span}.;
    }
    // This weight is attached to the parcel grid. It cannot expand
    // with eye altitude, repeat over the far hemisphere or follow a pan.
    float localWater(vec3 x){
        float r=length(x-vec3(0.,globeR,0.));
        if(coastWeather.x>=0.)return 1.-smoothstep(26000.,89000.,r);
        return (1.-smoothstep(4400.,7900.,length(x.xz)))*step(0.,x.y);
    }
    void applyCoastWeather(inout WeatherColumn w,float local){
        if(coastWeather.x<0.||local<=0.)return;
        float c=coastWeather.x;
        vec3 layers=mix(c*vec3(.85,.25,.19),coastLayers.xyz,step(vec3(0.),coastLayers.xyz));
        w.cover=mix(w.cover,vec4(layers,c),local);
        float baseM=coastWeather.y>=0.?coastWeather.y:max(70.,125.*(1.-clamp(airState.z/.016,0.,1.))*22.);
        // A zero in a coarse numerical cell cannot override a local
        // positive cloud observation. Estimate missing in-cloud path.
        float path=c<=0.?0.:coastWeather.w>0.?coastWeather.w:c*(.06+.16*rainCloud);
        if(dot(layers,vec3(1.))<.001)layers=vec3(c,0.,0.);
        w.water=mix(w.water,vec4(path,visibilityM,baseM,airState.x),local);
        // East and north in the equatorial tangent plane.
        vec2 wind=vec2(dot(windTrack.zw,vec2(.496139,.868243)),dot(windTrack.zw,vec2(.868243,-.496139)));
        w.lower=mix(w.lower,vec4(wind,wind),local);
    }
    // The projected shadows, view and sunlight all follow the same
    // advected water field. Lengths are metres in the planet frame.
    vec3 parcelUV(vec2 st,float h){
        vec2 shear=(h-.3)*vec2(370.,175.)*(.25+rainCloud);
        return vec3(weatherUV(st-shear),h);
    }
    float shadowColumn(vec3 uvw,vec3 sunPath){
        float column=0.;
        for(int i=0;i<4;i++){
            float h=(float(i)+.5)*.25;
            vec3 cell=uvw+sunPath*(h-uvw.z);
            column+=smoothstep(.20,.87,textureLod(cloudField,cell,0.).r);
        }
        return column*cloudDepth*.25;
    }
    const float waterExtinction=.0092;
    float planetShadow(vec3 point){
        vec3 light=solar();
        float b=dot(point,light);
        float r=globeR+cloudBase+408.;
        if(b<0.||dot(point,point)>=r*r)return 1.;
        vec3 hit=point+light*(sqrt(b*b+r*r-dot(point,point))-b);
        float range=length(hit-(globeR+observer.w)*observer.xyz);
        float local=localWater(hit);
        float regional=1.;
        #ifdef COAST_WATER
        // At the shoreline the local column is sufficient for direct
        // shadows. Keep the global array out of this 16-sampler pass.
        local=1.;
        if(coastWeather.x>=0.){
            WeatherColumn w=WeatherColumn(vec4(0.),vec4(0.),vec4(0.),vec4(0.));
            applyCoastWeather(w,1.);
            regional=.44+.56*regionalTransmission(w,max(.14,dot(light,normalize(hit))));
        }
        #else
        if(weatherSeries.z>.5&&(local<1.||coastWeather.x>=0.)){
            WeatherColumn w=regionalWeather(normalize(hit),range*cloudPixel);
            applyCoastWeather(w,local);
            regional=.44+.56*regionalTransmission(w,max(.14,dot(light,normalize(hit))));
        }
        #endif
        if(local<=0.||coastWeather.x>=0.)return regional;
        vec3 path=vec3(light.xz*cloudDepth/(${span}.*max(.14,dot(light,normalize(hit)))),1.);
        float column=shadowColumn(parcelUV(hit.xz,408./cloudDepth),path);
        float diffuse=.44+.56*exp(-waterExtinction*column);
        if(rainCloud>.001)diffuse*=mix(1.,deckBeam(cloudField,point,light,clockS),rainCloud);
        return mix(regional,diffuse,local);
    }
    float cloudLight(vec3 x){
        // Close-up water already occupies sixteen texture units. The
        // entire coast patch is inside the local station's support.
        // Its solar integral uses the same local column without fetching
        // the two global textures for a zero-weight regional component.
        if(coastWeather.x>=0.){
            WeatherColumn w=WeatherColumn(vec4(0.),vec4(0.),vec4(0.),vec4(0.));
            applyCoastWeather(w,1.);
            return .44+.56*regionalTransmission(w,max(.14,solar().y));
        }
        vec3 l=solar();
        float rise=max(.14,l.y);
        vec2 start=x.xz+l.xz*((cloudBase+p[33]-x.y)/rise);
        float column=shadowColumn(parcelUV(start,0.),vec3(l.xz*cloudDepth/(${span}.*rise),1.));
        float sunlight=.57+.43*exp(-waterExtinction*column/rise);
        if(rainCloud>.001)sunlight*=mix(1.,deckBeam(cloudField,
            x+vec3(0.,globeR-p[33],0.),l,clockS),.89*rainCloud);
        return sunlight;
    }
`;
export const integrateClouds=phaseFunction+transport+advection+`
    // Use the same rolling mixing interface for the eye and the first
    // shadow segment. Coarse optical depth is only used farther away.
    float boundaryWater(vec3 parcel,float ratio,float footprint){
        // Material has 64 texels per repeat. Band-limit each octave to
        // the size of the segment that integrates it, in metres.
        float support=footprint*.013;
        vec3 curl=textureLod(strata,twist3*parcel*.053,volumeLod(.053*support)).xyz-.5;
        vec3 roll=textureLod(strata,parcel.zxy*.213+.27*curl,volumeLod(.213*support)).xyz-.5;
        float fine=1.-smoothstep(15.,54.,footprint);
        float folds=.22-abs(roll.x+.42*roll.z);
        float mixRatio=ratio+.46*curl.x+.18*curl.z+.23*roll.y+.12*roll.z+.27*folds;
        if(fine>0.&&mixRatio>.14&&mixRatio<.8){
            vec2 peel=textureLod(strata,parcel.yzx*.76+roll*.26,volumeLod(.76*support)).gb-.5;
            mixRatio+=fine*(.12*peel.y+.07*(.22-abs(peel.x)));
        }
        return smoothstep(.305,.628,mixRatio);
    }
    // Extinction at geometric distances. Probe the near plume in full
    // detail, then use the two solar sweeps as a far-field estimate
    // only when the live sun is aligned with the baked light paths.
    float sunDepth(vec3 cell,vec3 path,float range,float rho,float nearWater,float alignment){
        float first=min(range,82.),second=min(range-first,183.);
        float farLength=range-first-second;
        vec4 middle=textureLod(cloudField,cell+path*(first+.5*second),0.);
        float local=first*(.25*rho+.75*nearWater)+second*smoothstep(.22,.82,middle.r);
        vec3 start=cell+path*(first+second);
        vec4 tail=textureLod(cloudField,start,0.);
        float sweep=-log(max(.0001,mix(tail.g,tail.b,dusk())));
        vec2 water=vec2(textureLod(cloudField,start+path*(.18*farLength),0.).r,
                        textureLod(cloudField,start+path*(.68*farLength),0.).r);
        float farTau=waterExtinction*farLength*dot(smoothstep(vec2(.26),vec2(.82),water),vec2(.36,.64));
        return waterExtinction*local+mix(farTau,sweep,.73*alignment*smoothstep(0.,260.,farLength));
    }
    // Extinction between a scatter event and the eye. Integrating an
    // exponential density profile along an affine-height chord gives
    // ds * exp(-min(h)/H) * (1-exp(-delta/H))/(delta/H). Retain the
    // curvature term on long, almost tangent paths.
    vec3 airColumn(float eyeH,float h,float ds,float mu){
        // Integrate toward the observer from the scattering point.
        // Cut the integral at 80 km. The impact parameter is retained
        // on a grazing ray even when both endpoints are high.
        float r=globeR+max(0.,h);
        float b=r*mu;
        float z=(80000.-h)*(globeR+80000.+r);
        float root=sqrt(max(0.,z+b*b));
        float span=min(ds,b>=0.?z/(root+b):root-b);
        vec2 H=vec2(8000.,1200.);
        vec2 mass;
        if(ds<14000.){
            vec2 x=max(vec2(.001),abs(eyeH-h)/H);
            mass=exp(-max(0.,min(eyeH,h))/H)*ds*(1.-exp(-x))/x;
        }else{
            mass=vec2(0.);
            const vec4 t=vec4(.0694318442,.3300094782,.6699905218,.9305681558);
            const vec4 weights=vec4(.1739274226,.3260725774,.3260725774,.1739274226);
            for(int i=0;i<4;i++){
                float s=t[i]*span;
                float sq=s*(s+2.*b);
                float y=h+sq/(r+sqrt(r*r+sq));
                mass+=weights[i]*exp(-max(0.,y)/H);
            }
            mass*=span;
        }
        vec3 molecular=vec3(5.802,13.558,33.100)*1.e-6;
        return molecular*mass.x+max(0.,2.99573227/max(10.,visibilityM)-molecular.g)*mass.y;
    }
    // A single front-to-back integral, including both arcs of a grazing
    // ray. Clip only at actual terrain, sea or the top of the atmosphere.
    vec4 cloudRay(vec3 eye,vec3 d,float limitM){
        vec3 origin=eye+chartOrigin-vec3(0.,p[33],0.);
        float radial=length(origin),b=dot(origin,d);
        float eyeH=radial-globeR;
        float top=globeR+12820.;
        float diff=(top-radial)*(top+radial);
        float outside=b*b+diff;
        if(outside<=0.||radial>=top&&b>=0.)return vec4(0.,0.,0.,1.);
        float outer=sqrt(outside);
        float start=radial>top?-diff/(outer-b):0.;
        float end=min(limitM,b>0.?diff/(outer+b):outer-b);
        float sea=eyeH*(radial+globeR);
        if(b<0.&&b*b>sea&&eyeH>=0.)end=min(end,sea/(sqrt(b*b-sea)-b));
        if(eyeH<0.&&b<0.)return vec4(0.,0.,0.,1.);
        // At the shoreline the ray can travel kilometres in clear air
        // before entering even the lowest possible deck.
        float lower=coastWeather.x<0.?min(cloudBase,45.):45.;
        if(eyeH<lower){
            float cap=(lower-eyeH)*(2.*globeR+lower+eyeH);
            float root=sqrt(b*b+cap);
            start=b>0.?cap/(root+b):root-b;
        }
        if(end<=start)return vec4(0.,0.,0.,1.);
        vec3 bank=normalize(origin+d*start);
        vec3 L=solar();
        float cosine=dot(L,d);
        float phaseGain=.41+.28*scatteringPhase(cosine,.57)+.049*scatteringPhase(cosine,.86)
            +.15*scatteringPhase(cosine,-.23);
        vec3 lightPath=vec3(L.xz/${span}.,max(.01,L.y)/cloudDepth);
        float alignment=smoothstep(.97,.999,dot(L,normalize(vec3(-.48,.51-.37*dusk(),-.85))))*smoothstep(.985,1.,bank.y);
        vec3 parcelStep=vec3(L.xz,L.y)*.013;
        float sunlit=smoothstep(-.04,.075,dot(bank,L));
        bool closeView=limitM>1.e8&&eyeH>510.&&eyeH<3650.;
        float cursor=start,transmission=1.,airLength=start;
        vec3 integrated=vec3(0.);
        vec3 shade=mix(vec3(.248,.33,.495),vec3(.219,.244,.382),dusk());
        shade=mix(shade,vec3(.114,.162,.213),rainCloud);
        vec3 white=mix(vec3(1.31,1.31,1.3),vec3(1.64,1.09,.61),dusk());
        vec3 ambient=paintLight(skyScatter(d,eyeH,sunlit));
        float jitter=cell(ivec2(gl_FragCoord.xy));
        float nextField=-1.,distanceToGrid=40030000./float(textureSize(weatherGrid,0).x);
        WeatherColumn forecast=WeatherColumn(vec4(0.),vec4(0.),vec4(0.),vec4(0.));
        float high=smoothstep(944.,4080.,eyeH);
        float closest=clamp(-b,start,end);
        // An upper bound for missing contributions after extinction.
        // On a very long ray through the air a clear gap cannot turn
        // opaque again in front of this point.
        float previousH=clamp(eyeH,lower,12820.);
        float previousLocal=localWater(origin+d*start);
        for(int i=0;i<384;i++){
            if(cursor>=end||transmission<=.004)break;
            float mu=abs(b+cursor)/globeR;
            // Do not align sample planes with either the shell or the
            // screen. Geometric growth is measured from the camera.
            // The concentric air shells have very different chord
            // lengths. An equal division of a 700 km chord skips the
            // nearby volume. Resolve that first, growing step length
            // with both projected footprint and distance. Cap the
            // vertical change to resolve the thinnest cloud deck.
            float nearStep=mix(18.,10.,float(closeView))+.018*cursor;
            float layerStep=mix(32.,86.,smoothstep(3100.,4800.,previousH));
            float stride=mix(layerStep+.024*cursor,nearStep,previousLocal*float(previousH<3610.));
            float dhMax=mix(93.,175.,smoothstep(2200.,4200.,previousH));
            stride=min(stride,dhMax/max(.010,mu));
            // Reserve a final set of samples for the far side of the
            // atmosphere on rays passing entirely above the horizon.
            if(i>=306)stride=max(stride,(end-cursor)/(384.-float(i)));
            float ds=min(end-cursor,stride);
            float within=fract(jitter+.61803399*float(i));
            float range=cursor+ds*(.21+.58*within);
            vec3 x=origin+d*range;
            float h=length(x)-globeR;
            if(eyeH<96000.){
                float sq=sea+range*(2.*b+range);
                h=sq/(length(x)+globeR);
            }
            float height=(h-cloudBase)/cloudDepth;
            float local=localWater(x),weight=coastWeather.x>=0.?0.:local;
            previousH=h;
            previousLocal=weight;
            cursor+=ds;
            airLength+=transmission*ds;
            float footprintM=max(.289*ds,range*cloudPixel*.54);
            float tau=0.,source=0.;
            if(weight>0.&&height>0.&&height<1.){
                vec3 uvw=parcelUV(x.xz,height);
                vec4 field=textureLod(cloudField,uvw,clamp(log2(max(1.,footprintM/104.)),0.,4.));
                if(field.r>.039||rainCloud>.001){
                    // Turbulent entrainment. Sample a solid in metres, so a
                    // horizontal pan and a vertical climb expose the same curls.
                    vec3 metre=uvw*vec3(${span}.,${span}.,cloudDepth);
                    vec3 parcel=advect(metre*.013,clockS*.029,.51);
                    // Standard deviation of a uniform segment is ds/sqrt(12).
                    float humidity=field.r;
                    float density=boundaryWater(parcel,humidity,footprintM);
                    density*=smoothstep(.045,.15,field.r);
                    density*=smoothstep(0.,.065,height)*(1.-smoothstep(.91,1.,height));
                    // The wet lower deck has a ragged underside and denser
                    // cores. Empty space remains between the passing banks.
                    float cover=0.,deck=0.;
                    if(rainCloud>.001){
                        cover=deckCover(cloudField,x,clockS);
                        deck=rainCloud*smoothstep(.04,.77,field.r)*(.55+.45*cover);
                        density=max(density,deck);
                    }
                    if(density>.0002){
                        float pathLength=clamp((1.-height)/max(.00012,lightPath.z),0.,3600.);
                    float ahead=min(49.,.68*pathLength);
                    vec4 upwind=textureLod(cloudField,uvw+lightPath*ahead,0.);
                    float nearWater=boundaryWater(parcel+parcelStep*ahead,upwind.r,max(footprintM,13.))
                        *smoothstep(.045,.15,upwind.r);
                    float sunTau=sunDepth(uvw,lightPath,pathLength,density,max(deck,nearWater),alignment);
                    if(rainCloud>.001){
                        float above=deckCover(cloudField,x+L*min(420.,pathLength*.5),clockS);
                        sunTau+=rainCloud*(1.-smoothstep(.1,.83,height))*3.9*smoothstep(.295,.71,.51*above+.49*cover);
                    }
                    // Direct and diffuse scattering. Later orders have shorter
                    // effective optical paths and progressively less directionality.
                    vec4 overhead=textureLod(cloudField,uvw+vec3(0.,0.,.107),0.);
                    // The illuminated rim, sky fill and occluded pockets all
                    // see the same surface roughness as the direct beam.
                    float overhang=textureLod(cloudField,uvw+vec3(0.,0.,.042),0.).r;
                    float openSky=exp(-1.85*(overhead.r+.6*overhang+.55*nearWater));
                    float shoulder=.47+.53*exp(-2.7*(.34*density+.66*nearWater));
                    float bounce=mix(overhead.g,overhead.b,dusk())*overhead.r;
                    float direct=phaseGain*exp(-sunTau);
                    float fill=(.37+.083*cosine)*exp(-.31*sunTau)+.20*exp(-.102*sunTau)+.057*exp(-.037*sunTau);
                    float sky=.014+.023*height+(.2+.15*height)*openSky+.36*bounce;
                    sky+=.065*(1.-height)*exp(-1.7*overhang);
                    float nearFilament=exp(-.009*range);
                    density*=1.-nearFilament*.64;
                    float light=max(.015,sky*shoulder+sunlit*(.73*direct+(.36+.49*shoulder)*fill))*(1.-.41*rainCloud);
                    if(bolt.z>.001){
                        vec2 offset=(x.xz-bolt.xy)*.0011;
                        light+=bolt.z*1.8*exp(-dot(offset,offset));
                    }
                        float localTau=ds*weight*(waterExtinction*density+.00225*deck);
                        airLength-=transmission*ds*weight*min(1.,density);
                        source+=light*localTau;
                        tau+=localTau;
                    }
                }
            }
            if(weatherSeries.z>.5&&(weight<.99999||h>3000.)){
                if(range>=nextField){
                    forecast=regionalWeather(normalize(x),range*cloudPixel);
                    nextField=range+min(2800.,distanceToGrid*.069);
                }
                WeatherColumn current=forecast;
                applyCoastWeather(current,local);
                // The authored field resolves low clouds. Upper clouds
                // enter continuously where the parcel solution ends.
                float regional=1.-weight*(1.-smoothstep(3000.,3900.,h));
                float beta=synopticBeta(x,current,h,footprintM)*regional;
                if(beta>1.e-9){
                    vec3 vertical=normalize(x);
                    float upwards=max(.065,dot(vertical,L));
                    float ahead=min(3800.,max(90.,(12820.-h)/upwards));
                    float sunTau=0.;
                    for(int j=0;j<3;j++){
                        float a=float(j)/3.,z=(float(j)+1.)/3.;
                        float s=.5*(z*z+a*a)*ahead;
                        sunTau+=(z*z-a*a)*ahead*synopticBeta(x+s*L,current,h+s*upwards,max(footprintM,125.));
                    }
                    float scatter=.27+.43*exp(-sunTau*.21)+.58*phaseGain*exp(-sunTau);
                    source+=beta*ds*scatter;
                    tau+=beta*ds;
                }
            }
            if(tau>0.){
                // Filter optical depth before compositing. A kilometre
                // of cloud is not equivalent to a kilometre of aerosol.
                vec3 lit=shade*shade+(white-shade*shade)*(source/tau);
                vec3 fade=exp(-airColumn(eyeH,h,range,-dot(d,normalize(x))));
                lit=mix(ambient,lit,fade);
                transfer(integrated,transmission,lit*tau,tau);
                if(fade.r<.00015&&cursor>closest)break;
            }
        }
        vec3 radiance=integrated;
        // Crepuscular rays. Integrate both missing skylight and illuminated
        // aerosol along the visible air column. Include the background in
        // shadow extinction, even when the viewing ray misses every droplet.
        if(airLength>35.&&eyeH<3408.&&sunlit>0.&&cosine>.18&&coastWeather.x<0.&&localWater(origin)>.001){
            float reach=min(airLength,6700.);
            float shadow=0.;
            int taps=closeView?18:9;
            for(int j=0;j<18;j++){
                if(j>=taps)break;
                float r=reach*(float(j)+.32+.36*jitter)/float(taps);
                vec3 point=origin+d*r;
                float h=(length(point)-globeR-cloudBase)/cloudDepth;
                if(h>=1.)continue;
                float along=max(0.,-h)/max(.00008,lightPath.z);
                point+=along*L;
                vec3 at=parcelUV(point.xz,max(0.,h));
                vec4 skySample=textureLod(cloudField,at,0.);
                float sweep=mix(skySample.g,skySample.b,dusk());
                float live=textureLod(cloudField,at+lightPath*410.,0.).r;
                float farther=textureLod(cloudField,at+lightPath*1020.,0.).r;
                float lit=exp(-4.2*smoothstep(.19,.85,max(live,farther)));
                float beam=mix(lit,sweep,alignment);
                shadow+=localWater(point)*(1.-beam*beam)*exp(-along*.00029);
            }
            float occlusion=clamp(shadow/float(taps),0.,1.);
            float forward=pow(cosine,7.);
            float optical=reach*.000115*sunlit*smoothstep(.18,.73,cosine)*(.85+.6*rainCloud);
            float shadeTau=optical*occlusion*(.46+1.85*forward);
            float through=exp(-min(1.3,shadeTau));
            transmission*=through;
            radiance*=mix(sqrt(through),through,smoothstep(.02,.8,transmission));
            float shaft=optical*(1.-occlusion)*exp(-shadeTau)*(.038+.53*forward);
            radiance+=white*shaft;
        }
        float day=smoothstep(-.16,.22,dot(bank,solar()));
        float twilight=smoothstep(-.17,.23,dot(observer.xyz,solar()));
        float daylight=mix(1.-.94*night(),.035+.965*day,smoothstep(.003,.22,1.-bank.y));
        daylight=max(daylight,.64*twilight*(1.-high)*(1.-night()));
        // The lower sun angle at the limb illuminates the cloud tops
        // less strongly than overhead sunlight on the day side.
        float diffuse=.57+.43*max(dot(bank,solar()),0.);
        radiance*=mix(1.,diffuse,high);
        return vec4(.5*radiance*daylight*mix(daylight,1.,.19),transmission);
    }
`;

// Project the volume once per eye at a lower sampling rate. The solar
// disc, stars, wisps and horizon stay at full resolution. A still camera
// may reuse a projection for up to 100 ms of cloud drift.
export function cloudViews(uniforms,fragmentShader){
    const material=new T.ShaderMaterial({uniforms,fragmentShader,defines:{ISLAND:1},
        depthTest:false,depthWrite:false,vertexShader:`
            varying vec2 plane;
            void main(){plane=position.xy;gl_Position=vec4(plane,0.,1.);}`});
    const quad=new T.Mesh(new T.PlaneGeometry(2,2),material);
    quad.frustumCulled=false;
    const target=w=>new T.WebGLRenderTarget(w,w*9/16,{depthBuffer:false,type:uniforms.colourType?.value??T.UnsignedByteType});
    const nearBank=target(960),main=target(576),mirror=target(288),rainMain=target(384),rainMirror=target(192);
    const sky={value:main.texture},sea={value:mirror.texture};
    const eye=new T.Vector3(),rotation=new T.Quaternion(),light=new T.Vector2(),frustum=new T.Vector4();
    let atmosphereKey='';
    let stamp=-Infinity,previousRain=-1,previousFlash=0,previousField,hasMirror=false;
    function project(renderer,camera,mirrorVisible=true){
        const t=uniforms.clockS.value,phase=uniforms.phase.value,rain=uniforms.rainCloud?.value??0;
        const flash=uniforms.bolt?.value.z??0;
        const key=[uniforms.visibilityM?.value,uniforms.weatherGrid?.value?.version,
            ...['observer','chartOrigin','solarVector','coastWeather','coastLayers'].flatMap(k=>uniforms[k]?.value?.toArray()??[]),
            uniforms.weatherSeries?.value?.x,uniforms.weatherSeries?.value?.z,uniforms.weatherGrid?.value?.uuid].join('/');
        if(atmosphereKey===key&&previousField===uniforms.cloudField?.value&&Math.abs(flash-previousFlash)<.015&&Math.abs(t-stamp)<.1&&eye.equals(camera.position)&&rotation.equals(camera.quaternion)
            &&(!uniforms.photoFrame||frustum.equals(uniforms.photoFrame.value))
            &&light.equals(phase)&&rain===previousRain&&(!mirrorVisible||hasMirror))return;
        if(uniforms.photoFrame)frustum.copy(uniforms.photoFrame.value);
        atmosphereKey=key;
        previousField=uniforms.cloudField?.value;
        previousFlash=flash;stamp=t;previousRain=rain;hasMirror=mirrorVisible;
        eye.copy(camera.position);rotation.copy(camera.quaternion);light.copy(phase);
        const h=uniforms.observer?.value.w??0;
        const direct=rain>.01?rainMain:h>510&&h<base+depth+630?nearBank:main,reflected=rain>.01?rainMirror:mirror;
        sky.value=direct.texture;sea.value=reflected.texture;
        if(uniforms.cloudPixel)uniforms.cloudPixel.value=2*(uniforms.photoFrame?.value?.y??.55)/direct.height;
        renderer.setRenderTarget(direct);
        renderer.render(quad,camera);
        if(mirrorVisible){
            uniforms.reflected.value=true;
            renderer.setRenderTarget(reflected);
            renderer.render(quad,camera);
            uniforms.reflected.value=false;
        }
        renderer.setRenderTarget(null);
    }
    return {project,material,main:sky,mirror:sea};
}
