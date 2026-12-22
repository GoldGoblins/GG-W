import {vehicleFilm} from './RelationCloudVehicleFinish.js';
import {dispatch,townRoutes,attend} from './RelationCloudTraffic.js';
import {lead} from './RelationCloudMotion.js';
import {plantView} from './RelationCloudPlantView.js';
import {community,fieldNoise,herbarium} from './RelationCloudFlora.js';
import {castSprites} from './RelationCloudSprite.js';
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {eyeM,chase,pier} from './RelationCloudSceneCamera.js';
import {deckFrame} from './RelationCloudSurf.js';
import {resident,guide,lanterns} from './RelationCloudEncounters.js';
import {townPlan,urban,cityBlocks,neighbourhood} from './RelationCloudCities.js';
import {legends} from './RelationCloudLegends.js';
import {fleets,crew} from './RelationCloudFleet.js';
import {planetFrame,radius,passes,gorgeAxis,localSite,localXZ,lookout,terrain,siteOffset,seaFloor,remoteGround} from './RelationCloudPlanet.js';
import {localRadiance,reflectionLight} from './RelationCloudRadiance.js';
import {plantShader,leafWind,leafFibres} from './RelationCloudFoliage.js';
import {imageWorld} from './RelationCloudRelief.js';
import {model} from './RelationCloudBiomeModels.js';
import {wolves} from './RelationCloudWolf.js';
import {wingMotion,gaitMotion,closeCoats,woodlandShader} from './RelationCloudWildlife.js';
import {flock} from './RelationCloudFlock.js';

export const vegetationShadow=`
    uniform vec4 cityCentre;
    uniform vec3 streetEast;
    // The lantern at the front of each fruit stall hangs left of the
    // counter. Use the same light field on skin, stone and road surfaces.
    vec3 marketLight(vec3 q,vec3 up,vec3 n,float day){
        vec3 east=streetEast,south=cross(east,up);
        vec3 p=vec3(dot(q,east),dot(q,up)-11.,dot(q,south));
        if(max(abs(p.x),abs(p.z))>38.)return vec3(0.);
        float row=clamp(floor((p.z+5.8)/10.4+.5),0.,2.);
        vec3 sum=vec3(.077,.085,.136)*(1.-day);
        for(int i=0;i<2;i++){
            float s=i==0?-1.:1.;
            vec3 delta=vec3(s*5.76,1.79,-5.8+10.4*row-s*1.39)-p;
            vec3 ray=delta.x*east+delta.y*up+delta.z*south;
            float radius2=dot(ray,ray)+.085;
            float cone=.22+.78*smoothstep(-.53,.61,delta.y*inversesqrt(radius2));
            float lambert=max(.13,dot(n,ray)*inversesqrt(radius2));
            sum+=vec3(8.7,3.98,1.26)*cone*lambert/(radius2+.23);
        }
        return sum*(1.-.79*day)*(1.-smoothstep(24.,38.,length(p.xz)));
    }
    uniform mat4 grovePV;
    uniform sampler2D groveMap;
    uniform float groveActive;
    float canopyShade(vec3 point){
        if(groveActive<.5)return 1.;
        vec3 p=(grovePV*vec4(point,1.)).xyz*.5+.5;
        float fade=1.-smoothstep(.41,.5,max(abs(p.x-.5),abs(p.y-.5)));
        float shade=0.;
        for(int i=0;i<4;i++){
            vec2 uv=p.xy+(vec2(i%2,i/2)-.5)/1024.;
            shade+=step(texture2D(groveMap,uv).r+.00062,p.z);
        }
        return 1.-.145*shade*fade;
    }
`;

// The depth camera and reflection probe sample exactly the same cutout
// as the colour pass, including the lowest-detail crown.
const foliage=plantShader+`
    varying vec3 cluster;
    varying float specimen;
`;

const vertexShader=wingMotion+gaitMotion+leafWind+deckFrame+`
    varying vec3 cluster;
    uniform float clockS,seaLevel;
    uniform vec4 observer;
    uniform vec3 localObserver,hullPose,hullAnchor;
    uniform mat3 hullBasis;
    uniform vec2 pilotAttitude;
    uniform vec4 drivetrain;
    attribute vec3 paint;
    attribute float botanical;
    varying float specimen;
    attribute float skyAccess;
    varying float skyVisibility;
    attribute float motionType;
    attribute float costume;
    varying vec3 dyeTint;
    varying vec3 pigment,location,axis,coord;
    varying vec3 modelNormal;
    varying float leaf;
    void main(){
        vec3 root=instanceMatrix[3].xyz;
        skyVisibility=skyAccess;
        float offset=dot(root,vec3(.817,.48,.37));
        vec3 p=position;
        float phase=clockS+offset;
        float look=mod(costume,72.),tint=floor(costume/72.);
        dyeTint=tint<.5?vec3(1.):tint<1.5?vec3(.69,.85,.98):
            tint<2.5?vec3(1.,.72,.59):tint<3.5?vec3(.61,.85,.66):
            tint<4.5?vec3(.98,.82,.52):tint<5.5?vec3(.84,.6,.81):
            tint<6.5?vec3(.65,.72,.83):vec3(.73,.55,.44);
        cluster=vec3(uv,motionType);
        if(tint==9.&&motionType>=40.){
            p.y+=smoothstep(1.33,1.52,p.y)*.038;
            p.z*=1.+.11*smoothstep(1.4,1.52,p.y);
            dyeTint=vec3(-1.);
        }
        if(motionType==41.){
            vec2 tile=vec2(mod(costume,8.),floor(look/8.));
            vec2 st=clamp(vec2(.5+position.z*1.94,(1.39-position.y)*1.13),.04,.96);
            cluster.xy=(tile+st)/vec2(8.,9.);
        }
        if(motionType==45.){
            vec2 tile=tint==8.?vec2(0.,1.):vec2(mod(look,2.),mod(floor(look*.5)+tint,2.));
            cluster.xy=.5*(clamp(uv,.012,.988)+tile);
        }
        specimen=(motionType==6.||motionType==7.||motionType==9.||motionType==16.)?botanical:-botanical;
        vec3 localN=normal;
        if(motionType==9.){
            // Stable variations in silhouette without bending the trunk.
            p.xz*=1.+.085*sin(offset+1.6*p.y);
            vec3 diff=root-localObserver;
            p*=1.-smoothstep(210.,305.,length(diff-observer.xyz*dot(diff,observer.xyz)));
            p*=1.-smoothstep(154.,298.,abs(dot(diff,observer.xyz)));
        }
        leaf=1.-step(.4,abs(motionType-1.))+step(5.5,motionType)*(1.-step(7.5,motionType));
        if(motionType==16.||motionType==32.||specimen>.5)leaf=1.;
        if(leaf>.5){
            if(motionType==16.||motionType==32.){
                float gust=sin(.53*clockS+dot(root,vec3(.17,.13,.11)));
                p.x+=.17*p.y*gust;
                p.x+=.11*p.y*sin(1.7*clockS+offset+p.z*1.6);
                p.z+=.11*p.y*cos(2.4*clockS+offset+p.x);
            }
            if(motionType==6.){
                float spread=length(p.xz);
                p.y+=spread*(.124*sin(p.x*3.+offset)+.091*sin(p.z*4.-offset));
                p.xz+=.089*spread*vec2(cos(offset+2.7*p.z),sin(offset+2.5*p.x));
            }
            if(motionType==16.){
                float bend=sin(offset*1.41+position.z*5.);
                p.xz+=p.y*p.y*vec2(.26*bend,.21*cos(offset+position.x*4.));
                p.y*=1.+.13*bend;
            }
            float sway=motionType==32.?length(uv):1.;
            swayLeaf(p,clockS,offset,sway);
        }
        if(motionType==2.)fly(p,localN,clockS,float(gl_InstanceID),length(instanceMatrix[0].xyz));
        if(motionType==4.){
            float fold=sin(clockS*(motionType==4.?32.:8.1)+float(gl_InstanceID)*.65);
            p.y+=abs(p.z)*fold*.86;p.z*=1.-.26*fold*fold;
        }
        #ifdef USE_INSTANCING_COLOR
        // Per-instance locomotion: accumulated stride, longitudinal slope
        // and cross slope. Foot correction is strongest at ground contact.
        if(motionType>=55.){
            if(motionType==60.||motionType==62.){
                vec3 pivot=vec3(sign(p.x)*drivetrain.x,drivetrain.w,sign(p.z)*drivetrain.y);
                float r=motionType==60.?instanceColor.x:0.,a=p.x>0.?-instanceColor.y:0.;
                mat2 spin=mat2(cos(r),sin(r),-sin(r),cos(r));
                mat2 turn=mat2(cos(a),-sin(a),sin(a),cos(a));
                p-=pivot;
                p.xy=spin*p.xy;localN.xy=spin*localN.xy;
                p.xz=turn*p.xz;localN.xz=turn*localN.xz;
                p+=pivot;
                p.y-=pivot.x*instanceColor.z;
            }
            if(motionType==59.)cluster.z=drivetrain.z>0.?58.:59.;
        }else if(motionType==46.||motionType==47.){
            p.y+=.04*sin(3.*clockS);
        }else if(motionType>=40.){
            float id=float(gl_InstanceID),stride=instanceColor.x;
            float walk=min(1.,instanceColor.y),beat=sin(stride)*walk;
            bool driver=instanceColor.z== -4.;
            float side=sign(p.z),lift=clamp(-instanceColor.z,0.,1.);
            if(instanceColor.z<= -3.)lift=0.;
            if(motionType==53.){
                p.y+=smoothstep(.24,.96,-p.x)*.052*sin(clockS*5.+p.x*8.+p.z*6.);
            }else if(motionType==42.){
                float foot=1.-smoothstep(.0,.82,p.y);
                p.x+=(.26*side*beat+.16*lift*side)*foot;
                p.y+=lift*(.112+.075*side)*foot;
                p.y+=.105*max(0.,cos(stride)*side)*walk*foot;
            }else if(motionType==43.){
                if(mod(costume,24.)>=22.&&p.y<1.38&&abs(p.z)>.25)p.y-=.14;
                float swing=.34*beat*side;
                swing-=lift*(.36+.45*side);
                if(side>0.)swing-=max(0.,instanceColor.z)*(1.68+.21*sin(clockS*6.));
                mat2 rot=mat2(cos(swing),-sin(swing),sin(swing),cos(swing));
                p.xy=rot*(p.xy-vec2(0.,1.32))+vec2(0.,1.32);
                localN.xy=rot*localN.xy;
            }else if(motionType==41.){
                p.x+=.071*beat*side*(1.-smoothstep(.5,.96,p.y));
            }
            if(driver){
                float knee=1.-smoothstep(.36,.9,p.y);
                p.x+=.39*knee+.16*smoothstep(1.,1.61,p.y);
                p.y+=.24+.36*knee+.04*sin(clockS*3.);
                if(motionType==43.){p.x+=.25*(1.-smoothstep(.76,1.23,p.y));p.y+=.23*(1.-smoothstep(.76,1.23,p.y));}
            }
            p.y+=smoothstep(.3,1.,p.y)*(.025*walk*abs(beat)+.003*sin(2.4*clockS+id));
        }else{
            // Optical surfaces retain their glossy material ID, but inherit
            // the animated head joint just like the adjacent eye socket.
            float joint=motionType==15.&&botanical>0.?botanical:motionType;
            walkPose(p,joint,instanceColor,clockS,float(gl_InstanceID));
        }
        // +X nose, +Z starboard. Roll the right side down on a right
        // turn. Both rider and hull pivot around the saddle.
        bool sled=motionType==46.||motionType==47.;
        bool riding=motionType>=40.&&instanceColor.z== -4.;
        if(sled||riding||instanceColor.z== -5.||instanceColor.z== -6.){
            float bank=pilotAttitude.x,angle=pilotAttitude.y;
            mat2 roll=mat2(cos(bank),sin(bank),-sin(bank),cos(bank));
            mat2 pitch=mat2(cos(angle),sin(angle),-sin(angle),cos(angle));
            float pivot=sled?1.20:.97;
            p.y-=pivot;
            p.yz=roll*p.yz;p.xy=pitch*p.xy;
            localN.yz=roll*localN.yz;localN.xy=pitch*localN.xy;
            p.y+=pivot;
        }
        #endif
        coord=position;modelNormal=normal;
        #ifdef USE_INSTANCING_COLOR
        if(motionType==45.&&instanceColor.z== -5.)
            coord.x=.945519*position.x+.325568*(position.y-.85);
        #endif
        mat3 basis=mat3(instanceMatrix);
        location=root+basis*p;
        axis=normalize(basis*localN);
        #ifdef USE_INSTANCING_COLOR
        if(motionType>=40.&&instanceColor.z== -3.){
            mat3 tilt=hullBasis*deckAttitude(hullPose)*transpose(hullBasis);
            location=hullAnchor+tilt*(location-hullAnchor)+hullBasis[1]*hullPose.y;
            axis=tilt*axis;
        }
        #endif
        pigment=paint*(.93+.09*sin(offset))*(.74+.26*smoothstep(-.05,.42,p.y));
        if(motionType==16.||motionType==7.||motionType==6.){
            float hue=.5+.5*sin(offset*1.2);
            pigment*=mix(vec3(.79,.98,1.04),vec3(1.23,1.04,.78),hue);
        }
        if(motionType==40.&&mod(costume,24.)==21.&&position.y>1.615) pigment=vec3(.88,.81,.65);
        if(motionType==44.&&paint.r>.48&&paint.g<.21&&mod(costume,24.)!=5.)
            pigment=mix(vec3(.12,.27,.25),vec3(.65,.39,.14),.5+.5*sin(costume*1.8));
        if(motionType==41.){
            float dye=mod(look,3.);
            pigment*=dye<.5?vec3(.52,.75,.88):dye<1.5?vec3(.94,.63,.36):vec3(1.);
        }
        gl_Position=projectionMatrix*viewMatrix*vec4(location,1.);
    }`;

