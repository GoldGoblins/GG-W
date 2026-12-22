// The pilot and the atlas have separate cameras. A scaled frame is drawn
// into the pilot's existing WebGL framebuffer, with the same clock, carrier,
// material sample, survey and ephemeris as the rest of the simulation.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {bodies,ly,observed} from './RelationCloudCosmos.js';
import {chartZoomStep,chartClock,instrumentsFrame,initialScale,levels,timeDial} from './RelationCloudStarChart.js';
import {coastPick,spacePick,sceneAt,lo,hi,spanText,local,global,vmul,vadd,bound,ramp,turn,
    surfaceSample,cameraBasis,chartFrame,vdot,unit,norm} from './RelationCloudChartSpace.js';
import {places,siteOffset,planetFrame} from './RelationCloudPlanet.js';
import {envelope} from './RelationCloudSurface.js';
import {constellations,curveStart,projectStars} from './RelationCloudChartSky.js';
import {cartography,chartCamera} from './RelationCloudChartRelief.js';
import {materialAt,specimen} from './RelationCloudChartSample.js';
import {stringAt} from './RelationCloudMicro.js';
import {hydroRevision} from './RelationCloudHydroAtlas.js';
import {starField,fieldCount} from './RelationCloudCurve.js';
import {herbarium,fieldNoise,plantBlock} from './RelationCloudFlora.js';
import {plantGeometry} from './RelationCloudPlantView.js';
import {sand} from './RelationCloudGeology.js';
import {sandSample} from './RelationCloudSediment.js';

