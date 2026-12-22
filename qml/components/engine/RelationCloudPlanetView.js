// The planet is centred below the original lagoon. Keep the physics grid in
// its metre chart and bend every visible surface at projection time only.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {townPlan,planSize,metresPerPixel} from './RelationCloudCities.js';
import {coastInView} from './RelationCloudFleet.js';
import {radius,siteOffset,oceanCap,planetFrame,remoteGround,terrain,localSite,localXZ,lookout} from './RelationCloudPlanet.js';
import {collections,forestLitter} from './RelationCloudSplats.js';
import {plantShader} from './RelationCloudFoliage.js';
import {precipitationField,seaIntersection} from './RelationCloudWeather.js';
import {solidNoise} from './RelationCloudVolume.js';
import {cloudLayerBase,integrateClouds} from './RelationCloudIslandClouds.js';
import {planetSurface} from './RelationCloudPlanetTerrain.js';
import {biosphere,vegetationShadow,groundContact} from './RelationCloudBiosphere.js';

export const curvature=`
    const float globeR=${radius}.;
    uniform vec3 chartOrigin,coastOffset;
    vec3 bendPoint(vec3 point,float sea){
        float r2=dot(point.xz,point.xz);
        float scale=1.+(point.y-sea)/globeR;
        point.y-=scale*r2/(globeR+sqrt(max(0.,globeR*globeR-r2)));
        point.xz*=scale;
        // Subtract the two planetary origins once in double precision on
        // the CPU. Some GLSL backends reassociate (p + R) - origin and
        // round all local heights to half-metre steps before subtraction.
        return point+coastOffset;
    }
`;

// Three world-space wave vectors avoid a longitude seam. The radial
// displacement and the shading normal use the same analytic derivative.
const swells=`
    vec4 waves3(vec3 p,float t){
        const mat3 k=mat3(.337,.091,-.154, -.17,.23,-.522, .804,.397,.328);
        vec3 a=p*k-vec3(1.935,2.414,3.06)*t;
        // Long, crossing wave packets bend the short wind crests. Include
        // the phase derivatives so a sun reflection follows the displacement.
        const mat3 m=mat3(.064,.037,.092, .081,-.043,.061, -.14,.088,.058);
        vec3 b=p*m-vec3(.69,.85,.98)*t;
        vec3 warp=vec3(1.41,1.82,2.1);
        vec3 s=sin(a+warp*sin(b));
        vec3 amplitude=vec3(.31,.142,.066);
        vec3 g=amplitude*cos(a+warp*sin(b))*(1.+.8*s);
        return vec4(k*g+m*(g*warp*cos(b)),dot(amplitude,s+.4*(s*s-.5)));
    }
`;
export const planetaryAir=curvature+seaIntersection+swells+solidNoise+precipitationField+`
    uniform vec4 observer;
    uniform bool interior,onNara;
    uniform sampler2D cloudPass;
    // Authored material colours use the original square-root palette.
    vec3 paintLight(vec3 c){c=max(vec3(0.),c);return c*c;}
    uniform vec3 reflect_bulk;
    uniform vec3 solarVector;
    vec3 solar(){return solarVector;}
    // Stable near root at the beach, even 18 cm above the water.
    float oceanHit(vec3 d){return seaRange(observer,d,globeR);}
    vec3 planetPoint(vec3 d,float distanceM){
        return (globeR+observer.w)*observer.xyz+distanceM*d;
    }
    vec3 skyScatter(vec3 d,float heightM,float day){
        float mu=clamp(dot(d,solar()),-1.,1.);
        float glare=pow(max(0.,mu),6.);
        // Normalized forward lobe and a broader molecular scattering term.
        float mie=.4224/pow(max(.058,1.5776-1.52*mu),1.5);
        vec3 air=mix(horizon()*vec3(.76,.87,.96),vec3(1.,.89,.72)*tint(),glare*.52);
        air+=day*(.008*mie*vec3(1.,.876,.69)+.019*(1.+mu*mu)*vec3(.36,.63,1.));
        float down=clamp(-dot(observer.xyz,d),0.,1.);
        return mix(air,vec3(.29,.50,.77)*(.1+.9*day),
            smoothstep(600.,13500.,heightM)*smoothstep(.01,.46,down));
    }
    // Optical mass in metres at sea-level density. Invert spherical
    // altitude at eight scale heights first, so that quadrature stays
    // on the air even from an interplanetary camera.
    uniform float visibilityM;
    vec2 airMass(float range,float mu){
        vec2 H=vec2(8000.,1200.);
        float b=globeR*max(0.,mu);
        vec2 c=8.*H*(2.*globeR+8.*H);
        vec2 span=min(vec2(range),c/(sqrt(b*b+c)+b));
        vec2 mass=vec2(0.);
        const vec4 t=vec4(.0694318442,.3300094782,.6699905218,.9305681558);
        const vec4 weights=vec4(.1739274226,.3260725774,.3260725774,.1739274226);
        for(int i=0;i<4;i++){
            vec2 s=t[i]*span;
            vec2 sq=s*(s+2.*b);
            vec2 altitude=sq/(sqrt(globeR*globeR+sq)+globeR);
            mass+=weights[i]*exp(-altitude/H);
        }
        return mass*span;
    }
    vec3 aerialGround(vec3 colour,vec3 up,vec3 ray,float range,float day){
        // WMO meteorological optical range has 5% beam transmission.
        // Set aerosol extinction after subtracting the molecular part.
        float mu=clamp(-dot(up,ray),0.,1.);
        vec2 mass=airMass(range,mu);
        vec3 molecular=vec3(5.802,13.558,33.100)*1.e-6;
        float aerosol=max(0.,2.99573227/max(10.,visibilityM)-molecular.g);
        vec3 through=exp(-mass.x*molecular-mass.y*aerosol);
        vec3 ambient=skyScatter(ray,max(0.,observer.w),day);
        vec3 fill=paintLight(ambient)*mix(.08,1.,day);
        return mix(fill,colour,through);
    }
    float planetShadow(vec3 point);
    vec3 openOcean(vec3 point,vec3 d,float range){
        vec3 normal=normalize(point);
        float day=smoothstep(-.16,.33,dot(normal,solar()));
        vec3 p=normal*globeR;
        vec3 wind=vec3(.37,-.13,-.29)*clockS;
        vec3 tide=mix(solidAt(p*.0019).rgb,solidAt(p*.0000017).rgb,smoothstep(3400.,24000.,range));
        vec3 bank=solidAt(p*.0083+.28*tide).rgb;
        float shoal=clamp(.26+1.23*tide.r+.56*bank.g,0.,1.);
        vec3 sea=mix(vec3(.012,.087,.226),vec3(.016,.338,.44),shoal);
        vec3 L=solar(),N=normal;
        float detail=1.-smoothstep(135.,820.,range);
        float glint=0.,whitewater=0.;
        if(detail>.001){
            // A weather front distorts the open-sea phase in metres.
            // Keep the near-coast displacement and its derivatives intact.
            float offshore=smoothstep(27.,115.,range);
            vec3 drift=textureLod(strata,twist3*(p*.0043-wind*.005),0.).rgb-.5;
            // Keep centimetre-scale derivatives out of planet coordinates.
            // At Earth radius a float skips half-metre intervals. Rebuild
            // the hit in the same local frame as the displaced water mesh.
            vec3 localHit=cameraPosition+range*d;
            vec3 seaPoint=localHit+offshore*(drift*34.+bank*13.);
            // All four ripple frequencies are integral thousandths and
            // twist3 has entries in 1/25. Folding by 25 km adds whole
            // texture periods even when the camera changes origin.
            vec3 phase=localHit+mod(chartOrigin+12500.,25000.)-12500.;
            vec4 field=waves3(seaPoint,clockS);
            // Filter by range, so a wave shorter than a pixel becomes
            // roughness instead of an isolated white fleck.
            vec3 pattern=solidAt(phase*.062-wind*.029).xyz;
            vec3 chop=solidAt(phase*.47+pattern*.32-wind*.33).rgb;
            vec3 fine=solidAt(phase*1.72+chop*.39+wind*.71).grb;
            float micro=1.-smoothstep(18.,117.,range);
            // Break the lattice of long crossing waves with a moving
            // capillary field. Above the coast a pixel spans many ripples.
            vec3 crossSea=solidAt(phase*.17+pattern*.6-wind*.16).bgr;
            // At a distance follow sparse wind-aligned ribbons. Independent
            // wave maxima produce a regular two-dimensional interference grid.
            vec3 lane=vec3(.016,.038,.057)*(twist3*seaPoint);
            vec3 crests=solidAt(lane+.56*drift+.21*pattern-.14*wind).rgb;
            vec3 grad=mix(field.xyz,crests.yzx,.76*offshore)*(.29+.46*pattern.r+.21*micro)+.61*chop+.29*fine*micro+.29*crossSea;
            vec2 ripple=rain(localHit.xz+localHit.y*vec2(.31,.77),clockS);
            grad+=.19*micro*vec3(ripple.x,0.,ripple.y);
            float streak=smoothstep(.10,.29,crests.g+.54*pattern.x+.19*chop.b);
            float gust=smoothstep(-.043,.18,drift.y+.63*bank.x+.31*pattern.b);
            float breaker=smoothstep(.12,.43,field.w+.21*pattern.x)
                *smoothstep(.09,.31,length(field.xyz)+.36*crossSea.z);
            whitewater=detail*mix(breaker,streak*gust*.31,offshore)
                *smoothstep(-.11,.16,chop.x+.54*fine.y);
            N=normalize(normal-detail*(grad-normal*dot(normal,grad)));
            glint=dot(chop,vec3(.102,.112,.104))+.136*pattern.g+.13*crossSea.z;
            sea*=1.+detail*(glint+.034*field.w);
        }
        float beam=day>.01?planetShadow(point):1.;
        float incidence=clamp(-dot(N,d),0.,1.);
        vec3 R=reflect(d,N);
        float fresnel=.022+.85*pow(1.-incidence,4.7);
        float altitude=max(0.,dot(R,normal));
        vec3 reflected=mix(horizon(),vec3(.09,.37,.79),smoothstep(.01,.65,altitude));
        reflected+=vec3(.24,.23,.22)*smoothstep(.05,.29,bank.x+.35*tide.g);
        float light=.48+.59*max(0.,dot(N,L));
        vec3 sky=mix(reflected,skyScatter(R,observer.w,day),.32);
        sea=mix(mix(paintLight(sea),reflect_bulk,.42-.27*shoal)*light*(.57+.43*beam),paintLight(sky),fresnel);
        float spec=clamp(dot(R,L),0.,1.);
        sea+=vec3(1.,.89,.71)*beam*(.17*pow(spec,48.)+.37*pow(spec,335.)
            +2.6*pow(spec,1720.)*detail);
        sea=mix(sea,vec3(.72,.83,.88)*beam,.79*whitewater);
        sea*=mix(vec3(.007,.026,.084),vec3(1.),day);
        return aerialGround(sea,normal,d,range,day);
    }
    vec3 coverClouds(vec3 c,vec2 uv){
        vec4 field=texture2D(cloudPass,uv);
        if(observer.w>570.&&observer.w<3300.){
            vec2 px=.89/vec2(textureSize(cloudPass,0));
            vec2 axis=vec2(px.x,-px.y);
            vec4 around=texture2D(cloudPass,uv+px)+texture2D(cloudPass,uv-px)
                       +texture2D(cloudPass,uv+axis)+texture2D(cloudPass,uv-axis);
            float strength=smoothstep(570.,930.,observer.w)*(1.-smoothstep(2540.,3300.,observer.w));
            // Preserve narrow shafts and the illuminated edge of a bank.
            float contrast=abs(field.a-.25*around.a);
            field=mix(field,.25*around,.19*strength*(1.-smoothstep(.016,.09,contrast)));
        }
        return c*field.a+field.rgb*2.;
    }
`;

