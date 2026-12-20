import * as T from '../../knowledge-cell/vendor/three.module.js';

import {precipitationPhase} from './RelationCloudInterception.js';
import {strike} from './RelationCloudFields.js';
import {waterAt} from './RelationCloudThermodynamics.js';
import {thermalWind,coastWater,wave,transport} from './RelationCloudMatter.js';

// The analytic ocean has no depth attachment. Both the main sky and
// integration of rain, haze and mist must stop at the same near root.
export const seaIntersection=`
    float seaRange(vec4 eye,vec3 d,float r){
        float h=eye.w;
        float b=(r+h)*dot(eye.xyz,d);
        float c=h*(2.*r+h);
        float disc=b*b-c;
        if(b>=0.||disc<0.||h<=0.)return -1.;
        return c/(sqrt(disc)-b);
    }
`;

// One update per frame. The coastal shadow projection needs a positive
// elevation even at night (moon fill). Direct irradiance, atmospheric
// scattering, vegetation, water and the light probe share the true sun.
export function sunPosition(target,phase){
    return target.set(-.48,.51-.37*(phase?.y??0)-.99*(phase?.x??0),-.85).normalize();
}
export function worldLighting(){
    const solarVector={value:new T.Vector3()},shoreKey={value:new T.Vector3()};
    const shadowSlope={value:new T.Vector2()},coastDetail={value:1};
    const wetLayer={value:new T.Vector4()},snowFraction={value:0};
    const weatherFX={value:new T.Vector2()},rainCloud={value:0},visibilityM={value:68000};
    const rainSamples={value:1};
    // xy is the integral of a varying wind in metres. zw is its
    // instantaneous velocity. A gust must not displace a cloud by
    // velocity * scene age. Both preview cameras share the scene clock.
    const windTrack={value:new T.Vector4()},coastRipple={value:new T.Vector4()};
    // Temperature affects the capillary layer. The offshore solver and
    // buoyancy still use the underlying sea, even below an icy skin.
    const coastPhase={value:new T.Vector3(0,0,coastWater.index)};
    let short=wave(180,4,coastWater),fine=wave(310,4,coastWater),last='';
    const bolt={value:new T.Vector4()};
    function update(phase,weather,height,diving,t=0,storm=null,probe=null,preset=null){
        const id=probe?[probe.T,probe.p,probe.S].join('/'):'';
        if(id!==last){
            const medium=probe&&waterAt(probe.T,probe.p,probe.S);
            const sea=probe?transport(medium):coastWater;
            short=wave(180,4,sea);fine=wave(310,4,sea);
            coastPhase.value.set(medium?.ice??0,medium?.vapour??0,sea.index);
            last=id;
        }
        const y=.51-.37*phase.y;
        sunPosition(solarVector.value,phase);
        shoreKey.value.set(-.48,y,-.85).normalize();
        shadowSlope.value.set(-.48/y,-.85/y);
        const wet=diving?0:1-T.MathUtils.smoothstep(height,850,1420);
        const a=t*.19,b=t*.49;
        const contrast=8*Math.max(0,solarVector.value.y)-1.2;
        const breeze=thermalWind(292,contrast,.43);
        const vx=.86*breeze.along-.51*breeze.across,vz=.51*breeze.along+.86*breeze.across;
        // The selected illumination is a boundary condition for the
        // run. Evaluate its mean integral directly so replay and seek
        // do not depend on frame order or accumulated roundoff.
        const along=vx*t,across=vz*t;
        windTrack.value.set(along+2.7*Math.sin(a)+.41*Math.sin(b),
            across+1.68*(1-Math.cos(a))+.31*Math.sin(b),
            vx+.513*Math.cos(a)+.2009*Math.cos(b),vz+.3192*Math.sin(a)+.1519*Math.cos(b));
        const cell=storm?.meteo;
        strike(bolt.value,cell?null:storm,t);
        if(cell||preset){
            const {east=0,north=0}=cell??preset.air;
            const {driftE=0,driftN=0}=cell??preset;
            windTrack.value.set(.496139*driftE+.868243*driftN,.868243*driftE-.496139*driftN,
                .496139*east+.868243*north,.868243*east-.496139*north);
        }else if(storm){
            const gust=.26*storm.wind;
            windTrack.value.x+=t*gust;windTrack.value.z+=gust;
        }
        const strength=(1-coastPhase.value.x-coastPhase.value.y)*
            (1-Math.exp(-.6*(windTrack.value.z**2+windTrack.value.w**2)));
        coastRipple.value.set(short.omega*t%(2*Math.PI),fine.omega*t%(2*Math.PI),
            strength*Math.exp(-2*short.decay),strength*Math.exp(-2*fine.decay));
        visibilityM.value=Math.max(10,storm?.visibility??(weather==='dimma'?190:weather==='snö'?1800:weather==='regn'?4800:weather==='klart'?106000:68000));
        const rate=cell?(cell.rain??0)/24:preset?.air.rate??(weather==='regn'?6:weather==='snö'?2:0);
        rainCloud.value=Math.min(1,Math.sqrt(Math.max(0,rate)/6));
        snowFraction.value=cell||storm?precipitationPhase(storm.T,
            storm.rh/100,cell?.localPressure??storm.low*100).snow:weather==='snö'?1:0;
        const moisture=preset?.film;
        const liquid=rainCloud.value*(1-snowFraction.value);
        const snow=cell?.snowWater??moisture?.frozen??0;
        wetLayer.value.set(cell?.leafFilm??moisture?.film[0]??liquid,cell?.woodFilm??moisture?.film[1]??liquid,
            cell?.soilFilm??moisture?.film[2]??liquid,1-Math.exp(-snow/1.35));
        weatherFX.value.set(wet*rainCloud.value,weather==='dimma'?wet:0);
        // The rising near plane hides most nearby particles during ascent.
        // Thin out the ensemble, retaining the represented area per volume.
        rainSamples.value=1-.8*T.MathUtils.smoothstep(height,450,850);
    }
    function coast(camera,level,visible,range){
        const {x,y,z}=camera.position;
        const distance=range??Math.hypot(x,y-level,z);
        coastDetail.value=visible?1-T.MathUtils.smoothstep(distance,88,176):0;
        return coastDetail.value>0;
    }
    return {uniforms:{wetLayer,snowFraction,visibilityM,bolt,solarVector,shoreKey,shadowSlope,coastDetail,weatherFX,rainCloud,rainSamples,windTrack,coastRipple,coastPhase},update,coast};
}

