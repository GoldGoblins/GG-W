// Image-based set dressing. For a turntable, intersect the occupied
// horizontal runs of the two perpendicular pairs of silhouettes at each
// height. For the single-view atlas use an explicitly estimated thickness.
// Rows are anchored at the feet in metres. No camera-space backgrounds.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {plume,transport} from './RelationCloudVolume.js';
import {projectGaussian,packedVolume} from './RelationCloudSplats.js';

const sizes=[
    [1.32,.81,.97],[.74,.81,.57],[.77,.97,.56],[1.44,1.05,1.06],
    [1.86,1.65,1.52],[1.1,.61,.41],[.75,.46,.54],[.79,.65,.55],
    [2.83,2.52,1.54],[1.69,1.28,.97],[1.76,1.84,.22],[3.14,1.95,1.63],
    [1.82,1.36,1.34],[2.46,2.76,.18],[1.32,.92,.89],[2.47,1.56,.52],
    [3.04,2.81,1.93],null,null,null,[8.6,10.6,8.35]
];
const leaf=id=>id<5||id===6||id===7||id===15;
export function reconstruct(id,{width:n,data},fine=false){
    const [w,h,d]=sizes[id],multi=id>=16,plant=leaf(id);
    const rows=fine?(multi?104:plant?42:58):(multi?72:plant?25:38),cols=rows;
    const raw=[];
    const pixel=(l,u,v)=>4*((l*n+Math.floor(n*v))*n+Math.floor(n*u));
    let state=id+251;
    const noise=()=>((state=Math.imul(state,1664525)+1013904223>>>0)>>>8)/16777216;
    for(let j=0;j<rows;j++){
        const v=(j+.5)/rows;
        // Outside-in carving. Use the opposing view as a second vote
        // because small signs and plants can move between elevations.
        const edges=[0,0,0,0];
        if(multi)for(let f=0;f<4;f++){
            for(let k=0;k<cols;k++){
                const t=(k+.5)/cols;
                if(data[pixel(id+f,t,v)+3]<125||data[pixel(id+(f+2)%4,1-t,v)+3]<125)continue;
                edges[f]=.5-t;break;
            }
        }
        const faces=multi?4:plant?3:id===10||id===13?1:4;
        for(let f=0;f<faces;f++){
            const angle=plant?f*Math.PI/3:f*Math.PI/2,c=Math.cos(angle),s=Math.sin(angle);
            const a=plant?w:f%2?d:w,b=plant?d:f%2?w:d;
            const layer=multi?id+f:id;
            for(let i=0;i<cols;i++){
                const u=(i+.5)/cols,k=pixel(layer,u,v);
                if(data[k+3]<60)continue;
                const x=(u-.5)*a;
                const albedo=(data[k]+data[k+1]+data[k+2])/765;
                let z;
                if(multi){
                    z=b*edges[(f+1)%4];
                    if(id===16&&f===0&&v>.44&&v<.67&&Math.abs(u-.5)<.37)z-=.45;
                    z+=.032*albedo;
                    if(id===20){
                        // Recess dark windows and project lit timbers and eaves.
                        z+=.105*T.MathUtils.smoothstep(albedo,.08,.54);
                        z+=.105*Math.exp(-((v-.59)**2)/.0016);
                    }
                }else if(plant){
                    // Branches curve away from the crown. Individual leaves
                    // occupy the crown interior as well as the silhouette.
                    z=b*(.13*Math.sin(u*11+v*3+f)+.093*Math.sin(v*13-u*8+f)
                        +.038*(noise()-.5)+.07*albedo);
                }else if(id===10||id===13){
                    const jamb=T.MathUtils.smoothstep(Math.abs(u-.5),.30,.41);
                    z=b*(.23+.28*jamb+.19*albedo+.19*(v<.23?1:0));
                }else z=b*(.44+.056*albedo-.28*(u-.5)**2);
                const r=plant?1.06:.86;
                raw.push(c*x+s*z,(v-.5)*h,c*z-s*x,
                    a*r/cols,h*r/rows,plant?.042*b:.57*b/cols,
                    u,v,layer,plant?.83:1,c,s,a,h);
            }
        }
    }
    return new Float32Array(raw);
}