export function worldGoal(cmd,x,goal,body){
    if(cmd==='scale')return lo+bound(x)*(hi-lo);
    if(cmd==='zoom')return bound(goal-bound(x,-5,5)*.165,lo,hi);
    if(cmd==='metres'||cmd==='focus')return bound(x,lo,hi);
    if(cmd==='level'&&levels[x])return Math.log10(x===3?body.radius*2.9:levels[x][1]);
    return null;
}
export function sampleKind(mat,w){
    if(mat.type==='quartz'&&/\bsand\b/i.test(mat.source)&&w>=.00039&&w<=.036)return 'sand';
    if(mat.type==='leaf'&&w<.089)return 'leaf';
    return '';
}
export function shootFocus(v,coast){
    const shoot=v.shoot,form=herbarium[shoot?.id];
    if(!form||v.space)return null;
    const site=places.find(t=>t.name===shoot.site);
    const up=shoot.site==='lagun'?planetFrame(shoot.x,shoot.z)[1]:
        site&&siteOffset(site,shoot.x,shoot.z);
    if(!up||norm(vadd(v.frame[1],up,-1))*bodies[0].radius>shoot.distance*2+.15)return null;
    const sc=sceneAt(v,coast),h=surfaceSample(sc)(up,.01);
    // The local herbarium also contains sponges, algae and dry stems.
    // A living leaf cross-section would misidentify those examples.
    const leaf=form.group!=='dried'&&(form.group!=='lagoon'||form.id==='turtleGrass');
    return {body:bodies[0],up,h,shoot,extract:{kind:leaf?'leaf':'unknown',source:form.label+' · formexempel'}};
}
function batch(geometry,count){
    const material=new T.MeshStandardMaterial({roughness:.72});
    const mesh=new T.InstancedMesh(geometry,material,count);
    mesh.frustumCulled=false;mesh.instanceMatrix.setUsage(T.DynamicDrawUsage);
    mesh.count=0;
    return mesh;
}
function particles(n){
    const geo=new T.BufferGeometry();
    for(const name of ['position','color'])
        geo.setAttribute(name,new T.BufferAttribute(new Float32Array(3*n),3).setUsage(T.DynamicDrawUsage));
    const cloud=new T.Points(geo,new T.PointsMaterial({vertexColors:true,size:2.1,sizeAttenuation:false,
        transparent:true,opacity:.91,blending:T.AdditiveBlending,depthWrite:false}));
    cloud.frustumCulled=false;
    return cloud;
}
function models(refresh){
    const scene=new T.Scene(),camera=new T.PerspectiveCamera(45,1,.01,64);
    const sun=new T.DirectionalLight(0xffefd2,2.4);
    sun.position.set(-3,6,4);
    const grain=batch(new T.IcosahedronGeometry(1,1),1681),atoms=batch(new T.SphereGeometry(1,20,14),14000);
    const mineral=grain.geometry.attributes.position;
    for(let i=0;i<mineral.count;i++){
        const x=mineral.getX(i),y=mineral.getY(i),z=mineral.getZ(i);
        const k=.95+.05*Math.sin(13*x-7*y+8*z);
        mineral.setXYZ(i,x*k,.94*y*k,z*(.88+.09*x));
    }
    grain.geometry.computeVertexNormals();
    const substrate=new T.Mesh(new T.PlaneGeometry(1,1),
        new T.MeshStandardMaterial({color:0x9b7043,roughness:1,side:T.DoubleSide}));
    substrate.rotation.x=-Math.PI/2;
    const cloud=particles(9000),matrix=new T.Object3D(),ink=new T.Color();
    const regular=cloud.material;
    // One static point sprite per exact pair. Its halo has no spatial
    // displacement and the hit test uses the same projected centre.
    const starlight=new T.ShaderMaterial({
        transparent:true,blending:T.AdditiveBlending,depthWrite:false,vertexColors:true,
        uniforms:{diameter:{value:1}},
        vertexShader:`
            uniform float diameter;
            varying vec3 tint;
            void main(){
                tint=color;
                gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
                gl_PointSize=diameter*(.68+.72*max(color.r,color.b));
            }`,
        fragmentShader:`
            varying vec3 tint;
            void main(){
                vec2 p=gl_PointCoord*2.-1.;
                float d=dot(p,p);
                float core=1.6*exp(-d*31.);
                float halo=.23*exp(-d*4.8);
                gl_FragColor=vec4(tint*(core+halo),1.);
            }`
    });
    const ray=new T.Raycaster(),uv=new T.Vector2(),plane=new T.Plane(new T.Vector3(0,1,0),0);
    const ring=new T.Mesh(new T.BufferGeometry(),new T.MeshStandardMaterial({
        color:0x55ddd9,emissive:0x126164,metalness:.18,roughness:.25,transparent:true}));
    scene.add(sun,new T.HemisphereLight(0xe4fdff,0x44332a,1.52),atoms,grain,substrate,cloud,ring);
    let field=0n,curve=starField(field),manual=null;
    let bed,site,plant,loading,failed,chosenPoint,used=0;
    function setField(n,point=null){
        if(typeof n!=='bigint'||n<0n||n>fieldCount)return;
        if(n!==field||point!==manual){
            field=n;manual=point;curve=starField(field);
            if(point)curve.select(point.x,point.y);
        }
        chosenPoint=point?0:null;
    }
    function put(mesh,p,r,colour,angle=0){
        if(mesh.count>=mesh.instanceMatrix.count)return;
        matrix.position.fromArray(p);matrix.scale.setScalar(r);
        matrix.rotation.set(angle*.53,angle,angle*.28);
        matrix.updateMatrix();
        mesh.setMatrixAt(mesh.count,matrix.matrix);
        mesh.setColorAt(mesh.count++,ink.set(colour));
    }
    function particle(p,c,gain=1){
        if(used>=cloud.geometry.attributes.position.count)return;
        cloud.geometry.attributes.position.setXYZ(used,...p);
        ink.set(c).multiplyScalar(gain);
        cloud.geometry.attributes.color.setXYZ(used++,ink.r,ink.g,ink.b);
    }
    function begin(f){
        atoms.count=grain.count=used=0;ring.visible=substrate.visible=false;
        cloud.material=regular;
        if(plant)plant.visible=false;
        chartCamera(f,camera);
        f.particle=particle;
        f.sphere=(p,r,c)=>put(atoms,p,r,c);
        f.loop=(t,a)=>{
            const path=[];
            for(let i=0;i<128;i++)path.push(new T.Vector3(...vmul(stringAt(turn*i/128,t).p,.61)));
            ring.geometry.dispose();
            ring.geometry=new T.TubeGeometry(new T.CatmullRomCurve3(path,true),144,.004,8,true);
            ring.visible=true;ring.material.opacity=a;
        };
    }
    function draw(renderer){
        for(const m of [grain,atoms]){
            m.visible=!!m.count;
            if(m.count)m.instanceMatrix.needsUpdate=m.instanceColor.needsUpdate=true;
        }
        cloud.visible=used>0;
        if(used){
            cloud.geometry.setDrawRange(0,used);
            for(const a of Object.values(cloud.geometry.attributes))a.needsUpdate=true;
        }
        if(used||grain.count||atoms.count||ring.visible||plant?.visible)renderer.render(scene,camera);
    }
    function grains(f,dt){
        const {sc,w}=f;
        const key=[sc.body.index,...sc.up.map(v=>Math.round(v*sc.body.radius*1000))].join('/');
        if(key!==site){
            site=key;
            bed=sandSample(sand,fieldNoise,Math.round((sc.up[0]+sc.up[2])*sc.body.radius*1000));
        }
        // Slow the short free fall for inspection. Centre the top layer.
        bed.advance(dt*.12);
        substrate.visible=true;substrate.scale.setScalar(41*bed.step/w);
        for(const p of bed.grains){
            const colour=p.held?0xffb52b:p.tint<.08?0x64493c:p.tint<.37?0xbe8858:p.tint<.8?0xe5bd8c:0xffe6c6;
            put(grain,[p.x/w,p.y/w,p.z/w],p.r/w,colour,p.yaw);
        }
        f.info='Sand · 3D-modell';
        f.note=bed.held?(bed.held===1?'1 korn lyft':bed.held+' korn lyfta')+
            ' · klicka för att släppa':'Klicka för ett korn · högerklicka för en skopa';
        if(bed.moving)refresh();
    }
    function pick(f,x,y,many){
        if(grain.count){
            ray.setFromCamera(uv.set(2*x-1,1-2*y),camera);
            if(bed.held){
                const p=ray.ray.intersectPlane(plane,new T.Vector3());
                if(p)bed.drop(p.x*f.w,p.z*f.w);
            }else{
                const hit=ray.intersectObject(grain,false)[0];
                if(hit)bed.lift(hit.instanceId,many);
                else if(many){
                    // A scoop can straddle the gap left by an earlier lift.
                    const p=ray.ray.intersectPlane(plane,new T.Vector3());
                    let best=2*bed.step,id;
                    if(p)for(const [i,g] of bed.grains.entries()){
                        const d=Math.hypot(g.x-p.x*f.w,g.z-p.z*f.w);
                        if(!g.falling&&d<best){best=d;id=i;}
                    }
                    if(id!=null)bed.lift(id,true);
                }
            }
            return true;
        }
        if(f.grid){
            // Hit test the same integer cells that were painted, not the
            // nearest star on the ring. Empty space clears the selection.
            const {left,top,step,columns,count}=f.grid;
            const col=Math.floor((x*f.W-left)/step),row=Math.floor((y*f.H-top)/step);
            const index=row*columns+col;
            chosenPoint=col>=0&&col<columns&&row>=0&&index<count?index:null;
            return true;
        }
        if(f.curve){
            let limit=9;
            chosenPoint=null;
            for(const [i,p] of f.curve.entries()){
                const d=Math.hypot(p[0]-x*f.W,p[1]-y*f.H);
                if(d<limit){limit=d;chosenPoint=i;}
            }
            if(chosenPoint!=null)return true;
        }
        return false;
    }
    // A separate inspection layout. Preserve both the exact point objects and
    // their 3D positions, even when two projected centres share a pixel.
    function pointGrid(f){
        const more=curve.extend(384);
        if(more)refresh();
        const count=curve.points.length;
        const width=Math.floor(f.W*.74),height=Math.floor(f.H*.49);
        if(!count||more||width*height<count){
            f.note=more?'Läser in fältet…':count?'Förstora bildfönstret för att visa alla rutor.':'Tomt fält';
            return;
        }
        let step=Math.floor(Math.sqrt(width*height/count));
        while(step>1&&Math.floor(width/step)*Math.floor(height/step)<count)step--;
        const columns=Math.min(count,Math.floor(width/step)),rows=Math.ceil(count/columns);
        const left=Math.round(f.W*.54-columns*step/2),top=Math.round(f.H*.365-rows*step/2);
        f.grid={left,top,step,columns,rows,count};
        const ctx=f.front,side=Math.max(1,Math.floor(step*.65)),pad=Math.floor((step-side)/2);
        for(let i=0;i<count;i++){
            const x=left+(i%columns)*step,y=top+Math.floor(i/columns)*step;
            const z=curve.points[i].p[2];
            ctx.fillStyle=z>.033?'#ffd89c':z<-.033?'#bdadf4':'#e0e0df';
            if(i===chosenPoint){
                ctx.fillStyle='#ffaf36';ctx.fillRect(x,y,step,step);
                ctx.fillStyle='#382305';
            }
            if(i!==chosenPoint||side<step)ctx.fillRect(x+pad,y+pad,side,side);
        }
        f.note=count+' punkter · en ruta per punkt · klicka för adress';
    }
    function points(f){
        cloud.material=starlight;
        starlight.uniforms.diameter.value=bound(f.px*.015,5,13);
        f.curve=[];
        if(f.skyMode==='grid')pointGrid(f);
        else projectStars(f,curve,refresh,(p,q,i,c,gain)=>{
            f.curve.push(q);
            particle(p,c,gain);
            if(i===chosenPoint){
                f.glow(f.front,q,18,'#ffb74c',.85);
                f.dot(f.front,q,2.4,'#fff6d0');
                f.line(f.front,[[0,-10],[10,0],[0,10],[-10,0],[0,-10]].map(([x,y])=>[x+q[0],y+q[1]]),'#ffe2a2');
            }
        });
        f.field=String(field);
        // Report loaded records independently of selection, clipping and pixel overlap.
        f.loadedPoints=curve.points.length;
        const label=f.field.length>13?f.field.slice(0,5)+'…'+f.field.slice(-6):f.field;
        f.info=field?'Stjärnfält '+label:'Kurvans stjärnor · y² = x³ + 7';
        if(f.skyMode!=='grid')f.note=curve.points.length+(field?' stjärnor':' provpunkter')+' · klicka för koordinater';
        if(chosenPoint!=null&&curve.points[chosenPoint]){
            const s=curve.points[chosenPoint];
            f.note='Punkt '+(chosenPoint+1)+' · exakta koordinater';
            f.coordinates='x = '+s.x+'\ny = '+s.y;
            f.pointAddress='@kurvpunkt '+s.x+' '+s.y;
        }
    }
    function botanical(f,shoot){
        const form=herbarium[shoot?.id];
        if(!form||f.w<.04||f.w>form.height*18)return;
        if(plant?.name!==form.id){
            if(loading!==form.id&&failed!==form.id){
                loading=form.id;
                // The selected plant in Biosphere and Island has seed .42.
                plantBlock(form,Math.floor(.42*form.variants),2).then(block=>{
                    if(loading!==form.id)return;
                    const g=plantGeometry(block);
                    g.setAttribute('color',g.attributes.pigment);
                    if(plant){scene.remove(plant);plant.geometry.dispose();plant.material.dispose();}
                    plant=new T.Mesh(g,new T.MeshStandardMaterial({vertexColors:true,side:T.DoubleSide}));
                    plant.name=form.id;scene.add(plant);loading=null;refresh();
                }).catch(()=>{if(loading===form.id){failed=form.id;loading=null;refresh();}});
            }
            if(failed===form.id)f.note='Växtgeometrin kunde inte läsas';
            return;
        }
        plant.visible=true;plant.rotation.y=shoot.yaw;
        plant.scale.setScalar(1/f.w);plant.position.set(0,-form.height*.5/f.w,0);
        f.info=form.label+' · växtmodell';
    }
    return {begin,draw,points,grains,botanical,pick,
        setField,stepField(direction){setField(field+(direction>0?1n:-1n));},
        starState(){return {field,manual,chosenPoint};},
        restoreStars(saved){
            setField(saved.field,saved.manual);
            chosenPoint=saved.chosenPoint;
        },
        get liftWidth(){return grain.count&&bed.held?(bed.held>1?.01:.003):0;},
        reset(){setField(0n);site=null;}};
}