export const planetSky=`
    uniform sampler2D starlight;
    // The flight renderer supplies incident radiance before the air and
    // clouds attenuate it. Project the reflected ray through the same eye.
    vec3 space(vec3 d,vec3 sun,float clear){
        float theta=length(d-sun);
        float disk=1.-smoothstep(.0041,.0053,theta);
        vec3 direct=vec3(1.,.935,.796)*(4.*disk+.4*exp(-theta*44.));
        if(clear<=0.)return paintLight(direct);
        vec3 eye=mat3(viewMatrix)*d;
        vec2 uv=.5-.5*eye.xy/(min(-.0001,eye.z)*vec2(.97777778,.55));
        if(eye.z>=0.||any(lessThan(uv,vec2(0.)))||any(greaterThan(uv,vec2(1.))))return paintLight(direct);
        return mix(paintLight(direct),texture2D(starlight,uv).rgb,clear);
    }
    // From inside the shell the positive root is always the far exit
    // on the inner surface. Land and lights stay anchored as the eye moves.
    vec3 insideSky(vec3 d){
        vec3 axis=observer.xyz;
        vec3 origin=-axis*(globeR-max(.02,observer.w));
        float b=dot(origin,d);
        vec3 p=normalize(origin+d*(sqrt(max(0.,b*b+observer.w*(2.*globeR-observer.w)))-b));
        float land=textureLod(strata,twist3*p*1.91,0.).x+.28*textureLod(strata,p*7.7,0.).g;
        float shore=smoothstep(.57,.665,land);
        vec3 shell=mix(vec3(.016,.073,.105),vec3(.143,.24,.125),shore);
        float lights=smoothstep(.73,.88,textureLod(strata,p*19.,0.).z)*shore;
        float elevation=max(0.,dot(axis,d));
        float dist=length(axis-d);
        vec3 sun=vec3(3.9,2.68,1.42)*(1.-smoothstep(.049,.053,dist)+.35*exp(-dist*8.));
        return mix(vec3(.115,.187,.21),shell+lights*vec3(1.,.51,.21),smoothstep(.0,.17,elevation))+sun;
    }
    vec3 sky(vec3 d,vec2 screenUV){
        if(interior)return insideSky(d);
        float range=oceanHit(d);
        vec3 light=solar();
        float h=observer.w;
        float elevation=dot(observer.xyz,d);
        float day=smoothstep(-.18,.18,dot(observer.xyz,light));
        float airDensity=exp(-pow(max(h,0.)/9850.,1.62));
        vec3 colour;
        if(range>0.){
            colour=openOcean(planetPoint(d,range),d,range);
        }else{
            // Follow the geometric horizon below the tangent plane in flight.
            // A smooth positive part also avoids a derivative crease at sea level.
            float r=globeR+max(h,0.);
            float dip=sqrt(max(0.,max(h,0.)*(r+globeR)))/r;
            float altitude=smoothstep(700.,12800.,h);
            float e=elevation+dip;
            float up=.5*(e+sqrt(e*e+.00031));
            float a=clamp(dot(d,light),0.,1.);
            float halo=pow(a,9.),glare=pow(a,85.);
            vec3 zenith=mix(vec3(.024,.225,.566),rgb(4),.072);
            vec3 blue=onNara?mix(vec3(.76,.38,.54),vec3(.11,.028,.271),smoothstep(.0,.48,up)):
                mix(vec3(.027,.572,.875),zenith,smoothstep(.05,.81,up));
            blue=mix(mix(blue,vec3(.24,.27,.54),dusk()),vec3(.012,.024,.094),night());
            vec3 air=mix(horizon(),blue,1.-exp(-up*8.6));
            air+=dusk()*vec3(.43,.177,.045)*exp(-up*5.)*(.46+.76*halo)*(1.-night());
            vec3 sun=mix(vec3(1.,.94,.83),vec3(1.,.52,.23),dusk());
            air=mix(air,vec3(.088,.286,.578)*(.08+.92*day),altitude*(.45+.53*smoothstep(.04,.44,up)));
            air+=sun*(.14*halo+.64*glare+1.85*pow(a,860.));
            float tangentHeight=(globeR+h)*sqrt(max(0.,1.-min(0.,elevation)*min(0.,elevation)))-globeR;
            float rim=exp(-max(0.,tangentHeight)/6200.);
            vec3 closest=normalize(observer.xyz-min(elevation,0.)*d);
            float lit=smoothstep(-.18,.24,dot(closest,light));
            vec3 limb=mix(vec3(.023,.061,.14),vec3(.25,.62,1.12),lit);
            float clear=1.-day*(1.-smoothstep(5500.,27000.,h));
            vec3 beyond=space(d,light,clear);
            colour=airDensity*paintLight(air*mix(.084,1.,max(day,night())))+
                beyond+(1.-airDensity)*rim*paintLight(limb);
        }
        return coverClouds(colour,screenUV);
    }
`;