const detail=`
    uniform highp sampler2DArray reliefMaps;
    uniform vec3 solarVector;
    varying vec3 tile,normalW,sky,toEye;
    vec4 shade(){
        vec4 c=texture(reliefMaps,tile);
        bool plant=tile.z<4.5||tile.z==6.||tile.z==7.||tile.z==15.;
        vec3 sun=normalize(solarVector);
        float day=smoothstep(-.12,.29,dot(sun,sky));
        float N=dot(normalW,sun);
        float through=plant?.43*max(0.,-N)*(.29+.71*c.g):0.;
        vec3 illumination=vec3(.095,.12,.195)+day*(vec3(.54,.65,.77)+
            vec3(1.,.86,.68)*(.22+.89*max(N,0.))+through*vec3(1.05,1.35,.39));
        vec3 albedo=c.rgb*c.rgb;
        bool emitter=tile.z>=16.||tile.z==10.||tile.z==13.;
        float lamp=emitter?smoothstep(.86,.99,c.r)*smoothstep(.41,.78,c.g)*(1.-smoothstep(.38,.84,c.b)):0.;
        if(tile.z>=16.&&tile.z<20.&&tile.y<.46)lamp=0.;
        if(tile.z==16.)illumination+=vec3(1.63,.69,.19)*exp(-15.*length(tile.xy-vec2(.048,.61)));
        vec3 radiance=albedo*(illumination*(.67+.33*smoothstep(0.,.48,tile.y))+lamp*vec3(3.9,2.4,.74));
        float gloss=plant?.26+.52*c.g:lamp*.75+.13;
        vec3 halfway=normalize(sun+normalize(toEye));
        float highlight=pow(max(0.,dot(normalize(normalW),halfway)),mix(9.,42.,gloss));
        radiance+=day*gloss*highlight*max(0.,N)*(.085+.12*c.rgb);
        return vec4(radiance,c.a);
    }`;
const vertex=projectGaussian+`
    attribute vec3 mu,sigma;
    attribute vec4 spin,rgba;
    uniform float clockS;
    varying vec3 tile,normalW,sky,toEye;
    void main(){
        vec3 p=mu;
        bool plant=rgba.z<4.5||rgba.z==6.||rgba.z==7.||rgba.z==15.;
        if(plant)p.x+=.028*rgba.y*rgba.y*sin(clockS*1.67+mu.z*4.+mu.y);
        vec4 eye=modelViewMatrix*vec4(p,1.);
        toEye=cameraPosition-(modelMatrix*vec4(p,1.)).xyz;
        gl_Position=projectionMatrix*eye;
        if(eye.z>=-.05){gl_Position=vec4(3.,3.,3.,1.);return;}
        vec3 U=vec3(spin.x,0.,-spin.y),V=vec3(0.,1.,0.),W=cross(U,V);
        sky=normalize(mat3(modelMatrix)*V);
        normalW=normalize(mat3(modelMatrix)*(W+V*(plant?.55:.14)));
        mat3 basis=mat3(modelViewMatrix)*mat3(U,V,W);
        vec2 center=gl_Position.xy;
        // Project the footprint only. Area compensation is for translucent
        // splats and would punch holes in solid walls at grazing angles.
        projectSplat(eye,basis*mat3(sigma.x,0.,0.,0.,sigma.y,0.,0.,0.,sigma.z));
        // Project the pixel footprint back onto this Gaussian's tangent
        // plane. Retain the source texture detail even at arm's length.
        mat2 J=mat2(basis[0].xy-basis[0].z*eye.xy/eye.z,basis[1].xy-basis[1].z*eye.xy/eye.z);
        vec2 delta=(gl_Position.xy-center)/vec2(projectionMatrix[0][0],projectionMatrix[1][1]);
        vec2 duv=abs(determinant(J))>.08?inverse(J)*delta/spin.zw:vec2(0.);
        tile=vec3(clamp(rgba.xy+duv,.001,.999),rgba.z);
    }`;
const fragment=detail+`
    varying vec2 offset;
    void main(){
        if(dot(offset,offset)>2.772589)discard; // Gaussian weight below 0.25
        vec4 c=shade();
        // The Gaussian defines coverage. The cart, houses and leaves
        // themselves occlude fog; only a hole in the atlas lets light through.
        if(c.a<.32)discard;
        gl_FragColor=vec4(c.rgb,1.);
    }`;

// Low-cost multi-plane impostors use the very same elevations and scale.
const distant=`
    uniform float clockS;
    attribute float layer;
    varying vec3 tile,normalW,sky,toEye;
    void main(){
        vec3 p=position;
        if(layer<4.5||layer==6.||layer==7.||layer==15.)
            p.x+=.025*uv.y*uv.y*sin(1.67*clockS+uv.y);
        tile=vec3(uv,layer);
        normalW=normalize(instanceMatrix[2].xyz);
        sky=normalize(instanceMatrix[1].xyz);
        toEye=cameraPosition-(instanceMatrix*vec4(p,1.)).xyz;
        gl_Position=projectionMatrix*viewMatrix*instanceMatrix*vec4(p,1.);
    }`;

