import * as T from '../../knowledge-cell/vendor/three.module.js';
import {plantBlock,plantDetail,herbarium,fieldNoise} from './RelationCloudFlora.js';

// One stem rotation, then the organ's local response about its own
// attachment. A leaf remains connected to its stalk at all wind speeds.
// The view, reflected view and sun all evaluate the same deformation.
const vertex=`
    attribute vec3 joint,tissue;
    attribute vec4 pigment;
    uniform vec4 plantWind;
    uniform vec3 eastward,southward;
    uniform float clockS,flex,tipHeight;
    #if defined(BEACH) || defined(REEF)
        uniform vec3 coastOffset;
        uniform float seaLevel;
        uniform vec2 shadowSlope;
        uniform bool reflected;
    #endif
    varying vec3 leafNormal,leafPosition,vertical;
    varying vec4 plantDye;
    varying vec3 leafKind;
    vec3 rotatePart(vec3 p,vec3 axis,float angle){
        float c=cos(angle),s=sin(angle);
        return p*c+cross(axis,p)*s+axis*dot(axis,p)*(1.-c);
    }
    void main(){
        mat4 pose=modelMatrix*instanceMatrix;
        vec3 root=pose[3].xyz;
        vec3 up=normalize(pose[1].xyz);
        vec3 delta=mat3(pose)*position;
        vec3 norm=normalize(mat3(pose)*normal);
        float type=tissue.x;
        float seed=instanceColor.x;
        float height=max(.02,tipHeight);
        float envelope=smoothstep(.0,.94,position.y/height);
        vec2 w=plantWind.zw;
        float speed=length(w);
        vec3 a=eastward*w.x+southward*w.y;
        #ifdef REEF
            // The oscillatory velocity decays with depth. Shoots stay
            // attached to the bed, including when surface drift changes.
            float angle=1.84*clockS+dot(root.xz,vec2(.73,.41));
            float tide=exp(-.39*max(0.,seaLevel-root.y));
            a=tide*(vec3(.71,0.,.26)*sin(angle)+vec3(-.25,0.,.74)*sin(.7*angle-.16*root.z));
            a+=.29*normalize(vec3(.001,0.,.001)+vec3(w.x,0.,w.y))*min(1.,.12*speed);
        #endif
        a-=up*dot(a,up);
        vec3 axis=cross(up,a+eastward*.0001);
        axis*=inversesqrt(max(1.e-10,dot(axis,axis)));
        float drift=instanceColor.y;
        float gust=sin(.96*clockS+drift)*.24+sin(2.21*clockS+drift*.7+seed)*.10;
        #ifdef REEF
            float windAngle=flex*atan(1.37*length(a))*(.95+gust);
        #else
            float windAngle=min(1.,(1.+gust)*flex*1.6*atan(length(a)*.11));
        #endif
        float sway=windAngle*(.48+.52*envelope);
        vec3 hinge=mat3(pose)*joint;
        float flicker=(.018+.12*abs(windAngle))*sin(clockS*5.1+seed+dot(hinge,vec3(7.,4.,5.)));
        float flutter=flicker*min(1.,type)*smoothstep(.0,.06,height)*min(1.,flex*4.);
        delta=hinge+rotatePart(delta-hinge,axis,flutter);
        delta=rotatePart(delta,axis,sway);
        leafNormal=rotatePart(norm,axis,sway+flutter);
        vec3 p=root+delta;
        leafPosition=p;
        vertical=up;
        leafKind=vec3(type,tissue.yz/255.);
        // Pigments are the square root of linear intensity times 204.
        plantDye=vec4(1.5625*pigment.rgb*pigment.rgb*instanceColor.z,pigment.a);
        #ifdef SHADOW_COAST
            vec2 q=p.xz-p.y*shadowSlope;
            gl_Position=vec4(2.*q/(54.+1.2*abs(q)),0.,1.);
        #else
            #ifdef BEACH
                if(reflected)p.y=2.*seaLevel-p.y;
            #endif
            #if defined(BEACH) || defined(REEF)
                p+=coastOffset;
            #endif
            gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);
        #endif
    }`;