// Composite the atlas' projected catalogue positions and reference plots
// after the solid geometry. No DOM canvas or second WebGL context is used.
function tracers(){
    const canvas=new OffscreenCanvas(1,1),ctx=canvas.getContext('2d');
    const map=new T.CanvasTexture(canvas);
    map.colorSpace=T.SRGBColorSpace;map.generateMipmaps=false;map.minFilter=T.LinearFilter;
    const quad=new T.Mesh(new T.PlaneGeometry(2,2),new T.MeshBasicMaterial({
        map,transparent:true,depthTest:false,depthWrite:false}));
    const camera=new T.OrthographicCamera(-1,1,1,-1,0,2);
    camera.position.z=1;
    return {
        start(w,h){
            if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
            ctx.clearRect(0,0,w,h);return ctx;
        },
        draw(renderer){map.needsUpdate=true;renderer.render(quad,camera);}
    };
}
// Orbit a real surface hit in the game's spherical coordinate system. The
// pilot and any vehicle keep their original pose and simulation clock.
export function scaleCamera(pose,coast,focus,width,home,turnX,turnY,explicit=false){
    const radius=bodies[0].radius,sea=coast[17],up=pose.frame[1];
    const origin=vmul(up,radius+pose.y-sea);
    const back=global(pose.frame,cameraBasis(-pose.yaw,-pose.pitch)[2]);
    const hit=focus?.up&&vmul(focus.up,radius+(focus.h??0));
    const range=hit?norm(vadd(origin,hit,-1)):0;
    const d=range>.01?range:Math.min(home*.5,Math.max(.15,pose.y-sea)/Math.max(.02,-Math.sin(pose.pitch)));
    const pivot=hit??vadd(origin,back,-d);
    const basis=chartFrame(unit(pivot),pose.frame[0]);
    const initial=local(basis,hit&&range>.01?unit(vadd(origin,pivot,-1)):back);
    const lift=explicit?1:ramp(1,7,width/home);
    const elevation=Math.asin(bound(initial[1],-1,1));
    const orbit=.91+.64*ramp(.04,1.8,width/radius);
    const pitch=bound(elevation+(orbit-elevation)*lift+turnY,-1.559,1.559);
    const yaw=Math.atan2(initial[0],initial[2])+turnX;
    const direction=global(basis,cameraBasis(yaw,pitch)[2]);
    const distance=explicit?width*.91:width<=home?d*width/home:
        d+(width-home)*Math.max(.91,d/home);
    const position=vadd(pivot,direction,Math.max(.034,distance));
    const frame=chartFrame(unit(position),basis[0]);
    const [x,y,z]=local(frame,direction);
    return {...pose,frame,x:frame[1][0]*radius,z:frame[1][2]*radius,
        y:norm(position)-radius+sea,pitch:-Math.asin(bound(y,-1,1)),yaw:Math.atan2(-x,z)};
}

