// Potato display only. World and Sphere144 retain ownership of all model state.
// Field and World scene mathematics adapted from https://github.com/aquariuslab/computer
// v5 (native/softspace_optics_wasm.c and native/softspace_world_pyro.c).
// Mathematical data and scenes © 2026 🜘lmtlssss🜐, https://creativecommons.org/licenses/by/4.0/
// The solid bed and moving surface share a world lattice in both views.
import {presetAt} from './RelationCloudInterception.js';
import {coastalAir} from './RelationCloudWeatherBoundary.js';
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {combustion} from './RelationCloudMatter.js';
import {channelShader} from './RelationCloudFields.js';
import {precipitation,worldLighting} from './RelationCloudWeather.js';
import {waterField,columnShader} from './RelationCloudSurf.js';
import {curvature,planetaryAir,planetSky,planetaryView,planetMaterial} from './RelationCloudPlanetView.js';
import {materialVolume,surfaceSamples} from './RelationCloudVolume.js';
import {botanicalAtlas,surfaceShader} from './RelationCloudFoliage.js';
import {coastSpectrum} from './RelationCloudRadiometry.js';
import {lightPass,lightFormat} from './RelationCloudLightPass.js';
import {radius} from './RelationCloudPlanet.js';
import {bodies,relative} from './RelationCloudCosmos.js';
import {motionSampler} from './RelationCloudMotion.js';
import {sloop,pier,islandHeight,followView} from './RelationCloudSceneCamera.js';
import {atmosphere,integrateClouds,cloudViews,weatherVolume} from './RelationCloudIslandClouds.js';

function screen(scene,uniforms,fragmentShader,defines={}){
    // Let early depth rejection skip cloud shading behind the island and
    // the ocean. The fire pass still uses its original background order.
    const sky=!!defines.ISLAND;
    const material=new T.ShaderMaterial({depthWrite:false,depthTest:sky,uniforms,fragmentShader,defines,
        vertexShader:`varying vec2 plane;
            void main(){plane=position.xy;gl_Position=vec4(plane,${sky?'1.':'0.'},1.);}`});
    const mesh=new T.Mesh(new T.PlaneGeometry(2,2),material);
    mesh.frustumCulled=false;mesh.renderOrder=sky?1:-1;scene.add(mesh);
}

const rays=`
    varying vec2 plane;
    #ifdef ISLAND
    uniform vec4 photoFrame;
    #endif
    vec3 ray(float scale){
        #ifdef ISLAND
        vec2 q=(plane+photoFrame.zw)*photoFrame.xy;
        #else
        vec2 q=plane*vec2(16./9.,1.)*scale;
        #endif
        return normalize(vec3(q,-1.)*mat3(viewMatrix));
    }`;

const fieldMath=`
    uniform float p[96];
    uniform float clockS;
    float cell(ivec2 i){
        uint h=uint(i.x)*374761393u+uint(i.y)*668265263u+0x27d4eb2du;
        h=(h^(h>>13u))*1274126177u;
        return float((h^(h>>16u))>>8u)/16777216.;
    }
    #ifdef ISLAND
    uniform sampler2D fibres;
    float grain(vec2 x){
        // A periodic lattice with smooth interpolation in texel space.
        // Leave the distinct sand grains on their full world-space hash.
        vec2 t=smoothstep(vec2(0.),vec2(1.),fract(x));
        return textureLod(fibres,(floor(x)+t+.5)/512.,0.).r;
    }
    #else
    float grain(vec2 x){
        ivec2 i=ivec2(floor(x));
        vec2 t=smoothstep(vec2(0.),vec2(1.),fract(x));
        return mix(mix(cell(i),cell(i+ivec2(1,0)),t.x),
                   mix(cell(i+ivec2(0,1)),cell(i+ivec2(1,1)),t.x),t.y);
    }
    #endif
    vec3 rgb(int i){return vec3(p[i],p[i+1],p[i+2]);}
`;
const optics=fieldMath+`
    uniform vec2 phase;
    float night(){return phase.x;}
    float dusk(){return phase.y;}
    #ifdef ISLAND
    uniform vec3 shoreKey;
    #endif
    vec3 sunDir(){
    #ifdef ISLAND
        return shoreKey;
    #else
        return normalize(rgb(1));
    #endif
    }
    vec3 tint(){
        return mix(mix(vec3(1.),vec3(1.,.69,.55),dusk()),vec3(.21,.32,.49),night());
    }
    vec3 horizon(){
        #ifdef ISLAND
        vec3 h=mix(vec3(.61,.808,.942),rgb(7),.06);
        #else
        vec3 h=mix(vec3(.67,.922,1.),rgb(7),.12);
        #endif
        return mix(mix(h,vec3(1.,.67,.43),dusk()),vec3(.08,.14,.29),night());
    }
    #ifndef ISLAND
    vec3 distanceColor(vec3 d){
        if(p[32]<.5)return horizon();
        vec3 ocean=vec3(.09,.43,.70)*tint();
        return mix(horizon(),ocean,smoothstep(.0,.11,-d.y));
    }
    #else
    ${planetaryAir}
    uniform sampler2D meadowSky;
    uniform sampler2D coastGrain;
    uniform vec2 sceneSize;
    bool behindSea(float dist,float h){
        if(dist<157.||observer.w<0.)return false;
        vec2 height=max(vec2(0.),vec2(observer.w,h));
        vec2 tangent=sqrt(height*(2.*globeR+height));
        return dist>tangent.x+tangent.y;
    }
    vec3 aerial(vec3 c,vec3 ray,float distanceM){
        vec3 colour=aerialGround(c,vec3(0.,1.,0.),ray,distanceM,smoothstep(-.16,.33,solar().y));
        if(observer.w>105.)colour=coverClouds(colour,gl_FragCoord.xy/sceneSize);
        return colour;
    }
    ${atmosphere}
    #endif
`;

const dome=rays+optics+`
    #ifdef ISLAND
    ${channelShader}
    ${planetSky}
    #else
    uniform highp sampler3D cloudField;
    vec3 sky(vec3 d,vec2 screenUV){
        if(d.y<=0.)return distanceColor(d);
        float up=max(0.,d.y);
        vec3 top=mix(vec3(.055,.20,.79),rgb(4),.1);
        vec3 blue=mix(vec3(.09,.60,1.),top,smoothstep(.15,.83,up));
        blue=mix(mix(blue,vec3(.31,.28,.66),dusk()),vec3(.014,.028,.12),night());
        vec3 c=mix(horizon(),blue,1.-exp(-up*9.));
        vec3 l=sunDir();
        float a=max(0.,dot(d,l));
        vec3 glow=mix(vec3(1.,.81,.50),vec3(.46,.69,.97),night());
        c+=glow*(.24*pow(a,9.)+.52*pow(a,150.)+1.6*smoothstep(.99951,.99961,a));
        if(up>.012){
            // Legacy terrain view. Integrate the same condensed water in
            // metres along the camera ray, including when inside the air.
            float nearCloud=max(0.,(240.-cameraPosition.y)/up);
            float ds=clamp((3408.-cameraPosition.y)/up-nearCloud,0.,16000.)/24.;
            float column=0.;
            for(int j=0;j<24;j++){
                vec3 q=cameraPosition+d*(nearCloud+(float(j)+.5)*ds);
                vec2 flow=q.xz-clockS*vec2(4.9,1.8);
                column+=ds*textureLod(cloudField,vec3(.5+flow/16384.,(q.y-240.)/3168.),0.).r;
            }
            float cloud=1.-exp(-.0092*column);
            c=mix(c,mix(vec3(.86,.91,1.),vec3(1.,.61,.39),dusk())*(1.-.83*night()),cloud);
            c+=glow*(.21*pow(a,48.)+1.3*smoothstep(.99945,.99967,a))*(1.-.52*cloud);
            if(night()>.1){
                vec2 star=d.xz*(250./(up+.46));
                c+=night()*(1.-cloud)*step(.994,cell(ivec2(floor(star))))*
                    (1.-smoothstep(.04,.31,length(fract(star)-.5)));
            }
        }
        return c*mix(1.,clamp(p[0],.89,1.07),smoothstep(.0,.04,up));
    }
    #endif
    #ifdef ISLAND
        uniform bool reflected;
    #endif
    void main(){
        vec3 d=ray(.55);
        #ifdef ISLAND
            if(reflected)d.y=-d.y;
        #endif
        vec3 result=sky(d,plane*.5+.5);
        #ifdef ISLAND
        result+=channelLight(cameraPosition,d,bolt);
        #endif
        gl_FragColor=vec4(result,1.);
    }`;

const surface=`
    varying vec3 pos;
    varying vec3 slopeNormal;
    #ifdef ISLAND
        uniform float seaLevel;
        uniform vec4 coastRipple;
        uniform vec3 coastPhase;
        uniform float worksite;
        ${waterField}
        uniform sampler2D shadeMap;
        const mat2 shortRays=mat2(.912,-.410,.982,.189);
        float ground(vec2 x){
            vec2 h=texture2D(heights,x/144.+.5).rg;
            return dot(h,vec2(256.,1.))*255./4096.-4.;
        }
    #else
        float ridge(vec2 v){
            float n=grain(v),r=1.-abs(2.*n-1.);
            return p[19]>.01?mix(n,r*r,min(p[19],1.)):n;
        }
        float ground(vec2 x){
            if(p[16]<.5)return 0.;
            vec2 a=x*(p[18]>.01?p[18]:.3)+p[47]*vec2(.25,-.18);
            vec2 b=(mat2(.8,.6,-.6,.8)*a+vec2(13.7,7.3))*2.03;
            return (.52*(ridge(a)+.49*ridge(b))-.46)*2.*p[17];
        }
    #endif
    float swell(vec2 x){
        #ifdef ISLAND
        return seaHeight(x,clockS);
        #else
        return clamp(p[34],.028,.07)*(.64*sin(dot(x,vec2(1.5,.87))-clockS*1.65)+
               .36*sin(dot(x,vec2(-.76,2.4))-clockS*2.05));
        #endif
    }
`;

// Twelve 12 m tiles cover the 768-texel relief at its native spacing.
// The offshore ring reaches beyond the fog cutoff even from the walk limit.
// Tile transforms never follow the eye. Only frustum culling depends on it.
export function fieldTiles(island=true){
    const cuts=island?64:32;
    const makeGrid=n=>{
        const mesh=new T.PlaneGeometry(12,12,n,n).rotateX(-Math.PI/2);
        mesh.deleteAttribute('normal');mesh.deleteAttribute('uv');
        return mesh;
    };
    const grid=makeGrid(cuts);
    return (scene,material,offshore=false,order=0)=>{
        const n=offshore?7:6;
        const surface=island?[]:null;
        for(let i=-n;i<n;i++)for(let j=-n;j<n;j++){
            // Avoid drawing the sea floor and its mirror in deep water.
            // Include the bilinear filter border and a generous wave margin.
            const heights=material.uniforms?.heights?.value.image;
            if(heights&&!offshore){
                const edge=heights.width,limit=(4+material.uniforms.p.value[33]-.48)*4096;
                let visible=false;
                for(let z=Math.max(0,(j+6)*64-1);z<Math.min(edge,(j+7)*64+1)&&!visible;z++){
                    const end=Math.min(edge,(i+7)*64+1);
                    for(let x=Math.max(0,(i+6)*64-1);x<end;x++){
                        const k=2*(z*edge+x);
                        if(heights.data[k]*256+heights.data[k+1]>limit){visible=true;break;}
                    }
                }
                if(!visible)continue;
            }
            const mesh=new T.Mesh(grid,material);
            const x=i*12+6,z=j*12+6;
            mesh.position.set(x,0,z);
            // In the outer tiles the shader stretches [72,84] to [72,156].
            const cx=Math.abs(x)>72?Math.sign(x)*114:x,cz=Math.abs(z)>72?Math.sign(z)*114:z;
            mesh.boundingSphere=new T.Sphere(new T.Vector3(cx-x,0,cz-z),
                Math.hypot(6+Math.abs(cx-x),6+Math.abs(cz-z),island&&offshore?1:16));
            mesh.renderOrder=order;
            scene.add(mesh);
            surface?.push(mesh);
        }
        if(surface){
            // Select one resolution for all neighbours to keep shared edges
            // watertight. Heights, shoreline and fluid state are unchanged.
            const medium=makeGrid(32),far=makeGrid(16);
            let previous=grid;
            return metresPerPixel=>{
                // Resolve the relief with the same vertex coordinates and
                // spacing on the land and water sides of the shoreline.
                const level=metresPerPixel>.75?far:metresPerPixel>.375?medium:grid;
                if(level!==previous)for(const tile of surface)tile.geometry=level;
                previous=level;
            };
        }
    };
}
const fixedGrid=`
    vec2 gridPoint(){
        vec2 x=(modelMatrix*vec4(position,1.)).xz;
        vec2 edge=max(abs(x)-72.,0.);
        return x+sign(x)*edge*edge/2.;
    }
`;