// Time-dependent world-space ensemble inside a camera-relative cell. The
// precipitation flux and mixed phase are diagnostic. Drawing fewer samples
// never changes the water budget. Streak length is speed × exposure.
export function precipitation(scene,uniforms){
    const geometry=new T.InstancedBufferGeometry();
    geometry.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3));
    geometry.setIndex([0,1,2,2,3,0]);
    // Two overlapping sampling volumes. A uniform sparse 21 m cube
    // almost never contained a resolved drop within a metre of the eye.
    const capacity=20480;
    geometry.instanceCount=capacity;
    uniforms.rainSamples??={value:1};
    uniforms.localLids={value:0};
    const material=new T.ShaderMaterial({uniforms,transparent:true,depthWrite:false,side:T.DoubleSide,
        vertexShader:`
            uniform float clockS,seaLevel,snowFraction,localLids,rainSamples,rainCloud;
            uniform sampler2D rainLid;
            uniform vec4 observer,windTrack;
            uniform vec3 coastOffset;
            uniform vec2 phase,sceneSize;
            varying float light,flake;
            varying vec3 eyeRay,centre,halfPath;
            float hash11(float p){
                p=fract(p*.1031);p*=p+33.33;p*=p+p;
                return fract(p);
            }
            void main(){
                float id=float(gl_InstanceID)+1.;
                vec3 seed=vec3(hash11(id),hash11(id+5009.),hash11(id+10061.));
                flake=step(hash11(id+15053.)+.000001,snowFraction);
                // Atlas et al. terminal velocity, D in metres. Stratified
                // sampling of small and large rain and a slower snow branch.
                float D=mix(.00038,.00345,seed.y*seed.y);
                float speed=mix(9.65-10.3*exp(-600.*D),.55+1.04*seed.y,flake);
                vec3 up=observer.xyz;
                vec3 right=normalize(cross(up,abs(up.z)<.94?vec3(0.,0.,1.):vec3(0.,1.,0.)));
                vec3 back=cross(right,up);
                vec3 drift=right*windTrack.x+back*windTrack.y;
                vec3 flow=right*windTrack.z+back*windTrack.w;
                float theta=1.84*clockS+6.283*seed.x;
                drift+=flake*(.21*right*sin(theta)+.14*back*cos(1.7*theta));
                flow+=flake*(.3864*right*cos(theta)-.43792*back*sin(1.7*theta));
                vec3 travel=drift-up*(speed*clockS);
                float nearVolume=1.-step(.5,mod(id,4.));
                float span=mix(21.,6.,nearVolume);
                vec3 p=mod(span*seed+travel-cameraPosition+.5*span,span)-.5*span;
                vec3 velocity=flow-up*speed;
                float dist=length(p);
                vec3 island=cameraPosition-coastOffset+p;
                float gap=observer.w+dot(p,up);
                if(localLids>.5&&max(abs(island.x),abs(island.z))<72.){
                    vec4 roof=texture2D(rainLid,island.xz/144.+.5);
                    float floorY=dot(roof.rg,vec2(65.28,.255));
                    float leafY=dot(roof.ba,vec2(65.28,.255));
                    if(hash11(id+20761.)<.56)floorY=max(floorY,leafY);
                    gap=island.y-seaLevel-floorY;
                }
                gl_Position=vec4(0.,0.,-2.,1.);
                if(gap<=0.||dist>span*.48||dist<.14)return;
                const float exposure=.0125;
                // Edge contact collapses a streak to a small outward glint.
                float lifetime=gap/speed;
                float splash=(1.-flake)*(1.-smoothstep(.0,exposure,lifetime));
                vec3 q=mat3(viewMatrix)*p;
                vec3 dq=mat3(viewMatrix)*velocity*(.5*exposure)*(1.-splash);
                // Clip shutter time [-1,1] at contact and at the moving
                // near plane before dividing either endpoint by depth.
                float nearZ=1.0001*projectionMatrix[3].z/(projectionMatrix[2].z-1.);
                float t0=-1.,t1=min(1.,2.*lifetime/exposure);
                if(-q.z+abs(dq.z)<=nearZ)return;
                if(dq.z>0.)t1=min(t1,(-nearZ-q.z)/dq.z);
                if(dq.z<0.)t0=max(t0,(-nearZ-q.z)/dq.z);
                if(t1<=t0)return;
                float fraction=.5*(t1-t0);
                q+=dq*(.5*(t0+t1));
                dq*=fraction;

                // Mean volume flux E[pi D^3 v / 6] = 2.622e-8 m^4/s
                // for this diameter law, hence 63.57 drops/m^3 at 6 mm/h.
                // Samples scale as sqrt(rate), area takes the other factor.
                // Snow retains a representative flake size.
                float count=mix(15360.,5120.,nearVolume);
                float weight=mix(63.57*rainCloud*span*span*span/count,1.,flake)/rainSamples;
                float radius=mix(.5*D,.003+.003*seed.z,flake)+.005*splash;
                float area=weight*radius*radius;
                vec2 focal=vec2(projectionMatrix[0].x,projectionMatrix[1].y);
                float pixel=-2.*q.z/(sceneSize.y*focal.y);
                float width=sqrt(area+.64*pixel*pixel);
                float support=1.414214*width;
                vec2 limit=(1.+abs(projectionMatrix[2].xy))/focal;
                if(any(greaterThan(abs(q.xy)-abs(dq.xy),
                    limit*(-q.z+abs(dq.z)+support)+support)))return;

                // Project both ends. The largest projected sphere bounds
                // the swept kernel even off axis and with lens shift.
                vec3 first=q-dq,last=q+dq;
                vec2 a=first.xy/-first.z,b=last.xy/-last.z;
                vec2 axis=b-a;
                float len=length(axis);
                axis=len>1.e-7?axis/len:vec2(0.,1.);
                float bound=support*max(length(vec3(a,1.))/max(.001,-first.z-support),
                    length(vec3(b,1.))/max(.001,-last.z-support));
                vec2 corner=position.y<0.?a:b;
                corner+=bound*(position.y*axis+position.x*vec2(-axis.y,axis.x));
                eyeRay=vec3(corner,-1.)*(position.y<0.?-first.z:-last.z);
                centre=q/width;halfPath=dq/width;
                gl_Position=projectionMatrix*vec4(eyeRay,1.);
                float fade=1.-smoothstep(.32*span,.48*span,dist);
                // Blend the near and far ensembles in the overlap.
                fade*=mix(smoothstep(1.54,2.77,dist),1.,nearVolume);
                light=(.56+.42*seed.x)*fade*smoothstep(.14,.46,dist)*(1.-.85*phase.x);
                light*=mix(.24+.32*seed.y,.92,flake)+.24*splash;
                light*=fraction*area/(width*width);
            }`,
        fragmentShader:`
            varying float light,flake;
            varying vec3 eyeRay,centre,halfPath;
            // Integrate max(0, 1 - r*r/2) during the open shutter.
            // Its area is pi for every speed, including a stationary centre.
            float exposureMean(float x2,float y,float h){
                if(h<.0001)return max(0.,1.-.5*(x2+y*y));
                float k=max(0.,2.-x2),chord=sqrt(k);
                float a=max(y-h,-chord),b=min(y+h,chord);
                return max(0.,b-a)*max(0.,k-(a*a+a*b+b*b)/3.)/(4.*h);
            }
            void main(){
                // The distance from a sightline to a moving centre is
                // |cross(ray, centre + t * halfPath)|. This preserves
                // perspective speed even for motion along the camera Z axis.
                vec3 ray=normalize(eyeRay);
                vec3 path=cross(ray,halfPath),delta=cross(ray,centre);
                float h=length(path);
                vec3 axis=h>0.?path/h:vec3(0.);
                float y=dot(delta,axis);
                vec3 across=delta-y*axis;
                float core=exposureMean(dot(across,across),y,h);
                gl_FragColor=vec4(mix(vec3(.78,.89,1.08),vec3(.98,.995,1.),flake),light*core);
            }`});
    const drops=new T.Mesh(geometry,material);
    drops.visible=false;drops.frustumCulled=false;drops.renderOrder=5;scene.add(drops);
    material.forceSinglePass=true;
    return (wet,coastal,distance)=>{
        uniforms.localLids.value=coastal&&distance<125?1:0;
        drops.visible=wet>.001;
        geometry.instanceCount=drops.visible?Math.ceil(capacity*uniforms.rainSamples.value*Math.min(1,wet)):0;
    };
}

// Two incommensurate showers. Each impact sends out a decaying wavelet.
export const precipitationField=`
    uniform vec2 weatherFX;
    uniform vec4 wetLayer;
    uniform float snowFraction;
    vec2 rippleSlope(vec2 p,float t){
        vec2 tile=floor(p);
        vec3 h=fract(vec3(tile.xyx)*vec3(.1031,.1030,.0973));
        h+=dot(h,h.yzx+33.33);
        h=fract((h.xxy+h.yzz)*h.zyx);
        float age=fract(t*1.41+h.z);
        vec2 x=fract(p)-.5-(h.xy-.5)*.24;
        float r=length(x),s=r-age*.36;
        return x*(sin(s*117.)*exp(-abs(s)*28.)*(1.-age)*(1.-smoothstep(.29,.38,r))/max(r,.001));
    }
    vec2 rain(vec2 p,float t){
        if(weatherFX.x<.001)return vec2(0.);
        return (1.-snowFraction)*weatherFX.x*(rippleSlope(p*1.63,t)+rippleSlope(p*2.39+7.,t*1.14));
    }
`;
