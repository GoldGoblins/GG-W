// Radial cloud shell. Weather is periodic, with clear air on both boundaries.
import {radius} from './RelationCloudPlanet.js';
import * as T from '../../knowledge-cell/vendor/three.module.js';

const side=128,levels=24,plane=side*side,span=16384,base=904,depth=1664;
const wrap=side-1;
const clamp=x=>Math.min(1,Math.max(0,x));

export function cloudVolume(weather){
    const data=new Uint8Array(plane*levels*4);
    const shape=new Float32Array(plane*levels);
    let seed=5011;
    const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
    // Clusters of overlapping lobes. Coordinates are relative to the
    // middle of the weather tile. Small satellites break the silhouettes.
    function puff(cx,cz,cy,rx,rz,ry){
        for(let y=Math.max(1,Math.floor(cy-ry));y<Math.min(levels-1,cy+ry);y++){
            const h=(y-cy)/ry;
            for(let z=Math.floor(cz-rz);z<cz+rz;z++){
                const v=(z-cz)/rz;
                const line=y*plane+(z&wrap)*side;
                for(let x=Math.floor(cx-rx);x<cx+rx;x++){
                    const u=(x-cx)/rx;
                    const k=line+(x&wrap);
                    const f=1-u*u-h*h-v*v;
                    if(f>shape[k])shape[k]=f;
                }
            }
        }
    }
    function cluster(x,z,rise){
        const cx=side*.5+x,cz=side*.5+z;
        const yaw=random()*Math.PI,c=Math.cos(yaw),s=Math.sin(yaw);
        for(let i=0;i<10;i++){
            const a=i===0?0:(random()-.5)*18,b=(random()-.5)*6;
            const size=(i===0?1.18:.21+.79*random())*rise;
            const height=size*(1-.067*Math.abs(a));
            const width=1.03+size*.22;
            const xx=cx+c*a-s*b,zz=cz+s*a+c*b;
            puff(xx,zz,1.9+height,width*1.17,width,height+1.1);
            // A flat condensation level with smaller cauliflower heads.
            for(let j=0;j<7;j++){
                const turn=random()*6.283,half=width*(.23+.61*random());
                puff(xx+Math.cos(turn)*width*.9,zz+Math.sin(turn)*width*.86,
                    2.4+height*(.18+random()*1.38),half,half*.89,half*1.63);
            }
        }
    }
    // Leave room for sunlight over the lagoon. Other banks continue
    // behind the viewer and beyond the first group of islands.
    for(const row of [[-32,-17,8],[-41,4,4],[-6,-39,8],[14,-24,5],[34,-8,7],
        [25,21,6],[-11,24,7],[-31,27,6],[9,9,4]])cluster(...row);
    for(let i=0;i<49;i++){
        const x=random()*side-side*.5,z=random()*side-side*.5;
        if(x*x+z*z>41*41)cluster(x,z,3+random()*5);
    }
    // Use optical variation from the reference sky to erode the volume,
    // tapering the reference at the boundaries of the periodic field.
    for(let z=0;z<side;z++)for(let x=0;x<side;x++){
        const edge=clamp(Math.min(z,x,wrap-x,wrap-z)*.12);
        const j=2*(Math.floor(z*224/side)*640+x*5);
        const humidity=edge*((weather[j]+weather[j+1])/510-.42);
        for(let y=0;y<levels;y++){
            const k=y*plane+z*side+x,i=k*4;
            const noise=random();
            const p=shape[k];
            data[i]=p<=0?0:Math.round(255*clamp(.29+.81*p+.27*humidity+.29*(noise-.5)));
            data[i+3]=Math.floor(noise*256);
        }
    }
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
    // Bake three periodic wind scales once into alpha on the clear
    // bottom slice. Colours there still encode empty air and sunlight.
    function octave(x,y,n,layer){
        const u=(x+.5)*n/side-.5,v=(y+.5)*n/side-.5;
        const i=Math.floor(u),j=Math.floor(v),s=u-i,t=v-j;
        const at=(a,b)=>data[4*(layer*plane+((j+b)&wrap)*side+((i+a)&wrap))+3];
        return (1-t)*((1-s)*at(0,0)+s*at(1,0))+t*((1-s)*at(0,1)+s*at(1,1));
    }
    for(let y=0;y<side;y++)for(let x=0;x<side;x++){
        const c=.60*octave(x,y,10,6)+.28*octave(x+17,y+44,24,14)+.12*octave(x+9,y,55,9);
        data[4*(y*side+x)+3]=Math.round(c);
    }
    const map=new T.Data3DTexture(data,side,side,levels);
    map.wrapS=map.wrapT=T.RepeatWrapping;
    map.wrapR=T.ClampToEdgeWrapping;
    map.magFilter=map.minFilter=T.LinearFilter;
    map.onUpdate=()=>{map.image.data=null;};
    map.needsUpdate=true;
    return map;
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
    uniform highp sampler3D cloudField;
    const float cloudBase=${base}.;
    const float cloudDepth=${depth}.;
    vec2 weatherUV(vec2 x){
        return .5+(x-windTrack.xy*5.2)/${span}.;
    }
    // Continuous trade-wind shear across the globe. Preserve the existing
    // lagoon forecast, including the shadow sweep, in the local cap.
    vec3 weatherChart(vec3 x){
        vec3 up=normalize(x);
        float farBank=smoothstep(9000.,45500.,length(x-vec3(0.,globeR,0.)));
        // The equatorial XZ projection becomes edge-on at the ice caps.
        // Project there along the planet's tilted polar axis instead.
        vec2 st=x.xz+smoothstep(.15,.83,1.-up.y)*x.y*vec2(.73,.41);
        float latitude=abs(dot(up,vec3(.868243,0.,-.496139)));
        vec2 polarUV=vec2(dot(x,vec3(.496139,0.,.868243)),x.y);
        st=mix(st,polarUV,smoothstep(.72,.93,latitude));
        if(farBank<.001)return vec3(st,1.);
        vec2 field=st+vec2(.53,-.42)*(x.y-globeR);
        vec2 shear=sin(field.yx*vec2(.0003,.000225)+vec2(.7,1.3)*up.y);
        st+=farBank*(vec2(1424.,1904.)*shear+vec2(2100.,1300.)*sin(.000092*field.yx));
        float bank=grain(.000019*field+shear*.38)+.31*grain(.00039*st);
        return vec3(st,mix(1.,smoothstep(.31,.88,bank),farBank));
    }
    // A pressure field on the unit sphere. Use the same moisture at
    // both scales, integrating the unresolved cloudlets as coverage when
    // the ray footprint becomes wider than an individual updraft.
    float front(vec3 u,float footprint){
        const vec3 axis=vec3(.868243,0.,-.496139);
        float lat=dot(u,axis);
        vec3 east=cross(axis,u);
        vec3 x=u+east*(.071*sin(13.*lat)+.000001*windTrack.x);
        vec3 bend=textureLod(strata,twist3*x*1.52,0.).xyz-.5;
        x+=.19*bend;
        vec3 shape=textureLod(strata,twist3*x*3.13,0.).xyz-.5;
        x+=.049*shape;
        float lod=max(0.,log2(max(.01,footprint*.00009)));
        float fine=textureLod(strata,x*13.85,lod).r-.5;
        float curl=textureLod(strata,twist3*x*48.3,lod+1.).g-.5;
        float pressure=.51+.42*bend.y+.72*shape.x+.44*fine+.26*curl;
        return smoothstep(.398,.83,pressure);
    }
    float planetShadow(vec3 point){
        vec3 light=solar();
        float b=dot(point,light);
        float r=globeR+cloudBase+408.;
        if(b<0.||dot(point,point)>=r*r)return 1.;
        vec3 hit=point+light*(sqrt(b*b+r*r-dot(point,point))-b);
        float range=length(hit-(globeR+observer.w)*observer.xyz);
        float fade=smoothstep(16400.,58000.,range);
        float mean=fade>0.?1.-.33*front(normalize(hit),range*.002):1.;
        if(fade>=1.)return mean;
        vec3 w=weatherChart(hit);
        vec2 uv=weatherUV(w.xy);
        float a=textureLod(cloudField,vec3(uv,.16),0.).r;
        float c=textureLod(cloudField,vec3(uv,.39),0.).r;
        float diffuse=1.-.46*w.z*smoothstep(.16,.84,max(a,c));
        if(rainCloud>.001)diffuse*=mix(1.,deckBeam(cloudField,point,light,clockS),rainCloud);
        return mix(diffuse,mean,fade);
    }
    float cloudLight(vec3 x){
        vec3 l=sunDir();
        vec2 uv=weatherUV(x.xz+l.xz*((cloudBase-x.y)/l.y));
        vec2 beam=textureLod(cloudField,vec3(uv,0.),0.).gb;
        float sunlight=mix(.76,1.,mix(beam.x,beam.y,dusk()));
        if(rainCloud>.001)sunlight*=mix(1.,deckBeam(cloudField,
            x+vec3(0.,globeR-p[33],0.),l,clockS),.89*rainCloud);
        return sunlight;
    }
`;
export const integrateClouds=`
    // Integrate scattered light and extinction along each eye ray.
    // The projected reflection starts at the virtual eye below the water.
    vec4 cloudRay(vec3 eye,vec3 d,float glare,float limitM){
        vec3 origin=eye+chartOrigin-vec3(0.,p[33],0.);
        float radial=length(origin);
        float b=dot(origin,d);
        // Difference of squares in factored form retains metre precision
        // close to the surface and for the virtual reflection camera.
        float bottom=globeR+cloudBase,top=bottom+cloudDepth;
        float outside=b*b+(top-radial)*(top+radial);
        if(outside<=0.||radial>=top&&b>=0.)return vec4(0.,0.,0.,1.);
        float span=sqrt(outside),start=max(0.,-b-span),end=-b+span;
        float inside=b*b+(bottom-radial)*(bottom+radial);
        if(inside>0.){
            float chord=sqrt(inside);
            if(radial<bottom){
                if(b<0.&&b*b>(radial-globeR)*(radial+globeR))return vec4(0.,0.,0.,1.);
                start=chord-b;
            }else if(b<0.)end=-b-chord;
        }
        // Stop at opaque terrain. Near a tangent, kilometres of empty
        // space must not stretch a sample into a visible horizontal slab.
        end=min(end,min(limitM,start+mix(13800.,42000.,smoothstep(2200.,46000.,start))));
        if(end<=start)return vec4(0.,0.,0.,1.);
        vec3 bank=normalize(origin+d*start);
        float footprint=start*.0034;
        float distant=smoothstep(29.,285.,footprint);
        float coverMean=front(bank,footprint);
        float moisture=mix(1.,.51+.65*coverMean,smoothstep(3000.,26000.,length(bank-vec3(0.,1.,0.))*globeR));
        // Cap the optical path at grazing angles. The long path crosses
        // many cells and is dominated by unresolved mean extinction.
        float mass=min(2.2,(end-start)/cloudDepth);
        float opacityFar=1.-exp(-mass*(1.36*coverMean*coverMean+.55*rainCloud));
        // Put more samples next to the eye in flight. Stable substep
        // variation breaks up parallel slices along grazing rays.
        float focus=(1.-smoothstep(0.,2320.,start))*smoothstep(2560.,10400.,end-start);
        float jitter=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
        float shift=.5+.68*(jitter-.5)*smoothstep(420.,1200.,end-start);
        float left=0.;
        float transmission=1.,brightness=0.;
        int count=distant>=1.?0:48+int(36.*focus)-int(10.*rainCloud*(1.-focus));
        if(limitM<1.e8)count=min(count,clamp(int(ceil((end-start)/94.)),2,28));
        for(int i=0;i<84;i++){
            if(i>=count)break;
            float f=(float(i)+1.)/float(count);
            float right=mix(f,f*f,focus*.82);
            float ds=(right-left)*(end-start);
            float range=start+mix(left,right,shift)*(end-start);
            left=right;
            vec3 x=origin+d*range;
            float height=(length(x)-bottom)/cloudDepth;
            vec3 chart=weatherChart(x);
            // The same wind drives the lower bank and the anvil.
            // Increasing shear with height stretches the wet upper deck.
            vec2 shear=(height-.3)*vec2(370.,175.)*(.25+rainCloud);
            vec3 uvw=vec3(weatherUV(chart.xy-shear),height);
            vec4 field=textureLod(cloudField,uvw,0.);
            if(rainCloud>.001||(field.r>.08&&chart.z>.005)){
                vec3 curl=uvw*vec3(2.16,2.16,1.54)+vec3(.27,.39,.07);
                curl.xy+=clockS*vec2(.00041,-.00018);
                float billow=textureLod(cloudField,vec3(curl.xy,abs(fract(curl.z*.5)*2.-1.)),0.).a-.5;
                float small=textureLod(cloudField,vec3(curl.xy*3.57,height),0.).a-.5;
                float fine=1.-smoothstep(64.,340.,ds);
                float density=moisture*chart.z*smoothstep(.224,.86,field.r+(.43+.12*fine)*billow+.22*fine*small-.36*(1.-chart.z));
                density*=smoothstep(0.,.065,height)*(1.-smoothstep(.91,1.,height));
                // The wet lower deck has a ragged underside and denser
                // cores. Empty space remains between the passing banks.
                float cover=0.,deck=0.;
                if(rainCloud>.001){
                    cover=deckCover(cloudField,x,clockS);
                    float base=max(.006,.060+.105*(1.-cover)+.166*billow+.068*small);
                    float top=min(.989,max(base+.20,.30+.62*cover+.24*billow));
                    float profile=smoothstep(base,base+.14,height)*(1.-smoothstep(top-.19,top,height));
                    deck=rainCloud*profile*smoothstep(.305,.665,cover+.23*billow+.092*small);
                    density=max(density,deck);
                }
                float beam=mix(field.g,field.b,dusk());
                float light=clamp(.15+.52*height+.79*beam-.083*density+.41*billow+.14*small,0.,1.);
                if(rainCloud>.001&&density>.001){
                    // Two light samples on the path toward the upper
                    // boundary. The sun can reach a thin edge from the side.
                    vec3 L=solar();
                    float a=deckCover(cloudField,x+L*296.,clockS);
                    float b=deckCover(cloudField,x+L*768.,clockS);
                    float shadow=smoothstep(.315,.62,.40*a+.32*b+.28*cover);
                    float tau=(.83+3.9*shadow)*(1.-smoothstep(.07,.82,height));
                    float silver=exp(-tau)*(.39+.61*beam);
                    float scatter=.019+.094*height+.099*billow+.035*small+1.01*silver;
                    light=mix(light,clamp(scatter,0.,1.),rainCloud);
                }
                float opacity=1.-exp(-ds*.125*(.031*density+.018*deck));
                brightness+=transmission*opacity*light;
                transmission*=1.-opacity;
                if(transmission<.008)break;
            }

        }
        transmission=mix(transmission,1.-opacityFar,distant);
        brightness=mix(brightness,opacityFar*(.47+.43*coverMean),distant);
        vec3 shade=mix(vec3(.39,.485,.63),vec3(.236,.224,.368),dusk());
        shade=mix(shade,vec3(.114,.162,.213),rainCloud);
        vec3 white=mix(vec3(1.38,1.37,1.34),vec3(1.61,.91,.46),dusk());
        // Accumulation is premultiplied. Mix the shaded core and the lit
        // rim in radiance, keeping sunward forward scattering above one.
        vec3 radiance=shade*shade*(1.-transmission)+(white-shade*shade)*brightness;
        float rim=4.*transmission*(1.-transmission);
        radiance+=white*(.073+.74*glare)*rim;
        radiance*=mix(vec3(1.),vec3(.69,.86,.98),rainCloud*(1.-brightness));
        float high=smoothstep(944.,4080.,radial-globeR);
        float haze=smoothstep(3040.,14960.,start)*(1.-high);
        radiance=mix(radiance,paintLight(horizon())*(1.-transmission),haze*(.86-.65*rainCloud));
        radiance+=white*glare*(.22*(1.-rainCloud)+.66*transmission)*(1.-transmission);
        float day=smoothstep(-.16,.22,dot(bank,solar()));
        float twilight=smoothstep(-.17,.23,dot(observer.xyz,solar()));
        float daylight=mix(1.-.94*night(),.035+.965*day,smoothstep(.04,.44,1.-bank.y));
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
    const nearBank=target(768),main=target(576),mirror=target(288),rainMain=target(384),rainMirror=target(192);
    const sky={value:main.texture},sea={value:mirror.texture};
    const eye=new T.Vector3(),rotation=new T.Quaternion(),light=new T.Vector2();
    let stamp=-Infinity,previousRain=-1,hasMirror=false;
    function project(renderer,camera,mirrorVisible=true){
        const t=uniforms.clockS.value,phase=uniforms.phase.value,rain=uniforms.rainCloud?.value??0;
        if(Math.abs(t-stamp)<.1&&eye.equals(camera.position)&&rotation.equals(camera.quaternion)
            &&light.equals(phase)&&rain===previousRain&&(!mirrorVisible||hasMirror))return;
        stamp=t;previousRain=rain;hasMirror=mirrorVisible;
        eye.copy(camera.position);rotation.copy(camera.quaternion);light.copy(phase);
        const h=uniforms.observer?.value.w??0;
        const direct=rain>.01?rainMain:h>base-280&&h<base+depth+630?nearBank:main,reflected=rain>.01?rainMirror:mirror;
        sky.value=direct.texture;sea.value=reflected.texture;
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