// Add parallax to a sparse subset of the continuous sand field. Only
// large nearby projections justify geometry. Instances are world-locked
// even while panning and never determine the boundary of sharp focus.
export function sandPatch(scene,material,profile){
    const geometry=new T.InstancedBufferGeometry();
    const points=[.19,1,-.12],faces=[];
    for(let i=0;i<6;i++){
        const a=i*Math.PI/3,r=i%2?.83:1;
        points.push(r*Math.cos(a),i%2?.18:.47,r*Math.sin(a),Math.cos(a),-.56,Math.sin(a));
        const j=i*2+1,k=(i+1)%6*2+1;
        faces.push(0,k,j,j,k,k+1,j,k+1,j+1);
    }
    geometry.setAttribute('position',new T.Float32BufferAttribute(points,3));
    geometry.setIndex(faces);
    geometry.instanceCount=160*160;
    const mesh=new T.Mesh(geometry,material);
    mesh.frustumCulled=false;mesh.visible=false;mesh.renderOrder=.61;
    material.side=T.FrontSide;
    const centre=new T.Vector2(),ray=new T.Vector3();
    const relief=material.uniforms.sandRelief={value:0};
    material.uniforms.sandCentre={value:centre};
    scene.add(mesh);
    return (camera,active)=>{
        mesh.visible=false;
        const eye=camera.position,sea=profile[17];
        if(!active||eye.y-sea>2.2||Math.max(Math.abs(eye.x),Math.abs(eye.z))>72)return;
        // The middle of a shifted frame is off the optical axis.
        ray.set(0,0,.5).applyMatrix4(camera.projectionMatrixInverse).normalize().applyQuaternion(camera.quaternion);
        if(ray.y>-.025)return;
        // Intersect the focus ray with the local relief, including slopes.
        const scale=camera.zoom||1;
        let reach=0;
        for(let i=0;i<12;i++){
            const x=eye.x+reach*ray.x,z=eye.z+reach*ray.z;
            const y=islandHeight(profile,x,z),gap=eye.y+reach*ray.y-y;
            if(reach>Math.min(3.2,.82*scale))return;
            if(Math.abs(gap)<.009){
                if(y<sea-.06||y>sea+.51)return;
                relief.value=(1-T.MathUtils.smoothstep(reach/scale,.21,.82))*(1-T.MathUtils.smoothstep(reach,2.4,3.2));
                centre.set(x,z);mesh.visible=relief.value>.001;return;
            }
            reach+=gap/Math.max(.32,-ray.y);
            if(reach<0)return;
        }
    };
}

const mineralVertex=`
    uniform vec2 sandCentre;
    uniform float sandRelief;
    varying vec4 mineral;
    void main(){
        const float spacing=.0021;
        ivec2 tile=2*(ivec2(floor(sandCentre/(2.*spacing)))+ivec2(gl_InstanceID%160,gl_InstanceID/160)-80);
        int pick=int(cell(tile+ivec2(83,67))*4.);
        ivec2 id=tile+ivec2(pick%2,pick/2);
        float a=cell(id),b=cell(id+ivec2(-71,19)),c=cell(id+ivec2(5,-31));
        vec2 x=(vec2(id)+.5+.81*(vec2(b,c)-.5))*spacing;
        // PlaneGeometry splits the square along the NE to SW diagonal.
        const float stepM=12./64.;
        vec2 base=floor(x/stepM)*stepM,uv=(x-base)/stepM;
        float signD=1.;
        if(uv.x+uv.y>1.){signD=-1.;base+=stepM;uv=1.-uv;}
        vec2 dx=vec2(stepM*signD,0.);
        float bed=ground(base);
        vec2 slope=vec2(ground(base+dx),ground(base+dx.yx))-bed;
        bed+=dot(slope,uv);
        slope/=dx.x;
        vec2 end=1.-smoothstep(vec2(.018),vec2(.33),abs(x-sandCentre));
        float fade=end.x*end.y*sandRelief*(1.-smoothstep(.29,.435,bed-p[33]))*smoothstep(-.05,.011,bed-p[33]);
        float angle=6.283*a;
        vec2 turn=vec2(cos(angle),sin(angle));
        vec3 crystal=position*vec3(.69+.64*b,.46+.54*c,.6+.49*a);
        // Break the hexagonal outline per grain, preserving the shared
        // centre, lower rim and slope. Flatten shell chips, round quartz.
        float chip=cell(id+ivec2(-29,13));
        crystal.xz*=1.+.18*sin(5.2*position.x+2.7*position.z+chip*27.);
        crystal.x+=.23*(b-.5)*position.y;
        crystal.y*=mix(.48,1.14,smoothstep(.05,.46,chip));
        crystal.xz=mat2(turn,vec2(-turn.y,turn.x))*crystal.xz;
        crystal*=spacing*(.38+.45*cell(id+ivec2(12,-17)))*fade;
        pos=vec3(x.x+crystal.x,bed+dot(slope,crystal.xz)+crystal.y,x.y+crystal.z);
        slopeNormal=vec3(-slope.x,1.,-slope.y);
        mineral=vec4(a,b,position.y,fade);
        gl_Position=projectionMatrix*viewMatrix*vec4(bendPoint(pos,p[33]),1.);
    }`;

// The same measured column is shared by the land and water passes. Only
// a change of illuminant recalculates the integrated colour of the 128 paths.
function coastOptics(uniforms){
    let previous,table,white;
    for(const k of ['dry','wet','quartz','ice','grass','bulk'])uniforms['reflect_'+k]={value:new T.Vector3()};
    uniforms.spectralColumn={value:null};
    uniforms.spectralPath={value:new T.Vector4()};
    function update(key='sol'){
        if(previous===key)return white;
        const values=coastSpectrum(key);
        if(!table){
            table=new T.DataTexture(new Uint16Array(values.pixels.length),values.stations,3,T.RGBAFormat,T.HalfFloatType);
            table.magFilter=table.minFilter=T.LinearFilter;
            uniforms.spectralColumn.value=table;
        }
        for(const k of ['dry','wet','quartz','ice','grass','bulk'])uniforms['reflect_'+k].value.fromArray(values[k]);
        const n=values.stations;
        uniforms.spectralPath.value.set(.5/n,(n-1)/n,1/values.reach,values.index-1.33564623);
        const dst=table.image.data;
        for(let i=0;i<dst.length;i++)dst[i]=T.DataUtils.toHalfFloat(values.pixels[i]);
        table.needsUpdate=true;
        previous=key;
        white=key==='sol'?null:values.white;
        return white;
    }
    update();
    return update;
}

