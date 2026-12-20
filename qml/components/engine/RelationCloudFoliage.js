// Colour and coverage of thirteen generated specimens and four surface tiles. The corresponding
// relief and tissue channels are inferred from the same registered texels.
// Each species has its own mip chain. No adjacent tree can leak into a tip.
import * as T from '../../knowledge-cell/vendor/three.module.js';

import {equipment} from './RelationCloudEquipment.js';
import {astronomerSkin} from './RelationCloudAstronomer.js';
import {projectGaussian,gaussianFragment} from './RelationCloudSplats.js';

const count=17;
export const furLayer=2*count+4;
export function plantLayers(n,sheets){
    const area=n*n,layers=new Uint8Array(count*2*area*4);
    const relief=new Float32Array(area);
    const sample=(x,y)=>relief[y*n+x];
    const byte=x=>Math.round(Math.max(0,Math.min(255,x)));
    for(let k=0;k<count;k++){
        const side=k<9?3:2,cell=k<9?k:k<13?k-9:k-13;
        const pixels=sheets[k<9?0:k<13?1:2];
        const start=k*area*4;
        for(let y=0;y<n;y++)for(let x=0;x<n;x++){
            const src=4*((side*n)*(Math.floor(cell/side)*n+n-1-y)+(cell%side)*n+x);
            const i=x+y*n,at=start+i*4;
            const r=pixels[src],g=pixels[src+1],b=pixels[src+2];
            // Soft white matte on the most finely divided grass and palm
            // blades is outside the actual photosynthetic tissue.
            const acid=k===3||k===5;
            const mask=acid?T.MathUtils.smoothstep(247-(r+g+b)/3,49,111):1;
            const alpha=T.MathUtils.smoothstep(pixels[src+3],acid?89:57,218)*mask;
            const a=k>=13?1:(x===0||x===n-1||y===0||y===n-1)?0:alpha;
            layers[at]=byte(r*a);layers[at+1]=byte(g*a);
            layers[at+2]=byte(b*a);layers[at+3]=byte(255*a);
            relief[i]=a*(.11+.0026*g+.00042*r);
        }
        // Slopes in the card's UV basis, roughness and transmission.
        for(let y=0;y<n;y++)for(let x=0;x<n;x++){
            const i=x+y*n,at=start+i*4,out=at+count*area*4;
            const a=layers[at+3]/255;
            const du=sample(Math.max(0,x-1),y)-sample(Math.min(n-1,x+1),y);
            const dv=sample(x,Math.max(0,y-1))-sample(x,Math.min(n-1,y+1));
            const wax=k===2||k===4?.17:0;
            layers[out]=byte(128+a*167*du);
            layers[out+1]=byte(128+a*167*dv);
            layers[out+2]=byte(255*(.72-wax-.26*relief[i]+.13*Math.abs(du)));
            layers[out+3]=byte(255*(.12*a+.87*relief[i]));
        }
    }
    return layers;
}

function arrayMap(data,n,depth=2*count){
    const tex=new T.DataArrayTexture(data,n,n,depth);
    tex.generateMipmaps=true;
    tex.magFilter=T.LinearFilter;
    tex.minFilter=T.LinearMipmapLinearFilter;
    tex.needsUpdate=true;
    return tex;
}

// The last sixteen layers share the plant sampler, but each swatch has
// independent mipmaps. Inset the extraction to exclude neighbouring cells.
export function surfaceLayers(n,plants,pixels){
    if(!pixels)return plants;
    const stride=n*n*4,all=new Uint8Array(plants.length+16*stride);
    all.set(plants);
    const cell=n+8,span=4*cell;
    for(let i=0;i<16;i++){
        const left=(i%4)*cell+4,top=(i>>2)*cell+4;
        for(let y=0;y<n;y++){
            const start=((top+y)*span+left)*4;
            all.set(pixels.subarray(start,start+n*4),plants.length+i*stride+y*n*4);
        }
    }
    return all;
}

