// Local, camera-sorted anisotropic Gaussian ellipses, sharing the opaque
// scene depth buffer. Capture provenance is in RelationCloudCaptured.js.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {exhibits,radius,siteOffset,remoteGround,localSite} from './RelationCloudPlanet.js';

export const projectGaussian=`
    varying vec2 offset;
    varying vec4 pigment;
    float projectSplat(vec4 center,mat3 axes){
        // Jacobian of the perspective divide in pixel units.
        vec2 focal=vec2(640.*projectionMatrix[0][0],360.*projectionMatrix[1][1])/(-center.z);
        vec3 u=vec3(1.,0.,-center.x/center.z)*axes*focal.x;
        vec3 v=vec3(0.,1.,-center.y/center.z)*axes*focal.y;
        float a=dot(u,u),b=dot(v,u),c=dot(v,v);
        float det0=max(0.,a*c-b*b);
        a+=.26;c+=.26;
        float k=sqrt(max(.00001,a*c-b*b));
        mat2 root=mat2(a+k,b,b,c+k)/sqrt(a+c+2.*k);
        offset=position.xy*3.;
        gl_Position.xy+=clamp(root*offset,vec2(-220.),vec2(220.))*gl_Position.w/vec2(640.,360.);
        return min(1.,sqrt(det0)/k);
    }`;

const vertexShader=`
    attribute vec3 mu,sigma;
    attribute vec4 spin,rgba;
    ${projectGaussian}
    vec3 rotate3(vec3 a){
        vec4 q=normalize(spin);
        return a+2.*cross(q.yzw,cross(q.yzw,a)+q.x*a);
    }
    void main(){
        vec4 center=modelViewMatrix*vec4(mu,1.);
        gl_Position=projectionMatrix*center;
        if(center.z>=-.025){gl_Position=vec4(3.,3.,3.,1.);return;}
        mat3 axes=mat3(modelViewMatrix)*mat3(rotate3(vec3(sigma.x,0.,0.)),
            rotate3(vec3(0.,sigma.y,0.)),rotate3(vec3(0.,0.,sigma.z)));
        float opacity=projectSplat(center,axes);
        pigment=vec4(rgba.rgb,rgba.a*opacity);
    }`;
export const gaussianFragment=`
    uniform vec3 exposure;
    varying vec2 offset;
    varying vec4 pigment;
    void main(){
        float alpha=pigment.a*exp(-.5*dot(offset,offset));
        if(alpha<.0039)discard;
        vec3 lit=exposure*pigment.rgb;
        gl_FragColor=vec4(lit*lit,alpha);
    }`;