function landscape(scene,program,island,groundProfile,{createIsland,islandLight,spaceView}={},prepare,fields,format){
    const p=program.slice(),defines=island?{ISLAND:1}:{};
    const uniforms={p:{value:p},clockS:{value:0},phase:{value:new T.Vector2()}};
    const tiles=fieldTiles(island);
    const lighting=island&&worldLighting();
    const selectLight=island&&coastOptics(uniforms);
    let locate,planet,airVolume,coastal=true,detail=true;
    if(island){
        const samples=motionSampler();
        scene.userData.motion=samples;
        // The life controller is CPU state, never a shader uniform.
        Object.defineProperty(uniforms,'life',{value:{samples}});
        uniforms.starlight={value:null};
        uniforms.burn={value:new T.Vector4(1,1,1,1)};
        Object.assign(uniforms,lighting.uniforms);
        airVolume=weatherVolume(uniforms,()=>{scene.userData.refreshExhibits=true;});
        scene.userData.weatherFX=uniforms.weatherFX.value;
        scene.userData.bolt=uniforms.bolt.value;
        uniforms.chartOrigin={value:new T.Vector3(0,radius,0)};
        uniforms.coastOffset={value:new T.Vector3()};
        uniforms.observer={value:new T.Vector4(0,1,0,1)};
        uniforms.sceneSize={value:new T.Vector2(format.width,format.height)};
        uniforms.photoFrame={value:new T.Vector4()};
        uniforms.colourType={value:format.type};
    }else airVolume=weatherVolume(uniforms);
    // Keep the history loop dynamic on D3D. Unrolling duplicates the
    // complete directional wave spectrum seven times per material.
    uniforms.shoreSamples={value:7};
    const land=layer(false),water=p[32]>.5?layer(true):null;
    const crystals=island?layer(false,true):null;
    if(crystals)crystals.side=T.FrontSide;
    screen(scene,uniforms,dome,defines);
    if(island){
        // Reuse a 256 KiB noise tile across the material, reflection and
        // sky passes. Avoid compiling four integer hashes per noise tap.
        const noise=new Uint8Array(512*512);
        for(let i=0;i<noise.length;i++){
            let h=(Math.imul(i%512,374761393)+Math.imul(i>>9,668265263)+0x27d4eb2d)>>>0;
            h=Math.imul(h^(h>>>13),1274126177);
            noise[i]=(h^(h>>>16))>>>24;
        }
        const tile=new T.DataTexture(noise,512,512,T.RedFormat);
        tile.magFilter=tile.minFilter=T.LinearFilter;
        tile.wrapS=tile.wrapT=T.RepeatWrapping;
        tile.needsUpdate=true;
        uniforms.fibres={value:tile};
        // Queue the planet shader while generating the coast. Geometry for
        // the first terrain tiles is only created when the camera is located.
        const samples=Promise.all([surfaceSamples(uniforms),botanicalAtlas(uniforms)]);
        scene.userData.samples=uniforms.samplesMap;
        planet=planetMaterial(uniforms,optics);
        // All three variants use position-only buffers. Start their driver
        // jobs together while the bed, shelter and textures are assembled.
        prepare([planet],[water,land,crystals].filter(Boolean));
        uniforms.strata={value:materialVolume()};
        const mirror=new T.Scene();
        uniforms.prints={value:new Float32Array(64)};
        uniforms.ripples={value:new Float32Array(12)};
        const clouds=cloudViews(uniforms,rays+optics+integrateClouds+`
            uniform bool reflected;
            void main(){
                vec3 d=ray(.55),eye=cameraPosition;
                if(reflected){d.y=-d.y;eye.y=2.*p[33]-eye.y;}
                gl_FragColor=cloudRay(eye,d,1.e9);
            }`);
        const mirrorLand=new T.ShaderMaterial({
            uniforms,defines,side:T.DoubleSide,
            vertexShader:fieldMath+surface+fixedGrid+(island?curvature:'')+`
                void main(){
                    vec2 x=gridPoint();
                    pos=vec3(x.x,ground(x),x.y);
                    gl_Position=projectionMatrix*viewMatrix*vec4(bendPoint(vec3(x.x,2.*p[33]-pos.y,x.y),p[33]),1.);
                }`,
            fragmentShader:optics+islandLight+`
                varying vec3 pos;
                void main(){
                    float h=pos.y-p[33];
                    if(h<0.)discard;
                    vec3 c=mix(vec3(.86,.74,.50),vec3(.18,.43,.13),smoothstep(.12,.52,h));
                    c*=.64+.24*grain(pos.xz*2.)+.22*visibility(pos,.04);
                    gl_FragColor=vec4(paintLight(c*tint())+paintLight(lamplight(pos)),1.);
                }`
        });
        const cast=createIsland(scene,program,uniforms,optics,mirror,groundProfile,
            (shader,shadow,bake)=>prepare([bake,clouds.material],[shader,shadow,mirrorLand]),fields);
        scene.userData.coastFields=cast.fields;
        scene.userData.ready=Promise.all([cast.ready,samples,airVolume.ready]);
        scene.userData.bake=cast.bake;
        scene.userData.cast=(renderer,camera)=>{
            scene.userData.incident=null;
            scene.userData.atmosphere.field=uniforms.cloudField;
            scene.userData.atmosphere.hearth=coastal?uniforms.flames?.value?.[0]:null;
            if(!uniforms.interior.value)clouds.project(renderer,camera,detail);
            if(coastal)cast(renderer,camera,detail);
            scene.userData.castNature?.(renderer);
        };
        uniforms.cloudPass=clouds.main;
        screen(mirror,{...uniforms,cloudPass:clouds.mirror},dome,defines);
        tiles(mirror,mirrorLand);
    }
    // Independent depth-tested passes prevent a wet vertex lifting a dry
    // triangle on a cliff. One shader program and one shared vertex buffer.
    function layer(water,crystal=false){
        return new T.ShaderMaterial({
        uniforms:{...uniforms},defines:{...defines,COAST_WATER:water?1:0,MINERAL:crystal?1:0},side:T.DoubleSide,
        vertexShader:fieldMath+surface+fixedGrid+(island?curvature:'')+(crystal?mineralVertex:`
            const bool waterLayer=COAST_WATER==1;
            #if COAST_WATER && defined(ISLAND)
            uniform vec4 windTrack;
            varying vec3 windResponse;
            // Estimate unobstructed fetch at water vertices. Four taps
            // upwind at 2, 6, 14 and 30 bed texels share the height field.
            // A dry bank also cuts off all the more distant samples.
            vec3 shortWind(vec2 x){
                vec2 flow=windTrack.zw;
                vec2 dir=flow*inversesqrt(dot(flow,flow)+.0625);
                vec4 bank=vec4(ground(x-.375*dir),ground(x-1.125*dir),
                    ground(x-2.625*dir),ground(x-5.625*dir));
                vec4 openSea=smoothstep(-.075,.045,seaLevel-bank);
                openSea.yzw=min(openSea.xyz,openSea.yzw);
                openSea.zw=min(openSea.xy,openSea.zw);
                // Weight the nearest water most strongly per metre.
                // Keep the wave phases fixed as wind changes direction.
                float energy=dot(openSea,vec4(.25,.31,.29,.15));
                vec2 along=dir*shortRays;
                return sqrt(energy*vec3(dot(dir,dir),.25+.75*along*along));
            }
            #endif
            void main(){
                vec2 x=gridPoint();
                float h=ground(x);
                vec2 dx=vec2(.09,0.);
                slopeNormal=vec3(ground(x-dx)-ground(x+dx),2.*dx.x,ground(x-dx.yx)-ground(x+dx.yx));
                if(waterLayer){
                    float shelf=p[33]-h;
                    #ifdef ISLAND
                    h=p[33]+seaHeightAtDepth(x,clockS,shelf);
                    #if COAST_WATER
                    windResponse=shortWind(x);
                    #endif
                    #else
                    float edge=smoothstep(-.2,.0,shelf)*(1.-smoothstep(.1,.45,shelf));
                    float surge=.038*sin(clockS*1.78+.55*sin(.94*clockS)+.64*grain(x*.7));
                    h=p[33]+swell(x)+edge*surge;
                    #endif
                }
                pos=vec3(x.x,h,x.y);
                #ifdef ISLAND
                gl_Position=projectionMatrix*viewMatrix*vec4(bendPoint(pos,p[33]),1.);
                #else
                gl_Position=projectionMatrix*viewMatrix*vec4(pos,1.);
                #endif
            }`),
        fragmentShader:optics+surface+(island?islandLight+surfaceShader:'')+`
            const bool waterLayer=COAST_WATER==1;
            #if COAST_WATER && defined(ISLAND)
            varying vec3 windResponse;
            #endif
            #if MINERAL
            varying vec4 mineral;
            #endif
            float shade(vec3 l){
            #ifdef ISLAND
                float contact=texture2D(shadeMap,projectLight(vec3(pos.x,0.,pos.z))).r;
                return (1.-.52*contact)*(.54+.46*visibility(pos,.012)*cloudLight(pos));
            #else
                float s=1.;
                for(int i=48;i<80;i+=8){
                    if(p[i]<.5)continue;
                    vec3 c=rgb(i+1)-pos;
                    float h=p[i+4],t=dot(l,c);
                    if(p[i]==3.){
                        t=dot(l.xz,c.xz)/max(.001,dot(l.xz,l.xz));
                        c.y-=clamp(c.y-t*l.y,-4.5*h,4.5*h);
                    }
                    if(t>0.)s=min(s,smoothstep(h*.7,h*1.35+.06*t,length(c-l*t)));
                }
                return .38+.62*s;
            #endif
            }
            // Stable world-space grains. Resolve individual grains only while
            // their diameter covers a pixel, then fade to filtered aggregates.
            float flecks(vec2 x,float width,float scale,float rarity){
                float fade=1.-smoothstep(.42,1.15,width*scale);
                if(fade<=0.)return 0.;
                vec2 q=x*scale,uv=fract(q)-.5;
                ivec2 id=ivec2(floor(q));
                float a=cell(id);
                if(a<rarity)return 0.;
                float b=cell(id+ivec2(-71,19)),c=cell(id+ivec2(5,-31));
                uv+=.37*(vec2(b,c)-.5);
                uv.y*=1.+.42*b;
                float r=.12+.21*c,aa=.02+.42*width*scale;
                float ink=1.-smoothstep(r-aa,r+aa,length(uv));
                return ink*(b-.58+.36*dot(uv,vec2(-1.,-1.))/r)*fade;
            }
            #ifdef ISLAND
            ${columnShader}
            uniform sampler2D spectralColumn;
            uniform vec3 reflect_dry,reflect_wet,reflect_quartz,reflect_ice,reflect_grass;
            uniform vec4 spectralPath;
            uniform sampler2D reflectionMap;
            uniform sampler2D capillaries;
            uniform sampler2D underwater;
            uniform vec3 ripples[4];
            uniform vec3 markers[5];
            uniform vec3 mooring;
            uniform vec2 hullAxis;
            uniform vec4 prints[16];
            float tracks(vec2 x){
                float depth=0.;
                for(int i=0;i<16;i++){
                    vec4 s=prints[i];
                    if(dot(s.zw,s.zw)<.5)break;
                    vec2 offset=x-s.xy;
                    if(dot(offset,offset)>.029)continue;
                    vec2 local=vec2(dot(offset,s.wz),dot(offset,vec2(s.z,-s.w)));
                    float toe=length((local-vec2(0.,.057))*vec2(18.,12.));
                    float heel=length((local+vec2(0.,.078))*vec2(21.,18.));
                    float r=min(toe,heel);
                    depth+=smoothstep(.0,.32,1.-r)*(.31-.64*local.x)-
                           .11*(1.-smoothstep(.0,.18,abs(r-1.05)));
                }
                return depth;
            }
            #endif
            vec3 beach(vec2 x,float width,float depth,vec3 v,vec3 l){
                float fine=grain(x*123.)-.5;
                float dots=flecks(x,width,107.,.68)*.26+flecks(x,width,37.,.968)*.38;
                float shells=flecks(x,width,14.,.986);
                float ripple=grain(x*vec2(3.2,19.)+1.93*grain(x*2.7));
                float damp=1.-smoothstep(.03,.169,-depth+.047*ripple);
                #ifdef ISLAND
                // The authored grain relief is in sqrt-light. Re-enter linear
                // light in wetBank, once, before reflection and the air path.
                vec3 sand=sqrt(mix(reflect_dry,reflect_wet,damp));
                #else
                vec3 sand=mix(vec3(1.,.912,.729),vec3(.69,.486,.302),damp);
                #endif
                sand+=.067*(ripple-.5)+.095*(grain(x*9.)-.5)+.067*(grain(x*31.)-.5);
                sand+=.13*fine*(1.-smoothstep(.004,.016,width))+dots+shells*.6;
                #ifdef ISLAND
                    float rippleLight=.5+.5*cos(57.*x.y+6.46*grain(x*3.1)+2.4*grain(x*10.));
                    vec4 granules=texture2D(basalt,x*.68);
                    sand+=vec3(.118,.116,.094)*(granules.b-.43)+.089*(granules.a-.5);
                    vec2 dune=x+.048*vec2(grain(2.1*x),grain(1.38*x));
                    float grit=texture2D(coastGrain,dune*1.72).g-.5;
                    float shelf=texture2D(coastGrain,mat2(.8,.6,-.6,.8)*dune*.66).g-.5;
                    sand+=vec3(.121,.108,.094)*grit+vec3(.11,.094,.084)*shelf;
                    sand+=vec3(.047,.063,.109)*(1.-damp);
                    float salt=.58*flecks(x,width,236.,.86);
                    sand+=vec3(.052,.036,.024)*(rippleLight-.48)*(1.-smoothstep(.013,.06,width));
                    sand+=vec3(.88,.81,.74)*salt+vec3(.26,.12,.026)*shells;
                    sand*=1.-.096*(1.-smoothstep(.017,.061,abs(depth+.11+.021*ripple)));
                    sand*=1.-tracks(x)*smoothstep(.0,.03,-depth);
                #endif
                float gloss=pow(1.-clamp(-v.y,0.,1.),3.);
                sand=mix(sand,horizon(),damp*(.13+.48*gloss));
                float sparkle=pow(max(0.,dot(reflect(v,vec3(0.,1.,0.)),l)),47.);
                sand+=vec3(1.,.95,.79)*damp*sparkle*(.68+fine*.43+1.6*dots);
                return sand;
            }
            #ifdef ISLAND
            // The analytic field covers the entire shore. Its IDs and crystal
            // centres match the relief mesh. The projected pixel area, not
            // the distance from the autofocus point, sets the filter width.
            void sandFacets(inout vec3 sand,inout vec3 n,vec2 x,float pixelM,float depth,vec3 v,vec3 l){
                const float spacing=.0021;
                float px=pixelM/spacing;
                float resolved=(1.-smoothstep(.42,1.38,px))*smoothstep(-.48,-.29,depth)
                    *(1.-smoothstep(.016,.09,depth));
                if(resolved<.001)return;
                // Evaluate the neighbouring centres as well. Clipping each
                // crystal at its own cell boundary prints the lattice at 2x.
                vec2 q=x/spacing-.5;
                ivec2 origin=ivec2(floor(q));
                float area=0.,pigment=0.,gloss=0.;
                vec2 slopes=vec2(0.);
                float aa=min(.24,.025+.31*px);
                for(int i=0;i<4;i++){
                    ivec2 id=origin+ivec2(i%2,i/2);
                    float b=cell(id+ivec2(-71,19)),c=cell(id+ivec2(5,-31));
                    vec2 uv=q-vec2(id)-.81*(vec2(b,c)-.5);
                    float a=cell(id),seed=cell(id+ivec2(12,-17));
                    // Uneven quartz edges. Nothing extends more than one
                    // cell past its nominal centre, even under filtering.
                    float r=.245+.21*seed;
                    vec2 axis=vec2(a-.5,c-.5);
                    axis*=inversesqrt(dot(axis,axis)+.001);
                    vec2 cut=uv+axis*(.17+.29*b)*dot(uv,axis);
                    float outline=max(length(cut),max(abs(uv.x+.5*uv.y),abs(uv.y-.63*uv.x)));
                    float facet=1.-smoothstep(r-aa,min(.594,r+aa),outline);
                    float quartz=smoothstep(.72,.99,a);
                    pigment+=facet*(.55*(b-.5)+.28*(quartz-.14)-.58*(1.-step(.027,a)));
                    slopes+=facet*(.62*uv/r+.56*(vec2(c,a)-.5));
                    gloss+=facet*(.21+.68*quartz);
                    area+=facet;
                }
                float cover=resolved/max(1.,area);
                sand*=1.+cover*pigment;
                n=normalize(n+vec3(slopes.x,0.,slopes.y)*cover);
                sand+=cover*gloss*pow(max(0.,dot(reflect(v,n),l)),61.);
            }
            uniform int shoreSamples;
            vec3 wetBank(vec3 col,vec2 x,float shelf,float runup,float t,vec3 v,vec3 n,vec3 l,float light,float slope){
                // Resolve wet sand from the live column. Only reconstruct
                // the offshore tail beyond its footprint.
                float exposed=texture2D(shadeMap,projectLight(vec3(x.x,0.,x.y))).g;
                float damp=.73*wetLayer.z*exposed;
                if(runup>0.&&shelf<.15){
                    float edge=max(abs(x.x),abs(x.y));
                    float coverage=coastDetail*(1.-smoothstep(13.,16.,edge));
                    float memory=waterMatter(x,0.).b;
                    if(coverage<1.){
                        vec4 mode=waveAmplitudes(x);
                        float pores=.7+.39*grain(x*3.1),history=0.;
                        for(int i=1;i<=shoreSamples;i++){
                            float ago=float(i)*.42,at=t-ago;
                            float past=dot(mode,wavePhase(at))+windWave(x,at)+oceanBands(x,at,shelf).x;
                            past+=swash(x,at,shelf);
                            history=max(history,smoothstep(-.021,.009,shelf+past)*exp(-ago*pores*.56));
                        }
                        memory+=(1.-coverage)*history;
                    }
                    damp=max(damp,memory);
                }
                float powder=wetLayer.w*exposed*smoothstep(.015,.16,-shelf)*smoothstep(.19,.83,n.y);
                col=mix(col,vec3(.89,.94,.98),powder);
                damp*=1.-powder;
                col=paintLight(col)*light*(.66+.57*slope)*(1.-damp*.38);
                float glintWet=pow(max(0.,dot(reflect(v,n),l)),103.);
                col+=damp*light*(vec3(.034,.083,.15)*pow(1.-abs(dot(v,n)),3.)+glintWet);
                return col;
            }
            #endif
            void main(){
                #ifdef ISLAND
                vec3 d=bendPoint(pos,p[33])-cameraPosition;
                #else
                vec3 d=pos-cameraPosition;
                #endif
                vec3 v=normalize(d),n=normalize(slopeNormal),l=sunDir();
                vec2 x=pos.xz;
                #ifdef ISLAND
                // Leave the open ocean to the analytic sphere outside the
                // simulation. Fade inside the inscribed circle, never the box.
                if(dot(x,x)>132.*132.||behindSea(length(d),pos.y-p[33]))discard;
                #endif
                float light=shade(l),t=clockS;
                float footprint=.7*length(fwidth(x));
                #if !COAST_WATER && defined(ISLAND) && !MINERAL
                float pixelM=sqrt(abs(determinant(mat2(dFdx(x),dFdy(x)))));
                #endif
                float grainy=grain(x*3.1)+.26*grain(x*17.);
                float bed=ground(x);
                float shelf=p[33]-bed;
                float runup=smoothstep(-.2,.0,shelf)*(1.-smoothstep(.1,.45,shelf));
                #ifdef ISLAND
                // Outside the shoals the spherical ocean is already in
                // the colour buffer. Keep its depth as well as its colour.
                // The sky has no solid depth. The bottom must never draw over
                // distant water, even where we elide the water mesh entirely.
                if(!waterLayer&&pos.y<p[33]-.38)discard;
                if(shelf>=2.95&&dot(x,x)>=48.*48.&&dot(d,d)>=39.*39.){
                    if(!waterLayer)discard;
                    float hit=oceanHit(v);
                    float reach=hit>0.?hit:length(d);
                    vec3 deep=openOcean(planetPoint(v,reach),v,reach);
                    if(observer.w>105.)deep=coverClouds(deep,gl_FragCoord.xy/sceneSize);
                    gl_FragColor=vec4(deep,105./255.);
                    return;
                }
                vec4 oceanRoll=vec4(0.);
                float depth=waterLayer?pos.y-bed:shelf;
                if(!waterLayer&&runup>0.)depth+=seaHeightAtDepth(x,clockS,shelf);
                #else
                float surge=.038*sin(t*1.78+.55*sin(.94*t)+.64*grain(x*.7));
                float depth=p[32]>.5?shelf+swell(x)+runup*surge:-5.;
                #endif
                float aa=clamp(fwidth(depth)*.8,.001,.04);
                float wet=smoothstep(-aa,aa,depth);
                vec3 col=vec3(0.),sand=vec3(.76,.576,.351);
                float substance=waterLayer&&depth>0.?21.:22.;
                if(depth>-.8&&depth<.17)sand=beach(x,footprint,depth,v,l);
                // Beyond the blended shoreline the water pass replaces
                // the bed completely and refracts its own bottom sample.
                #if COAST_WATER && defined(ISLAND)
                if(depth<=-aa)discard;
                // At the contact line a millimetre film reveals the same
                // dark, reflective substrate as the exposed side of the bank.
                if(depth<.05)col=wetBank(sand,x,shelf,runup,t,v,n,l,light,max(0.,dot(n,l)));
                #else
                if(!waterLayer||depth<aa){
                    float slope=max(0.,dot(n,l));
                    float m=grain(x*.81);
                    float patchiness=m+.13*grainy;
                    vec3 grass=mix(vec3(.19,.46,.15),vec3(.61,.81,.21),m);
                    #ifdef ISLAND
                        // Irregular ground cover and leaf litter, anchored to
                        // the hillside instead of stretched up the steep faces.
                        vec2 bank=x+.065*grain(x*4.6);
                        vec3 w=n*n;
                        float tuft=grain(bank*7.9)+.49*grain(bank*19.4)+.27*grain(bank*49.);
                        vec2 wall=vec2(bed,x.y);
                        float vertical=w.x*(grain(wall*6.8)+.54*grain(wall*18.4))
                            +w.z*(grain(pos.xy*6.8)+.54*grain(pos.xy*18.4));
                        tuft=w.y*tuft+vertical;
                        grass=mix(vec3(.156,.246,.105),vec3(.54,.65,.25),.42*m+.32*tuft);
                        // Overlap two orientations at different scales. Retain
                        // the fine silhouette in the mip chain during motion.
                        vec2 soil=x+.032*vec2(grain(x*2.7),grain(x*3.1+.44));
                        vec3 stems=texture2D(meadowSky,soil*.93).rgb;
                        vec3 straw=texture2D(meadowSky,mat2(.72,.69,-.69,.72)*soil*1.52).rgb;
                        float fringe=stems.r+.63*straw.r-.71;
                        grass*=.86+.17*tuft+.72*fringe+.08*(stems.g-.44);
                        grass+=vec3(.092,.04,.013)*smoothstep(.56,.89,stems.g);
                        patchiness+=.46*(tuft-.78)+.37*fringe;
                        if(hasSurfaces()&&footprint<.026&&depth<-.28){
                            vec3 turf=surfaceAt(soil*1.47,9.);
                            float reach=1.-smoothstep(.006,.026,footprint);
                            grass=mix(grass,turf*vec3(.73,.88,.69),.38*reach);
                            n=microNormal(pos,n,.004*grainHeight(turf)*reach);
                        }
                    #else
                        grass=mix(grass,mix(rgb(20),rgb(23),m),.52);
                        if(p[26]>.15){
                            grass+=.07*sin(dot(x,vec2(1.4,.9))+t*(1.1+p[28]*.8));
                            float a=.93-clamp(p[44],0.,1.)*.1;
                            grass=mix(grass,rgb(29),smoothstep(a,a+.045,grain(x*11.5+vec2(3.1,-2.7))));
                        }
                    #endif
                    vec3 cliff=mix(vec3(.32,.23,.21),vec3(.60,.54,.43),patchiness);
                    #ifdef ISLAND
                        vec4 rock=outcrop(pos*.51,n);
                        vec3 coral=surfaceSample(x*1.26+.066*grain(x*.93),vec2(1.));
                        float shoreDetail=samplesReady*(1.-smoothstep(.007,.036,footprint));
                        if(hasSurfaces()&&depth>-.6&&footprint<.006){
                            // Resolve the gaps between physical grains without
                            // darkening the distant shore or the refracted bed.
                            float reach=1.-smoothstep(.0012,.006,footprint);
                            vec2 grainUV=mat2(.8,.6,-.6,.8)*x*13.+.074*grain(x*17.);
                            vec3 quartz=surfaceAt(grainUV,8.);
                            sand*=1.+reach*.83*(quartz-vec3(.74,.59,.42));
                            n=microNormal(pos,n,.0012*grainHeight(quartz)*reach);
                        }
                        sand*=mix(vec3(1.),.29+coral*vec3(.84,.89,.97),shoreDetail);
                        n=microNormal(pos,n,.004*grainHeight(coral)*shoreDetail*smoothstep(-.48,-.22,depth));
                        float exposed=1.-smoothstep(.48,.86,n.y);
                        n=normalize(n+rock.xyz*exposed*.58);
                        slope=max(0.,dot(n,l));
                        cliff*=vec3(1.36,1.19,1.06);
                        if(hasSurfaces()&&exposed>.04){
                            vec2 ridgeUV=abs(n.x)>abs(n.z)?pos.zy:pos.xy;
                            vec3 ridge=surfaceAt(ridgeUV*.71,11.);
                            cliff=mix(cliff,ridge*vec3(.86,.78,.70),exposed*.45);
                        }
                        cliff*=.57+.32*tuft+.19*grain(bank*62.)+1.39*(rock.w-.42);
                        grass*=vec3(.88,.9,.91)*(.91+.25*rock.w);
                        cliff=mix(cliff,grass,.72*smoothstep(.72,1.04,tuft+.28*n.y));
                    #endif
                    #ifdef ISLAND
                    grass=mix(grass,sqrt(reflect_grass)*(.67+.51*m),.32);
                    #endif
                    col=mix(sand,grass,smoothstep(.35,.52,-depth-.15*patchiness));
                    col=mix(cliff,col,smoothstep(.50,.83,n.y+.075*grainy));
                    substance=n.y+.075*grainy<.665?23.:-depth-.15*patchiness>.435?24.:22.;
                    #ifdef ISLAND
                    if(worksite>.5){
                        vec4 packedBed=texture2D(heights,x/144.+.5);
                        float excavation=dot(packedBed.rg-packedBed.ba,vec2(256.,1.))*255./4096.;
                        float disturbed=smoothstep(.002,.021,abs(excavation));
                        vec3 fresh=beach(x,footprint,clamp(depth,-.42,.09),v,l);
                        if(worksite>1.5)fresh*=vec3(.39,.30,.24);
                        fresh*=mix(.45,1.,smoothstep(-.085,.03,excavation));
                        col=mix(col,fresh,disturbed);
                    }
                    #if !MINERAL && !COAST_WATER
                    sandFacets(col,n,x,pixelM,depth,v,l);
                    slope=max(0.,dot(n,l));
                    #endif
                    #if MINERAL
                    // Sample the same coral colour, footprint shadow, wetness
                    // and directional visibility as the bed under this grain.
                    vec3 facet=normalize(cross(dFdx(pos),dFdy(pos)));
                    float quartz=smoothstep(.72,.99,mineral.x);
                    vec3 tintStone=mix(vec3(.68,.53,.39),vec3(1.16,1.12,1.02),mineral.y);
                    if(mineral.x<.024)tintStone*=vec3(.32,.33,.41);
                    col*=mix(vec3(1.),mix(tintStone,1.22*sqrt(reflect_quartz),quartz)*(.89+.19*mineral.z),mineral.w);
                    n=normalize(mix(n,facet,.58*mineral.w));
                    slope=max(0.,dot(n,l));
                    col+=mineral.w*light*(.21+.53*quartz)*pow(max(0.,dot(reflect(v,n),l)),54.);
                    #endif
                    col=wetBank(col,x,shelf,runup,t,v,n,l,light,slope);
                    #else
                    col*=light*(.77+.39*slope);
                    #endif
                }
                #endif
                #if COAST_WATER
                if(waterLayer&&depth>-aa){
                    vec2 q=x*clamp(p[35]*.24,.75,1.55);
                    vec2 drift=vec2(.36*t,-.26*t);
                    #ifdef ISLAND
                    // Shallow-water horizontal excursion follows g grad(eta)/omega^2.
                    // Move small features with the swell, including its return phase.
                    vec4 ph=wavePhase(t),pull=ph*vec4(3.976,3.976,1.767,1.767);
                    vec2 dx=vec2(.25,0.);
                    vec4 gradX=2.*(waveAmplitudes(x+dx)-waveAmplitudes(x-dx));
                    vec4 gradZ=2.*(waveAmplitudes(x+dx.yx)-waveAmplitudes(x-dx.yx));
                    oceanRoll=oceanBands(x,t,shelf);
                    vec2 slopeSea=vec2(dot(gradX,ph),dot(gradZ,ph))+oceanRoll.yz;
                    vec2 excursion=vec2(dot(gradX,pull),dot(gradZ,pull));
                    q-=excursion;
                    drift*=.64;
                    #endif
                    float chop=grain(q*2.1+drift);
                    float lace=grain(q*6.3-drift+chop);
                    float detail=grain(q*vec2(15.,29.)+drift);
                    #ifdef ISLAND
                    // A rising shallow crest seeds white water. The shelf
                    // wave moves toward dry sand.
                    float rise=dot(waveAmplitudes(x),ph.yxwz*vec4(-1.571,1.571,-2.356,2.356));
                    float crest=shelf*26.+t*2.38+1.8*grain(q*.89)+clamp(7.*rise,-1.,1.);
                    #else
                    float crest=shelf*26.+t*2.38+1.8*grain(x*.89);
                    #endif
                    float breaker=pow(max(0.,sin(crest)),6.)*smoothstep(.052,.15,shelf)*
                        (1.-smoothstep(.25,.55,shelf));
                    float a=sin(dot(q,vec2(3.2,5.6))+4.1*chop-2.2*t);
                    float b=sin(dot(q,vec2(-5.4,2.3))+3.9*lace+1.7*t);
                    vec2 tilt=vec2(.52*a-.35*b+chop-.5,.46*a+.62*b+lace-.5);
                    tilt+=(vec2(detail,grain(q*21.-drift))-.5)*.8;
                    #ifdef ISLAND
                    // Fine foam at the waterline of wet timber. The wake
                    // gradient and breaking strength come from the solver.
                    float station=clamp(round((x.x-(${pier.start}))/1.52),0.,6.);
                    vec2 piling=vec2(x.x-(${pier.start}+station*1.52),abs(x.y-(${pier.z}))-${pier.half});
                    vec2 hull=mat2(hullAxis.x,-hullAxis.y,hullAxis.y,hullAxis.x)*(x-mooring.xz);
                    float hd=length(hull*vec2(.324,1.))-${.295*sloop.scale};
                    float pd=length(piling)-.092;
                    float contact=min(pd,hd);
                    for(int i=0;i<5;i++){
                        vec2 off=abs(x-markers[i].xz);
                        contact=min(contact,i==4?max(off.x,off.y)-.23:length(off)-.14);
                    }
                    vec2 wake=wakeAt(x,t);
                    vec2 uStep=vec2(1./6.,0.);
                    vec2 slopeWake=3.*vec2(wakeAt(x+uStep,t).x-wakeAt(x-uStep,t).x,
                        wakeAt(x+uStep.yx,t).x-wakeAt(x-uStep.yx,t).x);
                    // A roof suppresses direct impacts. Unforced swell,
                    // breakers and wakes can still pass under the jetty.
                    float openSky=texture2D(shadeMap,projectLight(vec3(x.x,0.,x.y))).g;
                    float breeze=windResponse.x*sqrt(openSky);
                    tilt=.61*(tilt*(.33+.67*breeze)+breaker*.67)-9.*(slopeSea+slopeWake)
                        +rain(x,t)*openSky*2.1*(1.-smoothstep(.01,.055,footprint));
                    float splash=wake.y;
                    for(int i=0;i<4;i++){
                        vec3 stepAt=ripples[i];
                        if(stepAt.z>0.&&stepAt.z<1.6){
                            vec2 u=x-stepAt.xy;
                            float radius=length(u);
                            float edge=radius-.07-1.05*stepAt.z;
                            float front=exp(-abs(edge)*7.-stepAt.z*1.98);
                            tilt+=front*sin(42.*edge)*u/max(radius,.001);
                            splash+=.36*front;
                        }
                    }
                    // Short wind waves ride the solved horizontal displacement.
                    // Counter-rotate the second slope into the water's basis.
                    mat2 windFrame=mat2(.8,.6,-.6,.8);
                    vec4 ripple=texture2D(capillaries,.29*q+.083*drift);
                    vec2 crossSlope=texture2D(capillaries,windFrame*q*.79-.19*drift).rg-.5;
                    vec2 shortWave=vec2(180.,310.);
                    vec2 filterWave=1.-smoothstep(vec2(.7),vec2(3.14),shortWave*footprint);
                    vec2 slopes=shortRays*(cos(shortWave*(q*shortRays)-coastRipple.xy)
                        *coastRipple.zw*filterWave*windResponse.yz);
                    tilt+=(.32*sqrt(openSky)*slopes+(.22+breeze*coastRipple.z)*(.55*(ripple.rg-.5)+.28*crossSlope*windFrame))
                        *smoothstep(.0,.21,depth);
                    tilt*=1.-coastPhase.x;
                    #else
                    tilt+=breaker*.67;
                    #endif
                    vec3 wave=normalize(vec3(.092*tilt.x,1.,.114*tilt.y));
                    vec3 reflection=reflect(v,wave);
                    float r=(1.-p[36])/(1.+p[36]);
                    float k=pow(clamp(1.+dot(v,wave),0.,1.),5.);
                    float deep=max(0.,depth)*clamp(.65+.4*p[37],.8,1.4);
                    #ifdef ISLAND
                    // Refract the view ray toward the bed. Correct its path once
                    // for the slope. The optical path attenuates red first.
                    float eta=max(1.0001,coastPhase.z+spectralPath.w);
                    vec3 rayIn=refract(v,wave,1./eta);
                    float path=max(0.,depth)/max(.57,-rayIn.y);
                    vec2 bedPoint=x+rayIn.xz*path;
                    float bottomDepth=max(0.,p[33]-ground(bedPoint));
                    path=mix(path,min(4.5,bottomDepth/max(.57,-rayIn.y)),.60);
                    bedPoint=x+rayIn.xz*path;
                    float grit=flecks(bedPoint,footprint,19.,.76)+.67*flecks(bedPoint,footprint,5.6,.93);
                    float ridges=grain(bedPoint*3.)+.48*grain(bedPoint*19.);
                    vec3 bottom=vec3(mix(.71,1.22,clamp(ridges*.77,0.,1.)));
                    bottom+=.42*grit+.107*(texture2D(coastGrain,bedPoint*1.63).g-.5);
                    vec2 focus=bedPoint*.32-.09*excursion+.041*drift;
                    focus+=.065*vec2(grain(bedPoint*.91+drift),grain(bedPoint*1.23-drift*.49));
                    float lens=texture2D(capillaries,focus+tilt*.027).b;
                    float bend=texture2D(capillaries,windFrame*focus*1.47-.08*drift).b;
                    bottom+=.48*(lens+.64*bend+1.68*lens*bend)*smoothstep(.018,.19,path)
                        *(.24+.87*chop)*(1.-smoothstep(.65,1.84,path));
                    // Integrate the camera path plus the refracted path of
                    // direct sunlight. Only the bed term gets the caustic gain.
                    float sunUp=max(.0,dot(l,wave));
                    float down=max(.0,depth)*inversesqrt(1.-(1.-sunUp*sunUp)/(eta*eta));
                    float u=spectralPath.x+spectralPath.y*sqrt(clamp((path+down)*spectralPath.z,0.,1.));
                    // Reef exposure is fixed to the bed, never to the view angle.
                    float carbonate=smoothstep(.04,.72,max(.0,p[33]-ground(bedPoint)));
                    vec3 bedLight=mix(texture2D(spectralColumn,vec2(u,1./6.)).rgb,
                        texture2D(spectralColumn,vec2(u,5./6.)).rgb,carbonate);
                    vec3 volume=texture2D(spectralColumn,vec2(u,.5)).rgb;
                    vec3 lagoon=(volume+bottom*bedLight)*(.90+.16*grain(bedPoint*.76));
                    if(coastDetail>0.&&dot(x,x)<400.){
                        vec3 stepWater=rayIn*min(path,3.8)*.25;
                        vec2 load=vec2(0.);
                        for(int i=0;i<4;i++){
                            vec3 sampleAt=stepWater*(float(i)+.5);
                            load+=waterMatter(x+sampleAt.xz,-sampleAt.y).rg;
                        }
                        lagoon=scatterMatter(lagoon,load*length(stepWater));
                    }
                    lagoon=mix(paintLight(sand),lagoon,smoothstep(.0,.059,depth));
                    vec2 uv=gl_FragCoord.xy/sceneSize;
                    vec4 animal=coastDetail<=0.?vec4(0.):texture2D(underwater,uv+tilt*vec2(.004,.008)*smoothstep(.0,.58,depth));
                    float fishVisibility=coastDetail*animal.a*smoothstep(.05,.18,depth)*(.87-.4*smoothstep(.34,2.1,path));
                    lagoon=mix(paintLight(lagoon),animal.rgb/max(animal.a,.001)*vec3(.72,.93,.98),fishVisibility);
                    uv+=tilt*vec2(.012,.036)*smoothstep(.0,.16,deep);
                    vec3 mirror=paintLight(horizon());
                    if(coastDetail>0.)mirror=mix(mirror,texture2D(reflectionMap,clamp(uv,.001,.999)).rgb/
                        max(paintLight(tint()),vec3(.04)),coastDetail);
                    float ci=clamp(-dot(v,wave),0.,1.);
                    float ct=sqrt(max(0.,1.-(1.-ci*ci)/(eta*eta)));
                    float rs=(ci-eta*ct)/(ci+eta*ct),rp=(ct-eta*ci)/(ct+eta*ci);
                    float fresnel=.5*(rs*rs+rp*rp);
                    vec3 ocean=mix(lagoon*light,mirror,fresnel);
                    #else
                    vec3 lagoon=mix(vec3(.29,.862,.786),vec3(.015,.719,.797),smoothstep(.04,.57,deep));
                    lagoon=mix(lagoon,vec3(.018,.335,.73)+rgb(40)*.08,smoothstep(.36,2.55,deep));
                    float net=abs(chop+.33*lace-.675);
                    lagoon+=.16*(1.-smoothstep(.001,.052+footprint,net))*exp(-deep*1.8)*
                            (1.-smoothstep(.05,.24,footprint));
                    lagoon=mix(sand,lagoon,.08+.92*smoothstep(-.018,.17,depth+.025*(chop-.5)));
                    vec3 mirror=mix(horizon(),vec3(.075,.40,.96),smoothstep(0.,.76,reflection.y));
                    mirror=mix(mirror,vec3(.98,.94,.96),smoothstep(.54,.77,grain(reflection.xz*4.6+drift*.03)));
                    vec3 ocean=mix(lagoon*light,mirror,.11+mix(r*r,.67,k));
                    #endif
                    float spec=max(0.,dot(reflection,l));
                    #ifdef ISLAND
                    float sunPath=.084*pow(spec,51.)+.36*pow(spec,433.)+4.24*pow(spec,2930.);
                    ocean+=max(0.,(light-.45)*1.82)*vec3(1.,.945,.755)*sunPath*(.81+.4*detail);
                    #else
                    float glint=(pow(spec,106.)*.47+pow(spec,720.)*1.46)*
                        (1.-.84*smoothstep(.04,.31,footprint));
                    ocean+=light*vec3(1.,.97,.78)*glint*(.42+.85*detail);
                    ocean+=.23*smoothstep(.73,1.30,tilt.y)*smoothstep(.54,.87,lace);
                    #endif
                    // The run-up edge, residual bubbles and breaking crests
                    // travel at different rates. Preserve a clear film at low tide.
                    float bubbles=grain(42.*x+chop-drift*.33);
                    float edge=depth+.012*(chop-.5)+.006*(lace-.5);
                    float foam=1.-smoothstep(.001,.004+aa,edge);
                    float wash=1.-smoothstep(.003,.128,depth+.045*(chop-.5));
                    float weave=lace*.46+detail*.29+bubbles*.25;
                    float froth=smoothstep(.45,.63,weave+.09*sin(crest));
                    foam+=wash*(.19+.83*froth)+breaker*(.18+.8*froth);
                    #ifdef ISLAND
                    float perforation=grain((x-excursion)*33.+3.6*lace+drift*.32);
                    float pearls=1.-smoothstep(.006,.078+footprint*4.,abs(perforation-.47));
                    foam+=pearls*.28*wash+.56*exp(-18.*max(0.,contact))*froth;
                    foam+=wash*pearls*smoothstep(.01,.08,rise)*.36;
                    foam+=splash*(.38+.72*perforation+.28*pearls);
                    // Ocean swells modulate the slope everywhere. Only shoaling
                    // crests break, and only along part of each moving front.
                    float bankBreak=1.-smoothstep(.72,1.95,shelf);
                    float sprayLine=smoothstep(.44,.8,.58*chop+.42*lace+.18*(perforation-.5));
                    foam+=oceanRoll.w*bankBreak*sprayLine*(.37+.51*pearls);
                    // Wind whitecaps on compressed, steep crests.
                    foam+=smoothstep(.19,.36,length(slopeSea))*oceanRoll.w*
                        smoothstep(.5,1.7,shelf)*(.24+.63*perforation);
                    float cells=texture2D(capillaries,(x-excursion)*1.42+.18*drift).a;
                    foam*=.56+.51*cells+.27*ripple.a;
                    vec2 filmFlow=x-excursion+.027*vec2(chop,lace)+.052*drift;
                    float lacework=texture2D(coastGrain,filmFlow*vec2(.89,1.36)).a;
                    float voids=smoothstep(.25,.74,lacework+.23*(cells-.5));
                    foam*=mix(1.,.51+1.03*voids,wash);
                    foam+=wash*(.19*cells+.36*voids);
                    vec4 plume=waterMatter(x,0.);
                    foam+=plume.r*(.28+.47*cells)+plume.a*voids*.18*bankBreak;
                    // Break up the leading edge. Bubbles drain and burst as
                    // the film thins, revealing patches of sand between them.
                    float film=depth+.012*(lacework-.5)+.007*(perforation-.5);
                    wet*=smoothstep(.0,.022+aa*.35,film);
                    foam*=smoothstep(.003,.026,film)*mix(.38,1.,mix(voids,1.,smoothstep(.018,.056,depth)));
                    ocean*=1.-.18*smoothstep(.22,.86,foam);
                    foam*=1.-coastPhase.x-coastPhase.y;
                    if(coastPhase.x>0.){
                        float frost=grain(x*.93)+.4*grain(x*14.);
                        vec3 sheet=reflect_ice*mix(.52,1.37,smoothstep(.13,1.3,frost));
                        ocean=mix(ocean,sheet*light+.11*mirror,coastPhase.x);
                    }
                    ocean=mix(ocean,vec3(.8,.87,.91)*light,coastPhase.y*(.23+.46*chop));
                    #endif
                    ocean=mix(ocean,vec3(1.)*light,clamp(foam,0.,.975));
                    col=mix(col,ocean,wet);
                }
                #endif
                #ifdef ISLAND
                col=aerial(col*paintLight(tint())+paintLight(lamplight(pos)),v,length(d));
                if(waterLayer){
                    // Use the physical depth of the banks, so the rectangular
                    // simulation domain cannot show through in an aerial view.
                    float farSea=smoothstep(79.,131.,length(x));
                    float basin=smoothstep(1.1,2.95,shelf)*smoothstep(10.,48.,length(x));
                    float edge=max(farSea,basin
                        *mix(.21,1.,smoothstep(8.,39.,length(d))));
                    if(edge>0.){
                        float hit=oceanHit(v);
                        float reach=hit>0.?hit:length(d);
                        vec3 deep=openOcean(planetPoint(v,reach),v,reach);
                        if(observer.w>105.)deep=coverClouds(deep,gl_FragCoord.xy/sceneSize);
                        col=mix(col,deep,edge);
                    }
                }
                #else
                float dist=length(d);
                col=mix(col*tint(),distanceColor(v),.25*smoothstep(10.,56.,dist)+.75*smoothstep(52.,88.,dist));
                #endif
                #ifdef ISLAND
                gl_FragColor=vec4(col,substance*(5./255.));
                #else
                gl_FragColor=vec4(col,1.);
                #endif
            }`
        });
    }
    for(const material of [land,water,crystals])if(material)Object.assign(material.uniforms,uniforms);
    const landLOD=tiles(scene,land,!island,.6);
    const minerals=island&&sandPatch(scene,crystals,groundProfile);
    const waterLOD=water?tiles(scene,water,true,.5):null;
    // The island shaders supply their own directional light. Keeping the
    // Three light lists identical lets both eyes link the same programs.
    let sun,ambient;
    if(!island){
        sun=new T.DirectionalLight();ambient=new T.AmbientLight();
        sun.position.fromArray(p,1);scene.add(sun,ambient);
    }
    if(!island)for(let i=48;i<80;i+=8){
        const kind=Math.round(p[i]),s=p[i+4]>.04?p[i+4]:.4,h=p[i+7];
        if(!kind)continue;
        const geo=kind===1?new T.SphereGeometry(s,32,20):
            kind===2?new T.BoxGeometry(2.8*s+.1,1.3*s+.1,1.7*s+.1):
            kind===3?new T.CylinderGeometry(s,s,9*s,40):new T.TorusGeometry(s,.16*s,12,48);
        const color=p[i+6]===1?new T.Color(.10+.08*h,.30+.14*h,.09):new T.Color().setHSL(h,.42,.55);
        const solid=new T.Mesh(geo,new T.MeshLambertMaterial({color}));
        solid.position.fromArray(p,i+1);scene.add(solid);
    }
    if(island){
        locate=planetaryView(scene,uniforms,optics,planet);
        scene.userData.optics={air:1};
        scene.userData.atmosphere={field:uniforms.cloudField,volume:uniforms.strata,offset:-p[33],chart:uniforms.chartOrigin.value,observer:uniforms.observer.value,
            clock:uniforms.clockS,sun:uniforms.solarVector,wind:uniforms.windTrack.value};
    }
    const showRain=island&&precipitation(scene,uniforms);
    const cosmos=island&&spaceView(uniforms.strata,()=>{scene.userData.refreshExhibits=true;},format);
    if(island){
        uniforms.starlight.value=cosmos.texture;
        scene.userData.prepareSpace=cosmos.prepare;
        scene.userData.resizeSpace=cosmos.resize;
    }
    let seenView,seenLight,seenTime,seenWeather;
    return (camera,state,now,scaledPose=null)=>{
        const tick=state.frozen?state.freezeTime-state.epoch:now;
        const t=1.25+(state.frozen&&Number.isSafeInteger(state.cursor)?state.cursor/60:state.seconds+(tick-(state.delay||0))*.001);
        if(!scaledPose&&state.frozen&&seenView===state.view&&seenLight===state.light&&seenTime===t&&seenWeather===state.weather&&!scene.userData.refreshExhibits)return false;
        scene.userData.refreshExhibits=false;
        seenView=scaledPose??state.view;seenLight=state.light;seenTime=t;
        seenWeather=state.weather;
        uniforms.phase.value.set(state.light?.night??0,state.light?.twilight??0);
        const away=island&&state.view.space;
        const altitude=away?Math.hypot(...away.delta)-radius:(scaledPose??state.view).y-p[33];
        if(island){
            const life=uniforms.life,view=state.view;
            scene.userData.worksite?.(view.soil,view.visitId);
            life.boat=view.boat;
            life.shoot=view.shoot;
            life.player=view.actor&&!view.diving?view:null;
            scene.userData.optics.portrait=!!life.player;
            life.frozen=state.frozen;
            life.policy=state.motion;
            life.encounter=state.encounter;
            life.samples=state.frozen?null:scene.userData.motion;
            if(state.frozen)scene.userData.motion.reset();
            else if(away)life.samples.observe(12,t,...away.delta,away.anchor);
            else if(view.frame){
                const u=view.frame[1],r=radius+altitude;
                const medium=view.diving?10:altitude>50?11:9;
                life.samples.observe(medium,t,u[0]*r,u[1]*r,u[2]*r,view.visitId);
            }
            scene.userData.exterior=false;
            scene.userData.cosmos=null;
            if(away){
                scene.userData.cosmos=cosmos;
                scene.userData.exterior=!cosmos.update(state.view,t,null,null,life);
                if(scene.userData.exterior){
                    uniforms.clockS.value=t;
                    scene.userData.drawPilot=null;
                    if(life.player)locate(camera,view,cosmos.camera,true);
                    return true;
                }
            }
            // Local time rotates the globe. Return to the planetary
            // reference frame gradually, before the floating origin moves.
            uniforms.phase.value.multiplyScalar(1-T.MathUtils.smoothstep(altitude,850,9200));
            const fire=combustion(state.view.fireBed,t);
            const burn=uniforms.burn.value;
            const torch=combustion({mass:.35,moisture:12},t,.43**2);
            burn.set(fire.radiation/18000,(fire.convection/50000)**.4,fire.smoke/.000043,
                torch.radiation/(18000*.43**2));
            scene.userData.atmosphere.soot=burn.z;
            const stationAir=coastalAir(state.view.storm,t);
            const preset=presetAt(state.view.showers,t);
            const skyMode=preset?.kind??(state.view.showers?'':seenWeather);
            airVolume(skyMode,stationAir,t);
            lighting.update(uniforms.phase.value,skyMode,altitude,state.view.diving,t,stationAir,state.view.physics?.coast,preset);
            const drift=uniforms.windTrack.value;
            life.samples?.observe(8,t,drift.x,0,drift.y);

        }
        if(island&&state.view.prints)uniforms.prints.value=state.view.prints;
        const {x,y,z,yaw,pitch}=state.view;
        uniforms.clockS.value=t;
        if(island){
            // The optical controls change the frustum, never the pose or the
            // model state. Space has its own survey projection.
            const settings=away?null:state.view.photo;
            scene.userData.optics.settings=settings;
            scene.userData.optics.source=selectLight(away?undefined:state.view.illumination);
            camera.zoom=settings?.zoom??1;
            const shift=(settings?.shift??0)*.01;
            if(shift)camera.setViewOffset(16,9,0,-9*shift,16,9);
            else if(camera.view?.enabled)camera.clearViewOffset();
            coastal=locate(camera,scaledPose??followView(state.view,groundProfile,scene.userData.boomBlocked),away?cosmos.camera:null);
            const proj=camera.projectionMatrix.elements;
            uniforms.photoFrame.value.set(1/proj[0],1/proj[5],proj[8],proj[9]);
            const here=uniforms.chartOrigin.value;
            const distance=Math.hypot(camera.position.x+here.x,camera.position.y-p[33]+here.y-radius,camera.position.z+here.z);
            detail=lighting.coast(camera,p[33],coastal,distance);
            showRain(uniforms.weatherFX.value.x,coastal,distance);
            scene.userData.coastPlants?.(camera,coastal&&detail,state.view);
            minerals(camera,detail&&!state.view.diving);
            const eye=uniforms.observer.value,sun=uniforms.solarVector.value;
            if(state.view.inside)sun.set(eye.x,eye.y,eye.z);
            const days=away?.days??state.view.orbitDays;
            if(days&&!state.view.inside&&altitude>850){
                const phase=T.MathUtils.smoothstep(altitude,850,9200);
                const ray=new T.Vector3(...relative(bodies[1],{anchor:0,days,delta:[0,0,0]})).normalize();
                sun.lerp(ray,phase).normalize();
            }
            // Direct starlight is extinguished in dense daylight. As soon
            // as any is transmitted, sample the same sky as free flight.
            if(!away&&!state.view.inside&&!state.view.diving&&(altitude>5500||eye.x*sun.x+eye.y*sun.y+eye.z*sun.z<.18)){
                const r=radius+altitude;
                const origin={anchor:0,days,band:0,delta:[r*eye.x,r*eye.y,r*eye.z]};
                cosmos.update({space:origin},t,camera,sun);
                scene.userData.cosmos=cosmos;
            }
            scene.userData.optics.flight=T.MathUtils.smoothstep(altitude,340,1250);
            if(coastal){
                const spacing=2*Math.max(0,distance-90)/(proj[5]*uniforms.sceneSize.value.y);
                landLOD?.(spacing);waterLOD?.(spacing);
            }
            scene.userData.optics.air=(1-.48*T.MathUtils.smoothstep(uniforms.observer.value.y,.995,.999))*(1-T.MathUtils.smoothstep(altitude,130,440));
        }
        else{camera.position.set(x,y,z);camera.rotation.set(pitch,-yaw,0,'YXZ');}
        const l=state.light;
        if(l){p.set(l.sky,4);p.set(l.horizon,7);for(let i=0;i<3;i++)p[10+i]=l.key[i]*l.energy;}
        if(!island){
            sun.color.fromArray(p,10).multiplyScalar(2.2);ambient.color.fromArray(p,7).multiplyScalar(1.1);
        }
        if(island){
            const steps=state.view.ripples,ages=uniforms.ripples.value;
            if(steps)for(let i=0;i<12;i+=3){
                ages[i]=steps[i];ages[i+1]=steps[i+1];
                ages[i+2]=steps[i+2]?((state.epoch+tick-steps[i+2])*.001):0;
            }
        }

        return true;
    };
}