const fragment=`
    uniform vec3 sunVector;
    uniform vec4 wetLayer;
    uniform float overcast,vigour;
    #if defined(BEACH) || defined(REEF)
        uniform sampler2D canopy;
        uniform vec2 shadowSlope;
        uniform float seaLevel,clockS;
        uniform bool reflected;
        float directAt(vec3 p){
            vec2 q=p.xz-p.y*shadowSlope;
            float lid=16.*texture2D(canopy,.5+q/(54.+1.2*abs(q))).r-2.;
            return 1.-.84*smoothstep(.07,.24,lid-p.y);
        }
    #elif defined(GROVE)
        uniform mat4 grovePV;
        uniform sampler2D groveMap;
        uniform float seaLevel;
        float directAt(vec3 p){
            vec3 q=(grovePV*vec4(p-vec3(0.,seaLevel,0.),1.)).xyz*.5+.5;
            if(any(lessThan(q.xy,vec2(0.)))||any(greaterThan(q.xy,vec2(1.))))return 1.;
            return 1.-.75*smoothstep(.00045,.0013,q.z-texture2D(groveMap,q.xy).r);
        }
    #else
        float directAt(vec3 p){return 1.;}
    #endif
    varying vec3 leafNormal,leafPosition,vertical;
    varying vec4 plantDye;
    varying vec3 leafKind;
    void main(){
        float type=leafKind.x;
        vec3 eye=normalize(cameraPosition-leafPosition);
        vec3 n=normalize(leafNormal);
        if(dot(n,eye)<0.)n=-n;
        vec3 sun=normalize(sunVector);
        float day=smoothstep(-.135,.24,dot(vertical,sun));
        float openness=directAt(leafPosition);
        float exposed=openness*(1.-.76*overcast);
        float light=dot(n,sun);
        float sky=clamp(.5+.5*dot(n,vertical),0.,1.);
        vec3 colour=plantDye.rgb;
        float lamina=1.-smoothstep(.1,.55,abs(type-1.));
        // Midrib and lateral veins are band-limited in leaf coordinates.
        vec2 st=leafKind.yz,foot=fwidth(st);
        float edge=abs(st.x-.5);
        float rib=1.-smoothstep(.008,.025+foot.x,edge);
        float side=.5+.5*cos(62.*st.y-24.*edge);
        float pattern=(.16*rib+.067*pow(side,6.))*(1.-smoothstep(.02,.12,max(foot.x,foot.y)));
        float green=smoothstep(.85,1.3,colour.g/max(.006,colour.r));
        colour=mix(colour*vec3(1.31,.86,.54),colour,1.-green*(1.-vigour));
        colour*=1.+pattern*lamina;
        float wet=wetLayer.x;
        float snow=wetLayer.w*smoothstep(.63,.98,sky);
        #ifdef REEF
            wet=1.;snow=0.;
        #endif
        colour=mix(colour*(1.-.17*wet),vec3(.86,.91,.98),snow);
        vec3 diffuse=colour*(vec3(.22,.24,.25)+sky*vec3(.13,.21,.33));
        float front=max(0.,light);
        float back=max(0.,-light)*plantDye.a*(.87+.74*pow(max(0.,dot(-eye,sun)),4.));
        vec3 sunlight=colour*vec3(1.47,1.32,1.1)*(front+back*vec3(1.,1.16,.65));
        float sheen=pow(max(0.,dot(n,normalize(sun+eye))),mix(22.,135.,wet));
        sunlight+=vec3(.054+.39*wet)*sheen*front;
        vec3 result=(diffuse+sunlight*exposed)*day+colour*vec3(.018,.031,.072)*(1.-day);
        #ifdef REEF
            float water=max(0.,seaLevel-leafPosition.y);
            vec2 p=leafPosition.xz;
            float ripple=abs(sin(16.*p.x+2.23*clockS)+sin(13.*p.y-clockS+p.x*4.));
            result*=1.+exposed*.58*exp(-7.*ripple);
            result*=exp(-vec3(.32,.08,.04)*water);
        #endif
        #ifdef BEACH
            if(reflected&&leafPosition.y<seaLevel)discard;
            float id=type>2.5&&type<3.5?14.:2.;
            gl_FragColor=vec4(result,reflected?1.:id*(5./255.));
        #else
            gl_FragColor=vec4(result,1.);
        #endif
    }`;

export function plantGeometry(block){
    const g=new T.BufferGeometry();
    g.setAttribute('position',new T.BufferAttribute(block.position,3));
    g.setAttribute('joint',new T.BufferAttribute(block.joint,3));
    g.setAttribute('normal',new T.BufferAttribute(block.normal,3,true));
    g.setAttribute('pigment',new T.BufferAttribute(block.colour,4,true));
    g.setAttribute('tissue',new T.BufferAttribute(block.tissue,3));
    g.setIndex(new T.BufferAttribute(block.indices,1));
    return g;
}

