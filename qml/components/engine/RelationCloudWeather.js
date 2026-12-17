import * as T from '../../knowledge-cell/vendor/three.module.js';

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
    const weatherFX={value:new T.Vector2()},rainCloud={value:0};
    // xy is the integral of a varying wind in metres. zw is its
    // instantaneous velocity. A gust must not displace a cloud by
    // velocity * scene age. Both preview cameras share the scene clock.
    const windTrack={value:new T.Vector4()};
    function update(phase,weather,height,diving,t=0){
        const y=.51-.37*phase.y;
        sunPosition(solarVector.value,phase);
        shoreKey.value.set(-.48,y,-.85).normalize();
        shadowSlope.value.set(-.48/y,-.85/y);
        const wet=diving?0:1-T.MathUtils.smoothstep(height,850,1420);
        const a=t*.19,b=t*.49;
        windTrack.value.set(1.38*t+2.7*Math.sin(a)+.41*Math.sin(b),
            .49*t+1.68*(1-Math.cos(a))+.31*Math.sin(b),
            1.38+.513*Math.cos(a)+.2009*Math.cos(b),.49+.3192*Math.sin(a)+.1519*Math.cos(b));
        rainCloud.value=weather==='regn'?1:0;
        weatherFX.value.set(wet*rainCloud.value,weather==='dimma'?wet:0);
    }
    function coast(camera,level,visible){
        const {x,y,z}=camera.position;
        const distance=Math.hypot(x,y-level,z);
        coastDetail.value=visible?1-T.MathUtils.smoothstep(distance,88,176):0;
        return coastDetail.value>0;
    }
    return {uniforms:{solarVector,shoreKey,shadowSlope,coastDetail,weatherFX,rainCloud,windTrack},update,coast};
}

// Camera-relative wrapping box, but seeds and trajectories belong to the
// planet. The same rain falls in the detached window and in the overview.
export function precipitation(scene,uniforms){
    const geometry=new T.InstancedBufferGeometry();
    geometry.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3));
    geometry.setIndex([0,1,2,2,3,0]);
    geometry.instanceCount=4096;
    const material=new T.ShaderMaterial({uniforms,transparent:true,depthWrite:false,side:T.DoubleSide,
        vertexShader:`
            uniform float clockS;
            uniform vec4 observer,windTrack;
            uniform vec2 phase;
            varying float light;
            varying vec2 offset;
            void main(){
                float id=float(gl_InstanceID);
                vec3 seed=fract(sin((id+1.)*vec3(3.783,8.984,6.127))*2122.91);
                float speed=8.+seed.y*3.;
                vec3 drift=vec3(windTrack.x,0.,windTrack.y)*1.8;
                vec3 velocity=vec3(windTrack.z,0.,windTrack.w)*1.8;
                vec3 fall=velocity-observer.xyz*(speed+dot(observer.xyz,velocity));
                vec3 travel=drift-observer.xyz*(speed*clockS+dot(observer.xyz,drift));
                vec3 p=mod(21.*seed+travel-cameraPosition+10.5,21.)-10.5;
                vec3 v=mat3(viewMatrix)*fall;
                vec3 along=normalize(v+.000001);
                vec3 side=normalize(vec3(v.y,-v.x,.000001));
                float r=length(p);
                vec3 q=mat3(viewMatrix)*p+along*position.y*.128+side*position.x*(.0028+.00116*r);
                gl_Position=projectionMatrix*vec4(q,1.);
                offset=position.xy;
                light=(.28+.5*seed.x)*(1.-smoothstep(5.,10.,r))*smoothstep(.2,.8,r)*(1.-.85*phase.x);
            }`,
        fragmentShader:`
            varying float light;
            varying vec2 offset;
            void main(){
                float a=light*(1.-abs(offset.x))*(1.-offset.y*offset.y);
                gl_FragColor=vec4(vec3(.83,.94,1.26),a);
            }`});
    const drops=new T.Mesh(geometry,material);
    drops.visible=false;drops.frustumCulled=false;drops.renderOrder=5;scene.add(drops);
    material.forceSinglePass=true;
    return wet=>{
        drops.visible=wet>.01;
        geometry.instanceCount=drops.visible?Math.ceil(4096*wet):0;
    };
}

// Two incommensurate showers. Each impact sends out a decaying wavelet.
export const precipitationField=`
    uniform vec2 weatherFX;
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
        return weatherFX.x*(rippleSlope(p*1.63,t)+rippleSlope(p*2.39+7.,t*1.14));
    }
`;