export async function botanicalAtlas(uniforms){
    uniforms.botany={value:null};
    uniforms.specimenMaps={value:null};
    function asset(file,type){
        return new Promise((ok,fail)=>{
            const r=new XMLHttpRequest();
            r.open('GET',new URL('./RelationCloud'+file,import.meta.url).href);
            r.responseType=type;r.onload=()=>ok(r.response);r.onerror=fail;r.send();
        });
    }
    async function read(name,side,n,height=side*n){
        const blob=await asset(name+'.png','blob');
        const bitmap=await createImageBitmap(blob,{colorSpaceConversion:'none'});
        try{
            const w=side*n;
            const ctx=new OffscreenCanvas(w,height).getContext('2d',{willReadFrequently:true});
            ctx.drawImage(bitmap,0,0,w,height);
            return ctx.getImageData(0,0,w,height).data;
        }finally{bitmap.close();}
    }
    // Normalize separately photographed elevations to a shared ground
    // plane. Retain the silhouettes on the CPU for intersecting the views.
    uniforms.reliefMaps={value:null};
    const relief=Promise.all([read('Specimens',1,1280),read('Bazaar',1,1280),read('Tavern',1,1280)]).then(images=>{
        const n=512,atlas=new Uint8Array(24*4*n*n);
        for(let l=0;l<24;l++){
            const src=images[l<16?0:l<20?1:2],cols=l<16?4:2,w=1280/cols;
            const tx=l%cols*w,ty=Math.floor(l%(cols*cols)/cols)*w;
            let x0=w,x1=0,y0=w,y1=0;
            for(let y=2;y<w-2;y++)for(let x=2;x<w-2;x++){
                const k=4*((ty+y)*1280+tx+x);
                if(Math.max(src[k],src[k+1],src[k+2])<39)continue;
                x0=Math.min(x,x0);x1=Math.max(x,x1);y0=Math.min(y,y0);y1=Math.max(y,y1);
            }
            if(x1<=x0||y1<=y0)throw Error('EMPTY_ELEVATION');
            for(let y=0;y<n;y++)for(let x=0;x<n;x++){
                const ix=tx+x0+Math.round(x*(x1-x0)/(n-1)),iy=ty+y1-Math.round(y*(y1-y0)/(n-1));
                const k=4*(iy*1280+ix),i=4*((l*n+y)*n+x);
                atlas[i]=src[k];atlas[i+1]=src[k+1];atlas[i+2]=src[k+2];
                atlas[i+3]=Math.min(255,Math.max(0,Math.max(src[k],src[k+1],src[k+2])-9)*12);
            }
        }
        uniforms.reliefMaps.value=arrayMap(atlas,n,24);
    }).catch(()=>console.warn('Missing image hulls. Keeping the geometry pass.'));
    // Retain only the cloth around each torso in the GPU array. Decode a
    // sheet at a time. The same decoded bytes supply the T-pose textures.
    // The full T poses feed the point renderer. The cloth crops remain
    // available for the geometry fallback when a sheet cannot be decoded.
    const portraits=[];
    Object.defineProperty(uniforms,'portraits',{value:portraits,configurable:true});
    function portrait(i,data,n,height=n){
        const map=new T.DataTexture(new Uint8Array(data.buffer),n,height);
        if(i===9||i===10||i>=12)map.anisotropy=4;
        map.generateMipmaps=true;map.magFilter=T.LinearFilter;
        map.minFilter=T.LinearMipmapLinearFilter;map.needsUpdate=true;
        portraits[i]=map;
    }
    const wizard=read('Stargazer',1,1536,1024).then(rgba=>portrait(9,rgba,1536,1024))
        .catch(()=>console.warn('Missing astronomer elevations.'));
    const head=read('StargazerHead',1,1536,1024).then(rgba=>portrait(10,rgba,1536,1024))
        .catch(()=>console.warn('Using the full-length astronomer sheet for the face.'));
    const augur=read('Augur',1,1536,1024).then(rgba=>portrait(11,rgba,1536,1024))
        .catch(()=>console.warn('Using the full-length Roman sheet for the face.'));
    const profile=read('StargazerSide',1,1536,1024).then(rgba=>portrait(12,rgba,1536,1024))
        .catch(()=>console.warn('Using the point figure without the side plate.'));
    const swatches=read('StargazerMaterials',1,1254).then(rgba=>portrait(13,rgba,1254))
        .catch(()=>console.warn('Using the point figure without costume materials.'));
    const citizens=read('Citizens',1,1254).then(rgba=>portrait(14,rgba,1254))
        .catch(()=>console.warn('Missing citizen portraits. Keeping the original costume figures.'));
    const contact=asset('StargazerContact.bin','arraybuffer').catch(()=>null);
    async function fabrics(n){
        const side=1254,src=new OffscreenCanvas(side,side).getContext('2d',{willReadFrequently:true});
        const dest=new OffscreenCanvas(n,n).getContext('2d',{willReadFrequently:true});
        for(let i=0;i<9;i++){
            try{
                const rgba=await read('Cast'+i,1,side);
                portrait(i,rgba,side);
                src.putImageData(new ImageData(rgba,side,side),0,0);
                for(let j=0;j<8;j++){
                    const u=(j%4+.5)*.25,v=j<4?.17:.65;
                    dest.drawImage(src.canvas,(u-.025)*side,v*side,.05*side,.145*side,j*n/8,i*n/9,n/8,n/9);
                }
            }catch{console.warn('Missing cloth sheet',i+1);}
        }
        return dest.getImageData(0,0,n,n).data;
    }
    async function heraldry(n){
        const src=new OffscreenCanvas(n,n).getContext('2d',{willReadFrequently:true});
        const out=new OffscreenCanvas(n,n).getContext('2d',{willReadFrequently:true});
        for(let i=0;i<4;i++){
            try{
                src.putImageData(new ImageData(await read('Gear'+i,1,n),n,n),0,0);
                for(let j=0;j<6;j++){
                    const [x,y,a,b]=equipment[6*i+j].slice(5);
                    out.drawImage(src.canvas,(512*(j%3)+x-a)*n/1536,(512*Math.floor(j/3)+y-b)*n/1024,
                        2*a*n/1536,2*b*n/1024,j*n/6,i*n/4,n/6,n/4);
                }
            }catch{console.warn('Missing heraldry sheet',i+1);}
        }
        return out.getImageData(0,0,n,n).data;
    }
    const cast=Promise.all([read('Faces',1,1024),read('Fauna',1,1024),read('Zodiac',1,1024),fabrics(1024),heraldry(1024),read('Field0',1,1024),read('Field1',1,1024),read('Astronomer',1,1024),
        read('WoodlandFauna',1,1024).catch(()=>null)]).then(images=>{
        if(!images.at(-1))images.pop();
        const n=1024,atlas=new Uint8Array(images.length*4*n*n);
        images.forEach((rgba,i)=>atlas.set(rgba,i*4*n*n));
        uniforms.specimenMaps.value=arrayMap(atlas,n,images.length);
    }).catch(()=>{
        console.warn('Portrait atlas unavailable. Using baked colours.');
        uniforms.specimenMaps.value=arrayMap(new Uint8Array(32),1,8);
    });
    try{
        const n=288;
        const [leaves,low,wood,surfaces]=await Promise.all([read('Foliage',3,n),read('Understory',2,n),
            read('Woodland',2,n),read('Swatches',4,n+8).catch(()=>null)]);
        const all=surfaceLayers(n,plantLayers(n,[leaves,low,wood]),surfaces);
        uniforms.botany.value=arrayMap(all,n,all.length/(4*n*n));
    }catch{
        // A missing file must not make all tree crowns disappear.
        console.warn('Plant atlas unavailable. Using fallback leaf silhouettes.');
        const n=32,b=new Uint8Array(n*n*36);
        for(let i=0;i<9*n*n;i++){
            const u=(i%n+.5)/n-.5,v=(Math.floor(i/n)%n+.5)/n-.5;
            if(6*u*u+4*v*v<1)b.set([76,118,53,255],4*i);
        }
        uniforms.botany.value=arrayMap(plantLayers(n,[b,b,b]),n);
    }
    const [visibility]=await Promise.all([contact,cast,relief,wizard,head,augur,profile,swatches,citizens]);
    // Prepare the one player mesh during scene loading, before the flight
    // clock starts. Switching to third person must never rebuild the mesh.
    if(portraits[9]&&portraits[10]&&portraits[12]&&portraits[13]){
        Object.defineProperty(uniforms,'astronomer',{value:astronomerSkin(visibility),configurable:true});
    }
}