// Only temperature, soot and live ember samples reach the GPU. Nothing in
// this codec is fed back to the full-precision solver or its rewind history.
const cells=32*48*32,sparks=256;
function volume(){
    const t=new T.Data3DTexture(new Uint8Array(2*cells),32,48,32);
    t.format=T.RGFormat;t.magFilter=t.minFilter=T.LinearFilter;
    return t;
}
function fire(scene){
    const uniforms={previous:{value:volume()},current:{value:volume()},blend:{value:1},glow:{value:0}};
    screen(scene,uniforms,rays+`
        uniform highp sampler3D previous,current;
        uniform float blend,glow;
        void main(){
            vec3 d=ray(.48),origin=cameraPosition+vec3(1.,0.,1.);
            vec3 a=-origin/d,b=(vec3(2.,3.,2.)-origin)/d;
            vec3 lo=min(a,b),hi=max(a,b);
            float start=max(0.,max(lo.x,max(lo.y,lo.z)));
            float end=min(hi.x,min(hi.y,hi.z));
            vec3 c=vec3(0.);
            float transmission=1.;
            if(end>start){
                float stride=(end-start)/32.;
                vec3 delta=d*stride/vec3(2.,3.,2.);
                vec3 q=(origin+d*start)/vec3(2.,3.,2.)+.5*delta;
                for(int i=0;i<32;i++){
                    vec2 f=mix(textureLod(previous,q,0.).rg,textureLod(current,q,0.).rg,blend);
                    float heat=max(f.r-.052,0.);
                    vec3 emission=vec3(1.,smoothstep(.05,.4,heat),smoothstep(.18,.62,heat));
                    // Integrate emission over the same attenuating segment
                    // that transmits the background through the hot soot.
                    float extinction=max(.0001,f.g*4.+heat*1.1);
                    float passThrough=exp(-stride*extinction);
                    c+=transmission*emission*(heat*heat)*(2.+f.g*26.)*24.*(1.-passThrough)/extinction;
                    transmission*=passThrough;
                    q+=delta;
                }
            }
            if(d.y<-.001 && cameraPosition.y>0.){
                vec2 ground=cameraPosition.xz-d.xz*(cameraPosition.y/d.y);
                c+=transmission*glow*vec3(.6,.27,.078)*exp(-2.2*dot(ground,ground));
            }
            gl_FragColor=vec4(sqrt(1.-exp(-c)),1.);
        }`);
    const geo=new T.BufferGeometry();
    const points=new T.Points(geo,new T.ShaderMaterial({
        uniforms,transparent:true,blending:T.AdditiveBlending,depthWrite:false,
        vertexShader:`
            attribute vec4 ember,prior;
            uniform float blend;
            varying float heat;
            void main(){
                vec4 e=mix(prior,ember,blend);
                heat=e.w;
                gl_Position=projectionMatrix*viewMatrix*vec4(e.xyz,1.);
                gl_PointSize=clamp(12.*heat/max(gl_Position.w,.1),1.,7.);
            }`,
        fragmentShader:`
            varying float heat;
            void main(){
                vec2 p=gl_PointCoord*2.-1.;
                gl_FragColor=vec4(1.,.58,.2,heat*max(0.,1.-dot(p,p)));
            }`
    }));
    points.frustumCulled=false;scene.add(points);
    // position supplies the point count. Shader attributes carry XYZ and heat.
    geo.setAttribute('position',new T.BufferAttribute(new Float32Array(sparks*3),3));
    for(const name of ['prior','ember'])geo.setAttribute(name,new T.BufferAttribute(new Float32Array(sparks*4),4));
    let last,seen,time=0,period=0,cadence=0,pose,previousGlow=0,glow=0;
    return (camera,state,now)=>{
        const view=state.view;
        const fresh=state.fields!==last;
        if(fresh){
            const f=new Float32Array(state.fields.buffer,2*cells);
            if(f.length!==8*sparks+1)throw Error('WORLD_LAYOUT');
            // Both views use the timestamp of the simulation sample. Allow
            // one extra refresh for arrival jitter. If the next field is
            // early, finish the previous mix at the arrival instant so the
            // flame does not jump. Only the worker's two display volumes
            // change. No extrapolation or new frame once the data runs out.
            const stamp=state.sampledAt===undefined?now:state.sampledAt-state.epoch;
            const fraction=period?Math.min(1,Math.max(0,(stamp-time)/period)):1;
            const old=uniforms.previous.value;
            const priorData=old.image.data,currentData=uniforms.current.value.image.data;
            if(fraction<1){
                for(let i=0;i<2*cells;i++)
                    currentData[i]=Math.round(priorData[i]+(currentData[i]-priorData[i])*fraction);
                uniforms.current.value.needsUpdate=true;
            }
            uniforms.previous.value=uniforms.current.value;
            uniforms.current.value=old;
            old.image.data=state.fields.subarray(0,2*cells);
            previousGlow+=(glow-previousGlow)*fraction;glow=f[8*sparks];
            old.needsUpdate=true;
            const {prior,ember}=geo.attributes;
            for(let i=0;i<prior.array.length;i++)prior.array[i]+=(ember.array[i]-prior.array[i])*fraction;
            for(let i=0;i<sparks;i++){
                const k=i*8,j=4*i;
                const visible=f[k+7]>0&&f[k+6]>750;
                if(visible){
                    for(let n=0;n<3;n++){
                        ember.array[j+n]=f[k+n];
                        if(!prior.array[j+3])prior.array[j+n]=f[k+n];
                    }
                }
                ember.array[j+3]=visible?Math.min(1,(f[k+6]-750)*.002):0;
            }
            prior.needsUpdate=ember.needsUpdate=true;
            if(last){
                const gap=Math.min(160,Math.max(state.stepMs,stamp-time));
                cadence=cadence ? .7*cadence+.3*gap : gap;
                period=cadence+1000/60;
            }
            last=state.fields;time=stamp;
        }
        const t=period?Math.max(0,Math.min(1,(now-time)/period)):1;
        if(t===0&&seen===1&&pose===view){seen=0;return false;}
        if(!fresh&&pose===view&&seen===t)return false;
        seen=t;pose=view;
        uniforms.blend.value=t;uniforms.glow.value=previousGlow+(glow-previousGlow)*t;
        const {yaw,pitch,zoom}=view;
        camera.position.setFromSphericalCoords(3.25/zoom,Math.PI*.5-pitch,yaw);
        camera.position.y+=.96;camera.lookAt(0,.96,0);
        return true;
    };
}