export function worldScale(renderer,state,scenery,centreHit,report,pilot){
    let active=false,visit,focus,chosen,frame,stamp=0,dirty=false,previous='',waiting=false;
    let scale,goal,velocity=0,yaw=.59,pitch=.72,view,soil;
    let home,pose=null,explicit=false;
    const refresh=()=>{dirty=true;};
    const atlas=cartography(renderer.domElement,refresh,renderer);
    const sky=constellations(refresh),geometry=models(refresh),layer=tracers();
    // History retains the exact inputs to the deterministic projection.
    // Screen coordinates are lossy. Never infer an original pair from them.
    const past=[],future=[];
    let turning=false,skyMode='both',miningView=0;
    function checkpoint(){return {...geometry.starState(),yaw,pitch,goal,skyMode};}
    function remember(){
        if(past.length===128)past.shift();
        past.push(checkpoint());future.length=0;
    }
    function replay(forward){
        const from=forward?future:past,to=forward?past:future;
        if(!from.length)return;
        to.push(checkpoint());
        const saved=from.pop();
        geometry.restoreStars(saved);
        skyMode=saved.skyMode;
        yaw=saved.yaw;pitch=saved.pitch;scale=goal=saved.goal;
        velocity=0;turning=false;refresh();
    }
    function stop(){
        pose=null;
        active=false;focus=chosen=frame=null;velocity=0;stamp=0;
        past.length=future.length=0;turning=false;
        previous='';report({active:false});
    }
    function enter(){
        const v=state.view;
        if(visit!==v.visitId)geometry.reset();
        visit=v.visitId;
        focus=v.space?spacePick(v,.5,.5):coastPick(v,centreHit());
        if(!focus||focus.extract?.kind==='leaf')focus=shootFocus(v,state.coast)??focus;
        active=true;chosen=null;yaw=.59;pitch=.72;skyMode='both';
        scale=goal=initialScale(sceneAt(v,state.coast,focus));
        home=10**scale;explicit=false;
        stamp=performance.now();velocity=0;
    }
    function input({key,x=0,y=0,mark,chosen:atom,point,field,mining}){
        if(!state.view?.frame||!Number.isFinite(x+y))return;
        const cmd=key.slice(6);
        if(cmd==='reset'){if(active)stop();return;}
        if(!active||visit!==state.view.visitId){
            if(!['scale','zoom','metres','level','focus'].includes(cmd))return;
            if(active)stop();
            enter();
        }
        if(cmd==='endTurn'){turning=false;return;}
        if(cmd==='history'){if(frame?.skyMode)replay(x>0);return;}
        if(cmd==='both'||cmd==='curve'||cmd==='universe'||cmd==='grid'){
            if(frame?.skyMode&&10**goal>curveStart&&cmd!==skyMode){
                remember();skyMode=cmd;turning=false;refresh();
            }
            return;
        }
        if(cmd==='field'&&!frame?.curve)return;
        if(frame?.skyMode==='grid'&&(cmd==='turn'||(!frame.grid&&(cmd==='pick'||cmd==='scoop'))))return;
        const target=worldGoal(cmd,x,goal,frame?.sc.body??sceneAt(state.view,state.coast,focus).body);
        if(cmd==='focus'||(target!=null&&10**target<=curveStart)){
            past.length=future.length=0;
        }else if(frame?.skyMode&&10**goal>curveStart&&
            (cmd==='field'||frame.curve&&(cmd==='pick'||cmd==='scoop')||cmd==='turn'&&!turning||target!=null)){
            remember();
        }
        turning=cmd==='turn';
        if(cmd==='level'&&x===6){
            if(mining){skyMode='curve';miningView++;}
            if((point||field!=null)&&skyMode==='universe')skyMode='both';
            geometry.setField(field??0n,point);
            // Start nearly face-on, leaving the web visible within the ring.
            // Rotation then reveals foreground and background without
            // altering the inertial positions or the traveller's location.
            const normal=local(sceneAt(state.view,state.coast,focus).basis,[0,.15,Math.sqrt(1-.15**2)]);
            yaw=Math.atan2(normal[0],normal[2]);pitch=Math.asin(bound(normal[1],-1,1));
        }
        if(cmd==='field')geometry.stepField(x);
        if(cmd==='focus'){
            const body=mark&&(mark.index<0?observed(-1-mark.index):bodies[mark.index]);
            focus=body?{...mark,body}:null;chosen=atom;explicit=!!body;
        }
        if(target!=null)goal=mining&&cmd==='level'&&x===6?hi:target;
        else if(cmd==='turn'){
            yaw-=x*4.2;pitch=bound(pitch+y*3.1,-1.57,1.57);
        }else if((cmd==='pick'||cmd==='scoop')&&frame){
            if(pose){
                const hit=coastPick(state.view,centreHit(x,y));
                if(hit){focus=hit;explicit=true;chosen=null;refresh();}
                return;
            }
            if(geometry.pick(frame,x,y,cmd==='scoop')){
                if(geometry.liftWidth>frame.w)goal=Math.log10(geometry.liftWidth);
            }else{
                const hit=frame.hits.find(h=>h.item&&Math.hypot(x*frame.W-h.p[0],y*frame.H-h.p[1])<Math.max(7,h.r||0));
                if(hit?.item.atom){chosen=hit.item;goal=-9.85;}
                else{
                    const item=hit?.item??(frame.tile||frame.planet?atlas.pick(frame,x,y):null);
                    if(item?.body){
                        focus=item;chosen=null;
                        if(!item.up)goal=bound(Math.log10(3.2*item.body.radius),lo,hi);
                    }
                }
            }
        }
        refresh();
    }
    function needsFrame(now){
        if(visit!==state.view.visitId){stop();return false;}
        if(pose&&!state.frozen)return true;
        if(dirty||waiting)return true;
        const animated=frame?.w<1e-6&&!state.frozen&&frame.sc.space.physics?.fine==null;
        return (animated||view!==state.view||soil!==state.view.soil?.revision)&&now-stamp>=42;
    }
    function draw(now){
        if(!active)return false;
        view=state.view;soil=view.soil?.revision;
        const dt=bound((now-stamp)/1000,1/240,.2);stamp=now;dirty=false;
        const step=chartZoomStep(scale,velocity,goal,0,dt);
        scale=step.scale;velocity=step.velocity;waiting=!step.rest;
        const w=10**scale;
        let sc=sceneAt(view,state.coast,focus);
        pose=null;
        if(pilot&&!view.space&&sc.body.index===0&&w>=.04&&w<4*sc.body.radius&&!focus?.shoot){
            pose=scaleCamera(pilot(),state.coast,focus,w,home,yaw-.59,pitch-.72,explicit);
            frame={w,sc};
            const info={active:true,scale:(scale-lo)/(hi-lo),range:spanText(w),suggested:timeDial(scale),
                info:focus?.name||sc.body.name,note:'',native:true};
            const msg=JSON.stringify(info);
            if(msg!==previous){report(info);previous=msg;}
            return false;
        }
        if(focus&&!focus.up&&w<2.1*sc.body.radius&&sc.body.type<=5&&sc.body.type!==1&&!envelope(sc.body)){
            // Continue a centred planet zoom on the near surface, along
            // the actual camera axis, instead of diving into its centre.
            const axis=cameraBasis(yaw,pitch);
            const up=global(sc.localAxes,axis[2]);
            const eastHint=global(sc.localAxes,vadd(vmul(axis[0],Math.cos(yaw)),axis[1],-Math.sin(yaw)));
            focus={...focus,up,eastHint,h:surfaceSample(sc)(up,1)};
            sc=sceneAt(view,state.coast,focus);
        }
        sc.scenery=scenery;sc.boat=view.boat;
        const {width:W,height:H}=renderer.domElement;
        const ctx=layer.start(W,H);
        const pan=[0,sc.surface?ramp(.78,2.1,w/sc.body.radius)*sc.dist/w:0,0];
        const f=instrumentsFrame(sc,{full:true,primary:true,W,H,style:1,w,pitch,yaw,pan,back:ctx,front:ctx,
            focus,chosen,revision:hydroRevision(),instant:chartClock(state),scale,zero:0,
            skyMode:w>curveStart?skyMode:undefined});
        const space=renderer.outputColorSpace,auto=renderer.autoClear,
            clear=renderer.getClearColor(new T.Color()),alpha=renderer.getClearAlpha();
        try{
            renderer.outputColorSpace=T.SRGBColorSpace;
            renderer.setRenderTarget(null);
            renderer.setClearColor(0x101010,1);renderer.clear();
            geometry.begin(f);
            const mat=w<.04?materialAt(sc,focus?.extract):null;
            const sandView=mat&&sampleKind(mat,w)==='sand';
            const shoot=focus?.shoot;
            const plantView=shoot&&w>.04&&w<=(herbarium[shoot.id]?.height??0)*18;
            const showSky=f.skyMode!=='curve'&&f.skyMode!=='grid';
            if(showSky&&!sandView&&!plantView&&(w/ly>5e6||w/sc.body.radius<100&&sc.body.type<=5))
                atlas.draw(f);
            renderer.autoClear=false;
            if(sandView)geometry.grains(f,dt);
            else{
                if(showSky&&w>=.0018&&!plantView)sky.draw(f);
                if(w<.0018||f.tile||f.leafView)specimen(f,state);
                if(shoot)geometry.botanical(f,shoot);
                if(f.skyMode&&f.skyMode!=='universe')geometry.points(f);
            }
            geometry.draw(renderer);
            layer.draw(renderer);
            frame=f;
            const reference=f.medium==='unknown'?'Referens · ':'';
            const info={active:true,scale:(scale-lo)/(hi-lo),range:spanText(w),suggested:timeDial(scale),
                info:reference+(f.info||f.material||sc.body.name),note:f.note||f.description||'',
                coordinates:f.coordinates,pointAddress:f.pointAddress,grid:f.grid,
                field:f.field,loadedPoints:f.loadedPoints,skyMode:f.skyMode,orbit:f.orbit,
                miningView:f.orbit?miningView:undefined,
                canUndo:!!past.length,canRedo:!!future.length};
            const msg=JSON.stringify(info);
            if(msg!==previous){report(info);previous=msg;}
            return true;
        }catch(error){
            console.warn('3D-skala',error);stop();
            report({active:false,error:'Kunde inte rita den valda skalan'});
            return false;
        }finally{
            renderer.autoClear=auto;renderer.setClearColor(clear,alpha);
            renderer.outputColorSpace=space;
        }
    }
    return {input,needsFrame,draw,get active(){return active;},get pose(){return pose;}};
}