// Short fibres and fragments of fallen leaves. Seed each triangle in
// planet coordinates. Height, tint and length follow the soil image,
// with the actual terrain as their base, even at a cube-face seam.
export function forestLitter(scene,uniforms,sea){
    const limit=24576,geo=new T.InstancedBufferGeometry();
    geo.setIndex([0,1,2,0,2,3]);
    geo.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3));
    const roots=new T.InstancedBufferAttribute(new Float32Array(limit*4),4).setUsage(T.DynamicDrawUsage);
    const normals=new T.InstancedBufferAttribute(new Int16Array(limit*3),3,true).setUsage(T.DynamicDrawUsage);
    geo.setAttribute('seeded',roots);geo.setAttribute('slope',normals);
    const vertexShader=projectGaussian+`
        attribute vec4 seeded;
        attribute vec3 slope;
        uniform vec3 solarVector;
        uniform sampler2D samplesMap,groveMap;
        uniform mat4 grovePV;
        vec3 sampleFloor(vec2 p){
            vec2 folded=abs(fract(p*.5)*2.-1.);
            return textureLod(samplesMap,.016+.468*folded,1.).rgb;
        }
        void main(){
            vec3 p=seeded.xyz,n=normalize(slope);
            float s=seeded.w;
            mat3 turn=mat3(.8,.36,-.48,-.6,.48,-.64,0.,.8,.6);
            vec3 w=turn*n;
            w*=w;w*=w;w/=dot(w,vec3(1.));
            vec3 st=.60*(turn*p);
            vec3 leaf=w.x*sampleFloor(st.zy)+w.y*sampleFloor(st.xz)+w.z*sampleFloor(st.xy);
            float height=dot(leaf,vec3(.29,.57,.14));
            float lengthM=.007+.017*height+.006*s;
            vec3 ref=abs(n.y)<.9?vec3(0.,1.,0.):vec3(1.,0.,0.);
            vec3 b=normalize(cross(n,ref));
            vec3 spine=b*cos(s*35.)+cross(n,b)*sin(s*35.);
            vec3 t=normalize(spine+n*(.18+.65*s));
            vec3 h=cross(n,spine);
            float width=.001+.006*s*s*height;
            vec4 center=modelViewMatrix*vec4(p+n*(.002+height*.012)+t*.007,1.);
            gl_Position=projectionMatrix*center;
            if(center.z>=-.025){gl_Position=vec4(3.,3.,3.,1.);return;}
            float coverage=projectSplat(center,mat3(modelViewMatrix)*mat3(t*lengthM,h*width,n*.0014));
            vec3 L=solarVector;
            vec3 q=(grovePV*vec4(p,1.)).xyz*.5+.5;
            float sun=1.-.67*step(textureLod(groveMap,q.xy,0.).x+.00062,q.z);
            float day=smoothstep(-.16,.33,dot(normalize(p),L));
            float weight=1.-smoothstep(3.,5.4,length(center.xyz));
            vec3 light=vec3(.07,.1,.135)+day*(.32+.92*sun*max(0.,dot(n,L)));
            pigment=vec4(leaf*light*vec3(.91,.97,.72)*(.78+.61*s),coverage*weight*.72);
        }`;
    const material=new T.ShaderMaterial({vertexShader,fragmentShader:gaussianFragment,
        uniforms:{...uniforms,exposure:{value:new T.Vector3(1,1,1)}},transparent:true,depthWrite:false});
    const mesh=new T.Mesh(geo,material);
    mesh.name='Forest litter';mesh.frustumCulled=false;mesh.visible=false;
    mesh.position.y=sea;scene.add(mesh);
    const tiles=scene.getObjectByName('Planet'),last=new T.Vector3(Infinity,0,0);
    const a=new T.Vector3(),b=a.clone(),c=a.clone(),n=a.clone(),eye=a.clone();
    return (camera,active)=>{
        mesh.visible=false;
        if(!active||!camera||!tiles||!uniforms.samplesReady?.value)return;
        eye.copy(camera.position).sub(mesh.position);
        if(eye.distanceToSquared(last)>1){
            last.copy(eye);
            let count=0;
            for(const tile of tiles.children){
                if(!tile.name.endsWith('/1'))continue;
                const g=tile.geometry,{position,bed,biome}=g.attributes,idx=g.index.array;
                for(let i=0;i<Math.min(g.drawRange.count,idx.length)&&count<limit;i+=3){
                    const j=idx[i];
                    if(bed.getX(j)<.49||Math.max(biome.getY(j),biome.getZ(j))<.45)continue;
                    a.fromBufferAttribute(position,j);
                    const shift=tile.position;
                    a.x+=shift.x;a.y+=shift.y-sea;a.z+=shift.z;
                    if(a.distanceToSquared(eye)>7.6*7.6)continue;
                    b.fromBufferAttribute(position,idx[i+1]).add(shift).sub(a).y-=sea;
                    c.fromBufferAttribute(position,idx[i+2]).add(shift).sub(a).y-=sea;
                    n.crossVectors(b,c);
                    const area=n.length()*.5;
                    if(!area||n.normalize().dot(uniforms.chartOrigin.value)<.77*radius)continue;
                    let seed=Math.imul(a.x*4096,1724759)^Math.imul(a.y*4096,8762351)^Math.imul(a.z*4096,17141467)^idx[i+1];
                    const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
                    const samples=Math.floor(area*108+random());
                    for(let k=0;k<samples&&count<limit;k++){
                        const s=Math.sqrt(random()),t=random()*s,u=s-t;
                        roots.setXYZW(count,a.x+b.x*t+c.x*u,a.y+b.y*t+c.y*u,a.z+b.z*t+c.z*u,random());
                        normals.setXYZ(count++,n.x,n.y,n.z);
                    }
                }
            }
            geo.instanceCount=count;
            if(count)roots.needsUpdate=normals.needsUpdate=true;
        }
        mesh.visible=geo.instanceCount>0;
    };
}

export function capture(encoded){
    const bytes=atob(encoded),count=bytes.length/17;
    if(!Number.isInteger(count)||!count||count>50000)throw Error('SPLAT_SIZE');
    const data=new Float32Array(count*14);
    for(let i=0,k=0;i<bytes.length;i+=17,k+=14){
        for(let c=0;c<3;c++){
            const word=bytes.charCodeAt(i+2*c)+256*bytes.charCodeAt(i+2*c+1);
            data[k+c]=(word<<16>>16)/32767;
            data[k+3+c]=2**(bytes.charCodeAt(i+6+c)/14-19);
        }
        for(let c=0;c<4;c++){
            data[k+6+c]=bytes.charCodeAt(i+9+c)/255;
            data[k+10+c]=bytes.charCodeAt(i+13+c)/128-1;
        }
    }
    return packedVolume(data);
}