// Instanced meshes are shared within a species, seed and level. The
// asynchronous boundary is keyed by geometry only, never by the camera.
// A late block therefore cannot plant anything at an obsolete position.
export function plantView(scene,u,mode,refresh,mirror=null,shadow=null){
    const uniforms={
        eastward:{value:new T.Vector3(1,0,0)},southward:{value:new T.Vector3(0,0,1)},
        vigour:{value:1},clockS:u.clockS,sunVector:u.solarVector??u.sun,
        plantWind:u.windTrack??{value:new T.Vector4(0,0,0,0)},
        wetLayer:u.wetLayer??{value:new T.Vector4(0,0,0,0)},overcast:u.rainCloud??{value:0}
    };
    for(const k of ['canopy','shadowSlope','reflected','seaLevel','coastOffset','groveMap','grovePV']){
        if(u[k])uniforms[k]=u[k];
    }
    const root=new T.Group(),echo=mirror&&new T.Group(),cast=shadow&&new T.Group();
    root.name=mode+' · WeedsJS';scene.add(root);
    if(echo)mirror.add(echo);
    if(cast)shadow.add(cast);
    const seeds=[],forms=new Map(),residents=new Set(),pending=[];
    const position=new T.Vector3(),rotation=new T.Matrix4(),axis=new T.Quaternion(),north=new T.Vector3();
    const scale=new T.Vector3(),unit=new T.Vector3(0,1,0),spin=new T.Quaternion();
    const frustum=new T.Frustum(),clip=new T.Matrix4(),sphere=new T.Sphere();
    const from=new T.Vector3();
    let loading=0,tick=0;
    function add(id,x,y,z,size,yaw,seed,normal=null,preferred=false){
        const p=herbarium[id];
        if(!p||!(size>0)||!Number.isFinite(x+y+z+size+yaw+seed))return;
        const variant=Math.min(p.variants-1,Math.floor(p.variants*(seed-Math.floor(seed))));
        const key=id+':'+variant;
        let form=forms.get(key);
        if(!form){
            form={p,variant,levels:[]};forms.set(key,form);
        }
        north.copy(normal||unit);
        axis.setFromUnitVectors(unit,north).multiply(spin.setFromAxisAngle(unit,yaw));
        const matrix=new T.Matrix4().compose(position.set(x,y,z),axis,scale.setScalar(size));
        const colour=new T.Color().setRGB(6.283*seed,6.283*fieldNoise(Math.floor(x*.4),Math.floor(z*.4)),
            .9+.18*fieldNoise(Math.floor(seed*15315),13));
        seeds.push({form,x,y,z,size,matrix,colour,preferred,extent:Math.max(.06,p.height)*size,
            variety:fieldNoise(Math.floor(seed*3377),87)});
    }
    function clean(level){
        for(const m of level.draw??[]){
            m.parent.remove(m);m.dispose();
        }
        level.draw=null;
    }
    function pump(){
        while(loading<5&&pending.length){
            const entry=pending.shift(),{form,lod}=entry;
            if(tick-entry.last>3){form.levels[lod]=null;continue;}
            loading++;
            plantBlock(form.p,form.variant,lod).then(block=>{
                entry.geo=plantGeometry(block);residents.add(entry);refresh?.();
            }).catch(()=>{
                entry.failed=true;
                console.warn('Kan inte läsa växtformen '+form.p.label);
            }).finally(()=>{loading--;pump();});
        }
    }
    function active(form,lod){
        let e=form.levels[lod];
        if(!e){
            e=form.levels[lod]={form,lod,last:tick,batch:[]};pending.push(e);
        }
        e.last=tick;
        if(!e.geo){
            const other=form.levels;
            e=other[1]?.geo?other[1]:other[0]?.geo?other[0]:other[2]?.geo?other[2]:null;
            if(!e)return null;
            e.last=tick;
        }
        return e;
    }
    function paint(e){
        const n=e.batch.length;
        if(!n){if(e.draw)for(const m of e.draw)m.visible=false;return;}
        if(!e.material){
            const opts={uniforms:{...uniforms,tipHeight:{value:e.form.p.height},flex:{value:e.form.p.flex}},
                defines:{[mode]:1},vertexShader:vertex,fragmentShader:fragment,side:T.DoubleSide};
            e.material=new T.ShaderMaterial(opts);
            if(cast){
                const coast=mode==='BEACH';
                e.occlusion=new T.ShaderMaterial({...opts,defines:coast?{BEACH:1,SHADOW_COAST:1}:opts.defines,
                    depthTest:!coast,depthWrite:!coast,blending:coast?T.CustomBlending:T.NoBlending,
                    blendSrc:T.OneFactor,blendDst:T.OneFactor,blendEquation:T.MaxEquation,
                    fragmentShader:coast?`varying vec3 leafPosition;
                        void main(){gl_FragColor=vec4((leafPosition.y+2.)/16.,0.,0.,1.);}`:
                        `varying vec4 plantDye;
                        void main(){gl_FragColor=vec4(.45*plantDye.rgb,1.);}`});
            }
        }
        if(!e.draw||e.capacity<n){
            clean(e);
            e.capacity=Math.max(8,2**Math.ceil(Math.log2(n)));
            const m=new T.InstancedMesh(e.geo,e.material,e.capacity);
            m.name=e.form.p.id;m.frustumCulled=false;
            m.instanceColor=new T.InstancedBufferAttribute(new Float32Array(e.capacity*3),3);
            m.instanceMatrix.setUsage(T.DynamicDrawUsage);m.instanceColor.setUsage(T.DynamicDrawUsage);
            root.add(m);e.draw=[m];
            function share(parent,material){
                const copy=new T.InstancedMesh(e.geo,material,0);
                copy.frustumCulled=false;
                copy.instanceColor=m.instanceColor;copy.instanceMatrix=m.instanceMatrix;
                parent.add(copy);e.draw.push(copy);
            }
            if(echo)share(echo,e.material);
            if(cast)share(cast,e.occlusion);
        }
        const m=e.draw[0];
        for(let i=0;i<n;i++){
            const item=e.batch[i];
            if(item.ratio<.99999){
                rotation.copy(item.matrix).scale(scale.setScalar(item.ratio));
                m.setMatrixAt(i,rotation);
            }else m.setMatrixAt(i,item.matrix);
            m.setColorAt(i,item.colour);
        }
        for(const attr of [m.instanceMatrix,m.instanceColor]){
            attr.clearUpdateRanges();attr.addUpdateRange(0,n*attr.itemSize);attr.needsUpdate=true;
        }
        for(const obj of e.draw){obj.count=n;obj.visible=true;}
        e.batch.length=0;
    }
    function update(camera,local=null){
        root.visible=!!camera;
        if(echo)echo.visible=root.visible;
        if(cast)cast.visible=root.visible;
        if(!camera)return;
        tick++;
        camera.updateMatrixWorld();
        clip.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse);
        from.copy(camera.position);
        if(local){
            clip.multiply(rotation.makeTranslation(local.x,local.y,local.z));
            from.sub(local);
        }
        frustum.setFromProjectionMatrix(clip);
        const zoom=Math.max(.5,camera.zoom||1);
        for(const a of seeds){
            const dx=a.x-from.x,dy=a.y-from.y,dz=a.z-from.z;
            const d2=dx*dx+dy*dy+dz*dz;
            const limit=(a.extent*76+2)*(.86+.26*a.variety)*zoom;
            if(!a.preferred&&d2>=limit*limit)continue;
            sphere.center.set(a.x,a.y,a.z);
            sphere.radius=1.6*a.extent+.12;
            // Keep the immediate ring even outside the camera, so its
            // shadows and reflected silhouettes cross the frame naturally.
            if(d2>25&&!frustum.intersectsSphere(sphere)){
                if(!cast||d2>144||mode!=='BEACH')continue;
            }
            const d=Math.sqrt(d2);
            const k=a.preferred?2:plantDetail(a.form.p,d,a.size*(.94+.12*a.variety),zoom);
            const e=active(a.form,k);
            if(!e)continue;
            a.ratio=a.preferred?1:1-T.MathUtils.smoothstep(d,.66*limit,limit);
            e.batch.push(a);
        }
        if(pending.length)pump();
        for(const e of residents){
            if(tick-e.last>36&&residents.size>48){
                clean(e);e.geo.dispose();e.material?.dispose();e.occlusion?.dispose();
                residents.delete(e);e.form.levels[e.lod]=null;
            }else paint(e);
        }
    }
    return {add,update,uniforms,root,echo,cast,clear(){seeds.length=0;},
        get count(){return seeds.length;},get busy(){return !!(loading+pending.length);}};
}