// The hot forge and inn flues share an instanced plume. Particle age
// follows the scene clock in both directions. Optical depth controls
// transmittance, so thin smoke disperses without an opaque grey sheet.
function chimneys(group,uniforms){
    const geometry=new T.InstancedBufferGeometry();
    geometry.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3));
    geometry.setIndex([0,1,2,0,2,3]);geometry.instanceCount=0;
    const chimney=new T.InstancedBufferAttribute(new Float32Array(24*4),4, false,24);
    const vertical=new T.InstancedBufferAttribute(new Float32Array(24*3),3,false,24);
    geometry.setAttribute('sourcePoint',chimney);
    geometry.setAttribute('vertical',vertical);
    const material=new T.ShaderMaterial({uniforms,transparent:true,depthWrite:false,
        vertexShader:projectGaussian+`
            uniform float clockS;
            uniform highp sampler3D strata;
            ${transport}
            ${plume}
            uniform vec3 solarVector;
            attribute vec4 sourcePoint;
            attribute vec3 vertical;
            void main(){
                float seed=float(gl_InstanceID);
                // Use the hearth's buoyant rise and extinction law. One
                // moving parcel per flight-time interval up the plume.
                float life=smokeAge(5.);
                float age=life*fract(seed/24.+clockS/life+.012*sourcePoint.x);
                float h=5.*age/life;
                for(int i=0;i<3;i++)h=clamp(h+(age-smokeAge(h))*smokeSpeed(h),0.,5.);
                float rad=.109+.182*h;
                vec3 right=normalize(cross(vertical,abs(vertical.z)<.87?vec3(0.,0.,1.):vec3(1.,0.,0.)));
                vec3 back=cross(right,vertical);
                vec3 breeze=right*windTrack.z+back*windTrack.w;
                vec3 v=vertical*h+breeze*(.32*age);
                vec3 q=vec3(dot(right,v),h,dot(back,v));
                float ds=smokeSpeed(h)*life/24.;
                float tau=ds*soot(strata,q,clockS,ds);
                vec4 eye=modelViewMatrix*vec4(sourcePoint.xyz+v,1.);
                gl_Position=projectionMatrix*eye;
                if(eye.z>=-.05){gl_Position=vec4(3.,3.,3.,1.);return;}
                float opacity=projectSplat(eye,mat3(rad));
                float light=smoothstep(-.17,.29,dot(vertical,solarVector));
                vec3 sun=vec3(dot(right,solarVector),dot(vertical,solarVector),dot(back,solarVector));
                float cover=rad*soot(strata,q+.64*rad*sun,clockS,ds);
                vec3 lit=mix(vec3(.092,.115,.16),vec3(.62,.56,.47)*exp(-cover),light);
                pigment=vec4(lit+vec3(.62,.21,.03)*exp(-1.7*h),opacity*sourcePoint.w*tau);
            }`,
        fragmentShader:`
            varying vec2 offset;
            varying vec4 pigment;
            void main(){
                float depth=pigment.a*exp(-.5*dot(offset,offset));
                gl_FragColor=vec4(pigment.rgb,1.-exp(-depth));
            }`});
    const mesh=new T.Mesh(geometry,material);
    mesh.frustumCulled=false;mesh.renderOrder=2;
    group.add(mesh);
    return {
        reset(){geometry.instanceCount=0;},
        add(position,up,density){
            const i=geometry.instanceCount/24;
            if(i>=24)return;
            chimney.setXYZW(i,position.x,position.y,position.z,density);
            vertical.setXYZ(i,...up);
            geometry.instanceCount+=24;
            chimney.needsUpdate=vertical.needsUpdate=true;
        }
    };
}

