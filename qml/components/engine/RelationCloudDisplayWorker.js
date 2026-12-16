// Potato display only. World and Sphere144 retain ownership of all model state.
// Field and World scene mathematics adapted from https://github.com/aquariuslab/computer
// v5 (native/softspace_optics_wasm.c and native/softspace_world_pyro.c).
// Mathematical data and scenes © 2026 🜘lmtlssss🜐, https://creativecommons.org/licenses/by/4.0/
// The solid bed and moving surface share a world lattice in both views.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {waterField} from './RelationCloudSurf.js';
import {pier} from './RelationCloudSceneCamera.js';
import {atmosphere,integrateClouds,cloudViews} from './RelationCloudIslandClouds.js';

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
    vec3 ray(float scale){
        return normalize(vec3(plane*vec2(16./9.,1.)*scale,-1.)*mat3(viewMatrix));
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
    vec3 sunDir(){
    #ifdef ISLAND
        return normalize(vec3(-.48,.51-.37*dusk(),-.85));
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
    vec3 distanceColor(vec3 d){
        if(p[32]<.5)return horizon();
        #ifdef ISLAND
        // Extend the ripples to the optical horizon past the finite wave grid.
        // Steepen the colour gradient at eye level and keep the reflected
        // twilight glow continuous where it meets the simulated water.
        float down=max(.0,-d.y);
        float extent=max(.45,cameraPosition.y-p[33]);
        float range=extent/max(.0002,down);
        vec2 point=cameraPosition.xz+d.xz*range;
        float ripple=grain(point*.49+clockS*vec2(.34,-.16))-.5;
        float stripe=(grain(point*.087+clockS*.067)-.5)+ripple*.7;
        float detail=1.-smoothstep(110.,430.,range);
        float shore=clamp(72./range+detail*.14*stripe,.0,1.);
        vec3 deepSea=mix(vec3(.051,.256,.433),vec3(.066,.415,.616),shore)*tint();
        float sunPath=pow(max(0.,dot(d,sunDir())),17.);
        vec3 skyLight=mix(horizon(),vec3(1.,.817,.516),dusk()*sunPath*(1.-night()));
        float glancing=(1.-smoothstep(.0,.16,down))*(.36+.19*dusk()+.27*stripe*detail);
        deepSea=mix(deepSea,skyLight,glancing*(.44+.56*shore));
        deepSea+=dusk()*(1.-night())*sunPath*(.24+.19*stripe*detail)*vec3(1.,.529,.29);
        return mix(horizon(),deepSea,smoothstep(.0001,.0019,down));
        #else
        vec3 ocean=vec3(.09,.43,.70)*tint();
        return mix(horizon(),ocean,smoothstep(.0,.11,-d.y));
        #endif
    }
    #ifdef ISLAND
    uniform sampler2D meadowSky;
    uniform sampler2D coastGrain;
    vec3 aerial(vec3 c,vec3 ray,float distanceM){
        // Wavelength-dependent haze. Fade the last island into the same
        // sea colour as the far edge of the rolling water surface.
        float path=max(0.,distanceM-3.);
        vec3 scatter=1.-exp(-path*vec3(.0033,.0045,.0063));
        float glare=pow(max(0.,dot(ray,sunDir())),6.);
        vec3 air=mix(horizon()*vec3(.76,.87,.96),vec3(1.,.89,.72)*tint(),glare*.52);
        vec3 colour=mix(c,air,scatter);
        if(distanceM<50.)return colour;
        return mix(colour,distanceColor(ray),smoothstep(50.,88.,distanceM));
    }
    vec3 film(vec3 c){
        // A soft shoulder preserves the hue of bright wet surfaces.
        float peak=max(c.r,max(c.g,c.b));
        float y=min(.76,peak)+.24*(1.-exp(-4.167*max(0.,peak-.76)));
        vec3 rgbOut=c*(y/max(peak,.0001));
        rgbOut=mix(rgbOut,vec3(y),.59*smoothstep(.99,2.4,peak));
        return max(vec3(0.),rgbOut+.094*rgbOut*(1.-rgbOut)*(2.*rgbOut-1.));
    }
    ${atmosphere}
    #endif
`;

const dome=rays+optics+`
    #ifdef ISLAND
    uniform sampler2D cloudPass;
    vec2 wind(){return clockS*vec2(.00067,-.00028);}
    vec3 sky(vec3 d,vec2 screenUV){
        if(d.y<=0.)return distanceColor(d);
        vec3 l=sunDir();
        float up=d.y,a=clamp(dot(d,l),0.,1.);
        float halo=pow(a,9.),glare=pow(a,85.);
        vec3 zenith=mix(vec3(.024,.225,.566),rgb(4),.072);
        vec3 blue=mix(vec3(.027,.572,.875),zenith,smoothstep(.05,.81,up));
        blue=mix(mix(blue,vec3(.24,.27,.54),dusk()),vec3(.012,.024,.094),night());
        vec3 air=mix(horizon(),blue,1.-exp(-up*8.6));
        air+=dusk()*vec3(.43,.177,.045)*exp(-up*5.)*(.46+.76*halo)*(1.-night());
        vec3 sun=mix(mix(vec3(1.,.94,.83),vec3(1.,.52,.23),dusk()),vec3(.41,.59,.9),night());
        vec2 slope=d.xz/(up+.073);
        vec2 uv=.125*slope+wind();
        float cirrus=texture2D(meadowSky,uv*vec2(.81,3.8)-wind()*.54).a;
        air+=sun*(.14*halo+.64*glare+1.85*pow(a,860.)+3.1*smoothstep(.99989,.99997,a));
        air+=vec3(.093,.087,.081)*smoothstep(.44,.8,cirrus)*(1.-night());
        vec4 cloud=texture2D(cloudPass,screenUV);
        float band=smoothstep(.03,.082,up);
        float trans=mix(1.,cloud.a,band);
        vec3 c=air*trans+cloud.rgb*(2.*band);
        if(night()>.1){
            vec2 star=d.xz*(250./(up+.46));
            c+=night()*trans*band*step(.994,cell(ivec2(floor(star))))*
                (1.-smoothstep(.04,.31,length(fract(star)-.5)));
        }
        return film(c*mix(1.,clamp(p[0],.92,1.045),smoothstep(.0,.13,up)));
    }
    #else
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
            vec2 q=d.xz*(1.9/(up+.105))+clockS*vec2(.011,-.004);
            float n=.52*grain(q)+.26*grain(q*2.15+1.3)+.135*grain(q*4.32)+
                    .062*grain(q*8.6)+.028*grain(q*17.);
            float bias=.54-.065*clamp(p[14],0.,1.)+.125*smoothstep(.27,.65,up);
            float cloud=smoothstep(bias-.035,bias+.04,n)*smoothstep(.012,.08,up);
            float edge=clamp(.06+2.55*(n-bias)+1.32*up+1.6*(grain(q-.19*l.xz)-grain(q)),0.,1.);
            vec3 cotton=mix(vec3(.58,.68,.85),vec3(1.09,1.07,1.),edge);
            cotton=mix(cotton,mix(vec3(.61,.33,.50),vec3(1.19,.86,.54),edge),dusk());
            c=mix(c,cotton*(1.-.83*night()),cloud*.96);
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
        gl_FragColor=vec4(sky(d,plane*.5+.5),1.);
    }`;

const surface=`
    varying vec3 pos;
    varying vec3 slopeNormal;
    #ifdef ISLAND
        ${waterField}
        uniform sampler2D heights;
        uniform sampler2D shadeMap;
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
    const grid=new T.PlaneGeometry(12,12,cuts,cuts).rotateX(-Math.PI/2);
    grid.deleteAttribute('normal');grid.deleteAttribute('uv');
    return (scene,material,offshore=false,order=0)=>{
        const n=offshore?7:6;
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

function landscape(scene,program,island,groundProfile,{createIsland,islandLight}={},prepare,fields){
    const p=program.slice(),defines=island?{ISLAND:1}:{};
    const uniforms={p:{value:p},clockS:{value:0},phase:{value:new T.Vector2()}};
    const tiles=fieldTiles(island);
    const land=layer(false);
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
        const mirror=new T.Scene();
        uniforms.prints={value:new Float32Array(64)};
        uniforms.ripples={value:new Float32Array(12)};
        uniforms.shadowSlope={value:new T.Vector2()};
        const clouds=cloudViews(uniforms,rays+optics+integrateClouds+`
            uniform bool reflected;
            void main(){
                vec3 d=ray(.55),eye=cameraPosition;
                if(reflected){d.y=-d.y;eye.y=2.*p[33]-eye.y;}
                gl_FragColor=d.y<=.03?vec4(0.,0.,0.,1.):
                    cloudRay(eye,d,pow(clamp(dot(d,sunDir()),0.,1.),85.));
            }`);
        const mirrorLand=new T.ShaderMaterial({
            uniforms,defines,side:T.DoubleSide,
            vertexShader:fieldMath+surface+fixedGrid+`
                void main(){
                    vec2 x=gridPoint();
                    pos=vec3(x.x,ground(x),x.y);
                    gl_Position=projectionMatrix*viewMatrix*vec4(x.x,2.*p[33]-pos.y,x.y,1.);
                }`,
            fragmentShader:optics+islandLight+`
                varying vec3 pos;
                void main(){
                    float h=pos.y-p[33];
                    if(h<0.)discard;
                    vec3 c=mix(vec3(.86,.74,.50),vec3(.18,.43,.13),smoothstep(.12,.52,h));
                    c*=.64+.24*grain(pos.xz*2.)+.22*visibility(pos,.04);
                    gl_FragColor=vec4(c*tint()+lamplight(pos),1.);
                }`
        });
        const cast=createIsland(scene,program,uniforms,optics,mirror,groundProfile,
            (shader,shadow,bake)=>prepare(land,shader,shadow,bake,clouds.material,mirrorLand),fields);
        scene.userData.coastFields=cast.fields;
        scene.userData.ready=cast.ready;
        scene.userData.bake=cast.bake;
        scene.userData.cast=(renderer,camera)=>{
            clouds.project(renderer,camera);
            cast(renderer,camera);
        };
        uniforms.cloudPass=clouds.main;
        screen(mirror,{...uniforms,cloudPass:clouds.mirror},dome,defines);
        tiles(mirror,mirrorLand);
    }
    // Independent depth-tested passes prevent a wet vertex lifting a dry
    // triangle on a cliff. One shader program and one shared vertex buffer.
    function layer(water){
        return new T.ShaderMaterial({
        uniforms:{...uniforms,waterLayer:{value:water}},defines,side:T.DoubleSide,
        vertexShader:fieldMath+surface+fixedGrid+`
            uniform bool waterLayer;
            void main(){
                vec2 x=gridPoint();
                float h=ground(x);
                vec2 dx=vec2(.09,0.);
                slopeNormal=vec3(ground(x-dx)-ground(x+dx),2.*dx.x,ground(x-dx.yx)-ground(x+dx.yx));
                if(waterLayer){
                    float shelf=p[33]-h;
                    float edge=smoothstep(-.2,.0,shelf)*(1.-smoothstep(.1,.45,shelf));
                    float surge=.038*sin(clockS*1.78+.55*sin(.94*clockS)+.64*grain(x*.7));
                    h=p[33]+swell(x)+edge*surge;
                }
                pos=vec3(x.x,h,x.y);
                gl_Position=projectionMatrix*viewMatrix*vec4(pos,1.);
            }`,
        fragmentShader:optics+surface+(island?islandLight:'')+`
            uniform bool waterLayer;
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
            uniform sampler2D reflectionMap;
            uniform sampler2D capillaries;
            uniform sampler2D underwater;
            uniform vec3 ripples[4];
            uniform vec3 markers[5];
            uniform vec3 mooring;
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
                float dots=flecks(x,width,670.,.0)*.59+flecks(x,width,107.,.68)*.38+
                           flecks(x,width,37.,.968)*.62;
                float shells=flecks(x,width,14.,.986);
                float ripple=grain(x*vec2(3.2,19.)+1.93*grain(x*2.7));
                float damp=1.-smoothstep(.03,.169,-depth+.047*ripple);
                vec3 sand=mix(vec3(1.,.912,.729),vec3(.69,.486,.302),damp);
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
                    float salt=flecks(x,width,236.,.86);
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
            void main(){
                vec3 d=pos-cameraPosition,v=normalize(d),n=normalize(slopeNormal),l=sunDir();
                vec2 x=pos.xz;
                float light=shade(l),t=clockS;
                float footprint=.7*length(fwidth(x));
                float grainy=grain(x*3.1)+.26*grain(x*17.);
                float bed=ground(x);
                float shelf=p[33]-bed;
                float runup=smoothstep(-.2,.0,shelf)*(1.-smoothstep(.1,.45,shelf));
                float surge=.038*sin(t*1.78+.55*sin(.94*t)+.64*grain(x*.7));
                #ifdef ISLAND
                float depth=waterLayer?pos.y-bed:shelf+runup*(swell(x)+surge);
                #else
                float depth=p[32]>.5?shelf+swell(x)+runup*surge:-5.;
                #endif
                float aa=clamp(fwidth(depth)*.8,.001,.04);
                float wet=smoothstep(-aa,aa,depth);
                vec3 col=vec3(0.),sand=vec3(.76,.576,.351);
                if(depth>-.8&&depth<.17)sand=beach(x,footprint,depth,v,l);
                // Beyond the blended shoreline the water pass replaces
                // the bed completely and refracts its own bottom sample.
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
                        float exposed=1.-smoothstep(.48,.86,n.y);
                        n=normalize(n+rock.xyz*exposed*.58);
                        slope=max(0.,dot(n,l));
                        cliff*=vec3(1.36,1.19,1.06);
                        cliff*=.57+.32*tuft+.19*grain(bank*62.)+1.39*(rock.w-.42);
                        grass*=vec3(.88,.9,.91)*(.91+.25*rock.w);
                        cliff=mix(cliff,grass,.72*smoothstep(.72,1.04,tuft+.28*n.y));
                    #endif
                    col=mix(sand,grass,smoothstep(.35,.52,-depth-.15*patchiness));
                    col=mix(cliff,col,smoothstep(.50,.83,n.y+.075*grainy));
                    col*=light*(.77+.39*slope);
                }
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
                    vec2 slopeSea=vec2(dot(gradX,ph),dot(gradZ,ph));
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
                    tilt+=(vec2(detail,grain(q*21.-drift))-.5)*.8+breaker*.67;
                    #ifdef ISLAND
                    // Fine foam at the waterline of wet timber. The wake
                    // gradient and breaking strength come from the solver.
                    float station=clamp(round((x.x-(${pier.start}))/1.52),0.,6.);
                    vec2 piling=vec2(x.x-(${pier.start}+station*1.52),abs(x.y-(${pier.z}))-${pier.half});
                    vec2 hull=mat2(.968912,-.247404,.247404,.968912)*(x-mooring.xz);
                    float hd=length(hull*vec2(.324,1.))-.34;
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
                    tilt=tilt*.61-9.*(slopeSea+slopeWake);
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
                    tilt+=(.55*(ripple.rg-.5)+.28*crossSlope*windFrame)*smoothstep(.0,.21,depth);
                    #endif
                    vec3 wave=normalize(vec3(.092*tilt.x,1.,.114*tilt.y));
                    vec3 reflection=reflect(v,wave);
                    float r=(1.-p[36])/(1.+p[36]);
                    float k=pow(clamp(1.+dot(v,wave),0.,1.),4.);
                    float deep=max(0.,depth)*clamp(.65+.4*p[37],.8,1.4);
                    #ifdef ISLAND
                    // Refract the view ray toward the bed. Correct its path once
                    // for the slope. The optical path attenuates red first.
                    vec3 rayIn=refract(v,wave,.75);
                    float path=deep/max(.57,-rayIn.y);
                    vec2 bedPoint=x+rayIn.xz*path;
                    float bottomDepth=max(0.,p[33]-ground(bedPoint));
                    path=mix(path,min(4.5,bottomDepth/max(.57,-rayIn.y)),.60);
                    bedPoint=x+rayIn.xz*path;
                    float grit=flecks(bedPoint,footprint,19.,.76)+.67*flecks(bedPoint,footprint,5.6,.93);
                    float ridges=grain(bedPoint*3.)+.48*grain(bedPoint*19.);
                    vec3 bottom=mix(vec3(.64,.535,.33),vec3(1.,.94,.76),clamp(ridges*.77,0.,1.));
                    bottom+=.42*grit+.107*(texture2D(coastGrain,bedPoint*1.63).g-.5);
                    vec2 focus=bedPoint*.32-.09*excursion+.041*drift;
                    focus+=.065*vec2(grain(bedPoint*.91+drift),grain(bedPoint*1.23-drift*.49));
                    float lens=texture2D(capillaries,focus+tilt*.027).b;
                    float bend=texture2D(capillaries,windFrame*focus*1.47-.08*drift).b;
                    bottom+=.48*(lens+.64*bend+1.68*lens*bend)*smoothstep(.018,.19,path)
                        *(.24+.87*chop)*(1.-smoothstep(.65,1.84,path));
                    vec3 penetration=exp(-vec3(3.16,1.13,1.19)*path);
                    vec3 scattering=mix(vec3(.012,.709,.749),vec3(.008,.188,.397),
                        smoothstep(.49,2.77,path));
                    vec3 lagoon=mix(scattering,bottom,penetration)*(.90+.16*grain(bedPoint*.76));
                    lagoon=mix(sand,lagoon,smoothstep(.0,.059,depth));
                    vec2 uv=gl_FragCoord.xy/vec2(1280.,720.);
                    vec4 animal=texture2D(underwater,uv+tilt*vec2(.004,.008)*smoothstep(.0,.58,depth));
                    float fishVisibility=animal.a*smoothstep(.05,.18,depth)*(.87-.4*smoothstep(.34,2.1,path));
                    lagoon=mix(lagoon,animal.rgb/max(animal.a,.001)*vec3(.83,.97,.99),fishVisibility);
                    uv+=tilt*vec2(.012,.036)*smoothstep(.0,.16,deep);
                    vec3 mirror=texture2D(reflectionMap,clamp(uv,.001,.999)).rgb/max(tint(),vec3(.2));
                    float fresnel=clamp(.017+.026*deep+mix(r*r,.93,k),.031,.935);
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
                    float cells=texture2D(capillaries,(x-excursion)*1.42+.18*drift).a;
                    foam*=.56+.51*cells+.27*ripple.a;
                    vec2 filmFlow=x-excursion+.027*vec2(chop,lace)+.052*drift;
                    float lacework=texture2D(coastGrain,filmFlow*vec2(.89,1.36)).a;
                    float voids=smoothstep(.25,.74,lacework+.23*(cells-.5));
                    foam*=mix(1.,.51+1.03*voids,wash);
                    foam+=wash*(.19*cells+.36*voids);
                    ocean*=1.-.18*smoothstep(.22,.86,foam);
                    #endif
                    ocean=mix(ocean,vec3(1.)*light,clamp(foam,0.,.975));
                    col=mix(col,ocean,wet);
                }
                col*=tint();
                #ifdef ISLAND
                col=aerial(film(col+lamplight(pos)),v,length(d));
                #else
                float dist=length(d);
                col=mix(col,distanceColor(v),.25*smoothstep(10.,56.,dist)+.75*smoothstep(52.,88.,dist));
                #endif
                gl_FragColor=vec4(col,1.);
            }`
        });
    }
    Object.assign(land.uniforms,uniforms);
    tiles(scene,land,!island,.6);
    if(p[32]>.5)tiles(scene,layer(true),true,.5);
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
    let seenView,seenLight,seenTime;
    return (camera,state,now)=>{
        const tick=state.frozen?state.freezeTime-state.epoch:now;
        const t=1.25+state.seconds+(tick-(state.delay||0))*.001;
        if(state.frozen&&seenView===state.view&&seenLight===state.light&&seenTime===t)return false;
        seenView=state.view;seenLight=state.light;seenTime=t;
        if(island&&state.view.prints)uniforms.prints.value=state.view.prints;
        const {x,y,z,yaw,pitch}=state.view;
        camera.position.set(x,y,z);camera.rotation.set(pitch,-yaw,0,'YXZ');
        const l=state.light;
        if(l){p.set(l.sky,4);p.set(l.horizon,7);for(let i=0;i<3;i++)p[10+i]=l.key[i]*l.energy;}
        if(!island){
            sun.color.fromArray(p,10).multiplyScalar(2.2);ambient.color.fromArray(p,7).multiplyScalar(1.1);
        }
        uniforms.phase.value.set(l?.night??0,l?.twilight??0);
        if(island){
            const sunY=.51-.37*uniforms.phase.value.y;
            uniforms.shadowSlope.value.set(-.48/sunY,-.85/sunY);
            const steps=state.view.ripples,ages=uniforms.ripples.value;
            if(steps)for(let i=0;i<12;i+=3){
                ages[i]=steps[i];ages[i+1]=steps[i+1];
                ages[i+2]=steps[i+2]?((state.epoch+tick-steps[i+2])*.001):0;
            }
        }
        uniforms.clockS.value=t;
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
                    vec2 f=mix(texture(previous,q).rg,texture(current,q).rg,blend);
                    float heat=max(f.r-.052,0.);
                    vec3 emission=vec3(1.,smoothstep(.05,.4,heat),smoothstep(.18,.62,heat));
                    c+=transmission*emission*(heat*heat)*(2.+f.g*26.)*stride*24.;
                    transmission*=max(0.,1.-stride*(f.g*4.+heat*1.1));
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
    // Let the hardware resolve the thin foliage edges only in the archipelago.
    const gl=canvas.getContext('webgl2',{alpha:false,antialias:!!state.island&&!state.smallInset,preserveDrawingBuffer:false});
    if(!gl)throw Error('NO_GL');
    const info=gl.getExtension('WEBGL_debug_renderer_info');
    if(!info||/swiftshader|llvmpipe|software|basic render/i.test(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)))
        throw Error('SOFTWARE');
    const renderer=new T.WebGLRenderer({canvas,context:gl,alpha:false,antialias:false});
    // @strand encodes film colour itself. Match the offscreen pass so the
    // driver can reuse the linked program for the canvas and water.
    if(state.island)renderer.outputColorSpace=T.LinearSRGBColorSpace;
    renderer.debug.onShaderError=(gl,program,vertex,fragment)=>{
        const detail=gl.getShaderInfoLog(vertex)||gl.getShaderInfoLog(fragment)||gl.getProgramInfoLog(program);
        throw Error('SHADER '+String(detail).slice(0,480));
    };
    const scene=new T.Scene(),camera=new T.PerspectiveCamera(2*Math.atan(state.fire ? .48 : .55)*180/Math.PI,16/9,.025,90);
    // Submit the shared material programs before constructing the
    // coast. The driver can link while the worker samples the terrain.
    function prepare(...materials){
        const placeholder=new T.Mesh(new T.BufferGeometry(),materials);
        renderer.compile(placeholder,camera,scene);
        renderer.compile(scene,camera);
        gl.flush();
    }
    const draw=state.fire?fire(scene):landscape(scene,state.program,state.island,state.coast,archipelago,prepare,state.coastFields);
    // Queue all island variants before the first draw forces a program
    // link. Shader compilation can overlap the material and shadow passes.
    if(state.island){
        renderer.compile(scene,camera);
        scene.userData.bake?.(renderer);
    }
    const ext=gl.getExtension('EXT_disjoint_timer_query_webgl2');
    const pending=[],queries=[];
    // Both views sample one clock, including when a projection opens mid-scene.
    const origin=state.epoch-performance.timeOrigin;
    let frames=0,count=0,from=performance.now(),next=0,times=[];
    let changedAt=from,sleeping=false;
    function frame(stamp){
        const now=performance.now();
        // Pace both views by the requested animation tick. GPU callbacks
        // and training can delay entry into this handler on alternating
        // frames. Continue measuring completion rates against real time.
        const tick=Number.isFinite(stamp)?stamp:now;
        if(gl.isContextLost())throw Error('LOST');
        while(pending.length){
            const status=gl.clientWaitSync(pending[0],0,0);
            if(status===gl.TIMEOUT_EXPIRED)break;
            if(status===gl.WAIT_FAILED)throw Error('FENCE');
            gl.deleteSync(pending.shift());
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
        if(frames&&now-from>=1000){
            times.sort((a,b)=>a-b);
            postMessage({frames,fps:count*1000/(now-from),gpuMs:times[times.length>>1],p95:times[Math.floor(times.length*.95)]});
            times=[];from=now;count=0;
        }
        // After the camera has settled, keep one frozen 720p frame instead
        // of a WebGL context, geometry, render targets and a ticking worker.
        // Draw before transfer: the default framebuffer isn't preserved.
        if(state.island&&state.frozen&&frames&&!pending.length&&now-changedAt>3000){
            changedAt=Infinity;
            scene.userData.cast(renderer,camera);
            renderer.render(scene,camera);
            // Take one independent still. A WebGL mailbox may be invalidated
            // when the worker is retired, before Qt presents the next frame.
            const copy=new OffscreenCanvas(canvas.width,canvas.height);
            const ctx=copy.getContext('2d',{willReadFrequently:true});
            if(ctx){
                ctx.drawImage(canvas,0,0);
                const still=copy.transferToImageBitmap();
                postMessage({still},[still]);
            }
        }else if((!state.hidden||!frames||state.frozen)&&pending.length<2&&tick>=next-2&&draw(camera,state,now-origin)){
            next=Math.max(next+1000/60,tick);
            const q=ext&&queries.length<4?gl.createQuery():null;
            if(q)gl.beginQuery(ext.TIME_ELAPSED_EXT,q);
            scene.userData.cast?.(renderer,camera);
            renderer.render(scene,camera);
            if(q){gl.endQuery(ext.TIME_ELAPSED_EXT);queries.push(q);}
            pending.push(gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0));
            gl.flush();
        }
        requestAnimationFrame(frame);
    }
    // Never draw placeholder water or report readiness before the first
    // complete island frame has passed its GPU fence.
    function begin(){
        // The sender coalesces input until the coast solver has finished.
        // Return the two fixed arrays only on a cold start.
        if(state.island)postMessage({accepted:true,coastFields:state.coastFields?undefined:scene.userData.coastFields});
        requestAnimationFrame(frame);
    }
    if(scene.userData.ready)scene.userData.ready.then(begin,error=>setTimeout(()=>{throw error;},0));
    else begin();
    return change=>{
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
    else update(data);
    postMessage({accepted:true});
};
