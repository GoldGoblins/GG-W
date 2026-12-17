// Six registered wolf views, baked by tools/world/bake_wolf.py.
// Each instance is a complete oriented, depth-sorted Gaussian surface.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {projectGaussian,gaussianFragment} from './RelationCloudSplats.js';
import {stormAir} from './RelationCloudIslandClouds.js';
import {gaitMotion} from './RelationCloudWildlife.js';
import {furLayer} from './RelationCloudFoliage.js';

let pending;
export function loadWolf(){
    return pending??=import('./RelationCloudWolfData.js').then(({default:encoded})=>{
        const binary=atob(encoded),count=binary.length/12;
        if(!Number.isInteger(count)||!count||count>500000)throw Error('Invalid wolf capture');
        const bytes=new Uint8Array(binary.length);
        for(let i=0;i<bytes.length;i++)bytes[i]=binary.charCodeAt(i);
        return {count,xyz:new Int16Array(bytes.buffer),words:new Uint32Array(bytes.buffer)};
    });
}

const vertex=projectGaussian+gaitMotion+stormAir+`
    uniform highp sampler3D cloudField;
    uniform highp sampler2DArray botany;
    uniform float rainCloud;
    uniform vec3 chartOrigin;
    attribute uvec3 record;
    uniform vec4 motion;
    uniform vec3 sunlight;
    uniform mat4 grovePV;
    uniform sampler2D groveMap;
    uniform float seaLevel,clockS,spacing;
    float signed16(uint x){return float(int(x<<16u)>>16)/25600.;}
    void main(){
        vec3 p=vec3(signed16(record.x),signed16(record.x>>16u),signed16(record.y));
        vec2 uvn=vec2((record.y>>16u)&255u,record.y>>24u)/127.5-1.;
        vec3 n=vec3(uvn,1.-abs(uvn.x)-abs(uvn.y));
        n.xy-=sign(n.xy)*max(0.,-n.z);
        n=normalize(n);
        uint code=record.z>>24u;
        float role=float((code>>4u)&7u)+8.;
        float size=.0003*float(code&15u)*spacing;
        bool hair=code>=128u;
        vec3 rgb=vec3(record.z&255u,(record.z>>8u)&255u,(record.z>>16u)&255u)/255.;
        vec3 rest=p;
        if(role>=14.){
            vec3 base=p;
            walkPose(base,8.,motion.xyz,clockS,motion.w);
            walkPose(p,14.,motion.xyz,clockS,motion.w);
            p=mix(base,p,smoothstep(.46,.61,p.x));
        }else walkPose(p,role,motion.xyz,clockS,motion.w);
        float breath=sin(clockS*2.35+motion.w)*smoothstep(.31,.6,p.y)*(1.-smoothstep(.13,.5,abs(p.x)));
        p+=n*breath*.003;
        p.y-=.016;
        vec4 center=modelViewMatrix*vec4(p,1.);
        gl_Position=projectionMatrix*center;
        vec3 facing=mat3(modelViewMatrix)*n;
        if(center.z>=-.025||dot(facing,center.xyz)>.24*length(center.xyz)*length(facing)){
            gl_Position=vec4(3.,3.,3.,1.);return;
        }
        #ifdef DEPTH_CORE
            if(hair){gl_Position=vec4(3.,3.,3.,1.);return;}
        #endif

        vec3 comb=role==11.||role==12.?vec3(-.14,-1.,0.):vec3(-1.,-.39,.06);
        if(role==13.)comb=vec3(-.31,-1.,0.);
        vec3 t=comb-n*dot(n,comb);
        if(dot(t,t)<.001)t=cross(n,vec3(0.,0.,1.));
        t=normalize(t);
        vec3 b=cross(n,t);
        mat3 axes=mat3(t*size,b*size,n*size*.48);
        if(hair){
            vec3 strand=normalize(t+n*.55);
            axes=mat3(strand*.0075,b*.00086,cross(strand,b)*.00086);
        }
        float opacity=projectSplat(center,mat3(modelViewMatrix)*axes);
        #ifdef DEPTH_CORE
            // Retain a recessed opaque depth for postprocessing and for
            // other transparent objects. Never cover the fine hair tips.
            center.z-=size*3.1;
            vec4 clip=projectionMatrix*center;
            gl_Position.z=clip.z/clip.w*gl_Position.w;
            pigment=vec4(rgb*mix(.09,.68,smoothstep(-.16,.33,dot(normalize(modelMatrix[1].xyz),sunlight))),1.);
        #else

        vec3 W=(modelMatrix*vec4(p,1.)).xyz;
        vec3 N=normalize(mat3(modelMatrix)*n);
        vec3 U=normalize(modelMatrix[1].xyz);
        vec3 eye=normalize(cameraPosition-W);
        vec3 q=(grovePV*vec4(W-vec3(0.,seaLevel,0.),1.)).xyz*.5+.5;
        float beam=1.-.73*step(textureLod(groveMap,q.xy,0.).x+.00066,q.z);
        if(rainCloud>.001)beam*=deckBeam(cloudField,W+chartOrigin-vec3(0.,seaLevel,0.),sunlight,clockS);
        float day=smoothstep(-.16,.33,dot(U,sunlight));
        float sky=.5+.5*dot(U,N);
        float diffuse=max(0.,.20+.80*dot(N,sunlight));
        vec3 ambient=mix(vec3(.38,.34,.30),vec3(.67,.75,.86),sky);
        vec3 direct=vec3(.52,.46,.39)*diffuse*beam;
        vec3 H=normalize(eye+sunlight);
        float longitudinal=dot(normalize(mat3(modelMatrix)*t),H);
        float sheen=pow(max(0.,1.-longitudinal*longitudinal),13.);
        float rim=pow(1.-clamp(abs(dot(eye,N)),0.,1.),3.);
        float wet=role==15.?1.:(role==14.&&p.x>.79?1.-smoothstep(.17,.33,max(rgb.r,rgb.b)):0.);
        // Use the same directional guard hair as the skinned animals. Follow
        // the bind pose so the hairs stay attached through turns and breathing.
        if(spacing<4.&&wet<.5&&textureSize(botany,0).z>${furLayer}){
            vec2 along=role==11.||role==12.?vec2(rest.x,-rest.y):
                mat2(.92,.39,-.39,.92)*vec2(rest.y+.28*abs(rest.z),-rest.x);
            vec2 tile=along*vec2(4.4,2.1);
            tile=vec2(1.-abs(fract(.5*tile.x)*2.-1.),fract(tile.y));
            vec3 fibre=textureLod(botany,vec3(tile,${furLayer}.),log2(spacing)).rgb;
            float grain=dot(fibre,vec3(.27,.62,.11))-.351;
            float weight=(1.-smoothstep(2.,4.,spacing))*(role==14.?.53:1.);
            rgb*=1.+weight*grain*.91;
            sheen*=1.+weight*grain;
        }
        rgb=pow(rgb,vec3(1.11));
        vec3 lit=rgb*(vec3(.062,.085,.13)+day*(ambient+direct));
        lit+=day*beam*(rgb*(.12*sheen*diffuse+.15*rim)+wet*pow(max(0.,dot(N,H)),65.)*.42);
        lit*=.52+.48*smoothstep(-.018,.134,p.y);
        pigment=vec4(lit,(hair?.46:.965)*opacity);
        #endif
    }`;

