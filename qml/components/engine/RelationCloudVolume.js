import * as T from '../../knowledge-cell/vendor/three.module.js';

// Henyey–Greenstein phase, relative to isotropic scattering. Incoming
// and outgoing directions are both reversed (eye to sample, sample to lamp).
export const phaseFunction=`
    float scatteringPhase(float cosine,float g){
        float s=1.+g*g-2.*g*clamp(cosine,-1.,1.);
        return (1.-g*g)*inversesqrt(s*s*s);
    }`;

// Optical depth is dimensionless. Callers integrate in metres or in
// object radii with extinction per radius. The series also works in thin gas.
export const transport=`
    // The solid noise texture has 64 texels per repeat. Filter by physical
    // support in texture coordinates, whether a segment is in metres,
    // parsecs, or fractions of the object's radius.
    float volumeLod(float footprint){
        return max(0.,log2(max(.001,64.*footprint)));
    }
    void transfer(inout vec3 light,inout float trans,vec3 emitted,float tau){
        float through=exp(-tau);
        float integrated=tau<.002?1.-.5*tau:(1.-through)/tau;
        light+=trans*emitted*integrated;
        trans*=through;
    }`;

// A layer maps incident radiance I to source + transmission * I.
// Ordered composition groups adjacent layers without commuting them. The
// three bands can have very different optical depths in absorbing tissue.
export const bandTransport=`
    struct BandLayer { vec3 source; vec3 through; };
    BandLayer bandLayer(vec3 sourceFn, vec3 depth){
        vec3 t=exp(-depth);
        vec3 absorb=mix(1.-t,depth*(1.-depth*(.5-depth/6.)),lessThan(depth,vec3(.008)));
        return BandLayer(sourceFn*absorb,t);
    }
    BandLayer ordered(BandLayer front, BandLayer rear){
        return BandLayer(front.source+front.through*rear.source, front.through*rear.through);
    }
    vec3 incoming(BandLayer layer, vec3 background){
        return layer.source+layer.through*background;
    }`;

// Back-trace a parcel through three transverse shear flows. Each displacement
// is independent of its own axis (unit Jacobian), so even thin filaments
// keep their volume. The signed clock is sampled directly, without drift.
export const advection=`
    vec3 advect(vec3 p,float time,float stretch){
        p.x-=stretch*(sin(p.y+time)-sin(p.y));
        p.z-=stretch*(sin(p.x-.71*time)-sin(p.x));
        p.y-=stretch*(cos(p.z+time*.83)-cos(p.z));
        return p;
    }`;

export const plume=advection+`
    uniform vec4 windTrack;
    // Excess temperature decays with entrainment over 2.6 m.
    // Integrate v dv/dh = g ΔT/(T+ΔT), ambient air at 293 K.
    // Stokes settling relative to the carrier for 1 µm radius soot.
    float smokeSpeed(float h){
        const float settle=2.*1.e-12*1799.*9.81/(9.*1.81e-5);
        float temp=293.+38.*exp(-h/2.6);
        return sqrt(.64+2.*9.81*2.6*log(331./temp))-settle;
    }
    float smokeAge(float h){
        return (h/6.)*(1./smokeSpeed(0.)+4./smokeSpeed(.5*h)+1./smokeSpeed(h));
    }
    // Backtrace the emission time from height and conserve scalar flux
    // through the widening cross section. Temperatures are model inputs.
    float soot(highp sampler3D field,vec3 q,float time,float ds){
        float h=q.y;
        if(h<=.12||h>=5.)return 0.;
        float v=smokeSpeed(h);
        float age=smokeAge(h);
        float width=.109+.182*h;
        vec2 drift=.32*windTrack.zw*age;
        vec3 parcel=vec3((q.xz-drift)/width,2.4*(age-time));
        float sigma=.289*ds/width;
        vec3 curl=textureLod(field,parcel*.081,volumeLod(.081*sigma)).xyz-.5;
        vec3 rolled=advect(parcel+.94*curl,.83*age,.54);
        float r2=dot(rolled.xy,rolled.xy);
        if(r2>5.)return 0.;
        float mixing=textureLod(field,rolled*.27+.15*curl,volumeLod(.27*sigma)).g;
        float core=exp(-.93*r2)*(.19+1.62*smoothstep(.15,.83,mixing+.38*curl.z));
        return .25*core*smoothstep(.12,.48,h)*(1.-smoothstep(3.,5.,h))/(v*width*width);
    }
`;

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