export function imageWorld(scene,uniforms){
    const geometry=new T.PlaneGeometry(1,1);
    const layers=new T.InstancedBufferAttribute(new Float32Array(8200),1);
    geometry.setAttribute('layer',layers);
    const cards=new T.InstancedMesh(geometry,new T.ShaderMaterial({uniforms,side:T.DoubleSide,
        vertexShader:distant,fragmentShader:detail+`
            void main(){
                vec4 c=shade();
                if(c.a<.32)discard;
                gl_FragColor=vec4(c.rgb,1.);
            }`}),layers.count);
    cards.name='Street and meadow impostors';cards.count=0;cards.frustumCulled=false;
    const material=new T.ShaderMaterial({uniforms,vertexShader:vertex,fragmentShader:fragment,
        transparent:false,depthTest:true,depthWrite:true,forceSinglePass:true});
    const group=new T.Group();
    group.add(cards);scene.add(group);
    const smoke=chimneys(group,uniforms);
    const assets=[],library=new Map(),pool=[],frame=new T.Object3D();
    const eye=new T.Vector3(Infinity,0,0),aim=new T.Vector3(),forward=new T.Vector3();
    const frustum=new T.Frustum(),pv=new T.Matrix4(),sphere=new T.Sphere();
    const yAxis=new T.Vector3(0,1,0);
    function add(id,anchor,scale=1){
        const position=anchor.position.clone().addScaledVector(yAxis.clone().applyQuaternion(anchor.quaternion),sizes[id][1]*scale*.5);
        assets.push({id,position,rotation:anchor.quaternion.clone(),scale,score:0});
    }
    function distantView(item){
        const {id,position,rotation,scale}=item;
        const [w,h,d]=sizes[id],plant=leaf(id);
        const count=plant?2:id===10||id===13?1:4;
        for(let i=0;i<count&&cards.count<layers.count;i++){
            frame.position.copy(position);frame.quaternion.copy(rotation);frame.rotateY(i*Math.PI/2);
            const width=plant?w:i%2?d:w;
            if(!plant)frame.translateZ((i%2?w:d)*scale*(id===20?.413:.395));
            frame.scale.set(width*scale,h*scale,1);
            frame.updateMatrix();cards.setMatrixAt(cards.count,frame.matrix);
            layers.setX(cards.count++,id>=16?id+i:id);
        }
    }
    function update(camera,changed){
        group.visible=!!(camera&&uniforms.reliefMaps?.value);
        if(!group.visible){eye.set(Infinity,0,0);return;}
        camera.getWorldDirection(forward);
        if(changed||eye.distanceToSquared(camera.position)>.12||forward.dot(aim)<.994){
            eye.copy(camera.position);aim.copy(forward);
            pv.multiplyMatrices(camera.projectionMatrix,pv.copy(camera.matrixWorld).invert());
            frustum.setFromProjectionMatrix(pv);
            cards.count=0;
            const close=[];
            for(const a of assets){
                const size=a.scale*Math.max(...sizes[a.id]);
                const d2=eye.distanceToSquared(a.position);
                if(d2>(size*46+6)**2)continue;
                sphere.center.copy(a.position);sphere.radius=size*1.41+Math.sqrt(d2)*.24+1;
                if(!frustum.intersectsSphere(sphere))continue;
                a.score=d2/(size*size);
                if(a.score<(a.id>=16?7:4.7)**2)close.push(a);
                else distantView(a);
            }
            close.sort((a,b)=>a.score-b.score);
            const limit=86000;
            let budget=limit;
            for(const m of pool)m.visible=false;
            for(const a of close){
                const {id,position,rotation,scale}=a;
                const span=Math.max(...sizes[id]);
                // Refine by projected size. Spend the remaining budget on a
                // coarser hull before dropping a visible object to a card.
                let key=id,data;
                for(let tier=Number(a.score<5.76&&budget>18000);tier>=0;tier--){
                    key=id+tier*24;
                    if(!library.has(key))library.set(key,reconstruct(id,uniforms.reliefMaps.value.image,!!tier));
                    data=library.get(key);
                    if(data.length/14<=budget)break;
                }
                if(data.length/14>budget){distantView(a);continue;}
                let mesh=pool.find(m=>!m.visible&&m.userData.key===key);
                if(!mesh){
                    if(pool.length>=38){
                        const i=pool.findIndex(m=>!m.visible);
                        if(i<0){distantView(a);continue;}
                        const old=pool.splice(i,1)[0];old.geometry.dispose();group.remove(old);
                    }
                    mesh=packedVolume(data,material,span);
                    mesh.userData.id=id;mesh.userData.key=key;mesh.name='Image volume '+id;group.add(mesh);pool.push(mesh);
                }
                budget-=data.length/14;
                mesh.visible=true;mesh.position.copy(position);mesh.quaternion.copy(rotation);mesh.scale.setScalar(scale);
            }
            cards.visible=cards.count>0;
            cards.instanceMatrix.needsUpdate=layers.needsUpdate=true;
            group.userData.splats=limit-budget;
        }
    }
    return {add,update,smoke,clear(){assets.length=0;smoke.reset();}};
}