export const surfaceShader=`
    uniform highp sampler2DArray botany;
    bool hasSurfaces(){return textureSize(botany,0).z>=${count*2+16};}
    // Layer index in row order on Swatches. Fold the horizontal coordinate
    // of directed materials only. Roof courses, fur and feathers face down.
    vec3 surfaceAt(vec2 st,float layer){
        vec2 uv=1.-abs(fract(.5*st)*2.-1.);
        if(layer==2.||(layer>=4.&&layer<=7.))uv.y=fract(st.y);
        return textureGrad(botany,vec3(uv,${2*count}.+layer),dFdx(st),dFdy(st)).rgb;
    }
`;
export const plantShader=surfaceShader+`
    const float plantCount=${count}.;
    // Reflect alternate repetitions and derive LOD before folding.
    vec3 groveTexture(vec2 st,float layer){
        vec2 area=max(abs(dFdx(st)),abs(dFdy(st)));
        float level=clamp(log2(max(.001,max(area.x,area.y)*280.)),0.,6.);
        vec2 coord=.019+.962*abs(fract(.5*st)*2.-1.);
        return textureLod(botany,vec3(coord,layer),level).rgb;
    }
    vec4 sprayAt(vec2 st,float layer){
        vec4 c=texture(botany,vec3(st,layer));
        float pixel=max(length(dFdx(st)),length(dFdy(st)));
        float dense=smoothstep(.008,.113,pixel);
        // Keep subpixel twigs and grass while filtering the spaces between.
        float low=layer==5.?.185:layer==8.?.14:.18;
        float cutoff=mix(.43,low,dense);
        if(c.a<cutoff)discard;
        return vec4(c.rgb/max(c.a,.015),c.a);
    }
    vec3 foldNormal(vec3 pos,vec3 n,vec2 st,vec2 slope){
        vec3 dx=dFdx(pos),dy=dFdy(pos);
        vec2 s=dFdx(st),t=dFdy(st);
        vec3 a=cross(dy,n),b=cross(n,dx);
        vec3 U=a*s.x+b*t.x,V=a*s.y+b*t.y;
        float scale=inversesqrt(max(1.e-16,max(dot(U,U),dot(V,V))));
        return normalize(n+(U*slope.x+V*slope.y)*scale*sign(dot(a,dx)));
    }
`;