const depthFragment=`
    varying vec2 offset;
    varying vec4 pigment;
    void main(){
        if(dot(offset,offset)>2.35)discard;
        gl_FragColor=vec4(pigment.rgb*pigment.rgb,1.);
    }`;

function instance(scene,uniforms,sunlight){
    const geometry=new T.InstancedBufferGeometry();
    geometry.setAttribute('position',new T.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3));
    geometry.setIndex([0,1,2,0,2,3]);
    const params={motion:{value:new T.Vector4()},spacing:{value:1},exposure:{value:new T.Vector3(1,1,1)},
        botany:uniforms.botany,windTrack:uniforms.windTrack,chartOrigin:uniforms.chartOrigin,cloudField:uniforms.cloudField,rainCloud:uniforms.rainCloud,
        groveMap:uniforms.groveMap,grovePV:uniforms.grovePV,seaLevel:uniforms.seaLevel,
        clockS:uniforms.clockS,sunlight:{value:sunlight}};
    const surface=new T.Mesh(geometry,new T.ShaderMaterial({uniforms:params,vertexShader:vertex,
        fragmentShader:gaussianFragment,transparent:true,depthWrite:false}));
    const depth=new T.Mesh(geometry,new T.ShaderMaterial({uniforms:params,vertexShader:vertex,
        fragmentShader:depthFragment,defines:{DEPTH_CORE:1}}));
    depth.name='Wolf depth';surface.name='Wolf splats';
    surface.matrixAutoUpdate=false;surface.frustumCulled=depth.frustumCulled=false;
    surface.add(depth);scene.add(surface);
    return {surface,params,last:new T.Vector3(),step:0};
}

