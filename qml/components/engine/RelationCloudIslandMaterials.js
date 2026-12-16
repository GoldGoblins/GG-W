// Procedural material tiles for @strand. Generated once on the current GPU.
// The mip chain filters fine grain as the projected footprint gets larger.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {coastalSamples} from './RelationCloudIslandSamples.js';
import {cloudVolume} from './RelationCloudIslandClouds.js';

function filteredField(bytes,w,h,format,wrapT){
    const map=new T.DataTexture(bytes,w,h,format);
    map.wrapS=T.MirroredRepeatWrapping;
    map.wrapT=wrapT;
    map.minFilter=T.LinearMipmapLinearFilter;
    map.magFilter=T.LinearFilter;
    map.generateMipmaps=true;
    map.onUpdate=()=>{map.image.data=null;};
    map.needsUpdate=true;
    return map;
}

// A row of periodic grids fits in the unused alpha channel of the bake
// seed. A duplicate last column and row let one linear tap interpolate all
// four corners, including across the seam of each different frequency.
const grids=[];
function grid(w,h=w){
    const x=grids.reduce((sum,g)=>sum+g.w+1,0);
    if(x+w>=512||h>=512)throw RangeError('Island material grid');
    grids.push({x,w,h});
    return 'vec3('+w+'.,'+h+'.,'+x+'.)';
}

// Stamp short tapered blades into a periodic texture once per scene.
// This visits only covered texels, not every nearby stem for every pixel.
function materialSeed(fibres){
    const n=512,pixels=new Uint8Array(n*n*4);
    let seed=87316;
    const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
    for(let i=0;i<pixels.length;i+=4){
        pixels[i]=46+42*random();pixels[i+1]=60+70*random();
    }
    for(let b=0;b<3400;b++){
        const x=n*random(),z=n*random(),angle=random()*Math.PI*2;
        for(let i=0;i<5;i++){
            const a=angle+i*2.39,c=Math.cos(a),s=Math.sin(a);
            const reach=7+random()*15,curl=random()*8-4,age=random();
            for(let j=0;j<reach;j++){
                const t=j/reach,u=j*c-curl*t*t*s,v=j*s+curl*t*t*c;
                const w=1.36*(1-t)+.3;
                for(let l=-w;l<=w;l+=.74){
                    const ix=Math.floor(x+u-l*s)&511,iz=Math.floor(z+v+l*c)&511;
                    const k=4*(ix+iz*n);
                    pixels[k]=60+91*t+55*age+23*l;
                    pixels[k+1]=age*255;
                }
            }
        }
    }
    // Share one periodic fractal across stone, surf and high wisps.
    // Precompute each cubic interpolation weight once per axis. Feeding
    // this into the bake avoids seven expanded six-octave shader loops.
    const weights=new Float32Array(n),lo=new Uint16Array(n),hi=new Uint16Array(n);
    const field=new Float32Array(n*n);
    for(let scale=5,amp=.433;scale<192;scale=2*scale+1,amp*=.58){
        for(let i=0;i<n;i++){
            const p=(i+.5)*scale/n,k=Math.floor(p),t=p-k;
            lo[i]=k;hi[i]=(k+1)%scale;
            weights[i]=t*t*(3-2*t);
        }
        for(let y=0;y<n;y++){
            const a=n*lo[y],b=n*hi[y],v=weights[y];
            for(let x=0;x<n;x++){
                const i=lo[x],j=hi[x],u=weights[x];
                const top=fibres[a+i]*(1-u)+fibres[a+j]*u;
                const bottom=fibres[b+i]*(1-u)+fibres[b+j]*u;
                field[y*n+x]+=amp*(top*(1-v)+bottom*v);
            }
        }
    }
    for(let i=0;i<field.length;i++)pixels[4*i+2]=Math.min(255,Math.round(field[i]));
    for(const {x,w,h} of grids){
        for(let j=0;j<=h;j++){
            const start=n*j+x,row=n*(j%h);
            for(let i=0;i<=w;i++)pixels[4*(start+i)+3]=fibres[row+i%w];
        }
    }
    const map=new T.DataTexture(pixels,n,n,T.RGBAFormat);
    map.wrapS=map.wrapT=T.RepeatWrapping;
    map.minFilter=map.magFilter=T.LinearFilter;
    map.needsUpdate=true;
    return map;
}