const pavedSites=new Set(['greek','oasis','jungle','desert','roman']);
function onApproach(kind,x,z,margin){
    return pavedSites.has(kind)&&Math.abs(x)<1.62+margin&&z>7&&z<56;
}
function architecture(kind,place){
    // Frame the approach, while keeping the main stairs and market aisles clear.
    if(pavedSites.has(kind)){
        const sand=kind==='desert',court=kind==='roman',garden=kind==='oasis';
        const start=court?30.9:kind==='jungle'?19.3:kind==='greek'?14.1:sand?16.9:8.5;
        const end=court?54:sand?51:44;
        for(let z=start;z<end;z+=1.88){
            if(!sand||Math.sin(7.7*z)>.13)place('pavers',0,z);
        }
        for(const s of [-1,1]){
            if(sand||garden){
                place('obelisk',s*4.8,garden?10.3:18.8,garden?.55:.83);
                if(sand)place('obelisk',s*7.9,37,.58);
            }
            if(court||garden){
                for(let i=0;i<4;i++){
                    const z=(court?32:14)+i*4.8;
                    place('urns',s*(4.4+.79*Math.sin(i)),z,.85+.35*Math.cos(i),i*.72);
                    place('thicket',s*6.2,z,1.36,i);
                    if(garden)place(i%2?'civic-spice':'civic-stall',s*8.6,z,.74,-s*1.57);
                }
            }
            if(court){
                for(let i=0;i<4;i++){
                    place('civic-column',s*8.8,31+i*5.5,.51);
                    place('poplar',s*11.7,34+i*5,.78+.07*i,i);
                }
                place('civic-domus',s*20,39,1,-s*Math.PI/2);
            }
            for(let i=0;i<40;i++){
                const v=i*2.399+s*.71;
                const z=start+(end-start)*((i*.617)%1);
                const x=s*(2.94+10.2*Math.sin(v)**2);
                if(!court&&!garden){
                    place(i%4||sand?'relic':'thicket',x,z,.42+.48*(1+Math.sin(v*4)),v);
                    if(kind==='jungle'){
                        place('fern',x+s,z,1.45,v);
                        if(i%5===0)place('jungle',s*(9.6+Math.cos(v)*3.),z,.75+.29*Math.sin(v),v);
                    }
                    if(kind==='greek'&&i%7===0)place('poplar',s*12,z,.68+.13*Math.cos(v),v);
                }else if(court){
                    place('flowers',s*(3.74+Math.sin(v)*.52),z,1.3,v);
                    if(i%3===0)place('thicket',s*(6.+1.3*Math.sin(v)),z,1.2,v);
                }
            }
        }
    }
    if(kind==='north'){
        for(let i=0;i<3;i++)place('house',8+i*7,-18+i*6,.72+.09*i,-.41);
        for(let i=0;i<19;i++)place('wall',-16+i*1.92,7,.98,0);
    }

    if(kind==='desert'){
        place('pyramid',0,0,1,.14);
        place('pyramid',-36,-29,.61,.12);place('pyramid',34,-31,.49,.14);
    }
    if(kind==='oasis'){
        place('palace',0,0,1);
        for(const s of [-1,1])for(let i=0;i<6;i++)place('palm',s*(12+Math.sin(i)),4+i*5,1+.36*Math.cos(i),i);
    }
    if(kind==='jungle')place('temple',0,0,1);
    if(kind==='greek')place('hellas',0,0,1,-.28);
    if(kind==='greek'){
        place('civic-bust',6,19);place('civic-shell',-6,19);
    }
    if(kind==='roman'){
        place('civic-pavement',0,2);
        place('civic-steps',6.8,20);
        place('civic-temple',0,-11);
        place('civic-column',-6,9,.89);
        place('civic-bath',-26,-11,1,.68);
        place('arches',-6,-35,1.08,-.09);
        // Chord lengths stay close to the width of one arcade pier.
        for(let i=0;i<30;i++){
            const t=i*Math.PI/15;
            place('civic-bay',25+15.35*Math.sin(t),-15+14.76*Math.cos(t),1,t);
        }
        for(const s of [-1,1]){
            for(let j=0;j<3;j++){
                const z=8.5+10.2*j;
                place(j===(s>0?0:1)?'civic-domus':'civic-insula',s*19.4,z,1,-s*Math.PI/2);
                place('civic-domus',s*32.5,z,.97,-s*Math.PI/2);
                place('poplar',s*11.3,z-3.7,.67+.12*Math.sin(5*j+s),j);
            }
            place('civic-column',s*9.4,-5,.56);
            place('civic-standard',s*7.69,1.91);
            for(let j=0;j<3;j++)
                place((s>0)===(j%2===0)?'civic-stall':'civic-spice',s*10.4,6.94+6.65*j,.94,-s*1.57);
        }
    }
    if(kind==='forest'){
        // Keep the sight line open above the undergrowth on the herd trail.
        for(let i=0;i<24;i++){
            const angle=i*2.4,x=(i%2?1:-1)*(1.36+3.1*Math.sin(angle)**2);
            place('fern',x,6+i*.67+.98*Math.cos(3*angle),.88+.34*Math.cos(angle),angle);
        }
    }
    if(kind==='north')place('house',-7,-3,.74,.36);
    // Stagger the façades along streets, leaving a lane to the monument.
    if(['greek','oasis'].includes(kind)){
        const eastBank=kind==='greek',bazaar=kind==='oasis';
        for(const s of eastBank?[1]:[-1,1])for(let row=0;row<2;row++)for(let j=0;j<5;j++){
            const id=j+5*row+s*3;
            const x=s*(23+11*row+Math.sin(id)),z=-23+j*11+Math.cos(id*3);
            place(bazaar?'adobe':'villa',x,z,.84+.13*Math.sin(id*23),-s*1.57+.064*Math.sin(id));
            if(row===0&&j%2===0)place(bazaar?'palm':'poplar',x-s*4.85,z+3.78,.93,j);
        }
    }
    if(['wine','meadow','oats'].includes(kind)){
        place('house',-9,-17,1,.38);
        for(let i=0;i<23;i++){
            place('wall',-18,24-i*1.93,1,1.57);
            place('wall',-17+i*1.93,-13);
            if(i%3===0)place('poplar',-20,24-i*1.93,.84+.15*Math.sin(i),i);
        }
        if(kind==='oats')for(let x=-15;x<=15;x++)for(let z=-11;z<=24;z++)
            if(Math.abs(x)>1)place('oats',x,z,.99+.12*Math.cos(x+z),z+x*.37);
    }
}

// Compact the heavy vegetation batches for the main camera only.
// Keep complete world matrices for collision, shadows and the cubemap.
export function vegetationView(scene,world,layer=0){
    const visible=new T.Group(),batches=new Map(),frustum=new T.Frustum();
    const matrix=new T.Matrix4(),sphere=new T.Sphere(),clip=new T.Matrix4();
    const last=new T.Matrix4().makeScale(0,0,0);
    visible.name=layer?'Sunlit vegetation':'Visible vegetation';scene.add(visible);
    const vegetation=/^(pine|broad|jungle|palm|flowers|oats|rosette|sorrel|tuft|sprigs|rush|straw|fern|sward|thicket|poplar|dry|crown-.*)$/;
    return camera=>{
        if(!camera){
            visible.visible=false;
            return;
        }
        visible.visible=true;
        camera.updateMatrixWorld();
        clip.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse);
        const moved=!clip.equals(last);
        last.copy(clip);
        frustum.setFromProjectionMatrix(clip);
        for(const source of world.children){
            let view=batches.get(source);
            if(!view){
                if(!vegetation.test(source.name)||!source.visible||source.count<32)continue;
                const shape=source.geometry;
                if(!shape.boundingSphere)shape.computeBoundingSphere();
                view=new T.InstancedMesh(shape,source.material,source.instanceMatrix.count);
                view.name=(layer?'Sun ':'View ')+source.name;
                view.layers.set(layer);
                view.frustumCulled=false;
                view.instanceMatrix.setUsage(T.DynamicDrawUsage);
                batches.set(source,view);visible.add(view);
                source.layers.set(1);
            }
            if(!source.visible||source.count===0){
                view.count=0;view.visible=false;view.userData.revision=-1;
                continue;
            }
            if(!moved&&view.userData.revision===source.instanceMatrix.version)continue;
            view.userData.revision=source.instanceMatrix.version;
            view.count=0;
            for(let i=0;i<source.count;i++){
                source.getMatrixAt(i,matrix);
                sphere.copy(source.geometry.boundingSphere);
                // Account for wind, procedural crown expansion and the
                // collapse towards the root of the distant canopy.
                const crown=source.name.startsWith('crown-');
                sphere.radius+=crown?.95+sphere.center.length():.17+.24*sphere.radius;
                sphere.applyMatrix4(matrix);
                if(frustum.intersectsSphere(sphere))view.setMatrixAt(view.count++,matrix);
            }
            view.visible=view.count>0;
            if(view.visible){
                view.instanceMatrix.clearUpdateRanges();
                view.instanceMatrix.addUpdateRange(0,16*view.count);
                view.instanceMatrix.needsUpdate=true;
            }
        }
    };
}