// Bins run from far to near in animal-local coordinates. Only move the
// three packed words per Gaussian. The joint offsets follow the GPU pose.
function sorter(data){
    const {count,xyz,words}=data;
    const sizes=new Uint32Array(4096),bins=new Uint16Array(count);
    return (entry,forward,step)=>{
        const {surface,params,last}=entry,geometry=surface.geometry;
        const gait=params.motion.value;
        const stride=gait.x;
        if(entry.step===step&&last.dot(forward)>.99997&&
           Math.abs(stride-entry.stride)<.13&&Math.abs(gait.y-entry.tilt)<.02&&Math.abs(gait.z-entry.bank)<.02)return;
        entry.step=step;last.copy(forward);entry.stride=stride;entry.tilt=gait.y;entry.bank=gait.z;
        sizes.fill(0);
        const length=Math.ceil(count/step);
        let record=geometry.getAttribute('record');
        if(!record||record.count<length){
            // Recreate the buffer on promotion to a finer tier.
            if(record)geometry.dispose();
            record=new T.InstancedBufferAttribute(new Uint32Array(length*3),3).setUsage(T.DynamicDrawUsage);
            record.gpuType=T.IntType;
            geometry.setAttribute('record',record);
        }
        const {x,y,z}=forward;
        for(let i=0;i<count;i+=step){
            const k=i*6;
            let u=xyz[k]/25600,v=xyz[k+1]/25600,w=xyz[k+2]/25600;
            const joint=(words[i*3+2]>>>28)&7;
            if(stride>=0&&(joint===3||joint===4)){
                const a=stride+(w<0?Math.PI:0)+(joint===4?2.63:0);
                const foot=1-T.MathUtils.smoothstep(v,.06,.68),lift=Math.max(0,Math.sin(a));
                u+=.149*Math.cos(a)*foot+.051*lift*Math.sin(foot*Math.PI)*(joint===3?1:-1);
                v+=foot*.094*lift;
            }
            if(joint===5)w+=.116*Math.sin(stride*.54+u)*T.MathUtils.smoothstep(-u,.46,.93);
            v+=u*gait.y*(1-.56*T.MathUtils.smoothstep(v,.02,.78))+w*gait.z*(1-T.MathUtils.smoothstep(v,.02,.67));
            const j=Math.min(4095,Math.max(0,2048-Math.round(970*(x*u+y*v+z*w))));
            bins[i]=j;sizes[j]++;
        }
        for(let j=0,start=0;j<sizes.length;j++){
            const size=sizes[j];sizes[j]=start;start+=size*3;
        }
        const out=record.array;
        for(let i=0;i<count;i+=step){
            const k=i*3,j=bins[i],start=sizes[j];sizes[j]+=3;
            out[start]=words[k];out[start+1]=words[k+1];out[start+2]=words[k+2];
        }
        geometry.instanceCount=length;
        record.clearUpdateRanges();record.addUpdateRange(0,3*length);record.needsUpdate=true;
        params.spacing.value=Math.sqrt(step)*(step===1?1:1.15);
    };
}

export function wolves(scene,uniforms,sunlight){
    const pool=[],forward=new T.Vector3(),matrix=new T.Matrix4(),point=new T.Vector3();
    const inverse=new T.Quaternion();
    let loading,sort;
    return (source,camera)=>{
        for(const entry of pool)entry.surface.visible=false;
        if(!camera||!source?.visible||!source.count)return;
        if(!sort){
            for(let i=0;i<source.count;i++){
                source.getMatrixAt(i,matrix);
                if(point.setFromMatrixPosition(matrix).distanceToSquared(camera.position)<24**2){
                    loading??=loadWolf().then(data=>{
                        sort=sorter(data);
                        scene.userData.refreshExhibits=true;
                    }).catch(()=>console.warn('Wolf capture unavailable. Keeping distant model.'));
                    break;
                }
            }
            return;
        }
        // Keep the original shadow caster out of the colour and depth cameras.
        source.layers.set(1);
        for(let i=0;i<source.count;i++){
            const entry=pool[i]??=instance(scene,uniforms,sunlight);
            const {surface,params}=entry;
            source.getMatrixAt(i,surface.matrix);
            surface.visible=true;surface.matrixWorldNeedsUpdate=true;
            const r=point.setFromMatrixPosition(surface.matrix).distanceTo(camera.position);
            const a=source.instanceColor;
            params.motion.value.set(a.getX(i),a.getY(i),a.getZ(i),i);
            matrix.extractRotation(surface.matrix);
            inverse.setFromRotationMatrix(matrix).invert();
            camera.getWorldDirection(forward).applyQuaternion(inverse);
            sort(entry,forward,r<1.27?1:r<1.85?2:r<2.9?3:r<6?6:r<12?13:r<25?36:100);
        }
    };
}