// Sample a thin shell of fixed Cartesian cells, not a camera-centred
// scatter pattern. Crossing a face of the planet cannot reseed the plants.
function rockField(scene,uniforms,sea,optics){
    const material=new T.ShaderMaterial({uniforms,defines:{ISLAND:1},side:T.DoubleSide,
        vertexShader:curvature+`
            uniform float seaLevel;
            varying vec3 location,n,local;
            varying vec3 eyeRelative;
            void main(){
                local=position;
                vec3 root=instanceMatrix[3].xyz;
                vec3 delta=root-cameraPosition;
                float scale=1.-smoothstep(42.,68.,length(delta));
                vec3 p=position;
                eyeRelative=delta+mat3(instanceMatrix)*p*scale;
                location=root+mat3(instanceMatrix)*p*scale;
                n=mat3(instanceMatrix)*normal;
                gl_Position=projectionMatrix*viewMatrix*vec4(location,1.);
            }`,
        fragmentShader:optics+vegetationShadow+`
            uniform float seaLevel;
            varying vec3 location,n,local;
            varying vec3 eyeRelative;
            void main(){
                vec3 planet=location+chartOrigin-vec3(0.,seaLevel,0.);
                vec3 axis=normalize(planet),light=solar();
                float day=smoothstep(-.16,.33,dot(axis,light));
                vec3 normal=normalize(n);
                float diff=dot(normal,light);
                float scale=grain(planet.xz*.08+planet.y*.09);
                vec3 normalView=abs(normal);
                vec2 plane=normalView.y>max(normalView.z,normalView.x)?local.xz:
                    (normalView.x>normalView.z?local.zy:local.xy);
                float noise=texture2D(coastGrain,plane).b-.5;
                float crack=grain(plane*7.)+.39*grain(plane*21.);
                float mineral=texture2D(coastGrain,plane*4.7).g-.5;
                vec3 stone=vec3(.415,.372,.33)*(.52+.51*scale+.32*crack+.57*noise+.29*mineral);
                stone*=1.-.33*(1.-smoothstep(.0,.052,abs(crack-.45)));
                vec3 granite=stoneSample(local*.64,normal,vec2(0.,1.));
                float amount=samplesReady*(1.-smoothstep(18.,52.,distance(cameraPosition,location)));
                // Use local derivatives before the globe translation consumes
                // the submillimetre mantissa in a macro view.
                normal=microNormal(eyeRelative,normal,.008*grainHeight(granite)*amount);
                diff=dot(normal,light);
                stone=mix(stone,granite*vec3(.90,.92,.97),amount*.78);
                vec3 albedo=stone;
                float lambert=max(.0,diff);
                float occlusion=smoothstep(-1.,.51,local.y);
                float beam=planetShadow(planet)*canopyShade(location-vec3(0.,seaLevel,0.));
                vec3 colour=paintLight(albedo)*(.55+.45*occlusion)*(vec3(.005,.009,.023)+day*(.21+1.43*lambert*beam));
                gl_FragColor=vec4(colour,1.);
            }`});
    const stone=new T.IcosahedronGeometry(1,3),p=stone.attributes.position;
    const gradient=new T.Vector3(),outward=new T.Vector3();
    for(let i=0;i<p.count;i++){
        const x=p.getX(i),y=p.getY(i),z=p.getZ(i);
        // Differentiate the radial deformation before scaling the axes.
        // Shared points on neighbouring faces then agree on a smooth normal.
        const a=6*x-5*y+3*z,b=2*x+8*y-5*z;
        const w=.95+.066*Math.sin(a)+.045*Math.cos(b);
        const u=.066*Math.cos(a),v=-.045*Math.sin(b);
        gradient.set(6*u+2*v,-5*u+8*v,3*u-5*v);
        outward.set(x,y,z);
        outward.multiplyScalar(w+gradient.dot(outward)).sub(gradient);
        outward.set(outward.x/1.22,outward.y/.68,outward.z).normalize();
        stone.attributes.normal.setXYZ(i,outward.x,outward.y,outward.z);
        p.setXYZ(i,1.22*x*w,.68*y*w,z*w);
    }
    const rocks=new T.InstancedMesh(stone,material,1536);
    rocks.count=0;rocks.frustumCulled=false;
    rocks.renderOrder=.9;scene.add(rocks);
    scene.userData.rockField=rocks;
    const cursor=new T.Object3D(),vertical=new T.Vector3(0,1,0),normal=new T.Vector3();
    const centre=new T.Vector3(Infinity,0,0),point=new T.Vector3();
    const lastChart=new T.Vector3();
    return (up,active)=>{
        rocks.visible=active;
        if(!active)return;
        point.copy(up).multiplyScalar(radius);
        if(centre.distanceToSquared(point)<64&&lastChart.equals(uniforms.chartOrigin.value))return;
        lastChart.copy(uniforms.chartOrigin.value);
        centre.copy(point);
        rocks.count=0;
        const step=4,band=21;
        const [cx,cy,cz]=centre.toArray().map(c=>Math.round(c/step));
        // Solve the spherical shell interval instead of scanning the volume.
        const r=radius/step;
        for(let i=cx-band;i<=cx+band;i++)for(let j=cy-band;j<=cy+band;j++){
          const cap=r*r-i*i-j*j+2.1*r;
          if(cap<0)continue;
          const extent=Math.floor(Math.sqrt(cap));
          for(let k=Math.max(cz-band,-extent);k<=Math.min(cz+band,extent);k++){
            const r2=i*i+j*j+k*k;
            if(Math.abs(r2-(radius/step)**2)>2.1*radius/step)continue;
            let seed=Math.imul(i,374761393)^Math.imul(j,668265263)^Math.imul(k,1274126177);
            const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
            normal.set(i+rand()-.5,j+rand()-.5,k+rand()-.5).normalize();
            cursor.position.copy(normal).multiplyScalar(radius);
            if(cursor.position.distanceToSquared(centre)>79**2)continue;
            const direction=normal.toArray(),mix=[0,0,0,0];
            const ground=terrain(direction,mix);
            const site=localSite(direction);
            if(site){
                const [u,v]=localXZ(site,direction);
                if(site.name==='nordpolen'&&Math.hypot(u,v-27)<14)continue;
                if(site.kind==='forest'&&(Math.hypot(u-lookout.x,v-lookout.z)<2.6||
                    Math.abs(u)<4.4&&v>13&&v<28))continue;
                if(site.kind==='roman'&&Math.abs(u)<51&&Math.abs(v)<43)continue;
                if(Math.abs(u)<3.25&&v>9&&v<56&&['roman','oasis','greek','desert','jungle'].includes(site.kind))continue;
                if((site.kind==='oats'||site.kind==='wine')&&Math.abs(u)<19&&Math.abs(v)<26)continue;
                if((site.city||site.kind==='roman')&&Math.hypot(u,v)<1500)continue;
                if(site.kind==='greek'&&Math.abs(u)<18&&Math.abs(v)<25)continue;
                if(Math.abs(u)<16&&Math.abs(v)<18&&['desert','oasis','greek','roman','jungle'].includes(site.kind))continue;
            }
            if(ground<.28||rand()<.36+.57*mix[0]+.6*mix[3])continue;
            const bush=ground>2&&ground<2100&&rand()<.72*(1-.98*mix[0])*(1-.99*mix[3]);
            if(bush||rocks.count>=rocks.instanceMatrix.count)continue;
            const size=.19+rand()**4*2.4;
            cursor.position.addScaledVector(normal,ground-.15*size);
            cursor.position.sub(lastChart).y+=sea;
            cursor.quaternion.setFromUnitVectors(vertical,normal);
            cursor.rotateY(rand()*Math.PI*2);
            cursor.scale.setScalar(size);
            cursor.updateMatrix();
            rocks.setMatrixAt(rocks.count++,cursor.matrix);
          }
        }
        rocks.instanceMatrix.needsUpdate=true;
    };
}