// A dedicated worker draws at display cadence while the WASM worker is busy.
// Count only signalled GPU fences. A fence is not a monitor presentation or
// a timing query, so expose GPU duration only when the device supplies one.
function start(canvas,state,archipelago){
    // Only the scene target needs multisampling. The final pass covers
    // every display pixel once, including thin foliage edges.
    const gl=canvas.getContext('webgl2',{alpha:false,antialias:!state.island,preserveDrawingBuffer:false});
    if(!gl)throw Error('NO_GL');
    const info=gl.getExtension('WEBGL_debug_renderer_info');
    if(!info||/swiftshader|llvmpipe|software|basic render/i.test(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)))
        throw Error('SOFTWARE');
    const renderer=new T.WebGLRenderer({canvas,context:gl,alpha:false,antialias:!state.island});
    // The final full-screen shader owns the only display transform.
    if(state.island)renderer.outputColorSpace=T.LinearSRGBColorSpace;
    renderer.debug.onShaderError=(gl,program,vertex,fragment)=>{
        const detail=[gl.getShaderInfoLog(vertex),gl.getShaderInfoLog(fragment),gl.getProgramInfoLog(program)]
            .flatMap(log=>(log||'').split('\n')).filter(line=>line.trim()&&!/warning/i.test(line)).join('\n');
        throw Error('SHADER '+String(detail).slice(0,480));
    };
    const scene=new T.Scene(),camera=new T.PerspectiveCamera(2*Math.atan(state.fire ? .48 : .55)*180/Math.PI,16/9,.025,90);
    // Submit the shared material programs before constructing the
    // coast. The driver can link while the worker samples the terrain.
    // Three keys programs by the presence of position and normal even
    // for procedural shaders. Match the real geometry here, or the first
    // cloud, mirror and terrain draws will link a second time in sequence.
    const quad=new T.PlaneGeometry(2,2);
    const bare=new T.BufferGeometry().setAttribute('position',quad.attributes.position);
    function prepare(withNormals,positionsOnly=[]){
        renderer.compile(new T.Mesh(quad,withNormals),camera,scene);
        if(positionsOnly.length)renderer.compile(new T.Mesh(bare,positionsOnly),camera,scene);
        renderer.compile(scene,camera);
        gl.flush();
    }
    const format=state.island?{width:canvas.width,height:canvas.height,
        ...lightFormat(gl,state.smallInset?0:Math.min(2,gl.getParameter(gl.MAX_SAMPLES)))}:null;
    const light=format?lightPass(format.width,format.height,format.samples,format.type):null;
    if(light)prepare(light.materials);
    const draw=state.fire?fire(scene):landscape(scene,state.program,state.island,state.coast,archipelago,prepare,state.coastFields,format);
    // Queue all island variants before the first draw forces a program
    // link. Shader compilation can overlap the material and shadow passes.
    if(state.island){
        renderer.compile(scene,camera);
        scene.userData.prepareSpace(renderer);
        scene.userData.bake?.(renderer);
    }
    const ext=gl.getExtension('EXT_disjoint_timer_query_webgl2');
    const pending=[],queries=[];
    // Both views sample one clock, including when a projection opens mid-scene.
    const origin=state.epoch-performance.timeOrigin;
    let frames=0,count=0,from=performance.now(),next=0,times=[];
    let changedAt=from,sleeping=false,shownVisit,shownVehicle;
    let world,loadingWorld;
    const worldInputs=[];
    function centreHit(x=.5,y=.5){
        if(!light||state.view.space||state.view.diving||shownVisit!==state.view.visitId)return;
        const hit=light.inspect(renderer,camera,x,y);
        if(!hit)return;
        const {chart,offset}=scene.userData.atmosphere;
        const p=new T.Vector3().fromArray(hit.p).add(chart);
        p.y+=offset;
        return {id:hit.id,h:p.length()-radius,up:p.normalize().toArray(),visit:shownVisit};
    }
    function scaleAction(action){
        if(!state.island||!action.key.startsWith('world:'))return;
        if(!world&&!loadingWorld&&action.key==='world:reset')return;
        changedAt=performance.now();
        if(world){
            world.input(action);
            if(!world.active)scene.userData.refreshExhibits=true;
        }
        else{
            if(worldInputs.length<64)worldInputs.push(action);
            else worldInputs[63]=action;
            loadingWorld??=import('./RelationCloudWorldScale.js').then(({worldScale})=>{
                world=worldScale(renderer,state,scene.userData.mapScenery,centreHit,
                    info=>postMessage({world:info}),
                    ()=>followView(state.view,state.coast,scene.userData.boomBlocked));
                loadingWorld=null;
                for(const event of worldInputs)world.input(event);
                worldInputs.length=0;
            }).catch(error=>{
                console.warn('3D-skala',error);
                loadingWorld=null;worldInputs.length=0;
                postMessage({world:{active:false,error:'Kunde inte öppna skalvyn'}});
            });
        }
    }
    // Only the exterior sky needs UHD. Keep the terrain, shadows, coast,
    // reflection and MSAA targets at their normal working size.
    const maxViewport=gl.getParameter(gl.MAX_VIEWPORT_DIMS);
    const supportsUHD=renderer.capabilities.maxTextureSize>=3840&&gl.getParameter(gl.MAX_RENDERBUFFER_SIZE)>=3840&&
        maxViewport[0]>=3840&&maxViewport[1]>=2160;
    function present(){
        if(format){
            const ultra=!world?.active&&supportsUHD&&scene.userData.exterior&&state.view.space?.ultra;
            const w=ultra?3840:format.width,h=ultra?2160:format.height;
            if(canvas.width!==w||canvas.height!==h){
                renderer.setSize(w,h,false);
                scene.userData.resizeSpace(w,h);
            }
        }
        if(world?.active){
            const now=performance.now();
            if(world.draw(now))return;
            draw(camera,state,now-origin,world.pose);
        }
        const space=scene.userData.cosmos;
        const motionTime=state.frozen?null:performance.now();
        if(space){
            space.render(renderer,scene.userData.exterior?scene.userData.drawPilot:null);
            if(scene.userData.exterior){light.drawSpace(renderer,space.texture,space.camera);return;}
        }
        if(light&&state.view.diving&&scene.userData.dive)light.draw(renderer,scene,camera,state.light,state.view,motionTime);
        else{
            scene.userData.cast?.(renderer,camera);
            if(light)light.draw(renderer,scene,camera,state.light,null,motionTime);
            else renderer.render(scene,camera);
        }
    }
    function inspect(request){
        let probe=null;
        if(light&&state.island&&!state.view.space&&!state.view.diving&&frames&&request?.visit===shownVisit){
            const result=light.inspect(renderer,camera,request.x,request.y);
            if(result){
                const {chart,offset}=scene.userData.atmosphere;
                const p=new T.Vector3().fromArray(result.p).add(chart);
                p.y+=offset;
                probe={id:result.id,h:p.length()-radius,up:p.normalize().toArray(),visit:shownVisit};
            }
        }
        postMessage({probe});
    }
    function frame(stamp){
        const now=performance.now();
        // Pace both views by the requested animation tick. GPU callbacks
        // and training can delay entry into this handler on alternating
        // frames. Continue measuring completion rates against real time.
        const tick=Number.isFinite(stamp)?stamp:now;
        if(gl.isContextLost())throw Error('LOST');
        while(pending.length){
            const status=gl.clientWaitSync(pending[0].fence,0,0);
            if(status===gl.TIMEOUT_EXPIRED)break;
            if(status===gl.WAIT_FAILED)throw Error('FENCE');
            const completed=pending.shift();
            shownVisit=completed.visitId;shownVehicle=completed.vehicle;
            gl.deleteSync(completed.fence);
            count++;
            if(++frames===1)postMessage({ready:true,size:[gl.drawingBufferWidth,gl.drawingBufferHeight]});
        }
        if(queries.length&&gl.getParameter(ext.GPU_DISJOINT_EXT)){
            for(const q of queries)gl.deleteQuery(q);
            queries.length=times.length=0;
        }
        while(queries.length&&gl.getQueryParameter(queries[0],gl.QUERY_RESULT_AVAILABLE)){
            const q=queries.shift();
            times.push(gl.getQueryParameter(q,gl.QUERY_RESULT)*1e-6);
            gl.deleteQuery(q);
        }
        if(state.hidden&&!state.frozen&&frames&&!pending.length){
            sleeping=true;
            postMessage({frames,fps:0,hidden:true});
            return;
        }
        // A cold shader compile can exceed an interval. Always announce
        // the first completed frame before any rate on either channel.
        // A newly visible material can stall the driver past the next
        // report boundary. Keep the whole interval (including the stall)
        // until a GPU query resolves, rather than reporting an empty
        // median. A genuinely stalled renderer still sends a heartbeat.
        const waiting=ext&&queries.length&&!times.length&&now-from<2000&&!state.frozen;
        if(frames&&now-from>=1000&&!waiting){
            times.sort((a,b)=>a-b);
            postMessage({frames,visitId:shownVisit,vehicle:shownVehicle,size:[gl.drawingBufferWidth,gl.drawingBufferHeight],fps:count*1000/(now-from),gpuMs:times[times.length>>1],p95:times[Math.floor(times.length*.95)],
                paint:scene.userData.paintReport?.(),
                skipped:scene.userData.cosmos?.reduction?.()??0,
                motion:state.island&&!state.frozen?scene.userData.motion.flush():undefined});
            times=[];from=now;count=0;
        }
        // After the camera has settled, keep one frozen frame instead
        // of a WebGL context, geometry, render targets and a ticking worker.
        // Draw before transfer: the default framebuffer isn't preserved.
        if(state.island&&state.frozen&&frames&&!pending.length&&!world?.active&&!loadingWorld&&!scene.userData.refreshExhibits&&now-changedAt>(state.cursor!=null?30000:3000)){
            changedAt=Infinity;
            present();
            // Take one independent still. A WebGL mailbox may be invalidated
            // when the worker is retired, before Qt presents the next frame.
            const copy=new OffscreenCanvas(canvas.width,canvas.height);
            const ctx=copy.getContext('2d',{willReadFrequently:true});
            if(ctx){
                ctx.drawImage(canvas,0,0);
                const still=copy.transferToImageBitmap();
                postMessage({still},[still]);
            }
        }else if((!state.hidden||!frames||state.frozen)&&pending.length<2&&tick>=next-2&&
            (world?.active?world.needsFrame(now):draw(camera,state,now-origin))){
            next=Math.max(next+1000/60,tick);
            const q=ext&&queries.length<4?gl.createQuery():null;
            if(q)gl.beginQuery(ext.TIME_ELAPSED_EXT,q);
            present();
            if(q){gl.endQuery(ext.TIME_ELAPSED_EXT);queries.push(q);}
            pending.push({fence:gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0),visitId:state.view?.visitId,vehicle:state.view?.actor?.car?.code});
            gl.flush();
        }
        requestAnimationFrame(frame);
    }
    // Never draw placeholder water or report readiness before the first
    // complete island frame has passed its GPU fence.
    function begin(){
        const samples=scene.userData.samples?.value;
        if(samples)renderer.initTexture(samples);
        // The sender coalesces input until the coast solver has finished.
        // Return the two fixed arrays only on a cold start.
        if(state.island)postMessage({accepted:true,coastReady:true,scenery:scene.userData.mapScenery,
            coastFields:state.coastFields?undefined:scene.userData.coastFields});
        requestAnimationFrame(frame);
    }
    if(scene.userData.ready)scene.userData.ready.then(begin,error=>setTimeout(()=>{throw error;},0));
    else begin();
    return change=>{
        if(change.worldAction){scaleAction(change.worldAction);return;}
        if(change.probe){inspect(change.probe);return;}
        changedAt=performance.now();
        Object.assign(state,change);
        if(sleeping&&(!state.hidden||state.frozen)){
            sleeping=false;from=changedAt;count=next=0;times.length=0;
            requestAnimationFrame(frame);
        }
    };
}

let update;
self.onmessage=({data})=>{
    // Signal that the static scene modules have loaded. Input still waits
    // for the original ready/accepted messages and the GPU fence.
    if(data.canvas)postMessage({modulesReady:true});
    // The sender coalesces input until this worker acknowledges startup.
    // Keep island assets out of the fire and ordinary terrain workers.
    if(data.canvas&&data.state.island){
        import('./RelationCloudIsland.js').then(module=>{
            update=start(data.canvas,data.state,module);
        }).catch(error=>{
            // Report async import and shader errors via the worker's onerror.
            setTimeout(()=>{throw error;},0);
        });
        return;
    }
    if(data.canvas)update=start(data.canvas,data.state);
    else if(data.probe||data.worldAction){update(data);return;}
    else update(data);
    postMessage({accepted:true});
};
