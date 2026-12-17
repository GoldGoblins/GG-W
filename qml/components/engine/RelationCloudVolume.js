import * as T from '../../knowledge-cell/vendor/three.module.js';

// A seamless solid texture. Each octave samples the same torus at a new
// frequency. Four independent channels for distortion, density and pores.
export function materialVolume(){
    const n=64,voxels=n*n*n,data=new Uint8Array(voxels*4);
    let seed=175121;
    const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
    const sum=new Float32Array(data.length);
    for(const [count,weight] of [[4,.43],[8,.29],[16,.17],[32,.11]]){
        const grid=Float32Array.from({length:count**3*4},random);
        const taps=[];
        for(let i=0;i<n;i++){
            const t=i*count/n,k=Math.floor(t),f=t-k;
            taps.push([4*k,4*((k+1)%count),f*f*(3-2*f)]);
        }
        let j=0;
        for(const [z,Z,h] of taps)for(const [y,Y,v] of taps){
            const a=(z*count+y)*count,b=(z*count+Y)*count;
            const c=(Z*count+y)*count,d=(Z*count+Y)*count;
            for(let i=0;i<n;i++){
                const [x,X,u]=taps[i];
                for(let l=0;l<4;l++){
                    const p=x+l,q=X+l;
                    const low=(grid[a+p]*(1-u)+grid[a+q]*u)*(1-v)+(grid[b+p]*(1-u)+grid[b+q]*u)*v;
                    const high=(grid[c+p]*(1-u)+grid[c+q]*u)*(1-v)+(grid[d+p]*(1-u)+grid[d+q]*u)*v;
                    sum[j++]+=weight*(low*(1-h)+high*h);
                }
            }
        }
    }
    for(let i=0;i<data.length;i++)data[i]=Math.min(255,Math.max(0,128+342*(sum[i]-.5)));
    const tex=new T.Data3DTexture(data,n,n,n);
    tex.wrapR=tex.wrapT=tex.wrapS=T.RepeatWrapping;
    tex.magFilter=T.LinearFilter;
    tex.minFilter=T.LinearMipmapLinearFilter;
    tex.generateMipmaps=true;
    tex.needsUpdate=true;
    return tex;
}


// Separate the four generated material samples with a guard band. A local
// URL keeps the data out of other workers and permits packaged offline use.
export function surfaceSamples(uniforms){
    uniforms.samplesMap={value:null};
    uniforms.samplesReady={value:0};
    const url=new URL('./RelationCloudSurfaces.png',import.meta.url);
    return new Promise((resolve,reject)=>{
        const request=new XMLHttpRequest();
        request.open('GET',url.href);
        request.responseType='blob';
        request.onerror=()=>reject(Error('SURFACE_READ'));
        request.onload=()=>resolve(request.response);
        request.send();
    }).then(blob=>createImageBitmap(blob,{colorSpaceConversion:'none'})).then(bitmap=>{
        const atlas=new T.Texture(bitmap);
        atlas.flipY=false;
        atlas.minFilter=T.LinearMipmapLinearFilter;
        atlas.magFilter=T.LinearFilter;
        atlas.needsUpdate=true;
        atlas.onUpdate=()=>bitmap.close();
        uniforms.samplesMap.value=atlas;
        uniforms.samplesReady.value=1;
    }).catch(()=>console.warn('Surface atlas unavailable. Using procedural materials.'));
}

export const solidNoise=`
    uniform highp sampler3D strata;
    uniform sampler2D samplesMap;
    uniform float samplesReady;
    // Atlas order: forest floor, travertine, granite, shell sand.
    vec3 surfaceSample(vec2 p,vec2 cell){
        vec2 st=abs(fract(p*.5)*2.-1.);
        // Use the unwrapped coordinates for a stable mip level at folds.
        // Leave enough margin for both neighbours in the coarsest mip.
        float footprint=max(dot(dFdx(p),dFdx(p)),dot(dFdy(p),dFdy(p)));
        float lod=clamp(.5*log2(max(1.,footprint*343396.)),0.,3.9);
        return textureLod(samplesMap,cell*.5+.016+.468*st,lod).rgb;
    }
    vec3 stoneSample(vec3 pos,vec3 n,vec2 cell){
        vec3 w=n*n; w*=w;
        w/=max(.0001,dot(w,vec3(1.)));
        return w.x*surfaceSample(pos.zy,cell)+w.y*surfaceSample(pos.xz,cell)+w.z*surfaceSample(pos.xy,cell);
    }
    float grainHeight(vec3 rgbSample){return dot(rgbSample,vec3(.29,.57,.14));}
    vec3 microNormal(vec3 p,vec3 n,float h){
        vec3 dx=dFdx(p),dy=dFdy(p),a=cross(dy,n),b=cross(n,dx);
        float det=dot(dx,a);
        vec3 slope=sign(det)*(dFdx(h)*a+dFdy(h)*b)/max(1.e-9,abs(det));
        return normalize(n-slope/(1.+length(slope)*1.3));
    }
    const mat3 twist3=mat3(.8,.36,-.48, -.6,.48,-.64, 0.,.8,.6);
    vec4 solidAt(vec3 p){
        return texture(strata,twist3*p)-.5;
    }
`;