export function planetMaterial(uniforms,optics){
    uniforms.filmSamples={value:6};
    uniforms.cityCentre={value:new T.Vector4()};
    uniforms.sill={value:new T.Vector4()};
    uniforms.sillAxis={value:new T.Vector3()};
    uniforms.sillLamp={value:new T.Color()};
    uniforms.streetEast={value:new T.Vector3()};
    uniforms.streets={value:null};
    uniforms.polarGate={value:new T.Vector4()};
    uniforms.onNara={value:false};
    uniforms.interior??={value:false};
    uniforms.chartOrigin??={value:new T.Vector3(0,radius,0)};
    uniforms.localObserver={value:new T.Vector3()};
    uniforms.grovePV={value:new T.Matrix4()};
    uniforms.groveMap={value:null};
    uniforms.groveActive={value:0};
    uniforms.herdFootprint={value:new Float32Array(20*4)};
    uniforms.herdCount={value:0};
    const make=high=>new T.ShaderMaterial({uniforms,defines:{ISLAND:1,IN_CLOUD:high?1:0},
        vertexShader:curvature+swells+`
            uniform float clockS;
            uniform float seaLevel;
            attribute float bed;
            attribute vec4 biome;
            attribute float moisture;
            varying vec4 climate;
            varying float height,humidity;
            varying vec3 groundPoint,slope;
            uniform vec4 sill;
            uniform vec3 sillAxis,sillLamp;
            void main(){
                groundPoint=position+modelMatrix[3].xyz-vec3(0.,seaLevel,0.);slope=normal;
                climate=biome;height=bed;humidity=moisture;
                if(bed<0.){
                    float scale=smoothstep(.07,2.8,-bed);
                    float dist=length((modelViewMatrix*vec4(position,1.)).xyz);
                    scale*=1.-smoothstep(36.,96.,dist);
                    groundPoint+=normalize(groundPoint+chartOrigin)*waves3(groundPoint,clockS).w*scale;
                }
                gl_Position=projectionMatrix*viewMatrix*vec4(groundPoint+vec3(0.,seaLevel,0.),1.);
            }`,
        fragmentShader:optics+vegetationShadow+plantShader+(high?integrateClouds:'')+`
            uniform int filmSamples;
            uniform vec4 polarGate;
            uniform sampler2D streets;
            ${groundContact}
            uniform sampler2D basalt;
            varying vec4 climate;
            varying float height,humidity;
            varying vec3 groundPoint,slope;
            uniform vec4 sill;
            uniform vec3 sillAxis,sillLamp;
            // Keep the density of the local photo materials on cliffs as
            // well as plains. Normal weights agree across the cube edges.
            vec3 triplanar(sampler2D layer,vec3 p,vec3 n){
                vec3 w=n*n;w*=w;
                w/=w.x+w.y+w.z;
                return w.x*texture2D(layer,p.zy).rgb+w.y*texture2D(layer,p.xz).rgb+w.z*texture2D(layer,p.xy).rgb;
            }
            void main(){
                vec3 sight=groundPoint+vec3(0.,p[33],0.)-cameraPosition;
                float dist=length(sight);
                vec3 d=sight/dist;
                float hit=oceanHit(d);
                vec3 normal=normalize(groundPoint+chartOrigin);
                // The flat chord of a coarse triangle can sit below the
                // reference sphere even with three dry vertices. Only an
                // intersection on the far half is actually occluded.
                if(polarGate.w>0.){
                    vec3 dp=groundPoint-polarGate.xyz;
                    if(abs(dot(dp,normal))<5.&&length(dp-normal*dot(dp,normal))<polarGate.w)discard;
                }
                if(interior&&dist>6100.)discard;
                if(hit>0.&&hit<dist-.1&&dot(normal,d)>0.)discard;
                if(height<=0.&&dist>15000.)discard;
                vec3 n=normalize(slope);
                vec2 q=groundPoint.xz+groundPoint.y*vec2(.616,.733);
                // Warp the material domains independently, across cube seams.
                // A shared 64-voxel tile at rational frequencies repeated from orbit.
                vec3 macro=solidAt(groundPoint*.001317).rgb;
                vec3 regional=solidAt((groundPoint+chartOrigin)*.0000039).rgb;
                macro+=regional*smoothstep(2200.,34500.,dist);
                vec3 weathered=groundPoint+53.*macro;
                vec3 broad=solidAt(weathered*.0064).rgb;
                vec3 fold=solidAt(twist3*groundPoint*.02731+.71*broad+.33*macro).rgb;
                float moss=.68+.62*broad.x+.76*fold.g;
                float day=smoothstep(-.16,.33,dot(normal,solar()));
                if(height<=0.){
                    if(height<=-12.&&dist>100.)discard;
                    vec3 deep=openOcean(groundPoint+chartOrigin,d,dist);
                    float depth=-height;
                    vec4 swell=waves3(groundPoint,clockS);
                    vec3 drift3=vec3(.31,-.17,.23)*clockS;
                    vec3 shoals=solidAt(groundPoint*.043).rgb;
                    vec3 eddy=solidAt(groundPoint*.32+.31*shoals-drift3*.17).rgb;
                    vec3 rip=solidAt(groundPoint*1.56+eddy*.57+drift3*.36).rgb;
                    vec3 froth=solidAt(groundPoint*4.2+eddy+drift3*.38).rgb;
                    float front=depth*4.2+clockS*1.62+3.1*shoals.y+1.35*eddy.x+.91*swell.w;
                    float breaker=pow(max(0.,sin(front)),5.)*smoothstep(.03,.24,depth)*(1.-smoothstep(.9,2.68,depth));
                    float runup=1.-smoothstep(.04,.54,depth+.22*eddy.x+.12*rip.x);
                    float lace=abs(eddy.g+.61*rip.b+.48*froth.z);
                    float foam=(.22+.73*smoothstep(.05,.25,lace))*runup
                        +breaker*smoothstep(-.13,.17,eddy.b+.67*rip.r+.42*froth.y)*.86;
                    float path=depth/max(.35,-dot(normal,d));
                    vec3 bottom=mix(vec3(.92,.82,.59),vec3(.34,.79,.69),smoothstep(.0,1.1,path));
                    float caustic=1.-smoothstep(.004,.048,abs(rip.g+.53*eddy.y));
                    bottom*=.93+.26*shoals.z+.3*eddy.r+.14*rip.b+
                        .41*caustic*(1.-smoothstep(12.,67.,dist))*exp(-.51*path);
                    vec3 water=mix(bottom,vec3(.015,.59,.63),smoothstep(.16,2.9,path+.74*shoals.x));
                    water*=1.+.31*shoals.r+.17*eddy.z+.13*swell.w;
                    vec2 ripple=rain(groundPoint.xz+groundPoint.y*vec2(.31,.77),clockS);
                    vec3 N=normalize(normal-.44*swell.xyz+.22*rip+.26*eddy+.17*vec3(ripple.x,0.,ripple.y));
                    float refl=.038+.71*pow(1.-clamp(-dot(N,d),0.,1.),4.);
                    vec3 R=reflect(d,N);
                    vec3 sky=mix(horizon(),vec3(.08,.38,.83),smoothstep(.0,.56,dot(R,normal)));
                    water=mix(paintLight(water),paintLight(sky),refl);
                    float glint=clamp(dot(R,solar()),0.,1.);
                    water+=vec3(1.,.89,.71)*(.22*pow(glint,64.)+2.9*pow(glint,1210.));
                    water=mix(water,vec3(.98,.995,1.),min(1.,foam));
                    water*=vec3(.048,.086,.14)+day*(.61+.45*max(0.,dot(normal,solar()))*planetShadow(groundPoint+chartOrigin)*canopyShade(groundPoint));
                    water=mix(water,deep,smoothstep(1.41,10.8,depth+.89*shoals.r));
                    float cloud=smoothstep(0.,42.,min(dist,observer.w-cloudBase));
                    gl_FragColor=vec4(mix(water,coverClouds(water,gl_FragCoord.xy/sceneSize),cloud),105./255.);
                    return;
                }
                float detail=1.-smoothstep(74.,500.,dist);
                float sand=grain(q*3.8)*detail;
                vec3 drift=solidAt(groundPoint*.123+fold*.61).rgb;
                vec3 patchPoint=groundPoint+1.23*drift;
                const mat3 turn=mat3(.8,.36,-.48, -.6,.48,-.64, 0.,.8,.6);
                patchPoint=turn*patchPoint;
                vec3 pn=turn*n;
                vec3 mineral=triplanar(basalt,patchPoint*.45,pn);
                vec3 grass=triplanar(meadowSky,patchPoint*.83,pn);
                float chips=triplanar(coastGrain,groundPoint*1.72+.29*drift,n).g-.5;
                sand+=chips*detail;
                float highland=.68+.82*broad.y+.62*fold.b;
                vec3 veins=solidAt(groundPoint.zxy*.1771+.68*fold+.72*drift+.45*broad).rgb;
                float scaleOut=smoothstep(62.,390.,dist);
                veins*=1.-.56*scaleOut;
                vec3 fibres3=solidAt(groundPoint*1.78+.54*veins).rgb;
                float fleck=.77+veins.x+.63*fibres3.x;
                float distanceFade=1.-smoothstep(70.,350.,dist);
                float dapple=1.+.22*fold.r+.32*veins.r+.17*broad.b+.16*distanceFade*(fleck-.77);
                vec3 beach=vec3(.94,.82,.59)*(.94+.16*sand);
                float groves=smoothstep(.29,.62,humidity+.29*broad.y+.21*macro.x+.26*fold.x+.22*veins.z);
                float stand=smoothstep(.055,.36,.67*broad.r+.52*macro.g+.38*fold.b+.12*drift.g);
                vec3 trees=mix(vec3(.065,.194,.116),vec3(.35,.419,.173),moss*.71);
                trees=mix(trees,vec3(.39,.322,.18),smoothstep(.81,1.32,highland)*.64);
                float crag=smoothstep(.035,.22,1.-dot(n,normal)+.000046*height+.042*(moss-.68));
                vec3 stone=vec3(.46,.382,.317)*(.85+.3*moss);
                float bedding=height+1.9*broad.y+.65*fold.z+.24*veins.x;
                float beddingAA=1.-smoothstep(.42,2.1,fwidth(bedding));
                float layers=.5+.5*sin(.84*bedding+1.63*sin(.34*bedding));
                float fissure=1.-smoothstep(.0,.13,layers);
                vec3 sandstone=mix(vec3(.48,.195,.102),vec3(.86,.566,.32),.58+.28*broad.x+.21*veins.g);
                stone=mix(stone,sandstone,climate.x);
                stone*=1.+crag*beddingAA*(.13*layers-.21*fissure+.065*sin(4.5*bedding));
                float soil=smoothstep(.6,5.,height+1.4*moss);
                trees*=mix(vec3(.82,.77,.71),vec3(1.,.96,.79),drift.z+.5);
                float arid=1.-smoothstep(.07,.53,humidity+.15*(moss-.62));
                trees=mix(trees,vec3(.62,.497,.234)*(.81+.34*moss),.82*arid);
                trees=mix(trees,vec3(.064,.236,.071)*(.78+.46*moss),climate.y);
                trees=mix(trees,vec3(.135,.243,.124)*(.86+.33*moss),climate.z);
                float dune=.5+.71*fold.x+.63*veins.z;
                float glade=smoothstep(.04,.44,fold.g+.32*broad.z+.16*veins.x);
                trees=mix(trees,vec3(.56,.471,.173),glade*(.22+.33*arid)*(1.-climate.y));
                trees*=.94+.43*fold.x+.32*veins.y;
                float canopy=scaleOut*soil*groves*(1.-climate.x);
                vec3 overstory=mix(vec3(.074,.19,.102),vec3(.211,.312,.107),clamp(.48+.84*fold.y+.51*broad.x,0.,1.));
                // The crown signal persists past the mesh streaming radius.
                // Its scale is independent of the camera and tile LOD.
                float crown=solidAt(groundPoint*.042+macro*.24).r;
                float shade=smoothstep(-.19,.28,crown+.35*broad.b);
                overstory*=.65+.56*shade;
                trees=mix(trees,overstory,canopy*(.34+.56*stand));
                trees*=1.+scaleOut*(.36*macro.r+.47*broad.g-.13*stand);
                vec3 ochre=mix(vec3(.71,.392,.155),vec3(1.,.817,.53),.53*dune+.34*moss);
                float crest=sin(21.*q.x+5.*q.y+5.*grain(q*.63))*(1.-smoothstep(.16,1.3,length(fwidth(q))*21.));
                ochre*=1.+detail*(.048*crest+.16*chips);
                vec3 cover=mix(mix(trees,ochre,climate.x),stone,crag);
                cover=mix(cover,vec3(.74,.835,.94)*(.9+.16*moss+.052*crest*detail),climate.w*(1.-.56*crag));
                float mossy=(1.-crag)*(1.-max(climate.x,climate.w));
                float relief=(1.-smoothstep(21.,84.,dist))*((.29+.88*crag)*(mineral.b-.42)+.48*chips+.32*fibres3.g+.26*veins.g+
                    mossy*(1.01*(grass.r-.43)+.33*(grass.g-.44)));
                relief*=1.-.76*climate.w;
                // Two object-space scales break up the texture mirror axes.
                float nearField=samplesReady*(1.-smoothstep(16.,61.,dist));
                if(nearField>0.){
                    vec3 coords=turn*(groundPoint+.082*fold+.034*veins);
                    vec3 leafMat=stoneSample(.60*coords,pn,vec2(0.));
                    vec3 stoneMat=stoneSample(coords*.318,pn,vec2(0.,1.));
                    vec3 shell=stoneSample(coords*1.17,pn,vec2(1.));
                    float litter=clamp(.17+.73*climate.z+.47*climate.y+.42*veins.x,.0,.93);
                    float forest=clamp(climate.z+.71*climate.y,0.,1.);
                    if(forest>.01){
                        vec3 p=groundPoint+.057*veins+.016*fibres3;
                        vec2 st=abs(normal.y)>.58?p.xz:abs(normal.z)>.58?p.xy:p.zy;
                        vec3 needles=groveTexture(st*1.07,13.);
                        vec3 velvet=groveTexture(mat2(.62,-.48,.48,.62)*st,15.);
                        vec3 duff=mix(needles,velvet,smoothstep(-.24,.19,fold.y+veins.z+.17*climate.y));
                        leafMat=mix(leafMat,duff*vec3(1.11,1.08,1.05),.91*forest);
                    }
                    // Transition from dry stems to deep leaf litter in
                    // sheltered hollows. Both scales stay fixed to the soil.
                    float hollow=smoothstep(-.28,.32,veins.y+.55*fold.b-.29*crag);
                    float damp=hollow*smoothstep(.22,.76,humidity);
                    float chipsMask=smoothstep(.052,.37,abs(fibres3.g+.52*veins.x));
                    float gravel=chipsMask*(.12+.55*crag+.28*arid)*(1.-damp);
                    vec3 carpet=mix(trees,leafMat*vec3(.75,.86,.63),litter);
                    // The same relief sources continue out of the lagoon.
                    // Stable tangent axes prevent lateral sliding as we walk.
                    if(hasSurfaces()&&dist<31.){
                        vec3 p=groundPoint+.024*veins+.017*fold;
                        vec2 st=abs(normal.y)>.58?p.xz:abs(normal.z)>.58?p.xy:p.zy;
                        float reach=1.-smoothstep(8.,31.,dist);
                        vec3 pasture=surfaceAt(st*1.12,9.);
                        vec3 floorMap=surfaceAt(mat2(.83,-.55,.55,.83)*st*1.8,10.);
                        float duff=smoothstep(.16,.88,forest+.28*hollow+.42*veins.x);
                        vec3 rug=mix(pasture,floorMap,duff);
                        float green=reach*mix(.24,.68,max(damp,forest))*(1.-arid*.66);
                        carpet=mix(carpet,rug*vec3(.89,.88,.79),green);
                        carpet*=1.+reach*(grainHeight(rug)-.35)*.48;
                        vec2 wallUV=abs(n.x)>abs(n.z)?p.zy:p.xy;
                        stoneMat=mix(stoneMat,surfaceAt(wallUV*.68,11.),reach*crag*.57);
                        if(soil<.99&&dist<4.)shell*=1.+(surfaceAt(st*12.,8.)-vec3(.74,.59,.42))*
                            (1.-smoothstep(1.,4.,dist))*.84;
                    }
                    carpet=mix(carpet,stoneMat*vec3(.89,.82,.72),gravel);
                    carpet*=mix(vec3(1.05,1.,.94),vec3(.71,.84,.69),damp);
                    vec3 broken=stoneMat*(1.-.32*fissure*beddingAA);
                    broken=mix(broken,leafMat*vec3(.55,.69,.36),damp*chipsMask*.49);
                    vec3 earth=mix(carpet,ochre*(shell*1.06+.21),climate.x);
                    cover=mix(cover,mix(earth,broken*.92,crag),nearField*(1.-climate.w));
                    beach=mix(beach,shell*vec3(1.04,1.,.98),nearField*.88);
                    relief+=nearField*soil*(1.-climate.w)*(.29*gravel-.26*damp-.25*fissure*beddingAA*crag);
                    relief+=nearField*(1.-climate.w)*2.1*
                        (grainHeight(mix(shell,mix(leafMat,stoneMat,crag),soil))-.45);
                }
                cover*=max(.36,1.+.66*relief);
                vec3 surface=mix(beach,cover,max(soil,climate.w));
                surface*=.68+.32*smoothstep(0.,.75,height);
                surface*=1.+.24*fold.b+.36*veins.b+.18*fibres3.r;
                if(cityCentre.w>0.){
                    vec3 offset=groundPoint-cityCentre.xyz;
                    vec2 st=vec2(dot(offset,streetEast),dot(offset,cross(streetEast,normal)));
                    vec2 routeUV=.5+st/${planSize*metresPerPixel}.;
                    float lane=texture2D(streets,routeUV).r;
                    float pavement=smoothstep(.57,.77,lane);
                    vec2 brick=st*vec2(1.34,2.52);
                    brick.x+=.5*mod(floor(brick.y),2.);
                    vec2 edge=abs(fract(brick)-.5);
                    float groove=(1.-smoothstep(.428,.495,max(edge.x,edge.y)))*(1.-smoothstep(13.,65.,dist));
                    float tone=.78+.23*fract(52.982*fract(dot(floor(brick),vec2(.06711,.00584))));
                    if(hasSurfaces()&&pavement>0.&&dist<27.){
                        vec3 wear=surfaceAt(st*.57+veins.xy*.027,3.);
                        tone*=1.+(grainHeight(wear)-.58)*.76*(1.-smoothstep(8.,27.,dist));
                    }
                    surface=mix(surface,vec3(.48,.412,.322)*tone*(.84+.16*groove+.17*fold.x+.29*relief),
                        pavement*(1.-smoothstep(1480.,1530.,length(st))));
                }
                float seams=abs(veins.g+.27*fold.x+.13*fibres3.y);
                surface*=1.-crag*.33*(1.-smoothstep(.004,.037,seams));
                vec3 dx=dFdx(groundPoint),dy=dFdy(groundPoint);
                vec3 x=cross(dy,n),y=cross(n,dx);
                float det=dot(dx,x);
                vec3 grad=sign(det)*(dFdx(relief)*x+dFdy(relief)*y);
                n=normalize(n-(.0075+.009*crag)*grad/max(abs(det),.000001));
                surface=mix(surface,vec3(.91,.934,.96),smoothstep(2630.,3540.,height+330.*moss+climate.z*800.));
                vec3 skyFill=mix(vec3(.092,.114,.157),vec3(.212,.257,.334),max(0.,dot(n,normal)));
                vec3 directSun=vec3(1.97,1.76,1.47)*max(0.,dot(n,solar()))*planetShadow(groundPoint+chartOrigin)*canopyShade(groundPoint);
                vec3 lamps=cityCentre.w>0.?marketLight(groundPoint-cityCentre.xyz,normal,n,day):vec3(0.);
                surface=paintLight(surface*dapple)*(vec3(.009,.014,.028)+lamps+day*(skyFill+directSun)
                    +climate.w*vec3(.26,.34,.49)*(1.-night()));
                float wetFilm=.73*wetLayer.z;
                if(height<.68){
                    // Evaluate this coast's own wave field at the previous
                    // high-water marks rather than reusing the lagoon.
                    for(int i=1;i<=filmSamples;i++){
                        float age=.47*float(i);
                        float past=waves3(groundPoint,clockS-age).w;
                        float penetration=smoothstep(-.05,.03,past-height);
                        wetFilm=max(wetFilm,penetration*exp(-age*(.46+.33*fibres3.x)));
                    }
                }
                float powder=wetLayer.w*smoothstep(.04,.31,height)*smoothstep(.21,.79,dot(n,normal));
                surface=mix(surface,vec3(.85,.91,.97)*(skyFill+directSun),powder);
                wetFilm*=1.-powder;
                surface*=1.-.33*wetFilm;
                surface+=wetFilm*day*vec3(.69,.78,.85)*(.048*pow(1.-clamp(-dot(d,n),0.,1.),3.)+
                    .71*pow(max(0.,dot(reflect(d,n),solar())),111.));
                // Local diffuse occlusion remains in shade, including under trees.
                surface*=contactLight(groundPoint,dist);
                if(sill.w>0.&&dist<42.){
                    vec3 offset=groundPoint-sill.xyz;
                    vec2 local=vec2(dot(offset,sillAxis),dot(offset,cross(sillAxis,normal)));
                    vec2 pad=abs(local)/vec2(sill.w,.96);
                    float overlap=1.-smoothstep(.65,1.43,max(pad.x,pad.y));
                    surface*=1.-.68*overlap;
                    vec2 rim=vec2(max(0.,abs(local.x)-sill.w+.39),abs(local.y)-.915);
                    surface+=sillLamp*exp(-4.65*dot(rim,rim));
                }
                surface=aerialGround(surface,normal,d,dist,day);
                // When the surface itself cuts through the cloud layer,
                // integrate only the visible segment, never the bank behind it.
                if(interior){
                    surface=mix(surface,vec3(.115,.187,.21),smoothstep(600.,5800.,dist));
                #if IN_CLOUD
                }else if(height>=cloudBase && !(height>cloudBase+cloudDepth && observer.w>cloudBase+cloudDepth && dot(observer.xyz,d)>=0.)){
                    vec4 bank=cloudRay(cameraPosition,d,dist);
                    surface=surface*bank.a+2.*bank.rgb;
                #endif
                }else if(height<cloudBase&&observer.w>cloudBase){
                    surface=coverClouds(surface,gl_FragCoord.xy/sceneSize);
                }
                gl_FragColor=vec4(surface,125./255.);
            }`});
    // Interpolated height cannot exceed the largest vertex. Below the
    // layer the existing cloud buffer is exact for this branch. Only a
    // tile that can intersect the layer needs a second ray integral.
    const low=make(false);
    let high;
    low.forPeak=peak=>peak>=cloudLayerBase?(high??=make(true)):low;
    return low;
}

