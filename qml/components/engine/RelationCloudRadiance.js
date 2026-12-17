import * as T from '../../knowledge-cell/vendor/three.module.js';

import {plantShader} from './RelationCloudFoliage.js';

// Integrate the scale and bias of Schlick Fresnel over the GGX distribution.
// The axes are N.V and perceptual roughness. Shared by all biome instances.
function environmentBRDF(){
    const n=48,count=128,table=new Uint8Array(n*n*2);
    for(let y=0;y<n;y++){
        const a=((y+.5)/n)**2,a2=a*a;
        for(let x=0;x<n;x++){
            const nv=(x+.5)/n,vx=Math.sqrt(1-nv*nv);
            let scale=0,bias=0;
            for(let i=0;i<count;i++){
                const t=(i+.5)/count;
                const nh=Math.sqrt((1-t)/(1+(a2-1)*t));
                const vh=nv*nh+vx*Math.sqrt(1-nh*nh)*Math.cos(2.39996323*i);
                const nl=2*vh*nh-nv;
                if(nl<=0)continue;
                const g=2*nl/(nl*Math.sqrt(nv*nv*(1-a2)+a2)+nv*Math.sqrt(nl*nl*(1-a2)+a2));
                const w=g*vh/nh,f=(1-vh)**5;
                scale+=w*(1-f);bias+=w*f;
            }
            const j=2*(x+y*n);
            table[j]=Math.min(255,Math.round(scale*255/count));
            table[j+1]=Math.min(255,Math.round(bias*255/count));
        }
    }
    const tex=new T.DataTexture(table,n,n,T.RGFormat);
    tex.magFilter=tex.minFilter=T.LinearFilter;
    tex.needsUpdate=true;
    return tex;
}

// Six small views of the static neighbourhood. Alpha is directional coverage,
// allowing the animated sky to fill holes even when the probe is not updated.
// A dedicated diffuse shader cannot sample the target it is rendering into.
export function localRadiance(uniforms,world){
    uniforms.specularTable={value:environmentBRDF()};
    uniforms.nearField={value:null};
    uniforms.probeOrigin={value:new T.Vector4()};
    const origin=uniforms.probeOrigin.value;
    const eye=new T.Vector3(),prior=new T.Vector3(),sun={value:new T.Vector3()};
    let probe,capture,area;
    function create(){
        const map=new T.WebGLCubeRenderTarget(64,{
            generateMipmaps:true,minFilter:T.LinearMipmapLinearFilter,
            type:uniforms.colourType?.value??T.UnsignedByteType
        });
        probe=new T.CubeCamera(.23,26,map);
        for(const face of probe.children)face.layers.enable(1);
        capture=new T.ShaderMaterial({
            uniforms:{sun,botany:uniforms.botany},side:T.DoubleSide,
            vertexShader:`
                attribute vec3 paint;
                attribute float botanical;
                varying vec3 card;
                uniform vec3 sun;
                varying vec3 reflectedLight;
                void main(){
                    vec3 n=normalize(mat3(instanceMatrix)*normal);
                    card=vec3(uv,botanical);
                    reflectedLight=paint*paint*(.17+1.09*max(0.,dot(n,sun)));
                    gl_Position=projectionMatrix*viewMatrix*instanceMatrix*vec4(position,1.);
                }`,
            fragmentShader:plantShader+`
                varying vec3 reflectedLight,card;
                void main(){
                    if(card.z>.5)sprayAt(card.xy,card.z-1.);
                    gl_FragColor=vec4(reflectedLight,1.);
                }`
        });
        uniforms.nearField.value=map.texture;
    }
    return (renderer,camera,site,direction)=>{
        if(!site||!['roman','wine','greek','oasis'].includes(site.kind)||!camera){
            origin.w=0;
            return;
        }
        eye.copy(camera.position);
        if(site===area&&origin.w&&prior.distanceToSquared(eye)<16&&sun.value.dot(direction)>.998)return;
        if(!probe)create();
        probe.position.copy(eye);
        sun.value.copy(direction);
        const old=renderer.getClearAlpha(),override=world.overrideMaterial;
        renderer.setClearAlpha(0);
        world.overrideMaterial=capture;
        try{
            probe.update(renderer,world);
            prior.copy(eye);area=site;
            origin.set(eye.x,eye.y,eye.z,1);
        }finally{
            world.overrideMaterial=override;
            renderer.setClearAlpha(old);
        }
    };
}

export const reflectionLight=`
    uniform samplerCube nearField;
    uniform sampler2D specularTable;
    uniform vec4 probeOrigin;
    vec3 incoming(vec3 r,vec3 up,vec3 ground,float rough,float day,vec3 point){
        float h=dot(r,up);
        vec3 zenith=mix(vec3(.12,.34,.73),vec3(.39,.46,.60),rough);
        vec3 sky=mix(paintLight(horizon()),zenith,smoothstep(.02,.77,h));
        vec3 env=mix(ground,sky,smoothstep(-.06-.37*rough,.09+.37*rough,h));
        float distanceM=length(point-probeOrigin.xyz);
        if(probeOrigin.w>.5&&distanceM<15.){
            // Approximate parallax on a sphere about the captured viewpoint.
            vec3 delta=point-probeOrigin.xyz;
            float b=dot(r,delta);
            vec3 dir=r*(sqrt(max(.001,b*b+256.-dot(delta,delta)))-b)+delta;
            vec4 field=textureLod(nearField,dir,rough*5.7);
            float weight=1.-smoothstep(6.,15.,distanceM);
            env=env*(1.-weight*field.a)+weight*field.rgb;
        }
        return env*(vec3(.012,.026,.067)+day*vec3(1.,.972,.926));
    }
    vec3 environmentSpec(vec3 env,vec3 f0,float nv,float rough){
        vec2 brdf=texture2D(specularTable,vec2(nv,rough)).rg;
        return env*(f0*brdf.x+brdf.y);
    }
`;
