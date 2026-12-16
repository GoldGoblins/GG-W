// A world-space cloud slab over the archipelago. X and Z repeat without
// a reflection. The vertical axis ends in clear air on both sides.
import * as T from '../../knowledge-cell/vendor/three.module.js';

const side=128,levels=24,plane=side*side,span=2048,base=113,depth=208;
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
    const map=new T.Data3DTexture(data,side,side,levels);
    map.wrapS=map.wrapT=T.RepeatWrapping;
    map.wrapR=T.ClampToEdgeWrapping;
    map.magFilter=map.minFilter=T.LinearFilter;
    map.onUpdate=()=>{map.image.data=null;};
    map.needsUpdate=true;
    return map;
}

export const atmosphere=`
    uniform highp sampler3D cloudField;
    const float cloudBase=${base}.;
    const float cloudDepth=${depth}.;
    vec2 weatherUV(vec2 x){
        return .5+(x-clockS*vec2(1.38,.49))/${span}.;
    }
    float cloudLight(vec3 x){
        vec3 l=sunDir();
        vec2 uv=weatherUV(x.xz+l.xz*((cloudBase-x.y)/l.y));
        vec2 beam=textureLod(cloudField,vec3(uv,0.),0.).gb;
        return mix(.76,1.,mix(beam.x,beam.y,dusk()));
    }
`;
export const integrateClouds=`
    // Integrate scattered light and extinction along each eye ray.
    // The projected reflection starts at the virtual eye below the water.
    vec4 cloudRay(vec3 eye,vec3 d,float glare){
        float slope=max(.0001,d.y);
        float start=max(0.,(cloudBase-eye.y)/slope);
        float end=min(2950.,(cloudBase+cloudDepth-eye.y)/slope);
        if(end<=start)return vec4(0.,0.,0.,1.);
        // Intersect concentric sampling shells, closer together near the
        // observer. At grazing angles a constant vertical step skips entire
        // cloud heads. Screen-space jitter leaves a visible weave there.
        const float spacing=1.032;
        float range=exp2(ceil(log2(max(start,1.))/log2(spacing))*log2(spacing));
        float transmission=1.,brightness=0.;
        for(int i=0;i<48;i++){
            if(range>=end)break;
            float ds=range*(spacing-1.);
            vec3 x=eye+d*range;
            float height=(x.y-cloudBase)/cloudDepth;
            vec3 uvw=vec3(weatherUV(x.xz),height);
            vec4 field=textureLod(cloudField,uvw,0.);
            if(field.r>.11){
                vec3 curl=uvw*vec3(2.16,2.16,1.54)+vec3(.27,.39,.07);
                curl.xy+=clockS*vec2(.00041,-.00018);
                float billow=textureLod(cloudField,vec3(curl.xy,abs(fract(curl.z*.5)*2.-1.)),0.).a-.5;
                float small=textureLod(cloudField,vec3(curl.xy*3.57,height),0.).a-.5;
                float density=smoothstep(.30,.87,field.r+.62*billow+.30*small);
                float beam=mix(field.g,field.b,dusk());
                float light=clamp(.21+.47*height+.81*beam-.09*density+.38*billow+.12*small,0.,1.);
                float opacity=1.-exp(-.029*ds*density);
                brightness+=transmission*opacity*light;
                transmission*=1.-opacity;
                if(transmission<.008)break;
            }
            range*=spacing;
        }
        vec3 shade=mix(vec3(.39,.485,.63),vec3(.236,.224,.368),dusk());
        vec3 white=mix(vec3(1.38,1.37,1.34),vec3(1.61,.91,.46),dusk());
        vec3 radiance=shade*(1.-transmission)+(white-shade)*brightness;
        float haze=smoothstep(380.,1870.,start);
        radiance=mix(radiance,horizon()*(1.-transmission),haze*.86);
        radiance+=white*glare*(.22+.66*transmission)*(1.-transmission);
        return vec4(.5*radiance*(1.-.94*night()),transmission);
    }
`;

// Project the volume once per eye at a lower sampling rate. The solar
// disc, stars, wisps and horizon stay at full resolution. A still camera
// may reuse a projection for up to 100 ms of cloud drift (14 cm).
export function cloudViews(uniforms,fragmentShader){
    const material=new T.ShaderMaterial({uniforms,fragmentShader,defines:{ISLAND:1},
        depthTest:false,depthWrite:false,vertexShader:`
            varying vec2 plane;
            void main(){plane=position.xy;gl_Position=vec4(plane,0.,1.);}`});
    const quad=new T.Mesh(new T.PlaneGeometry(2,2),material);
    quad.frustumCulled=false;
    const target=w=>new T.WebGLRenderTarget(w,w*9/16,{depthBuffer:false});
    const main=target(576),mirror=target(288);
    const eye=new T.Vector3(),rotation=new T.Quaternion(),light=new T.Vector2();
    let stamp=-Infinity;
    function project(renderer,camera){
        const t=uniforms.clockS.value,phase=uniforms.phase.value;
        if(Math.abs(t-stamp)<.1&&eye.equals(camera.position)&&rotation.equals(camera.quaternion)
            &&light.equals(phase))return;
        stamp=t;
        eye.copy(camera.position);rotation.copy(camera.quaternion);light.copy(phase);
        renderer.setRenderTarget(main);
        renderer.render(quad,camera);
        uniforms.reflected.value=true;
        renderer.setRenderTarget(mirror);
        renderer.render(quad,camera);
        uniforms.reflected.value=false;
        renderer.setRenderTarget(null);
    }
    return {project,material,main:{value:main.texture},mirror:{value:mirror.texture}};
}
