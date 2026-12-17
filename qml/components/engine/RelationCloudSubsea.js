import * as T from '../../knowledge-cell/vendor/three.module.js';
import {waterField,columnShader} from './RelationCloudSurf.js';
import {baitBall} from './RelationCloudBaitBall.js';
import {radius,nearLagoon,oceanCap,terrain,seaFloor,siteOffset} from './RelationCloudPlanet.js';

// The curved seabed uses the same height atlas as the beach within the
// lagoon and the planet sampler beyond it. Keep opaque depth for the fish.
export function subsea(uniforms){
    const scene=new T.Scene(),geometry=new T.PlaneGeometry(1,1,160,160);
    const pos=geometry.attributes.position;
    const axis=new T.Vector3(),last=new T.Vector3(Infinity,0,0);
    const shared={...uniforms,lagoon:{value:false}};
    const marine=new T.Scene();
    let school;
    const water=`
        uniform float clockS,seaLevel;
        uniform vec2 phase;
        uniform vec3 solarVector;
        uniform bool lagoon;
        ${waterField}
        ${columnShader}
        uniform vec4 observer;
        uniform sampler2D fibres,capillaries;
        uniform highp sampler3D strata;
        vec3 underwater(vec3 color,float d,vec3 direction){
            vec3 ray=solarVector;
            float day=smoothstep(-.2,.22,dot(observer.xyz,ray));
            vec3 viewDir=normalize(direction);
            vec3 loss=vec3(.219,.086,.061);
            vec3 through=exp(-loss*d);
            float sun=max(0.,dot(viewDir,ray));
            float depth=max(.0,-observer.w);
            float visibility=exp(-depth*.091);
            // Integrate light through the moving water column. Project a
            // common caustic pattern along the refracted sun to each sample.
            float stepM=min(d,33.)*.125;
            vec3 beam=normalize(.72*ray+.49*observer.xyz);
            vec3 stride=stepM*viewDir;
            vec3 q=cameraPosition+stride*.5;
            float shafts=0.;
            vec2 load=vec2(0.);
            for(int i=0;i<8;i++){
                float h=max(0.,depth-dot(q-cameraPosition,observer.xyz));
                vec3 top=q+beam*(h/max(.28,dot(beam,observer.xyz)));
                vec2 uv=top.xz+top.y*vec2(.31,.47);
                float ripple=textureLod(capillaries,.133*uv+clockS*vec2(.038,-.012),1.2).b;
                float dust=textureLod(strata,q*.12+vec3(.006,0.,-.009)*clockS,0.).x;
                if(lagoon){
                    vec4 medium=waterMatter(q.xz,h);
                    load+=medium.rg;
                    dust+=medium.a*.34;
                }
                shafts+=ripple*ripple*(.56+.77*dust)*exp(-.099*(h+float(i)*stepM));
                q+=stride;
            }
            vec3 scattered=vec3(.001,.065,.139)*(1.-through);
            scattered+=vec3(.16,.71,.83)*stepM*shafts*(.009+.064*sun*sun);
            return scatterMatter(color*color*through+scattered,stepM*load)*(.076+.924*day)*(.36+.64*visibility)*(1.-phase.x*.95);
        }`;
    const sky=new T.Mesh(new T.PlaneGeometry(2,2),new T.ShaderMaterial({
        uniforms:shared,depthTest:false,depthWrite:false,
        vertexShader:`
            varying vec3 ray;
            void main(){
                ray=vec3(position.xy*vec2(.97778,.55),-1.)*mat3(viewMatrix);
                gl_Position=vec4(position.xy,1.,1.);
            }`,
        fragmentShader:water+`
            varying vec3 ray;
            void main(){
                vec3 d=normalize(ray);
                float y=dot(observer.xyz,d);
                float r=max(.043,-observer.w)/max(y,.0001);
                vec3 hit=cameraPosition+d*min(120.,r);
                // Correct the intersection with the same surface the hull rides.
                vec2 slope=vec2(0.);
                if(lagoon&&y>.09&&r<33.){
                    float lift=seaHeight(hit.xz,clockS);
                    r=max(.02,r+lift/y);
                    hit=cameraPosition+d*r;
                    vec2 e=vec2(.115,0.);
                    slope=vec2(seaHeight(hit.xz+e,clockS)-seaHeight(hit.xz-e,clockS),
                        seaHeight(hit.xz+e.yx,clockS)-seaHeight(hit.xz-e.yx,clockS))/.23;
                }
                vec2 p=hit.xz+hit.y*vec2(.4,.69);
                vec2 drift=vec2(.13,-.09)*clockS;
                vec3 lens=texture2D(capillaries,p*.24+drift).rgb;
                vec3 silk=texture2D(capillaries,p*.47-drift).rgb;
                vec3 n=normalize(observer.xyz-vec3(slope.x,0.,slope.y)+.24*(lens+silk-1.));
                float cone=smoothstep(.64,.69,dot(n,d));
                float sun=pow(max(0.,dot(reflect(d,n),-solarVector)),31.);
                vec3 c=mix(vec3(.029,.31,.38),vec3(.36,.82,.92),cone);
                c+=.174*lens.b+.11*silk.b+vec3(.86,.95,1.)*sun;
                gl_FragColor=vec4(underwater(c,r,d),1.);
            }`
    }));
    sky.frustumCulled=false;sky.renderOrder=-1;scene.add(sky);
    const floor=new T.Mesh(geometry,new T.ShaderMaterial({side:T.DoubleSide,uniforms:shared,
        vertexShader:`
            varying vec3 world;
            uniform sampler2D heights;
            uniform float seaLevel;
            uniform bool lagoon;
            void main(){
                world=position;
                if(lagoon){
                    vec2 code=texture2D(heights,position.xz/144.+.5).rg;
                    float h=dot(code,vec2(256.,1.))*255./4096.-4.;
                    if(max(abs(position.x),abs(position.z))>72.)h=seaLevel-3.;
                    world.y=h-dot(position.xz,position.xz)/${2*radius}.;
                }
                gl_Position=projectionMatrix*viewMatrix*vec4(world,1.);
            }`,
        fragmentShader:water+`
            varying vec3 world;
            uniform sampler2D coastGrain;
            void main(){
                vec2 p=world.xz+world.y*vec2(.54,.28);
                vec2 drift=vec2(.059,.073)*clockS;
                float lens=texture2D(capillaries,p*.42+drift).b;
                float silk=texture2D(capillaries,p*.81-drift).b;
                float sand=texture2D(coastGrain,1.3*p).r;
                float ridge=sin(49.*p.y+4.*sin(1.7*p.x+.38*p.y)+1.4*world.x);
                sand+=.12*ridge*(1.-smoothstep(.013,.079,length(fwidth(p))));
                float depth=-observer.w-dot(world-cameraPosition,observer.xyz);
                vec3 c=vec3(.26,.521,.466)*(.68+.48*sand+.82*lens+.65*silk)*exp(-.086*max(0.,depth));
                gl_FragColor=vec4(underwater(c,length(world-cameraPosition),world-cameraPosition),1.);
            }`
    }));
    floor.frustumCulled=false;scene.add(floor);
    return (renderer,camera,view,shoal)=>{
        const [east,up,south]=view.frame,point={up,east,south};
        axis.fromArray(up).multiplyScalar(radius);
        const local=nearLagoon(up),chart=uniforms.chartOrigin.value;
        const sea=uniforms.seaLevel.value;
        // Once turbidity hides the floor, avoid an enormous coarse grid
        // which also loses the centimetres needed when diving near it.
        const span=local?19:Math.min(155,Math.max(29,12-2*uniforms.observer.value.w));
        if(!floor.userData.chart?.equals(chart)||local!==shared.lagoon.value||axis.distanceToSquared(last)>4||Math.abs(span-floor.userData.span)>4){
            shared.lagoon.value=local;
            floor.userData.chart=chart.clone();floor.userData.span=span;last.copy(axis);
            for(let j=0,k=0;j<=160;j++)for(let i=0;i<=160;i++,k++){
                const x=(i/80-1)*span,z=(j/80-1)*span;
                if(local)pos.setXYZ(k,view.x+x,0,view.z+z);
                else{
                    const p=siteOffset(point,x,z);
                    const r=radius+(p[1]>oceanCap?seaFloor(p):terrain(p));
                    pos.setXYZ(k,r*p[0]-chart.x,r*p[1]+sea-chart.y,r*p[2]-chart.z);
                }
            }
            pos.needsUpdate=true;
        }
        // Keep the output selected by the planet light pass for both draws.
        renderer.render(scene,camera);
        if(!local){
            school??=baitBall(marine,uniforms,true);
            school(camera,view);
        }
        renderer.autoClear=false;
        try{renderer.render(local?shoal:marine,camera);}finally{renderer.autoClear=true;}
    };
}