// The same chart-relative footprints darken both natural ground and paving.
export const groundContact=`
    uniform vec4 herdFootprint[20];
    uniform int herdCount;
    float contactLight(vec3 localPoint,float dist){
        if(dist>=34.||herdCount==0)return 1.;
        float occlusion=0.;
        for(int i=0;i<20;i++){
            if(i==herdCount)break;
            vec4 centre=herdFootprint[i];
            vec3 delta=(localPoint-centre.xyz)*centre.w;
            occlusion=max(occlusion,1.-smoothstep(.0,.54,dot(delta,delta)));
        }
        return 1.-.49*occlusion*(1.-smoothstep(20.,34.,dist));
    }
`;
export function biosphere(scene,uniforms,sea,optics){
    uniforms.drivetrain={value:new T.Vector4()};
    uniforms.pilotAttitude={value:new T.Vector2()};
    const group=new T.Scene(),staticWorld=new T.Scene(),animals=new T.Group(),rows=new T.Group();
    const probe=localRadiance(uniforms,staticWorld);
    const cull=vegetationView(scene,staticWorld);
    const castPlants=vegetationView(group,staticWorld,2);
    group.add(rows);
    group.name='Biosphere';group.add(staticWorld,animals);scene.add(group);
    const shadow=new T.WebGLRenderTarget(1024,1024);
    shadow.depthTexture=new T.DepthTexture(1024,1024);
    uniforms.groveMap.value=shadow.depthTexture;
    const sun=new T.OrthographicCamera(-66,66,66,-66,.5,302);
    const shade=new T.ShaderMaterial({uniforms,vertexShader,side:T.DoubleSide,
        fragmentShader:foliage+`
            varying vec3 pigment,axis;
            void main(){
                vec3 tint=pigment;
                if(specimen>.5)tint=mix(tint,sprayAt(cluster.xy,specimen-1.).rgb,.78);
                float cosine=abs((mat3(viewMatrix)*normalize(axis)).z);
                gl_FragColor=vec4(tint*tint*(.12+.88*cosine),1.);
            }`});
    const chart=uniforms.chartOrigin.value;
    const indirect={projection:new T.Matrix4(),depth:shadow.depthTexture,flux:shadow.texture,span:sun.far-sun.near,energy:0};
    const material=new T.ShaderMaterial({uniforms,vertexShader,side:T.DoubleSide,defines:{ISLAND:1},
        fragmentShader:optics+reflectionLight+vegetationShadow+groundContact+foliage+`
            uniform float seaLevel;
            uniform highp sampler2DArray specimenMaps;
            ${woodlandShader}
            varying vec3 pigment,location,axis,coord;
            varying vec3 modelNormal;
            varying float leaf;
            varying float skyVisibility;
            varying vec3 dyeTint;
            void main(){
                vec3 p=location+chartOrigin-vec3(0.,seaLevel,0.);
                vec3 up=normalize(p),n=normalize(axis),L=solar();
                if(specimen>.5){
                    // Reject clear texels before stone, animal or building
                    // work. The colour and the relief share the same UVs.
                    float id=specimen-1.;
                    vec4 scan=sprayAt(cluster.xy,id);
                    vec4 tissue=texture(botany,vec3(cluster.xy,id+plantCount));
                    vec3 V=normalize(cameraPosition-location);
                    if(dot(n,V)<0.)n=-n;
                    float dist=length(cameraPosition-location);
                    float close=1.-smoothstep(8.,45.,dist);
                    vec2 slope=(tissue.xy*2.-1.)*(.46+.43*close);
                    n=foldNormal(location,n,cluster.xy,slope);
                    // The silhouette still comes from the species. Only the
                    // leaf tissue, never a flower's colour, carries the veins.
                    float vein=0.;
                    if(dist<8.&&hasSurfaces()&&scan.g>scan.r){
                        vec2 leafUV=cluster.xy*vec2(4.,5.)+coord.xz*.84;
                        vec3 tissueMap=surfaceAt(leafUV,12.);
                        vein=(tissueMap.g-.416)*(1.-smoothstep(2.,8.,dist));
                        n=microNormal(location,n,.00061*vein);
                    }
                    float sky=mix(.52,1.,skyVisibility);
                    float sun=canopyShade(location-vec3(0.,seaLevel,0.))*planetShadow(p);
                    float day=smoothstep(-.16,.33,dot(up,L));
                    float wet=wetLayer.x*sky;
                    float a=dot(n,L);
                    float thin=(tissue.w+.30*vein)*(.61+.82*pow(max(0.,-dot(V,L)),4.));
                    float back=max(0.,-a);
                    float cloud=cluster.z==9.?1.:0.;
                    float hemi=.5+.5*dot(n,up);
                    float occlusion=sky*(.66+.34*smoothstep(-.05,.6,coord.y));
                    vec3 ambient=vec3(.009,.014,.026)+day*mix(vec3(.151,.167,.089),vec3(.31,.43,.61),hemi);
                    vec3 direct=day*sun*mix(vec3(1.86,1.67,1.38),vec3(1.47,.72,.35),dusk());
                    vec3 dye=mix(scan.rgb,pigment,id==5.?.43:.21);
                    if(id==5.||id==11.||id==12.){
                        float tip=smoothstep(.15,.92,cluster.y);
                        dye*=mix(vec3(.74,.78,.59),vec3(1.13,1.03,.86),tip);
                        if(id==5.)dye+=vec3(.039,.071,.016)*tip;
                    }
                    // Raised edges catch a wider specular lobe when dry.
                    float rough=max(.24,tissue.z-.21*wet);
                    float directFace=mix(.09+.91*max(0.,a),.51+.33*abs(a),cloud);
                    vec3 lit=ambient*occlusion+direct*(directFace+vec3(1.,.92,.58)*thin*(.11+back));
                    float highlight=pow(clamp(dot(n,normalize(V+L)),0.,1.),mix(115.,7.,rough));
                    float fibre=1.+.19*close*solidAt(coord*4.63).y;
                    vec3 c=paintLight(dye)*lit*(fibre+.79*vein)*(1.-.25*wet);
                    c+=direct*highlight*(.014+.052*wet+.018*(1.-rough))*(.23+.77*close);
                    c=aerialGround(c,up,-V,dist,day);
                    gl_FragColor=vec4(c,1.);
                    return;
                }
                // Tangent-plane grain on the dominant face. The former shear
                // collapsed orthogonal detail on vertical trim and stone sides.
                vec3 an=abs(modelNormal);
                vec2 uv=an.y>max(an.x,an.z)?coord.xz:an.x>an.z?coord.zy:coord.xy;
                vec4 patina=solidAt(coord*.34);
                vec3 pore=solidAt(coord*3.1+patina.rgb*.39).rgb;
                bool fur=(cluster.z>=7.5&&cluster.z<14.5&&cluster.z!=9.)||cluster.z==38.||cluster.z==3.||cluster.z==5.;
                bool plume=cluster.z==2.;
                float fleck=texture2D(coastGrain,uv*2.9).g-.5;
                float age=grain(uv*1.43)+.33*grain(uv*9.);
                float joints=1.-smoothstep(.01,.04+fwidth(coord.y)*1.5,abs(fract(coord.y*2.1)-.5));
                float grainScale=1.+.33*(age-.69)+.33*fleck-.09*joints*(1.-leaf);
                grainScale+=.23*patina.r+.31*pore.x;
                if(fur||plume){
                    vec3 flow=plume?vec3(3.,16.,24.):vec3(7.3,17.,16.);
                    vec3 tuft=solidAt(coord*flow+.97*patina.rgb+.13*pore).rgb;
                    float fine=1.-smoothstep(.005,.032,length(fwidth(coord)));
                    grainScale=1.+.21*patina.g+.25*pore.y+fine*dot(tuft,vec3(.55,.41,.23));
                    // Short guard hairs sweep towards the rump, switching
                    // to the length of the shin beneath the joint.
                    vec3 comb=coord;
                    if(cluster.z==11.||cluster.z==12.)comb=comb.yxz;
                    comb.y-=.11*sin(5.*comb.x)+.022*patina.r;
                    vec3 hairs=solidAt(vec3(16.,87.,79.)*comb+.28*tuft).bgr;
                    grainScale+=fine*.22*(hairs.g+hairs.r);
                    if(specimen<0.)grainScale=mix(grainScale,1.,.51);
                    n=normalize(n+fine*(.17*tuft+.25*hairs));
                }
                if(cluster.z==15.)grainScale=1.;
                if(cluster.z>=40.)grainScale=1.+.11*(age-.65)+.12*fleck;
                if(cluster.z>=20.&&cluster.z<=25.){
                    // Stone courses, baked clay, plaster and forum slabs have
                    // independent coursing, micro relief and pore structure.
                    bool road=cluster.z==23.,roof=cluster.z==21.;
                    vec2 st=road||roof?coord.xz:uv;
                    // Align courses on cylindrical shafts with their circumference.
                    if(!road&&!roof&&an.y<.27&&length(coord.xz)>.01&&
                       abs(dot(normalize(coord.xz),modelNormal.xz))>.985)
                        st.x=atan(coord.z,coord.x)*length(coord.xz);
                    st+=.007*pore.xy+.011*patina.yz;
                    vec2 bricks=st*(road?vec2(1.05,1.66):roof?vec2(2.39,3.8):vec2(1.31,2.77));
                    bricks.x+=.5*mod(floor(bricks.y),2.);
                    vec2 size=fwidth(bricks);
                    vec2 edge=min(fract(bricks),1.-fract(bricks));
                    vec2 mortar=1.-smoothstep(vec2(.003),.019+.58*size,edge);
                    float seam=max(mortar.x,mortar.y)*(1.-smoothstep(.15,.83,max(size.x,size.y)));
                    float block=grain(floor(bricks)+.19);
                    float focus=1.-smoothstep(3.,24.,length(cameraPosition-location));
                    grainScale=.99+.17*patina.g+(.077+.165*focus)*pore.r+.123*focus*fleck;
                    // Replace the procedural joints where the masonry plate
                    // resolves. Two independent sets of joints look like a grid.
                    float cladding=hasSurfaces()&&cluster.z<23.?
                        1.-smoothstep(28.,67.,length(cameraPosition-location)):0.;
                    if(cluster.z<22.||road)grainScale+=(.17*(block-.5)-.28*seam)*(1.-cladding);
                    if(roof)grainScale+=.13*cos(bricks.x*6.283)*(1.-smoothstep(.2,.8,size.x));
                    if(cluster.z==22.)grainScale-=.21*smoothstep(.15,.32,patina.r+.38*pore.g);
                    grainScale*=.77+.23*smoothstep(-.1,.71,coord.y+.17*patina.g+float(road));
                    if(cluster.z==25.)grainScale*=.49+.51*smoothstep(.09,.26,length(coord.xz));
                    vec3 pores=stoneSample(coord*(road?.82:.61)+patina.xyz*.047,normalize(modelNormal),vec2(1.,0.));
                    float amount=samplesReady*(1.-smoothstep(18.,66.,length(cameraPosition-location)));
                    float pits=grainHeight(pores)-.734;
                    grainScale*=1.+pits*amount*(.29+focus)*(roof?.56:1.07);
                    // Pale deposits from water collecting below courses,
                    // darker sheltered joints and worn clay on raised lips.
                    if(!road&&cluster.z!=24.){
                        float rainline=grain(vec2(st.x*8.3,st.y*.31)+.17*patina.xy);
                        float runoff=(1.-abs(modelNormal.y))*smoothstep(.42,.93,rainline+.16*pore.r);
                        float baseWear=1.-smoothstep(.05,1.63,coord.y+.28*patina.x);
                        grainScale*=1.+amount*(.085*(rainline-.5)-.138*runoff-.13*baseWear);
                        if(roof)grainScale+=.109*amount*smoothstep(.35,.5,edge.x);
                    }
                    vec2 bevel=(1.-smoothstep(vec2(.012),.054+.52*size,edge));
                    float relief=amount*(.006*focus*pits-.005*max(bevel.x,bevel.y)*(1.-cladding));
                    if(cladding>0.){
                        bool stucco=cluster.z==22.;
                        // Tile lips point downslope, even on opposite roof faces.
                        vec2 sheet=roof?(an.x>an.z?vec2(coord.z,coord.x*sign(modelNormal.x)):
                            vec2(coord.x,coord.z*sign(modelNormal.z))):st*vec2(1.,-1.);
                        if(roof&&an.y>.995)sheet=coord.xz;
                        vec3 face=surfaceAt(sheet*(stucco?.63:roof?.84:.49),stucco?3.:roof?2.:0.);
                        float high=grainHeight(face)-(stucco?.592:roof?.367:.652);
                        grainScale*=max(.46,1.+cladding*high*(stucco?.69:1.04));
                        relief+=cladding*high*(stucco?.006:roof?.032:.019);
                    }
                    n=microNormal(location,normalize(n+.061*pore+.017*patina.xyz),relief);
                }
                if(cluster.z==24.){
                    vec3 fibreAxis=abs(modelNormal.y)>.8?coord.yxz:coord;
                    vec3 wood=solidAt(fibreAxis*vec3(4.4,.29,5.6)+patina.rgb*.23).rgb;
                    float bands=sin(fibreAxis.x*174.+wood.z*7.7+patina.x*17.);
                    grainScale=1.02+.26*patina.r+.52*wood.r+.077*bands;
                }
                if(cluster.z==26.){
                    vec2 weave=cluster.xy*vec2(131.,401.)*6.283;
                    vec2 fibres=cos(weave)*(1.-smoothstep(vec2(1.),vec2(3.14),fwidth(weave)));
                    vec2 border=min(cluster.xy,1.-cluster.xy);
                    float seam=1.-smoothstep(.004,.012,border.x);
                    float trim=1.-smoothstep(.001,.005,abs(border.y-.021));
                    grainScale=.96+.34*patina.r+.17*pore.g+.078*(fibres.x+fibres.y)-.23*seam-.36*trim;
                    n=normalize(n+.063*pore+.074*patina.rgb);
                }
                if(cluster.z>=27.)grainScale=.99+.17*patina.r+.10*fleck;
                bool grape=cluster.z==30.,dew=cluster.z==31.,vineLeaf=cluster.z==32.;
                bool fruit=grape||cluster.z==28.,metal=cluster.z==27.||cluster.z==46.||cluster.z==51.;
                vec3 V=normalize(cameraPosition-location);
                if((leaf>.5||cluster.z>=55.)&&dot(n,V)<0.)n=-n;
                if(cluster.z==56.||cluster.z==57.)grainScale=1.+.024*patina.r+.017*fleck;
                float ageAA=fwidth(age);
                float rough=clamp(.77-.31*leaf+.14*fleck+.21*ageAA,.37,.96);
                if(fur||plume)rough=fur?.81:.61;
                if(cluster.z==15.)rough=.176;
                if(cluster.z>=20.)rough=cluster.z==24.?.49:.78;
                if(cluster.z==26.)rough=.91;
                if(metal)rough=clamp(.26+.23*pore.x+.21*patina.g,.19,.56);
                if(cluster.z==29.)rough=.63;
                if(cluster.z==56.)rough=.24;
                if(cluster.z==57.)rough=.14;
                vec3 base=paintLight(pigment*grainScale);
                if(cluster.z==54.||cluster.z==53.){
                    vec2 st=cluster.z==54.?cluster.xy:vec2(cluster.y,cluster.x);
                    // Sample the gold hem along the left edge of the approved cloak.
                    vec2 stitch=vec2(.242,.47)+vec2(.075,.049)*st.x+vec2(-.008,.083)*st.y;
                    vec4 velvet=texture(specimenMaps,vec3(stitch,7.));
                    base=mix(base,paintLight(velvet.rgb*1.23),.24*velvet.a);
                    float band=min(st.y,1.-st.y);
                    vec2 weave=vec2(23.,17.)*st;
                    float filigree=abs(band-.044-.014*sin(weave.x*6.283));
                    float braid=1.-smoothstep(.002,.006+.52*fwidth(band),min(filigree,abs(band-.017)));
                    vec2 knot=abs(fract(weave)-.5);
                    float star=1.-smoothstep(.085,.17,knot.x+knot.y);
                    float thread=max(braid,.77*star)*(1.-smoothstep(.01,.05,fwidth(band)));
                    base=mix(base,vec3(.93,.51,.137),thread);
                    rough=.68;
                }else if(cluster.z==49.){
                    vec4 emblem=texture(specimenMaps,vec3(cluster.xy,4.));
                    base=mix(base,paintLight(emblem.rgb*1.16),emblem.a);
                    rough=.37+.13*pore.x;
                }else if(cluster.z==41.){
                    vec4 fabric=texture(specimenMaps,vec3(cluster.xy,3.));
                    base=mix(base,paintLight(fabric.rgb*abs(dyeTint)*(1.09+.12*fleck)),.87*fabric.a);
                }else if(cluster.z==45.){
                    vec4 skin=texture(specimenMaps,vec3(cluster.xy,0.));
                    float front=smoothstep(.021,.071,coord.x)*(1.-smoothstep(.069,.084,abs(coord.z)));
                    base=mix(base,paintLight(skin.rgb*1.10),skin.a*front);
                    rough=.51+.12*fleck;
                }else if(cluster.x< -1.5&&fur){
                    base=woodlandCoat(base,coord,cluster.x,cluster.z);
                }else if(cluster.x<0.&&cluster.z>=2.&&cluster.z<=14.){
                    vec4 coat=texture(specimenMaps,vec3(-cluster.x,fract(cluster.y),1.+floor(cluster.y)));
                    base=mix(base,paintLight(coat.rgb*(1.12+.071*fleck)),.91*coat.a);
                }
                float wax=0.,open=.71+.29*skyVisibility;
                if(hasSurfaces()&&(fur||plume||cluster.z==24.||cluster.z==26.)){
                    bool timber=cluster.z==24.,cloth=cluster.z==26.;
                    float reach=timber?38.:cloth?13.:9.;
                    float resolve=1.-smoothstep(.36*reach,reach,length(cameraPosition-location));
                    if(resolve>0.){
                        float layer=timber?1.:cloth?15.:plume?6.:specimen<0.?-specimen:4.;
                        bool feather=layer==6.,fleece=layer==5.;
                        vec2 weave=timber?uv*.91:cloth?uv*8.:
                            vec2(coord.x,-coord.y+.28*abs(coord.z))*(feather?10.:fleece?4.7:5.6);
                        if(layer==4.){
                            // Direct the coat along the flank. Leg hair falls vertically.
                            bool shin=cluster.z==11.||cluster.z==12.;
                            vec2 flank=vec2(coord.y+.28*abs(coord.z),-coord.x);
                            if(!shin)weave=mat2(.92,.39,-.39,.92)*flank*vec2(4.4,2.1);
                        }
                        if(plume)weave=vec2(abs(coord.z),-coord.x)*9.;
                        vec3 sw=surfaceAt(weave+.035*patina.xy,layer);
                        float ridge=grainHeight(sw)-(timber?.346:cloth?.69:fleece?.72:feather?.379:.351);
                        base*=max(.44,1.+resolve*ridge*(timber?1.34:feather?.84:1.24));
                        rough=clamp(rough-resolve*ridge*.39,.27,.92);
                        n=microNormal(location,n,resolve*ridge*(timber?.007:fleece?.003:feather?.0013:.00048));
                    }
                }
                if(cluster.z==39.){
                    vec3 chip=stoneSample(coord*1.58,normalize(modelNormal),vec2(0.,1.));
                    if(hasSurfaces())chip=mix(chip,surfaceAt(uv*.96+.04*patina.xy,11.),
                        .63*(1.-smoothstep(4.,19.,length(cameraPosition-location))));
                    float crack=grainHeight(chip)-.55;
                    base*=max(.25,1.+1.6*crack*samplesReady+.29*patina.r);
                    n=microNormal(location,n,.004*crack+.005*pore.b);
                    rough=.84;
                }
                if(cluster.z==33.||cluster.z==35.){
                    vec3 bark=solidAt(coord*vec3(3.2,.39,3.2)+.18*patina.rgb).rgb;
                    float line=solidAt(coord*vec3(12.,.9,12.)+.22*bark).r;
                    float split=smoothstep(.04,.31,bark.r+.43*line);
                    base*=1.17-.67*split+.42*line;
                    n=microNormal(location,n,.008*bark.x+.003*line-.004*split);
                    if(cluster.z==33.){
                        vec2 barkUV=vec2(uv.x*1.68,uv.y*.97)+patina.xy*.048;
                        vec3 wood=groveTexture(barkUV,pigment.r>.32?14.:16.);
                        if(hasSurfaces())wood=mix(wood,surfaceAt(barkUV*1.41,13.),
                            (.26+.35*smoothstep(-.19,.15,patina.r))*(1.-smoothstep(4.,28.,length(cameraPosition-location))));
                        float height=grainHeight(wood);
                        float moss=smoothstep(.03,.34,patina.y+.41*pore.z)*(1.-smoothstep(.0,1.3,coord.y));
                        base=mix(base,paintLight(wood)*(.52+.28*skyVisibility),.84);
                        base=mix(base,paintLight(groveTexture(barkUV,15.)),moss*.71);
                        n=microNormal(location,n,.008*height);
                    }
                    rough=.84-.09*line;
                    if(cluster.z==35.)rough=.49;
                }else if(cluster.z==34.){
                    float frost=smoothstep(-.2,.23,patina.g+.76*pore.x);
                    rough=.19+.63*frost;
                    base*=mix(vec3(.29,.64,.84),vec3(1.),frost);
                    n=normalize(n+pore*.17);
                }else if(cluster.z==36.||cluster.z==37.){
                    rough=(cluster.z==37.?.23:.41)+.23*pore.y;
                    base*=1.+pore.y*.45+.32*fleck;
                    n=normalize(n+.095*pore);
                }
                if(vineLeaf){
                    vec2 st=cluster.xy;
                    float a=atan(st.x,st.y+.00001),r=length(st);
                    float sector=fract(a*(5.97/6.283185)+.5)-.5;
                    float width=length(fwidth(st));
                    float mainRib=1.-smoothstep(.004,.016+width,abs(sector)*r);
                    float wave=fract(10.*r-2.37*abs(sector)*r+.17*pore.x);
                    float rib=1.-smoothstep(.013,.083+width*6.,abs(wave-.5));
                    vec3 tissue=solidAt(coord*13.+pore*.14).rgb;
                    float vein=(mainRib*.54+rib*.096)*(1.-smoothstep(.008,.066,width));
                    float edge=smoothstep(.57,1.04,r);
                    base=paintLight(pigment)*(1.+.69*pore.g+.8*tissue.x+.48*edge);
                    base=mix(base,vec3(.39,.46,.115),vein*.69);
                    n=microNormal(location,normalize(n+.17*tissue),.00046*vein+.00029*tissue.y);
                    rough=.43+.19*tissue.y;
                }
                if(fruit){
                    // Local coordinates keep the bloom of epicuticular wax and
                    // small pigment variations attached to each moving fruit.
                    float scale=grape?1.:.43;
                    vec3 local=coord*scale;
                    vec3 stain=solidAt(29.*local+.24*pore).rgb;
                    vec3 bloom=solidAt(65.*local+stain*.37).rgb;
                    vec3 pits=solidAt(312.*local+bloom*.33).rgb;
                    float close=1.-smoothstep(.00045,.0023,length(fwidth(local)));
                    float maturity=grape?cluster.y:.5;
                    wax=smoothstep(-.17,.145,stain.r+.64*bloom.g+.25*pits.y+.06*(maturity-.5));
                    rough=mix(.19,.62,wax)+.037*pits.b;
                    n=normalize(n+.041*stain+.068*bloom+close*.15*pits);
                    base=paintLight(pigment)*vec3(1.+.77*stain.g,.77+.28*bloom.x,.95+.64*stain.g);
                    base=mix(base,grape?vec3(.108,.077,.124):base*.83+.095,.45*wax);
                    open*=grape?mix(.31,1.,cluster.x):1.;
                }
                float NV=clamp(abs(dot(n,V)),.003,1.),signedL=dot(n,L);
                float NL=max(.0,signedL),back=max(0.,-signedL);
                float day=smoothstep(-.16,.33,dot(up,L));
                float beam=canopyShade(location-vec3(0.,seaLevel,0.))*planetShadow(p);
                vec3 sun=day*beam*mix(vec3(2.18,1.91,1.53),vec3(1.6,.69,.32),dusk());
                float hemi=.5+.5*dot(n,up);
                float travertine=cluster.z>=20.&&cluster.z<30.?1.:0.;
                vec3 groundLight=mix(vec3(.067,.093,.041),vec3(.19,.132,.092),travertine);
                vec3 ambient=vec3(.006,.011,.029)+day*mix(groundLight,vec3(.32,.414,.57),hemi);
                ambient+=vec3(.052,.073,.11)*(1.-smoothstep(.0,.32,abs(dot(up,L))))*(1.-night());
                float bounce=.68+.32*smoothstep(0.,8.,coord.y);
                if(cluster.z==9.||cluster.z==16.)NL=.24+.76*abs(signedL);
                float forward=pow(max(0.,-dot(V,L)),4.);
                float skyAccess=mix(.72,1.,skyVisibility);
                vec3 c=base*(ambient*open*skyAccess+sun*NL)*mix(1.,bounce,leaf);
                if(cityCentre.w>0.)c+=base*marketLight(location-vec3(0.,seaLevel,0.)-cityCentre.xyz,up,n,day);
                if(cluster.z>=40.&&cluster.z<=54.){
                    c+=base*vec3(.092,.121,.159)*(.52+.48*hemi);
                    c+=mix(vec3(.074,.10,.17),vec3(.26,.205,.135),day)*pow(1.-NV,3.);
                }
                if(cluster.z==40.||cluster.z==45.){
                    float wrap=clamp((signedL+.5)/1.5,0.,1.);
                    c+=base*day*vec3(.31,.211,.167)*(.48+.64*back+wrap);
                    c+=sun*vec3(.15,.038,.019)*back*pow(1.-NV,2.);
                }
                if(leaf>.5){
                    vec3 trans=vec3(.96,.85,.39)*(.41+1.6*forward);
                    c+=base*sun*trans*(.17+.86*back);
                }
                if(fruit){
                    float wrap=.15+.36*back+.58*forward;
                    c+=open*sun*base*vec3(1.43,.57,.72)*wrap;
                    c+=day*open*vec3(.03,.028,.052)*wax;
                }
                // Visible normal variance broadens sub-pixel glints.
                vec3 H=normalize(V+L);
                float NH=clamp(dot(n,H),0.,1.);
                float a=rough*rough;
                vec3 dx=dFdx(n),dy=dFdy(n);
                float a2=a*a+min(.16,.16*(dot(dx,dx)+dot(dy,dy)));
                a=sqrt(a2);
                float denom=1.+NH*NH*(a2-1.);
                float D=a2/(3.141593*max(1.e-8,denom*denom));
                float vis=.5/max(.004,NL*sqrt(NV*NV*(1.-a2)+a2)+NV*sqrt(NL*NL*(1.-a2)+a2));
                vec3 f0=metal?min(vec3(.98),1.31*base):vec3(fruit?.042:.032);
                vec3 F=mix(f0,vec3(1.),pow(1.-clamp(dot(V,H),0.,1.),5.));
                vec3 R=reflect(-V,n);
                if(cluster.z==48.){
                    vec3 gold=texture(specimenMaps,vec3(cluster.x,1.-cluster.y,2.)).rgb;
                    c=paintLight(gold)*(.76+.13*patina.r);
                }
                if(dyeTint.x<0.)c=c*vec3(.39,.94,.46)+vec3(.043,.31,.103)*(.83+.17*sin(clockS*3.));
                if(cluster.z==23.)c*=contactLight(location-vec3(0.,seaLevel,0.),length(cameraPosition-location));
                if(cluster.z==52.)c=base*3.1;
                if(cluster.z==58.||cluster.z==61.)c=base*4.6;
                if(cluster.z==59.)c+=base*.52;
                if(cluster.z==47.)c=base*(3.3+.33*sin(31.*clockS));
                if(metal)c*=.04;
                float exposed=(leaf>.5?wetLayer.x:wetLayer.y)*skyVisibility;
                c=mix(c,(ambient+sun*NL)*vec3(.86,.91,.96),wetLayer.w*skyVisibility*smoothstep(.18,.84,dot(n,observer.xyz)));
                float specEnergy=leaf>.5?.34:1.;
                c*=1.-.32*exposed;
                c+=exposed*sun*.62*pow(clamp(dot(R,L),0.,1.),83.);
                c+=specEnergy*open*sun*min(vec3(13.),NL*D*vis*F*2.35);
                // The broad white lobe is a second, extended part of the
                // sky reflection, filtered by each fruit's bloom or wet coat.
                if(fruit){
                    vec3 skyKey=normalize(up-.57*L+vec3(.11,.12,-.33));
                    float cloud=pow(clamp(dot(R,skyKey),0.,1.),mix(36.,6.,wax));
                    c+=day*open*cloud*vec3(.58,.65,.76)*(.55-.38*wax);
                }
                if(rough<.74||dew){
                    vec3 env=incoming(R,up,groundLight,dew?.08:rough,day,location);
                    if(dew){
                        // Shallow beads see the dark skin through the core and
                        // reflect the whole sky at the grazing edge.
                        float fresnel=.02037+.97963*pow(1.-NV,5.);
                        float flash=pow(max(0.,dot(R,L)),1310.);
                        vec3 core=vec3(.064,.021,.039)*(.39+.61*day);
                        c=day*open*vec3(.9,.97,1.)*pow(max(0.,dot(R,normalize(up-.57*L+vec3(.11,.12,-.33)))),109.)
                            +mix(core,env,fresnel)+sun*(flash*6.+.48*back*pow(1.-NV,2.));
                    }else{
                        c+=specEnergy*open*environmentSpec(env,f0,NV,rough);
                        if(cluster.z==56.||cluster.z==57.){
                            float edge=pow(clamp(1.-NV,0.,1.),5.);
                            float coat=cluster.z==57.?.17+.57*edge:.038+.15*edge;
                            c=mix(c,env,open*coat);
                        }
                        if(fruit){
                            float top=smoothstep(.08,.38,dot(R,up));
                            float rim=pow(1.-NV,3.);
                            c+=open*day*top*(.038+.14*rim)*vec3(.82,.88,1.);
                            c+=sun*open*pow(clamp(dot(R,L),0.,1.),183.)*(.46-.31*wax);
                        }
                    }
                }
                if(cluster.z==26.)c+=sun*(base*back*.43+vec3(.113,.094,.078)*pow(1.-NV,4.));
                if(fur||plume)c+=sun*vec3(.109,.087,.064)*pow(1.-NV,3.)*(.44+forward);
                // A collapsed feather normal can produce an invalid highlight
                // inside a single pixel. Keep bad radiance out of HDR mips.
                if(any(isnan(c))||any(isinf(c)))c=base*ambient;
                c=clamp(c,0.,32.);
                float dist=length(location-cameraPosition);
                c=aerialGround(c,up,-V,dist,day);
                gl_FragColor=vec4(c,1.);
            }`});
    const cache=new Map(),normal=new T.Vector3(),east=new T.Vector3(),south=new T.Vector3();
    const transform=new T.Object3D(),basis=new T.Matrix4(),centre=new T.Vector3();
    const last=new T.Vector3(Infinity,0,0),siteCentre=new T.Vector3();
    const figures=castSprites(scene,uniforms,vegetationShadow);
    const stance=new T.Color();
    function stamp(kind,up,right,h,scale,angle,moving=false,gait=null,pitch=0,levels=1,roll=0){
        normal.fromArray(up);east.fromArray(right);south.crossVectors(east,normal).normalize();
        east.crossVectors(normal,south);
        transform.position.copy(normal).multiplyScalar(radius+h);
        transform.position.sub(chart).y+=sea;
        if(airborne)transform.position.copy(normal).multiplyScalar(h-airborne.y+sea);
        transform.quaternion.setFromRotationMatrix(basis.makeBasis(east,normal,south));
        if(kind==='pavers'){
            // Use the slope across the footprint, with 120 mm of paving above
            // grade. A horizontal slab cuts through even gentle desert slopes.
            const sample=(axis,d)=>remoteGround(normal.clone().multiplyScalar(radius)
                .addScaledVector(axis,d).normalize().toArray());
            transform.rotateZ(Math.atan2(sample(east,1.62)-sample(east,-1.62),3.24));
            transform.rotateX(Math.atan2(sample(south,-.94)-sample(south,.94),1.88));
        }
        transform.rotateY(angle);
        if(pitch)transform.rotateZ(pitch);
        if(roll)transform.rotateX(roll);
        transform.scale.set(scale,scale*levels,scale);transform.updateMatrix();
        if((kind==='citizen'||kind==='visitor'||kind==='merlin'||kind==='broom')&&figures.draw(kind,transform,gait)){
            if(kind!=='broom')return true;
            kind='mount';
        }
        let mesh=cache.get(kind);
        if(!mesh){
            const cap=['citizen','visitor','kit-ears'].includes(kind)?48:kind.startsWith('distant-')?2600:kind.startsWith('block-')?128:kind.startsWith('crown-')?3800:({sprigs:380,tuft:7100,rush:6400,straw:6200,thicket:1200,
                scree:2300,frost:2300,pebbles:2200,relic:140,pavers:50,urns:42,obelisk:16,
                'civic-bay':32,fern:360,sorrel:820,rosette:460,sward:1750,oats:1100,pine:1100,broad:500,poplar:120,jungle:720,flowers:720,dry:1024,
                palm:360,vine:16,'vine-mid':80,'vine-far':192,ice:400,cactus:270,fungi:320,wall:64,bird:100,insect:80})[kind]??24;
            mesh=new T.InstancedMesh(model(kind),material,cap);
            if(kind==='citizen'||kind==='visitor'||kind==='merlin'||kind==='broom'||kind.startsWith('kit-')){
                const clothing=new T.InstancedBufferAttribute(new Float32Array(cap),1);
                mesh.geometry.setAttribute('costume',clothing.setUsage(T.DynamicDrawUsage));
            }
            mesh.name=kind;mesh.count=0;mesh.frustumCulled=false;
            mesh.instanceMatrix.setUsage(T.DynamicDrawUsage);
            (moving?animals:kind.startsWith('vine')?rows:staticWorld).add(mesh);cache.set(kind,mesh);
        }
        if(mesh.count===mesh.instanceMatrix.count)return;
        if(gait)mesh.setColorAt(mesh.count,stance.setRGB(gait[0],gait[1],gait[2]));
        mesh.geometry.attributes.costume?.setX(mesh.count,gait?.[3]??5);
        mesh.setMatrixAt(mesh.count++,transform.matrix);
    }
    function finish(parent){
        for(const m of parent.children){
            m.visible=m.count>0;
            if(m.visible)m.instanceMatrix.needsUpdate=true;
            if(m.visible&&m.instanceColor)m.instanceColor.needsUpdate=true;
            if(m.visible&&m.geometry.attributes.costume)m.geometry.attributes.costume.needsUpdate=true;
        }
    }
    // Select detail independently of the ten-metre tree streaming step.
    // Cached root transforms and hysteresis keep rows stable on return.
    const vineyard=[],lastVineEye=new T.Vector3(Infinity,0,0);
    function vines(site,camera){
        rows.visible=site?.kind==='wine';
        if(!rows.visible)return;
        if(!vineyard.length){
            for(let x=-15;x<=16;x+=2)for(let z=-10;z<=24;z+=3){
                const dir=siteOffset(site,x,z),height=remoteGround(dir)-.045;
                const point=new T.Vector3(...dir).multiplyScalar(radius+height+1.);
                point.sub(chart).y+=sea;
                vineyard.push({dir,point,height,tier:0});
            }
        }
        if(lastVineEye.distanceToSquared(camera.position)<.09)return;
        lastVineEye.copy(camera.position);
        for(const m of rows.children)m.count=0;
        for(const item of vineyard){
            const d=item.point.distanceTo(camera.position);
            item.tier=d<(item.tier===2?3.23:2.85)?2:d<(item.tier?10.3:9.6)?1:0;
            stamp(['vine-far','vine-mid','vine'][item.tier],item.dir,site.east,item.height,1,0);
        }
        finish(rows);
    }
    const volumes=imageWorld(scene,uniforms);
    function detail(id,up,right,h,scale,angle){
        normal.fromArray(up);east.fromArray(right);south.crossVectors(east,normal).normalize();
        east.crossVectors(normal,south);
        transform.position.copy(normal).multiplyScalar(radius+h).sub(chart).y+=sea;
        transform.quaternion.setFromRotationMatrix(basis.makeBasis(east,normal,south));
        transform.rotateY(angle);
        volumes.add(id,transform,scale);
    }
    function market(site,x,z){
        const city=urban(site),plan=townPlan(city);
        const timber=city.style==='hall'||city.style==='round';
        const lush=['jungle','dome','step','terrace'].includes(city.style);
        function put(id,u,v,angle,size=1,dy=0){
            if((x-u)**2+(z-v)**2>155**2)return;
            if(id===20)flue(u+2.03*Math.cos(angle),v-2.03*Math.sin(angle),size*10.31,.31);
            detail(id,siteOffset(site,u,v),site.east,11+dy,size,angle);
        }
        function flue(u,v,h,density){
            const axis=siteOffset(site,u,v);
            const p=new T.Vector3(...axis).multiplyScalar(radius+11+h).sub(chart);
            p.y+=sea;
            volumes.smoke.add(p,axis,density);
        }
        if(site.city){
            if(Math.hypot(x-9.76,z-10)<94)flue(9.92,10.85,1.13,.37);
            for(const sign of [-1,1]){
                const face=-sign*Math.PI/2;
                for(let j=0;j<5;j++){
                    const v=j*5.2-5.8;
                    if(j===3)continue;
                    const u=sign*(6.85+.22*Math.sin(v));
                    put(j%2?8:16,u,v,face+.08*Math.sin(v),1);
                    put((j+sign)%3?9:14,u-sign*.79,v+1.87,face,.74);
                    put(5,u-sign*.78,v-1.74,face,.83);
                }
                for(let j=0;j<8;j++){
                    const v=-4+j*5.49;
                    put(j%2?12:11,13.2*sign,v,face+.45,.86);
                    put(lush?4:3,15*sign,v+.72,face+.74,1.31);
                }
                for(let j=0;j<5;j++){
                    const u=sign*(23+1.8*Math.sin(j)),v=23-j*10.4;
                    if(timber)put(20,u,v,face+.08*Math.sin(j),.92+.047*(j%3));
                    else stamp('block-'+city.style+'-'+(j%2+1),siteOffset(site,u,v),site.east,10.95,.58,face,false,null,0,1.61);
                    stamp(lush?'palm':'broad',siteOffset(site,16.9*sign,v+.73),site.east,10.93,.84,j);
                }
            }
        }
        for(const [u,v] of plan.stops){
            put(16,u+9,v-9,-.6);
            put(11,u+14,v-9,.31);
            if(timber)put(20,u-13,v+12,1.84);
        }
        for(const l of plan.lots){
            if((l.x-x)**2+(l.z-z)**2>135**2)continue;
            const face=l.angle+Math.PI,c=Math.cos(face),s=Math.sin(face);
            const front=(id,a,b,size,dy)=>put(id,l.x+(a*c+b*s)*l.size,l.z+(b*c-a*s)*l.size,face,size,dy);
            front(13,0,12.16,.94,0);
            front(12,2.4,13.1,.78,0);
            front(5,-2.36,12.78,1,0);
            if(l.height>1)front(10,0,12.21,1,4.71);
            front(15,4.32,12.19,1,2.05);
            if(l.height>2)front(16,-5,13.9,.95,0);
            if((l.x-x)**2+(l.z-z)**2<72**2){
                const side=Math.sin(l.x*.07+l.z)>.0?1:-1;
                front(lush?4:3,side*6.1,12.79,.93,0);
                front(timber?12:14,-side*4.85,13.04,.89,0);
                if(l.height>1){
                    front(10,side*4.19,12.22,.91,4.71);
                    front(15,-side*3.42,12.29,.87,4.18);
                }
            }
        }
    }
    // Keep the playable portico, counters and fruit meshes. Attach the
    // captured shop details to the actual villa bays behind them.
    function forumFronts(site){
        const put=(id,x,z,angle,size,h=.116)=>detail(id,siteOffset(site,x,z),site.east,11+h,size,angle);
        for(const s of [-1,1]){
            const face=-s*Math.PI/2;
            for(let j=0;j<3;j++){
                const z=8.5+j*10.2,villa=j===(s>0?0:1);
                for(let k=0;k<4;k++){
                    const bay=z+s*(k-1.5)*2.18;
                    if((k+j)%2===0)put(10,s*16.72,bay,face,.80,3.15);
                    else put(15,s*15.22,bay,face,.81,villa?2.16:3.13);
                    if(k===1||k===3)put(5,s*15.57,bay,face,.96);
                    if(!villa&&k===1)put(10,s*16.72,bay,face,.79,5.97);
                }
                put(j===1?12:14,s*13.97,z+s*2.83,face,.84);
                put(j===2?3:5,s*13.99,z-s*2.16,face,1.03);
                if(j!==1)put(9,s*10.5,3.56+6.65*j,face,.66);
            }
            put(5,4.72*s,-2.62,0,1.1,1.58);
            put(3,6.83*s,1.82,0,1.13);
            put(15,s*4.06,-3.04,0,1.22,6.75);
        }
    }
    // Sample a fixed shell in metres. Only two coordinates are iterated.
    // Neighbouring patches share moisture and exposure, not a repeated tile.
    const castHerbs=new T.Scene();
    const herbs=plantView(scene,uniforms,'GROVE',()=>{scene.userData.refreshExhibits=true;},null,castHerbs);
    const stemUp=new T.Vector3(),root=new T.Vector3();
    function sprout(id,dir,h,size,angle,seed,preferred=false){
        stemUp.fromArray(dir);
        root.copy(stemUp).multiplyScalar(radius+h).sub(chart);
        herbs.add(id,root.x,root.y+sea,root.z,size,angle,seed,stemUp,preferred);
    }
    function undergrowth(up,site,clearance){
        if(clearance>85||site?.city)return;
        const step=1.05,extent=56;
        const axis=up.toArray(),face=axis.map(Math.abs).indexOf(Math.max(...axis.map(Math.abs)));
        const A=(face+1)%3,B=(face+2)%3;
        const ca=Math.round(radius*axis[A]/step),cb=Math.round(radius*axis[B]/step);
        const dir=[0,0,0],weights=[0,0,0,0,0],k=site?.kind;
        const reference=Math.abs(up.y)<.8?[0,1,0]:[1,0,0];
        for(let i=ca-extent;i<=ca+extent;i++)for(let j=cb-extent;j<=cb+extent;j++){
            let seed=Math.imul(i,198491317)^Math.imul(j,6542989)^Math.imul(face+3,281117381);
            seed=Math.imul(seed^(seed>>>16),0x7feb352d);seed^=seed>>>15;
            const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
            dir[A]=(i+rand()-.5)*step/radius;dir[B]=(j+rand()-.5)*step/radius;
            dir[face]=Math.sign(axis[face])*Math.sqrt(1-dir[A]**2-dir[B]**2);
            const d2=normal.fromArray(dir).distanceToSquared(up)*radius**2;
            if(d2>53**2||d2>30**2&&rand()<(k==='meadow'?.32:.61))continue;
            const h=terrain(dir,weights);
            if(h<.24)continue;
            let trail=false;
            if(site){
                const [x,z]=localXZ(site,dir),a=Math.abs(x);
                if(site.name==='nordpolen'&&Math.hypot(x,z-27)<13)continue;
                if(k==='forest'&&Math.hypot(x-lookout.x,z-lookout.z)<2.05)continue;
                if(k==='roman'&&a<38&&z>-39&&z<35)continue;
                if(onApproach(k,x,z,.88))continue;
                if((k==='oasis'||k==='greek'||k==='desert'||k==='jungle')&&
                    a<16&&z<18&&z>-16)continue;
                if(k==='oats'&&a<15&&z>-12&&z<25)continue;
                if(k==='wine'&&a<17&&z>-12&&z<25&&Math.abs(Math.cos(x*1.571))>.6)continue;
                trail=(k==='forest'||k==='north'||k==='meadow')&&Math.abs(x-.84*Math.sin(z*.26))<1.27;
            }
            const [sand,rain,pine,ice,wet]=weights;
            const patch=.44+.28*Math.sin(i*.32+j*.15)+.24*Math.cos(i*.07-j*.41)+.14*Math.sin(j*.73+i*.69);
            const choice=rand(),size=.64+.73*rand(),angle=rand()*6.283;
            let species='tuft',scale=size*(.81+.53*patch);
            if(ice>.45||sand>.45||h>2100){
                if(choice>(ice>.45?.017+.072*patch:.09+.32*patch))continue;
                species=ice>.45?'frost':sand>.45?'pebbles':'scree';
                if(ice>.45)scale*=.93;
                if(sand>.45&&choice<.064&&patch>.43)species='straw';
            }else if(trail||choice<.052){
                if(choice>.24)continue;
                species='scree';scale*=.46;
            }else if((pine>.45||rain>.48)&&patch>.3&&choice<.24){
                species=choice<.106?'fern':rain>.48?'rosette':'sorrel';
                scale*=species==='rosette'?.83:1.04;
            }else if(choice<.066+.038*patch&&k!=='wine'){
                species='thicket';scale*=.49+.41*patch+.27*rain;
            }else if(k==='steppe'||wet<.26||k==='oats'){
                species='straw';scale*=.93;
            }else if(h<1.7||rain>.48||patch>.84&&pine<.44){
                species='rush';scale*=.86;
            }
            if(k==='wine'&&species!=='scree')scale*=.68;
            if((species==='tuft'||species==='rush')&&k!=='wine'){
                scale*=1.02+.26*patch;
                if(d2<17**2&&patch>.22&&rand()<(k==='meadow'?.87:.53))
                    stamp('sprigs',dir,reference,h-.016,scale,angle+.51);
            }
            if(!trail&&ice<.41&&patch>.17&&species!=='scree'&&species!=='pebbles'&&
                (choice<.21||patch>.74&&choice<.65)){
                const id=sand>.45||k==='steppe'?7:rain>.48?choice<.14?4:0:
                    pine>.45||k==='forest'?choice<.096?6:0:choice<.064?2:patch>.77?3:1;
                // Keep woodland plants tall. Set meadow blossoms below the knee.
                const size=k==='meadow'?.34:id===4?.72:.60;
                detail(id,dir,reference,h-.038,Math.max(.24,scale)*size,angle);
            }
            // The broad ground cover stays in the cheap canopy batches.
            // In its openings put botanically distinct clumps. Key the
            // choice to this surface cell, independent of the walking path.
            if(!trail&&ice<.16&&h<2200&&species!=='scree'&&species!=='pebbles'&&
                fieldNoise(i,j,7)<(.06+.31*Math.max(0,patch))){
                const key=sand>.45?'arid':k==='steppe'||wet<.24?'savanna':
                    rain>.48?'grove':pine>.45?(k==='forest'?'wood':'boreal'):
                    k==='oats'?'field':h<1.7?'damp':k==='meadow'?'meadow':'pasture';
                const id=community(key,fieldNoise(i,j,11));
                const amount=T.MathUtils.clamp(size*(.88+.24*patch),.63,1.51);
                const lift=Math.min(.012,.065*herbarium[id].height);
                sprout(id,dir,h-lift,amount,angle,fieldNoise(i,j,12));
            }
            stamp(species,dir,reference,h-.011,Math.max(.15,scale),angle);
        }
    }
    function plant(up,site,clearance){
        volumes.clear();
        herbs.clear();
        const shoot=uniforms.life?.shoot;
        if(shoot&&shoot.site===site?.name&&herbarium[shoot.id]){
            const dir=siteOffset(site,shoot.x,shoot.z);
            const g=herbarium[shoot.id].group;
            const y=g==='pond'||g==='floating'?.012:g==='water'||g==='bank'||g==='shallows'?
                seaFloor(dir)-.008:remoteGround(dir)-.002;
            sprout(shoot.id,dir,y,1,shoot.yaw,.42,true);
        }
        for(const m of staticWorld.children)m.count=0;
        if(site?.kind==='oasis'&&clearance<80){
            for(let i=0;i<78;i++){
                const angle=fieldNoise(i,102)*2*Math.PI;
                const r=1.1+2.32*fieldNoise(i,103);
                const x=-39+Math.cos(angle)*r/.84,z=26.5+Math.sin(angle)*r;
                if(Math.abs(x+39)<.85&&z>24.4)continue;
                const dir=siteOffset(site,x,z),bottom=seaFloor(dir);
                if(bottom>=0)continue;
                const floating=r<2.69;
                const id=floating?community('pool',fieldNoise(i,104)):community('marsh',fieldNoise(i,105));
                sprout(id,dir,floating?.011:bottom-.008,.75+.33*fieldNoise(i,106),angle,fieldNoise(i,107));
            }
        }
        if(site)for(const r of legends){
            if(r.site!==site.name)continue;
            const dir=siteOffset(site,r.x,r.z);
            stamp('legend-'+r.model,dir,site.east,remoteGround(dir),1,r.angle);
        }
        if(site)architecture(site.kind,(kind,x,z,size=1,angle=0)=>{
            const dir=siteOffset(site,x,z);
            stamp(kind,dir,site.east,remoteGround(dir)-.045,size,angle);
        });
        if(site?.kind==='wine'){
            for(let i=0;i<580;i++){
                const x=14*Math.sin(i*2.479),z=5+14*Math.cos(i*1.735);
                const spot=siteOffset(site,x,z);
                stamp('sward',spot,site.east,remoteGround(spot)-.012,.29+.19*Math.sin(i*5.),i*2.4);
            }
        }
        if(urban(site)){
            const [eyeX,eyeZ]=localXZ(site,up.toArray());
            if(site.kind==='roman'&&clearance<110&&Math.hypot(eyeX,eyeZ)<120)forumFronts(site);
            if(clearance<140)market(site,eyeX,eyeZ);
            cityBlocks(site,eyeX,eyeZ,(kind,u,v,size,yaw,levels)=>{
                const dir=siteOffset(site,u,v);
                stamp(kind,dir,site.east,11-.06,size,yaw,false,null,0,levels);
            });
        }
        if(site?.name==='nordpolen'||site?.name==='agartha'){
            const pole=site.name==='nordpolen',dir=siteOffset(site,0,pole?27:29);
            stamp('portal',dir,site.east,pole?9.8:11.05,pole?1:.21,0);
        }
        if(site?.kind==='desert'){
            const panel=siteOffset(site,-gorgeAxis(-180)+3,-180);
            stamp('starslab',panel,site.east,remoteGround(panel),1,0);
        }
        if(site&&passes.includes(site.kind)){
            const [eyeX,eyeZ]=localXZ(site,up.toArray());
            const ice=site.kind==='ice',dry=site.kind==='desert'||site.kind==='steppe'||site.kind==='oasis';
            const style=ice?'ice':dry?'rust':'granite';
            // The eroded bridge is local to sandstone. In the north ice
            // forms a deeper vault, while forest trails open between stacks.
            const centreZ={desert:-180,ice:-198,jungle:-251,alpine:-408,fjord:-340,
                forest:-353,north:-615,steppe:-530,oasis:-310}[site.kind];
            const centreX=-gorgeAxis(centreZ);
            if(Math.hypot(eyeX-centreX,eyeZ-centreZ)<482){
                const base=siteOffset(site,centreX,centreZ);
                const turn=Math.atan((gorgeAxis(centreZ+4)-gorgeAxis(centreZ-4))/8);
                stamp('vault-'+style,base,site.east,remoteGround(base),ice?1.31:dry?1:.91,turn);
            }
            for(const z of [-180,-358,-722]){
                const x=-gorgeAxis(z);
                if(Math.hypot(eyeX-x,eyeZ-z)>470)continue;
                for(let i=0;i<13;i++){
                    const u=x+(i%2?1:-1)*(20+8*Math.sin(i*12.69)+12*Math.cos(2.4*i)**2);
                    const w=z+87*Math.cos(i*1.99),p=siteOffset(site,u,w);
                    if(Math.abs(u+gorgeAxis(w))<12)continue;
                    stamp('pillar-'+style,p,site.east,remoteGround(p)-1,.57+.88*Math.cos(7.7*i)**2,i*2.7);
                }
            }
        }
        if(site&&['north','forest','meadow'].includes(site.kind)){
            const limb=siteOffset(site,-3.4,15);
            stamp('bough',limb,site.east,remoteGround(limb),1,0);
        }
        undergrowth(up,site,clearance);
        // Scatter on the fixed cube lattice. Climate and placement persist
        // through a flight, a detour across a cube seam or a return visit.
        if(clearance>320){finish(staticWorld);return;}
        const cell=6,span=53;
        const [cx,cy,cz]=centre.toArray().map(c=>Math.round(c/cell));
        // Walk only the two tangent coordinates of the shell. Recover
        // the dominant coordinate from its radius, including cube seams.
        const axis=[cx,cy,cz],main=axis.map(Math.abs).indexOf(Math.max(...axis.map(Math.abs)));
        const A=(main+1)%3,B=(main+2)%3,index=[0,0,0];
        const climate=[0,0,0,0,0];
        for(let a=axis[A]-span;a<=axis[A]+span;a++)for(let b=axis[B]-span;b<=axis[B]+span;b++){
          const r2=(radius/cell)**2-a*a-b*b;
          if(r2<0)continue;
          const root=Math.round(Math.sqrt(r2)*Math.sign(axis[main]));
          for(let offset=-1;offset<=1;offset++){
            index[A]=a;index[B]=b;index[main]=root+offset;
            const [i,j,k]=index;
            if(Math.abs(i*i+j*j+k*k-(radius/cell)**2)>radius/cell*1.28)continue;
            let seed=Math.imul(i,1724759)^Math.imul(j,8762351)^Math.imul(k,17141467);
            const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
            normal.set(i+rand()-.5,j+rand()-.5,k+rand()-.5).normalize();
            const horizontal=normal.distanceToSquared(up)*radius**2;
            if(horizontal>312**2)continue;
            const range=Math.sqrt(horizontal+clearance**2);
            if(range>106&&((seed>>>8)&255)>184+54*Math.cos(.07*i+.12*k+.14*j))continue;
            const dir=normal.toArray(),h=terrain(dir,climate);
            if(h<.44||h>2700)continue;
            const [sand,rain,pine,ice,wetness]=climate;
            const [x,z]=site?localXZ(site,dir):[0,0];
            const kind=site?.kind,near=site&&Math.hypot(x,z)<74;
            if(site?.name==='nordpolen'&&Math.hypot(x,z-27)<13)continue;
            if(urban(site)&&Math.hypot(x,z)<1500)continue;
            if(site&&z< -56&&Math.abs(x+gorgeAxis(z))<12)continue;
            if(site&&Math.abs(x)<(kind==='forest'?4.5:3.3)&&z>6&&z<site.back+7)continue;
            if(kind==='roman'&&Math.abs(x)<53&&Math.abs(z)<43)continue;
            if(site&&['greek','roman','oasis'].includes(kind)&&Math.abs(x)<40&&Math.abs(z)<29)continue;
            if(near&&kind!=='forest'&&kind!=='ice'&&Math.abs(x)<(kind==='roman'?29:18)&&
                z>-19&&z<39&&kind!=='steppe'&&kind!=='meadow')continue;
            // Moist pockets form groves. On cliffs the bed gradient
            // over a metre excludes trees even in the conifer band.
            const across=Math.abs(dir[0])<.9?[1,0,0]:[0,0,1];
            east.fromArray(across);south.crossVectors(east,normal).normalize();
            east.crossVectors(normal,south);
            const probe=axis=>terrain(axis.addScaledVector(normal,radius).normalize().toArray());
            const slope=range>120?0:Math.hypot(probe(east)-h,probe(south)-h);
            if(slope>(pine>.44?2.45:1.3)&&ice<.5){
                if(slope<2.1&&range<109&&rand()<.45)stamp('scree',dir,across,h-.18,3.+rand()*6.,rand()*6.28);
                continue;
            }
            const humidity=.5+.19*Math.sin(i*.48+k*.28)+.21*Math.cos(j*.81-k*.38)+.17*Math.sin(.136*i+.18*j+.26*k);
            const grove=site?.kind==='meadow'&&!near?
                Math.sin(.035*x+.012*z)+.71*Math.sin(.048*z-.027*x)+.43*Math.sin(.092*x+.083*z):0;
            const r=rand()+.13*slope+.41*(.5-humidity)-.39*grove,size=(.63+.66*rand())*(.78+.38*humidity),angle=rand()*6.283;
            let species;
            if(ice>.48)species=r<.067?'ice':r<.129?'frost':null;
            else if(sand>.47)species=r<.071?'cactus':kind==='oasis'&&r<.28?'palm':null;
            else if(near&&kind==='steppe')species=r<.87?'dry':'flowers';
            else if(near&&kind==='meadow')species=r<.84?'flowers':'dry';
            else if(!near&&wetness<.29)species=r<.14?'broad':r<.84?'dry':null;
            else if(!near&&wetness>.66&&h<2.1)species=r<.63?'dry':r<.84?'broad':null;
            else if(pine>.44)species=r<.66?'pine':r<.74?'fungi':r<.84?'flowers':null;
            else if(rain>.48)species=r<.37?'jungle':r<.63?'palm':r<.78?'broad':'flowers';
            else species=r<.28?'broad':r<.318?'poplar':r<.59?'flowers':r<.75?'dry':null;
            const tree=['broad','jungle','palm','poplar','pine'].includes(species);
            const edge=55+rand()*35;
            if(range<29&&ice<.2&&sand<.35&&slope<.68){
                // Understorey positions are tied to the same seed as the trunk.
                for(let l=0;l<12;l++){
                    const u=rand()*6-3,v=rand()*6-3;
                    const d=new T.Vector3(...dir).multiplyScalar(radius);
                    east.fromArray(across);south.crossVectors(east,d).normalize();
                    east.crossVectors(d,south).normalize();
                    const spot=d.addScaledVector(east,u).addScaledVector(south,v).normalize().toArray();
                    const f=terrain(spot);
                    if(f<=.39)continue;
                    const size=.61+.69*rand(),rotation=rand()*6.28;
                    // The scattered child can reach the road even if the
                    // parent is outside. Preserve the seed sequence on skips.
                    if(kind==='forest'){
                        const [u,v]=localXZ(site,spot);
                        if(Math.hypot(u-lookout.x,v-lookout.z)<2.6)continue;
                    }
                    if(pavedSites.has(kind)&&onApproach(kind,...localXZ(site,spot),1.95*size))continue;
                    stamp('sward',spot,across,f-.009,size,rotation);
                    if((pine>.44||rain>.48)&&l===0&&f>.4)
                        stamp('fern',spot,across,f-.018,.92+.43*humidity,angle);
                }
            }
            if(!species||!tree&&range>64)continue;
            if(tree&&range>edge)species='crown-'+species;
            stamp(species,dir,across,h-.04,species==='frost'?size*3.5:size,angle);
          }
        }
        finish(staticWorld);
    }
    const light=new T.Vector3(),focus=new T.Vector3();
    let probeCamera,probeSite;
    scene.userData.castNature=renderer=>{
        if(!group.visible||!staticWorld.visible)return;
        cull(probeCamera);
        probe(renderer,probeCamera,probeSite,light);
        sun.position.copy(focus).addScaledVector(light,149);
        sun.lookAt(focus);sun.updateMatrixWorld();
        uniforms.grovePV.value.multiplyMatrices(sun.projectionMatrix,sun.matrixWorldInverse)
            .multiply(basis.makeTranslation(0,sea,0));
        indirect.projection.multiplyMatrices(sun.projectionMatrix,sun.matrixWorldInverse);
        indirect.energy=1.55*T.MathUtils.smoothstep(light.dot(normal.copy(centre).normalize()),.0,.38);
        scene.userData.incident=indirect;
        castPlants(sun);
        renderer.setRenderTarget(shadow);group.overrideMaterial=shade;
        const clear=renderer.autoClear;
        try{
            renderer.render(group,sun);
            if(herbs.count){
                renderer.autoClear=false;
                renderer.render(castHerbs,sun);
            }
            if(figures.root.visible){
                renderer.autoClear=false;
                figures.castShadows(renderer,sun);
            }
        }finally{
            group.overrideMaterial=null;renderer.autoClear=clear;renderer.setRenderTarget(null);
        }
    };
    let habitat,herd,flockBirds,bugs,previous,lastTick;
    const strides=new Float32Array(24);
    const obstacles=[];
    function mapObstacles(){
        obstacles.length=0;
        for(const mesh of [scene.userData.rockField,...staticWorld.children]){
            if(!mesh?.visible)continue;
            const rock=mesh===scene.userData.rockField;
            if(!rock&&!['pine','jungle','broad','palm','poplar'].includes(mesh.name))continue;
            const a=mesh.instanceMatrix.array;
            for(let k=0;k<mesh.count*16;k+=16){
                const x=a[k+12]+chart.x,y=a[k+13]+chart.y-sea,z=a[k+14]+chart.z;
                const dot=v=>x*v[0]+y*v[1]+z*v[2];
                const u=dot(habitat.east),v=dot(habitat.south);
                if(Math.abs(u)>16||Math.abs(v-9)>12)continue;
                const r=Math.hypot(a[k],a[k+1],a[k+2])*(rock?1.26:.24);
                if(r>.11)obstacles.push(u,v,(r+.42)**2);
            }
        }
    }
    function clearPath(x,z){
        for(let i=0;i<obstacles.length;i+=3){
            if((x-obstacles[i])**2+(z-obstacles[i+1])**2<obstacles[i+2])return false;
        }
        return true;
    }
    function populate(site,up){
        const normal=up.toArray(),u=Math.abs(up.y)<.9?[0,1,0]:[1,0,0];
        const e=new T.Vector3().fromArray(u).cross(up).normalize();
        habitat=site??{east:e.toArray(),up:normal,south:e.cross(up).toArray(),kind:'wild'};
        siteCentre.fromArray(habitat.up).multiplyScalar(radius);
        const kind=habitat.kind;
        mapObstacles();
        const dry=(x,z)=>terrain(siteOffset(habitat,12*x,8*z+9))>.4;
        const ice=kind==='ice',wild=kind==='wild';
        const meadow=kind==='meadow'||kind==='steppe';
        const grazers=ice||meadow||['forest','north','alpine'].includes(kind)||wild&&dry(0,0);
        herd=grazers&&dry(0,0)?flock(ice?9:14,ice?0:1,737,{flat:true,speed:.24,spacing:ice?1.66:1.28,habitat:(x,z)=>dry(x,z)&&clearPath(x*12,z*8+9)}):null;
        flockBirds=ice?null:flock(74,2,214,{speed:.35});
        bugs=ice||kind==='desert'?null:flock(48,0,83,{speed:.73});
    }
    const localDrivers=dispatch();
    function wildlife(t,up,clearance){
        const life=uniforms.life;
        const [eyeX,eyeZ]=localXZ(habitat,up.toArray());
        const eyeH=uniforms.observer?.value?.w;
        for(const m of animals.children)m.count=0;
        const kind=habitat.kind,centreHeight=remoteGround(habitat.up);
        const dt=life?.frozen?0:Math.max(0,Math.min(.2,t-(lastTick??t)));lastTick=t;
        function footprint(dir,h,scale){
            if(uniforms.herdCount.value>=uniforms.herdFootprint.value.length/4)return;
            const k=4*uniforms.herdCount.value++,out=uniforms.herdFootprint.value;
            for(let c=0;c<3;c++)out[k+c]=dir[c]*(radius+h)-chart.getComponent(c);
            out[k+3]=1/scale;
        }
        function animate(group,prey,hunter,x,z,width,depth,alt,spread,size){
            if(!group)return;
            const track=group===herd?0:group===bugs?3:1;
            const y=eyeH-centreHeight-alt-(alt?(kind==='desert'?23:kind==='jungle'||kind==='oasis'?18:0):0);
            let player=null;
            if(clearance<(alt?45:4)&&Math.abs(eyeX-x)<width+6&&Math.abs(eyeZ-z)<depth+6){
                const range=alt?(group===bugs?1.5:4):5.5;
                player={x:eyeX-x,y:alt?y:clearance-1,z:eyeZ-z,w:width,d:depth,h:spread,range};
                if(!alt)player.visible=(dx,dz,d)=>{
                    for(let k=.4;k<d-.45;k+=.44)
                        if(!clearPath(eyeX+dx*k/d,eyeZ+dz*k/d))return false;
                    return true;
                };
            }
            group.advance(t,life,track,player);
            life?.samples?.observe(track,t,width*group.pos[0],spread*group.pos[1],depth*group.pos[2],habitat);
            const {pos,vel}=group;
            for(let j=0;j<pos.length;j+=3){
                let dir=siteOffset(habitat,x+width*pos[j],z+depth*pos[j+2]);
                const hunting=j>=group.panic.length*3;
                const angle=Math.atan2(-depth*vel[j+2],width*vel[j]);
                const ground=terrain(dir);
                if(!alt&&ground<.28)continue;
                const ceiling=kind==='desert'?23:kind==='jungle'||kind==='oasis'?18:0;
                let h=alt?Math.max(ground+.28,centreHeight+alt+ceiling+spread*pos[j+1]):ground;
                let name=hunting?hunter:prey;
                if(!alt&&!hunting){
                    if(kind==='meadow')name=['cow','sheep','pig'][j/3%3];
                    else if(kind==='north')name='reindeer';
                    else if(kind==='alpine')name='goat';
                    else if(kind==='forest'&&j%12===3)name='boar';
                    else if(prey==='deer'&&j%9!==0)name='doe';
                }
                // Independent landings alternate with flocking. Sample a real
                // support point on the bough, the portico or the ground.
                if(group===flockBirds&&(j<36||hunting)){
                    const roof=habitat.city&&habitat.name!=='nördlingen'&&(hunting||j===0);
                    const branch=!habitat.city&&['north','forest','meadow'].includes(kind)&&(j===0||hunting);
                    const u=roof?(hunting?5:-5):branch?(hunting?-2.02:-2.6):2.73*Math.sin(j+1);
                    const v=roof?-12:branch?15:9+.17*j;
                    const spot=siteOffset(habitat,u,v);
                    const target=roof?11-.06+9.1*1.35:branch?remoteGround(siteOffset(habitat,-3.4,15))+2.84:remoteGround(spot);
                    const cycle=(t+2.17*j)%31,nearby=Math.hypot(eyeX-u,eyeZ-v);
                    const landing=T.MathUtils.smoothstep(cycle,0,5)*(1-T.MathUtils.smoothstep(cycle,15,20))*
                        T.MathUtils.smoothstep(nearby,1,2.8);
                    if(target>.21&&(!hunting||roof||branch)&&landing>0){
                        const peck=!roof&&!branch?.69*Math.max(0,Math.sin(t*5+j))**4:0;
                        if(landing>.998){
                            stamp(hunting?'raptor':'perched',spot,habitat.east,target+.012,1,j*.73+.22*Math.sin(t*2+j),true,null,-peck);
                            continue;
                        }
                        dir=siteOffset(habitat,T.MathUtils.lerp(x+width*pos[j],u,landing),
                            T.MathUtils.lerp(z+depth*pos[j+2],v,landing));
                        h=T.MathUtils.lerp(h,target+.16,landing)+.63*Math.sin(landing*Math.PI);
                    }
                }
                const scale=size*(hunting&&alt?2.04:.96+.14*Math.sin(j+1));
                const speed=Math.hypot(width*vel[j],depth*vel[j+2]);
                let gait=null;
                if(!alt){
                    const a=Math.cos(angle),b=-Math.sin(angle),u=x+width*pos[j],v=z+depth*pos[j+2];
                    const grade=(a,b)=>Math.max(-.82,Math.min(.82,
                        (terrain(siteOffset(habitat,u+.36*a,v+.36*b))-terrain(siteOffset(habitat,u-.36*a,v-.36*b)))/.72));
                    strides[j/3]+=dt*Math.min(15.,speed*6.37/scale);
                    gait=[strides[j/3]+j*.71,grade(a,b),grade(-b,a)];
                    footprint(dir,h,scale);
                }
                const pitch=alt?Math.atan2(spread*vel[j+1],.01+speed):0;
                stamp(name,dir,habitat.east,h,scale,angle,true,gait,pitch);
            }
        }
        const ice=kind==='ice';
        const species=ice?(habitat.name==='nordpolen'?'bear':'penguin'):kind==='meadow'?'cow':'deer';
        animate(herd,species,ice?'bear':'wolf',0,9,12,8,0,0,1);
        if(kind==='desert'&&Math.abs(eyeZ+164)<87){
            const p=lanterns(t,life?.encounter);
            for(const sign of [-1,1]){
                const dir=siteOffset(habitat,p.x+.51*sign,p.z+.22*sign);
                const gait=[p.gait+sign,p.walking?1:0,0,9*72+(sign<0?1:4)];
                for(const model of ['citizen','kit-lamp'])
                    stamp(model,dir,habitat.east,remoteGround(dir),.74+sign*.044,p.yaw,true,gait);
            }
        }
        // Solitary animals use short, species-specific patrols with listening
        // pauses. No second flock solver and no change to the herd track.
        if(Math.abs(eyeZ+121)<75){
            const animal={north:'fox',forest:'lynx',desert:'fennec',jungle:'jaguar'}[kind];
            if(animal){
                const cycle={fox:10,lynx:17,fennec:7,jaguar:13}[animal];
                const pace=(t/cycle)%1,move=Math.min(1,pace/(animal==='lynx'?.55:.78));
                const a=2*Math.PI*move,r=animal==='fennec'?.83:1.55;
                let x=5+r*Math.cos(a),z=-121+.54*r*Math.sin(a);
                const actor=life?.player?.actor;
                if(actor?.car){
                    const look=lead(life.policy,0)*.39*(actor.velocity||0);
                    const [ax,az]=localXZ(habitat,life.player.frame[1]);
                    const dx=x-ax-look*Math.sin(actor.yaw),dz=z-az+look*Math.cos(actor.yaw);
                    const distance=Math.max(.1,Math.hypot(dx,dz));
                    const escape=Math.max(0,1-distance/12)*3/distance;
                    x+=dx*escape;z+=dz*escape;
                }
                const dir=siteOffset(habitat,x,z),h=remoteGround(dir);
                const yaw=Math.atan2(-.54*Math.cos(a),-Math.sin(a));
                const step=animal==='fox'?Math.max(0,1-Math.abs(10*pace-5))**2:0;
                if(h>.2){
                    stamp(animal,dir,habitat.east,h+.26*step,1,yaw,true,[move<1?8*a:-1,0,0],.17*step);
                    if(!step)footprint(dir,h,1);
                }
            }
        }
        if(habitat.name==='skog'){
            const {x,z,yaw,gait}=guide(t,life?.encounter),dir=siteOffset(habitat,x,z),h=remoteGround(dir);
            life?.samples?.observe(14,t,x,h,z);
            const a=Math.cos(yaw),b=-Math.sin(yaw);
            const height=(u,v)=>remoteGround(siteOffset(habitat,x+.31*u,z+.31*v));
            const slope=(u,v)=>(height(u,v)-height(-u,-v))/.62;
            stamp('wolf',dir,habitat.east,h,1,yaw,true,[gait,slope(a,b),slope(-b,a)]);
            footprint(dir,h,1);
            // Foot contact is smaller than the canopy shadow texel.
            for(const [u,w] of [[.381,.074],[.381,-.074],[-.299,.128],[-.299,-.128]]){
                const toe=siteOffset(habitat,x+a*u-b*w,z+b*u+a*w);
                footprint(toe,remoteGround(toe),.137);
            }
        }
        if(habitat.city){
            const traffic=[];
            if(clearance<125){
                const plan=townPlan(habitat.city);
                const actor=life?.player?.actor;
                let player=null;
                if(actor?.car){
                    const [x,z]=localXZ(habitat,life.player.frame[1]);
                    const v=actor.velocity||0;
                    player={x,z,vx:v*Math.sin(actor.yaw),vz:-v*Math.cos(actor.yaw)};
                }
                localDrivers(townRoutes(plan),t,eyeX,eyeZ,player,car=>{
                    if(car.dist>140**2)return;
                    traffic.push(car);
                    const {x,z,angle,id,fleet,fade}=car;
                    const dir=siteOffset(habitat,x,z);
                    const type=fleet===2?'lastbil':fleet===1?'tuner':'bil';
                    const model='commuter-'+type+':'+(id%3+1);
                    stamp(model,dir,habitat.east,11.06,fade,angle,true);
                    if(car.dist<26**2)footprint(dir,11.06,1.43);
                },life?.policy);
                if(player)traffic.push(player);
            }
            const visitor=['lyshamn','sändebud'].includes(habitat.name);
            neighbourhood(habitat,eyeX,eyeZ,t,life?.encounter,p=>{
                if(traffic.length&&p.activity!=='samtalar')attend(p,traffic,life?.policy);
                const dir=siteOffset(habitat,p.x,p.z),scale=.946+p.id%4*.026;
                if(life?.player&&p.activity!=='samtalar'&&!p.speed){
                    const [x,z]=localXZ(habitat,life.player.frame[1]);
                    const d=Math.hypot(p.x-x,p.z-z);
                    if(d<3.6&&d>.08){
                        const turn=Math.atan2(p.z-z,x-p.x)-p.yaw;
                        p.yaw+=Math.min(1,(3.6-d)*.75)*Math.atan2(Math.sin(turn),Math.cos(turn));
                        if(p.id===0||p.job===1)p.wave=.36;
                    }
                }
                const h=11.06;
                // A fixed courier per town supplies the existing resident
                // predictor. Never join consecutive samples from different cities.
                if(p.id===5)life?.samples?.observe(13,t,p.x,h,p.z,habitat);
                const draw=kind=>stamp(kind,dir,habitat.east,h,scale,p.yaw,true,[p.gait,p.speed,p.wave,p.outfit+72*p.dye]);
                const dressed=draw(visitor?'visitor':'citizen');
                if(p.kit==='guard'||p.kit==='sentinel'){
                    if(!visitor&&!dressed)draw('kit-helm');
                    draw('kit-shield-'+p.outfit%24);
                    draw('kit-weapon-'+p.outfit%24);
                }else if(p.job===10||p.job===13)draw('kit-craft-'+p.outfit%24);
                else draw('kit-'+p.kit);
                if(habitat.name==='agartha')draw('kit-ears');
                footprint(dir,h,.67);
            });
        }
        if(kind==='roman'&&Math.hypot(eyeX,eyeZ)<145){
            for(let i=0;i<6;i++){
                const p=resident(i,t,life?.encounter);
                const dir=siteOffset(habitat,p.x,p.z);
                const ground=11.116;
                const dressed=stamp('citizen',dir,habitat.east,ground,.96+.022*(i%4),p.yaw,true,
                    [p.gait,p.speed,p.wave??0,(i===1?29:i===3?53:5)+72*i]);
                const dress=item=>stamp('kit-'+item,dir,habitat.east,ground,.96+.022*(i%4),p.yaw,true,[p.gait,p.speed,p.wave??0]);
                if(i===1){if(!dressed)dress('helm');dress('shield-5');dress('weapon-5');}
                else if(i!==0)dress(['','','satchel','staff','craft-5','book'][i]);
                footprint(dir,ground,.66);
                if(!i)life?.samples?.observe(13,t,p.x,ground,p.z,habitat);
            }
        }
        animate(flockBirds,'bird','hawk',0,-8,24,16,14,7,.97);
        animate(bugs,'insect',null,-4,10,3.8,3,1.12,.91,.37);
    }
    const paintFilm=vehicleFilm(scene);
    scene.userData.paintReport=paintFilm.report;
    let lastMotor='';
    function walker(view,camera){
        const a=view.actor;
        uniforms.pilotAttitude.value.set((a.bank||0)*.40,a.trim||0);
        if(a.ride&&a.car){
            const car=a.car,name='motor-'+car.code;
            // Keep at most one generated player mesh, even after thousands of rolls.
            if(lastMotor&&lastMotor!==name){
                const m=cache.get(lastMotor);
                if(m){animals.remove(m);m.geometry.dispose();m.dispose();cache.delete(lastMotor);}
            }
            lastMotor=name;
            const flying=a.ride==='racer',hover=car.kind==='svävare';
            uniforms.drivetrain.value.set(car.axle*.5,car.track,Number(!!a.brake),car.tyreRadius||.337);
            stamp(name,view.frame[1],view.frame[0],view.y-sea-(flying?1.84:eyeM),1,Math.PI/2-a.yaw,
                true,[a.stride||0,a.steer||0,car.tyreRadius?a.trim-a.slope:0],hover?0:a.trim||0,1,hover?0:a.bank*(flying?.43:1));
            if(!airborne)paintFilm.update(car,transform,camera,uniforms,performance.now()*.001);
            if(!hover)return;
        }else if(a.ride==='racer')stamp('racer',view.frame[1],view.frame[0],view.y-sea-1.84,1,Math.PI/2-a.yaw,true,[0,a.bank,0]);
        const worn=kind=>stamp(kind,view.frame[1],view.frame[0],view.y-sea-eyeM,1,Math.PI/2-a.yaw,true,
            [a.stride,a.speed,a.ride==='racer'?-4:a.ride==='boat'?-3:view.space?-6:a.flight?-1:a.jumps?-.76:0,(a.outfit??5)+72*(a.tint??0)]);
        if(a.merlin){
            stamp(a.flight?'broom':'merlin',view.frame[1],view.frame[0],view.y-sea-eyeM,1,Math.PI/2-a.yaw,true,
                [a.stride,a.speed,a.ride==='racer'?-4:a.ride==='boat'?-3:a.flight?-5:a.jumps?-.76:0,8*72+2]);
        }else worn('citizen');
        if(!a.ride&&!a.merlin){
            const home=(a.outfit??5)%24;
            if(a.shield)worn('kit-shield-'+home);
            if(a.tool===7||a.tool===8)worn((a.tool===7?'kit-weapon-':'kit-craft-')+home);
            else if(a.tool)worn('kit-'+['','hammer','pick','staff','lamp','scroll','book'][a.tool]);
            if(a.outfit%24===21)worn('kit-ears');
        }
    }
    const canopy=scene.userData.canopy={sun:light,shadow:shadow.depthTexture,pv:uniforms.grovePV.value,
        offset:-sea,chart,volume:uniforms.strata,clock:uniforms.clockS,mist:0,haze:0};
    let lastHeight=-1e5,lastShoot=null;
    const lastChart=new T.Vector3();
    const fibres=leafFibres(scene,uniforms);
    const coats=closeCoats(scene,uniforms),showWolves=wolves(scene,uniforms,light);
    sun.layers.enable(2);
    // Each hull and its escort share geometry. Cache the five probe functions
    // per berth, including after a fresh coast bake replaces sampleKeel.
    const flotilla=fleets.flatMap(({id,x,z})=>[0,1,2].map(n=>{
        const offset=n===1?-24:n===2?24:0;
        const frame=planetFrame(x+offset,z-(n?21:0));
        return {id,x:x+offset,z:z-(n?21:0),frame,scale:n?.53:1,angle:n===1?-.53:n===2?.41:.13};
    }));
    const islanders=crew.map(q=>({...q,frame:planetFrame(q.x,q.z)}));
    function shipping(x,z,t){
        if(Math.hypot(x,z)<38){
            // The pier is a dry path even while the tide advances.
            const life=uniforms.life;
            const phase=t*.293,dx=3.67*Math.sin(phase),u=-1.52+dx;
            const dir=planetFrame(u,pier.z-.21);
            const person={x:u,z:pier.z-.21,yaw:Math.cos(phase)>0?0:Math.PI,
                speed:Math.abs(Math.cos(phase)),wave:0};
            const actor=life?.player?.actor;
            if(actor){
                const v=actor.velocity||0;
                attend(person,[{x:life.player.x,z:life.player.z,vx:v*Math.sin(actor.yaw),vz:-v*Math.cos(actor.yaw)}],life.policy);
            }
            stamp('citizen',dir[1],dir[0],pier.height,.977,person.yaw,true,
                [dx*5.2,person.speed,person.wave,6+72*2]);
            life?.samples?.observe(13,t,u,pier.height,person.z,'pier');
        }
        for(const b of flotilla){
            if((x-b.x)**2+(z-b.z)**2>82**2)continue;
            if(uniforms.sampleKeel&&b.sample!==uniforms.sampleKeel){
                b.sample=uniforms.sampleKeel;
                b.pose=b.sample(b.x,b.z,-b.angle,7.6*b.scale);
            }
            const m=b.pose?.(t);
            stamp('ship-'+b.id,b.frame[1],b.frame[0],m?.[1]??0,b.scale,b.angle,true,null,
                m?Math.atan(m[0]*Math.cos(b.angle)-m[2]*Math.sin(b.angle)):0,1,
                m?-Math.atan(m[0]*Math.sin(b.angle)+m[2]*Math.cos(b.angle)):0);
        }
        if(Math.hypot(x-45,z-8)>29||!uniforms.shoreHeight)return;
        // A fixed cast order keeps the shared face atlas stable while walking.
        for(const i of [3,1,4,2,0,5]){
            const p=islanders[i],ground=uniforms.shoreHeight(p.x,p.z);
            const draw=(name,outfit=0)=>stamp(name,p.frame[1],p.frame[0],ground,1,-Math.PI/2,true,[0,0,0,outfit]);
            if(i===5)stamp(uniforms.life?.encounter?.opened?'ship-treasure':'ship-chest',p.frame[1],p.frame[0],ground-.065,1,0,true);
            else{
                draw('citizen',[14+432,3+144,10+72,16+288,53][i]);
                draw('kit-'+['blackbeard','kerchief','kerchief','tricorn','tricorn'][i]);
                draw('kit-'+['lamp','satchel','scroll','weapon-15','book'][i]);
            }
        }
    }
    // Reuse the same instanced player geometry. Above all nearby scenery
    // use an eye-relative origin and an independent projection in metres.
    let airborne=null;
    const lens=new T.PerspectiveCamera();
    function drawPilot(renderer){
        const clear=renderer.autoClear;
        renderer.autoClear=false;
        try{
            renderer.render(animals,lens);
            figures.root.visible=true;renderer.render(figures.root,lens);
        }finally{figures.root.visible=false;renderer.autoClear=clear;}
    }
    return (up,active,t,clearance=0,camera,harbourView=false)=>{
        uniforms.herdCount.value=0;
        if(!active||clearance>=155){
            coats(animals,null);
            showWolves(null,null);
        }
        canopy.mist=canopy.haze=0;
        const player=uniforms.life?.player;
        airborne=player&&!active&&clearance>650?player:null;
        if(!player?.actor?.ride||!player.actor.car||airborne)paintFilm.release();
        scene.userData.drawPilot=airborne?drawPilot:null;
        figures.begin(airborne?lens:camera,!!airborne,!uniforms.life?.frozen);
        if(airborne){
            lens.copy(camera);lens.near=.14;lens.far=64;lens.updateProjectionMatrix();
            if((player.space?.steering||player.space?.tracking)&&!player.space.skimming&&!player.actor.ride){
                // Move only the rider's projection off the sight line. The sky
                // camera, the direction of travel and world positions agree.
                lens.projectionMatrix.elements[8]+=.24;
                lens.projectionMatrix.elements[9]+=.11;
                lens.projectionMatrixInverse.copy(lens.projectionMatrix).invert();
            }
            lens.position.set(0,0,chase(player.actor)).applyQuaternion(lens.quaternion)
                .addScaledVector(normal.fromArray(player.frame[1]),-.48);
        }
        group.visible=active||!!player&&!airborne||harbourView;
        staticWorld.visible=active;
        if(!active){cull(null);fibres(null,null);volumes.update(null);herbs.update(null);}
        uniforms.groveActive.value=active?1:0;
        if(!active){
            if(player||harbourView){
                animals.visible=true;
                for(const m of animals.children)m.count=0;
                if(harbourView)shipping(up.x*radius,up.z*radius,t);
                if(player)walker(player,camera);
                finish(animals);
            }
            return;
        }
        const site=localSite(up.toArray());
        const rebased=!lastChart.equals(chart);
        if(rebased){
            lastChart.copy(chart);
            vineyard.length=0;lastVineEye.set(Infinity,0,0);
        }
        vines(site,camera);
        probeCamera=camera;probeSite=clearance<13?site:null;
        if(uniforms.solarVector)light.copy(uniforms.solarVector.value);
        if(['forest','north','jungle','fjord'].includes(site?.kind)){
            canopy.mist=(1-T.MathUtils.smoothstep(clearance,8,35))*T.MathUtils.smoothstep(light.dot(up),0,.38);
        }
        if(site&&['north','fjord','alpine'].includes(site.kind)){
            const [u,v]=localXZ(site,up.toArray());
            canopy.haze=(1-T.MathUtils.smoothstep(clearance,120,305))*
                (1-T.MathUtils.smoothstep(Math.hypot(u,v),116,220));
        }
        centre.copy(up).multiplyScalar(radius);
        const step=clearance<90?10:29;
        const shoot=uniforms.life?.shoot?.id;
        const changed=rebased||lastShoot!==shoot||centre.distanceToSquared(last)>step**2||site!==previous||Math.abs(lastHeight-clearance)>step;
        if(changed){
            lastHeight=clearance;lastShoot=shoot;
            const east=herbs.uniforms.eastward.value;
            if(site)east.fromArray(site.east);
            else east.set(-.868243142,0,.496138938).cross(up).normalize();
            herbs.uniforms.southward.value.crossVectors(east,up);
            last.copy(centre);plant(up,site,clearance);
            if(!habitat||site!==previous||!site&&siteCentre.distanceToSquared(centre)>56**2)populate(site,up);
            else mapObstacles();
            previous=site;
            focus.copy(centre).addScaledVector(up,remoteGround(up.toArray()));
            focus.sub(chart).y+=sea;
        }
        herbs.update(clearance<98?camera:null);
        volumes.update(clearance<140?camera:null,changed);
        fibres(staticWorld,clearance<4?camera:null,changed);
        animals.visible=clearance<155||!!player;
        if(animals.visible){
            if(clearance<155)wildlife(t,up,clearance);
            else for(const m of animals.children)m.count=0;
            if(player)walker(player,camera);
            finish(animals);
            showWolves(cache.get('wolf'),camera);
            coats(animals,camera);
        }
    };
}