// Sub-centimetre fibres lifted from the image on folded foliage. Sample the
// actual triangles in UV space. Keep the angular footprint from the existing
// Gaussian projector and the wind function from the opaque pass.
export const leafWind=`
    uniform vec4 windTrack;
    uniform float rainCloud;
    void swayLeaf(inout vec3 p,float time,float seed,float sway){
        float speed=length(windTrack.zw);
        float drive=12.*atan(speed/12.);
        sway*=.55+.28*drive+.75*rainCloud;
        p.xz+=windTrack.zw*(drive/max(speed,.001))*(.005+.012*rainCloud)*max(p.y,0.)*sway;
        p.x+=.018*p.y*sin(1.7*time+seed+p.y*.47)*sway;
        p.z+=.011*p.y*sin(2.2*time+seed+p.x)*sway;
    }
`;
export function leafFibres(scene,uniforms){
    const limit=8192,last=new T.Vector3(Infinity,0,0),point=new T.Vector3(),matrix=new T.Matrix4();
    const pool=new WeakMap(),nearest=[];
    const shape=new T.InstancedBufferGeometry();
    shape.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3));
    shape.setIndex([0,1,2,2,3,0]);
    const names=['centre','across','along','dye'];
    const attrs=names.map(name=>{
        const attr=new T.InstancedBufferAttribute(new Float32Array(limit*3),3);
        shape.setAttribute(name,attr.setUsage(T.DynamicDrawUsage));
        return attr;
    });
    const material=new T.ShaderMaterial({transparent:true,depthWrite:false,
        uniforms:{...uniforms,exposure:{value:new T.Vector3(1,1,1)}},
        vertexShader:projectGaussian+leafWind+`
            uniform float clockS;
            uniform vec3 solarVector;
            uniform vec4 observer;
            uniform mat4 grovePV;
            uniform sampler2D groveMap;
            uniform float seaLevel;
            attribute vec3 centre,across,along,dye;
            void main(){
                vec3 p=centre;
                swayLeaf(p,clockS,dot(instanceMatrix[3].xyz,vec3(.817,.48,.37)),1.);
                vec4 pos=instanceMatrix*vec4(p,1.);
                vec4 eye=viewMatrix*pos;
                gl_Position=projectionMatrix*eye;
                if(eye.z>=-.025){gl_Position=vec4(3.,3.,3.,1.);return;}
                vec3 n=normalize(cross(across,along));
                mat3 axes=mat3(viewMatrix)*mat3(instanceMatrix)*mat3(across,along,n*.0011);
                float a=projectSplat(eye,axes);
                vec3 q=(grovePV*vec4(pos.xyz-vec3(0.,seaLevel,0.),1.)).xyz*.5+.5;
                float light=1.-.7*step(textureLod(groveMap,q.xy,0.).x+.00062,q.z);
                float day=smoothstep(-.16,.33,dot(observer.xyz,solarVector));
                float face=abs(dot(normalize(mat3(instanceMatrix)*n),solarVector));
                float sun=day*(.39+light*(.42+.66*face));
                pigment=vec4(dye*sqrt(.037+sun),.44*a*(1.-smoothstep(1.05,2.4,length(eye.xyz))));
            }`,fragmentShader:gaussianFragment});
    const mesh=new T.InstancedMesh(shape,material,limit);
    mesh.name='Leaf fibres';mesh.count=0;mesh.visible=false;mesh.frustumCulled=false;
    mesh.instanceMatrix.setUsage(T.DynamicDrawUsage);
    scene.add(mesh);
    function samples(g,image){
        if(pool.has(g))return pool.get(g);
        const {width:n,data}=image,pts=g.attributes.position,arr=[];
        const a=new T.Vector3(),b=new T.Vector3(),p=new T.Vector3(),normal=new T.Vector3();
        let seed=8149;
        const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
        const sprays=g.userData.sprays;
        for(const {first,cols,steps,layer} of sprays){
            for(let i=0;i<Math.ceil(5300/sprays.length);i++){
                const s=rand(),t=rand(),u=s*(cols-1),v=t*steps;
                const j=first+Math.floor(u)+Math.floor(v)*cols;
                const k=4*((layer*n+Math.floor(t*n))*n+Math.floor(s*n));
                if(data[k+3]<216)continue;
                const f=u%1,h=v%1,base=f>h?j+1:j+cols;
                p.fromBufferAttribute(pts,j);
                a.fromBufferAttribute(pts,base).sub(p);
                b.fromBufferAttribute(pts,j+cols+1).sub(p);
                p.addScaledVector(a,Math.abs(f-h)).addScaledVector(b,Math.min(f,h));
                b.sub(a);
                if(f<=h){point.copy(a);a.copy(b);b.copy(point);}
                normal.crossVectors(a,b).normalize();
                const lift=(rand()-.5)*.006;
                p.addScaledVector(normal,lift);
                a.setLength(.00075+.0011*rand());b.setLength(.002+.004*rand());
                const tint=(.81+.47*rand())/data[k+3];
                arr.push(p.x,p.y,p.z,a.x,a.y,a.z,b.x,b.y,b.z,data[k]*tint,data[k+1]*tint,data[k+2]*tint);
            }
        }
        const result=new Float32Array(arr);
        pool.set(g,result);
        return result;
    }
    return (world,camera,changed)=>{
        const image=uniforms.botany?.value?.image;
        if(!camera||!image){mesh.visible=false;last.x=Infinity;return;}
        if(!changed&&last.distanceToSquared(camera.position)<.22**2)return;
        last.copy(camera.position);nearest.length=0;
        for(const src of world.children){
            if(!src.visible||!['fern','sorrel','rosette','thicket'].includes(src.name))continue;
            for(let j=0;j<src.count;j++){
                point.fromArray(src.instanceMatrix.array,16*j+12);
                const d=point.distanceToSquared(last);
                if(d<3.2**2)nearest.push({d,j,src});
            }
        }
        nearest.sort((a,b)=>a.d-b.d);mesh.count=0;
        const perPlant=Math.floor(limit/Math.min(6,nearest.length||1));
        for(const {src,j} of nearest.slice(0,6)){
            src.getMatrixAt(j,matrix);
            const arr=samples(src.geometry,image);
            const count=Math.min(perPlant,arr.length/12);
            for(let i=0;i<count;i++){
                const k=12*Math.floor(i*(arr.length/12)/count);
                for(let c=0;c<4;c++){
                    const u=k+c*3;
                    attrs[c].setXYZ(mesh.count,arr[u],arr[u+1],arr[u+2]);
                }
                mesh.setMatrixAt(mesh.count++,matrix);
            }
        }
        mesh.visible=mesh.count>0;
        if(mesh.visible)for(const attr of [...attrs,mesh.instanceMatrix]){
            attr.clearUpdateRanges();attr.addUpdateRange(0,mesh.count*attr.itemSize);
            attr.needsUpdate=true;
        }
    };
}