// Tangents from the two ends of a sightline meet at the last visible
// point on a spherical sea. Use double precision here, also for the
// difference of the camera position and the coast's floating origins.
export function horizonDistance(h,r=radius){
    h=Math.max(0,h);
    return Math.sqrt(h*(2*r+h));
}
export function visibleExtent(camera,eyeHeight,range,diameter,top,resolution){
    if(range-diameter>horizonDistance(eyeHeight)+horizonDistance(top))return false;
    // At a corner of a displaced frame more pixels subtend the same arc.
    // Conservative bound including the edge of a shifted photographic lens.
    const m=camera.projectionMatrix.elements;
    const corner=1+((1+Math.abs(m[8]))/m[0])**2+((1+Math.abs(m[9]))/m[5])**2;
    return .5*resolution*m[5]*corner*diameter>.125*(range-diameter);
}

export function planetaryView(scene,uniforms,optics,material=planetMaterial(uniforms,optics)){
    const sea=uniforms.p.value[33];
    // The full-screen sky is the first draw object in the island scene.
    const coast=scene.children.slice(1).filter(mesh=>mesh!==scene.userData.sloop);
    const observer=uniforms.observer.value;
    const origin=uniforms.chartOrigin.value;
    const updateLand=planetSurface(scene,material,sea);
    let nature,litter;
    const exhibit=collections(scene,uniforms,sea);
    const basis=new T.Matrix4(),rotation=new T.Matrix4(),angles=new T.Euler();
    const east=new T.Vector3(),up=new T.Vector3(),south=new T.Vector3();
    const frustum=new T.Frustum(),clip=new T.Matrix4();
    const limits=new T.Box3(new T.Vector3(-157,sea-9,-157),new T.Vector3(157,sea+46,157));
    const lagoon=new T.Box3(),prior=new T.Vector3();
    const offset=(uniforms.coastOffset??={value:new T.Vector3()}).value;
    const bounds=coast.filter(m=>m.frustumCulled&&m.boundingSphere)
        .map(m=>[m.boundingSphere,m.boundingSphere.center.clone()]);
    let nearCoast=true,cover;
    return (camera,view,orbit=null,exterior=false)=>{
        if(exterior){
            camera.quaternion.copy(orbit.quaternion);
            if(!nature)nature=biosphere(scene,uniforms,sea,optics);
            nature(up.fromArray(view.frame[1]),false,uniforms.clockS.value,Infinity,camera);
            return false;
        }
        const frame=view.frame??planetFrame(view.x,view.z);
        const h=orbit?Math.hypot(...view.space.delta)-radius:view.y-sea;
        if(orbit){
            up.fromArray(view.space.delta).normalize();
            camera.quaternion.copy(orbit.quaternion);
        }else{
            east.fromArray(frame[0]);up.fromArray(frame[1]);south.fromArray(frame[2]);
            rotation.makeRotationFromEuler(angles.set(view.pitch,-view.yaw,view.roll||0,'YXZ'));
            camera.quaternion.setFromRotationMatrix(basis.makeBasis(east,up,south).multiply(rotation));
        }
        uniforms.interior.value=!!view.inside;
        uniforms.onNara.value=!!view.nara;
        observer.set(up.x,up.y,up.z,h);
        // Keep the entire lagoon, including its mirror, in the authored
        // frame. Elsewhere, quantisation makes the chart a function of
        // position, independent of the path taken or the preview camera.
        if(up.y>oceanCap)origin.set(0,radius,0);
        else origin.copy(up).multiplyScalar(radius/8192).round().multiplyScalar(8192);
        camera.position.copy(up).multiplyScalar(radius+h).sub(origin);
        camera.position.y+=sea;
        const driver=uniforms.life?.player,car=driver?.actor?.car;
        const pad=uniforms.sill.value;
        pad.w=0;
        if(car&&['rally','tuner','bil','lastbil','truck'].includes(car.kind)){
            const [east,normal,south]=driver.frame,a=driver.actor.yaw;
            const r=radius+driver.y-sea-1.61;
            pad.set(normal[0]*r-origin.x,normal[1]*r-origin.y,normal[2]*r-origin.z,car.length*.5);
            uniforms.sillAxis.value.fromArray(east.map((e,i)=>e*Math.sin(a)-south[i]*Math.cos(a)));
            uniforms.sillLamp.value.setHex(car.street?car.accent:0).multiplyScalar(1.7);
        }
        const gate=uniforms.polarGate.value;
        gate.w=0;
        const here=orbit?null:localSite(frame[1]);
        const town=uniforms.cityCentre.value;
        town.w=0;
        if(here?.city){
            town.set(here.up[0]*radius-origin.x,here.up[1]*radius-origin.y,here.up[2]*radius-origin.z,1);
            uniforms.streetEast.value.fromArray(here.east);
            const map=uniforms.streets;
            if(map.value?.userData.city!==here.city.i){
                map.value?.dispose();
                const sheet=new T.DataTexture(townPlan(here.city).field,planSize,planSize,T.RedFormat);
                sheet.userData.city=here.city.i;
                sheet.magFilter=sheet.minFilter=T.LinearFilter;
                sheet.needsUpdate=true;
                map.value=sheet;
            }
        }
        if(here?.name==='nordpolen'||view.inside&&here?.name==='agartha'){
            const d=siteOffset(here,0,view.inside?29:27);
            gate.set(d[0]*radius-origin.x,d[1]*radius-origin.y,d[2]*radius-origin.z,view.inside?2.04:9.71);
            gate.x+=11*d[0];gate.y+=11*d[1];gate.z+=11*d[2];
        }
        uniforms.localObserver.value.copy(camera.position);
        const clearance=orbit?h:h-remoteGround(frame[1]);
        if(!view.diving)updateLand(up,clearance,h);
        const close=!view.diving&&up.y<=oceanCap&&clearance<100&&h<4000;
        const inhabited=!view.diving&&up.y<=oceanCap&&clearance<620;
        exhibit(camera,frame[1],inhabited);
        if(close&&!cover)cover=rockField(scene,uniforms,sea,optics);
        cover?.(up,close);
        const harbourView=!view.diving&&up.y>oceanCap&&h<120&&(Math.hypot(up.x,up.z)*radius<38||coastInView(up.x*radius,up.z*radius));
        if(!nature&&(inhabited||harbourView||uniforms.life?.player))nature=biosphere(scene,uniforms,sea,optics);
        nature?.(up,inhabited,uniforms.clockS?.value??0,clearance,camera,harbourView);
        if(close&&clearance<7&&!litter)litter=forestLitter(scene,uniforms,sea);
        litter?.(camera,close&&clearance<7&&!here?.city);
        camera.near=Math.max(.025,(clearance-12)*.004);
        if(uniforms.life?.player&&!scene.userData.drawPilot)camera.near=Math.min(camera.near,.14);
        camera.far=h+2*radius+1024;
        camera.updateProjectionMatrix();
        // The reef and the quadtree share an origin, including the CPU
        // bounding volumes used by Three before its vertex shaders run.
        offset.set(-origin.x,radius-origin.y,-origin.z);
        lagoon.copy(limits).translate(offset);
        const range=Math.hypot(camera.position.x-offset.x,camera.position.y-sea-offset.y,camera.position.z-offset.z);
        const pixels=uniforms.sceneSize?.value.y??720;
        let inRange=!view.inside&&visibleExtent(camera,h,range,314,46,pixels);
        if(inRange&&!lagoon.containsPoint(camera.position)){
            camera.updateMatrixWorld();
            clip.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse);
            inRange=frustum.setFromProjectionMatrix(clip).intersectsBox(lagoon);
        }
        if(inRange&&!prior.equals(offset)){
            for(const [box,centre] of bounds)box.center.copy(centre).add(offset);
            prior.copy(offset);
        }
        if(inRange!==nearCoast){
            nearCoast=inRange;
            for(const mesh of coast)mesh.visible=nearCoast;
        }
        scene.userData.placeBoat?.(camera,(distance)=>!view.inside&&visibleExtent(camera,h,distance,14,12,pixels));
        return nearCoast;
    };
}