// Shared camera-space depth bins for measured objects and image hulls.
export function packedVolume(data,surface=null,span=1){
    const count=data.length/14;
    const geometry=new T.InstancedBufferGeometry();
    geometry.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3));
    geometry.setIndex([0,1,2,0,2,3]);geometry.instanceCount=count;
    const opaque=surface?.depthWrite&&!surface.transparent;
    const sorted=new T.InstancedInterleavedBuffer(opaque?data:new Float32Array(data.length),14)
        .setUsage(opaque?T.StaticDrawUsage:T.DynamicDrawUsage);
    for(const [name,n,k] of [['mu',3,0],['sigma',3,3],['rgba',4,6],['spin',4,10]])
        geometry.setAttribute(name,new T.InterleavedBufferAttribute(sorted,n,k));
    const exposure=new T.Vector3(1,1,1);
    const material=surface??new T.ShaderMaterial({vertexShader,fragmentShader:gaussianFragment,uniforms:{exposure:{value:exposure}},
        transparent:true,depthTest:true,depthWrite:false});
    const mesh=new T.Mesh(geometry,material);
    mesh.frustumCulled=false;
    if(opaque)return mesh;
    const previous=new T.Vector3(),forward=new T.Vector3(),inverse=new T.Quaternion();
    const counts=new Int32Array(4096),bins=new Uint16Array(count);
    mesh.userData.sort=camera=>{
        camera.getWorldDirection(forward).applyQuaternion(inverse.copy(mesh.quaternion).invert());
        if(forward.dot(previous)>.99998)return;
        previous.copy(forward);counts.fill(0);
        const {x,y,z}=forward;
        for(let i=0,k=0;i<count;i++,k+=14){
            const depth=x*data[k]+y*data[k+1]+z*data[k+2];
            const bin=Math.max(0,Math.min(4095,2048-Math.round(1940*depth/span)));
            bins[i]=bin;counts[bin]++;
        }
        let offset=0;
        for(let j=0;j<counts.length;j++){const c=counts[j];counts[j]=offset;offset+=14*c;}
        for(let i=0,k=0;i<count;i++,k+=14){
            const j=bins[i],start=counts[j];counts[j]+=14;
            for(let c=0;c<14;c++)sorted.array[start+c]=data[k+c];
        }
        sorted.needsUpdate=true;
    };
    return mesh;
}

export function collections(scene,uniforms,sea){
    const cache=new Map();
    let dataset,loading;
    return (camera,normal,active)=>{
        for(const m of cache.values())m.visible=false;
        if(!active)return;
        const site=localSite(normal);
        if(!site)return;
        for(const [name,x,z,base,scale,,,,id] of Object.values(exhibits)){
            if(name!==site.name)continue;
            const up=siteOffset(site,x,z),height=remoteGround(up);
            const axial=new T.Vector3(...up);
            const at=axial.clone().multiplyScalar(radius+height+base+scale*(id==='shell'?.183:.481));
            at.sub(uniforms.chartOrigin.value).y+=sea;
            if(at.distanceToSquared(camera.position)>(scale*42)**2)continue;
            if(!dataset){
                loading??=import('./RelationCloudCaptured.js').then(m=>{
                    dataset=m;
                    scene.userData.refreshExhibits=true;
                });
                continue;
            }
            if(!cache.has(id)){
                const obj=capture(dataset[id]);
                obj.name='3DGS '+id;
                obj.position.copy(at);
                const east=new T.Vector3(...site.east),south=east.clone().cross(axial).normalize();
                obj.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(east.crossVectors(axial,south),axial,south));
                obj.rotateX(Math.PI);
                if(id==='demosthenes')obj.rotateY(Math.PI);
                obj.scale.setScalar(scale);
                scene.add(obj);cache.set(id,obj);
            }
            const m=cache.get(id);m.visible=true;
            const phase=uniforms.phase?.value;
            const f=1-.78*(phase?.x??0);
            m.material.uniforms.exposure.value.set(f,f*(1-.09*(phase?.y??0)),f*(1-.19*(phase?.y??0)));
            m.userData.sort(camera);
        }
    };
}