const bake=`
    varying vec2 uv0;
    uniform sampler2D fibres;
    uniform int layer;
    uniform sampler2D materialSeed;
    float seed(vec2 i,vec2 size){
        return texture2D(fibres,(mod(i,size)+.5)/512.).r;
    }
    float noiseAt(vec2 uv,vec3 grid){
        vec2 p=fract(uv)*grid.xy;
        vec2 tap=floor(p)+smoothstep(vec2(0.),vec2(1.),fract(p));
        return texture2D(materialSeed,(tap+vec2(.5+grid.z,.5))/512.).a;
    }
    float fractal(vec2 p){return texture2D(materialSeed,p).b;}
    // Distances to two nearest irregular sites in a periodic field.
    vec2 cells(vec2 p,float scale){
        vec2 q=p*scale,i=floor(q),f=fract(q);
        vec2 d=vec2(4.);
        for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){
            vec2 k=vec2(float(x),float(y)),id=mod(i+k,vec2(scale));
            vec2 r=k+.1+.8*vec2(seed(id,vec2(512.)),seed(id+76.,vec2(512.)))-f;
            float w=dot(r,r);
            d=vec2(min(d.x,w),min(d.y,max(d.x,w)));
        }
        d=sqrt(d);
        return vec2(d.x,d.y-d.x);
    }
    vec4 stone(vec2 uv,float grit){
        vec2 a=uv+.155*vec2(fractal(uv+.57),fractal(uv));
        float n=fractal(a),l=fractal(2.*a);
        vec2 fault=cells(a,5.);
        float crack=1.-smoothstep(.0,.032+.077*l,fault.y);
        float strata=abs(fract(uv.y*13.+uv.x*3.+1.32*n+.51*l)-.5);
        float flake=smoothstep(.03,.33,strata);
        float hole=smoothstep(.64,.94,noiseAt(uv,${grid(91)})*.63+grit*.37);
        float base=.42*n+.38*l+.115*flake-.18*crack-.12*hole+.085*grit;
        float relief=.52*n+.31*l+.13*flake-.28*crack-.091*hole;
        vec2 normal=vec2(dFdx(relief),dFdy(relief));
        return vec4(.5-2.85*normal,base,grit);
    }
    vec4 timber(vec2 uv,float grit){
        // Along-grain fibres curl around knots. A separate low-frequency
        // channel bleaches weather-exposed wood and varies reed bundles.
        vec2 q=uv*vec2(3.,7.),id=floor(q);
        vec2 offset=vec2(seed(id,vec2(3.,7.)),seed(id+2.,vec2(3.,7.)))-.5;
        vec2 d=fract(q)-.5-.36*offset;
        float r=length(d*vec2(1.,1.4));
        float knot=exp(-r*r*49.)*smoothstep(.1,.42,offset.y);
        float warp=noiseAt(uv,${grid(3,8)});
        vec2 p=uv+vec2(0.,.042*warp+.008*noiseAt(uv,${grid(7,23)})+.18*d.y*knot);
        float strand=noiseAt(p,${grid(7,177)});
        float saw=noiseAt(p,${grid(21,309)});
        float lines=sin(6.283185*(p.y*41.+.48*noiseAt(p,${grid(3,30)})));
        float fibre=.33*noiseAt(p,${grid(4,38)})+.31*strand+.20*saw+.16*grit;
        float split=(1.-smoothstep(.085,.18,strand))*smoothstep(.43,.64,noiseAt(p,${grid(9,93)}));
        float ring=cos(179.*r)*knot;
        return vec4(fibre+.105*lines-.36*split-.32*knot+.19*ring,
                    strand*.68+.32*saw,warp,split+.58*knot);
    }
    vec4 surf(vec2 uv){
        vec2 a=uv+.09*vec2(fractal(uv+.31),fractal(uv));
        vec2 bubbles=cells(a,16.);
        float spume=1.-smoothstep(.045,.28,bubbles.y);
        float lens=1.-smoothstep(.008,.113,cells(a,7.).y);
        float h=noiseAt(a,${grid(15,31)})+.47*noiseAt(a,${grid(27,63)})+
            .24*noiseAt(a,${grid(53,117)})+.12*noiseAt(a,${grid(109,221)});
        return vec4(.5+2.6*vec2(dFdx(h),dFdy(h)),lens,spume);
    }
    // Pack the fine reticulate veins and high wisps with the ground
    // cover. All four signals are filtered at their own projected scale.
    vec4 meadowSky(vec2 uv,float grit){
        float bend=.12*(uv.x-.5)*sin(uv.y*3.14)+.008*noiseAt(uv,${grid(17)});
        vec2 mesh=cells(uv+vec2(bend,.004*grit),34.);
        float vein=1.-smoothstep(.012,.115,mesh.y);
        float pulp=.19+.36*noiseAt(uv,${grid(92)})+.21*grit+.29*vein;
        return vec4(texture2D(materialSeed,uv).rg,pulp,fractal(uv+.39));
    }
    void main(){
        float grit=texture2D(fibres,uv0).r;
        if(layer==0)gl_FragColor=stone(uv0,grit);
        else if(layer==1)gl_FragColor=timber(uv0,grit);
        else if(layer==2)gl_FragColor=surf(uv0);
        else gl_FragColor=meadowSky(uv0,grit);
    }
`;

export function islandMaterials(uniforms,prepare){
    const data=coastalSamples();
    uniforms.coastGrain={value:filteredField(data.relief,128,128,T.RGBAFormat,T.MirroredRepeatWrapping)};
    uniforms.cloudField={value:cloudVolume(data.weather)};
    const layers=['basalt','heartwood','capillaries','meadowSky'];
    const targets=layers.map(key=>{
        const target=new T.WebGLRenderTarget(512,512,{depthBuffer:false,
            minFilter:T.LinearMipmapLinearFilter,generateMipmaps:true,
            wrapS:T.RepeatWrapping,wrapT:T.RepeatWrapping});
        uniforms[key]={value:target.texture};
        return target;
    });
    let material=new T.ShaderMaterial({
        uniforms:{layer:{value:0},fibres:uniforms.fibres,materialSeed:{value:null}},depthTest:false,depthWrite:false,
        vertexShader:`varying vec2 uv0;
            void main(){ uv0=uv; gl_Position=vec4(position.xy,0.,1.); }`,
        fragmentShader:bake
    });
    prepare?.(material);
    return renderer=>{
        if(!material)return;
        const seed=materialSeed(uniforms.fibres.value.image.data);
        material.uniforms.materialSeed.value=seed;
        const geometry=new T.PlaneGeometry(2,2);
        const tile=new T.Mesh(geometry,material);
        tile.frustumCulled=false;
        const camera=new T.Camera();
        for(let i=0;i<targets.length;i++){
            material.uniforms.layer.value=i;
            renderer.setRenderTarget(targets[i]);
            renderer.render(tile,camera);
        }
        renderer.setRenderTarget(null);
        geometry.dispose();material.dispose();seed.dispose();
        material=null;
    };
}
