import {network,dispatch,roadLift,pedestrians,deckHeight} from './RelationCloudTraffic.js';
import {localTown} from './RelationCloudBuiltAtlas.js';
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {geoFrame,groundRadius} from './RelationCloudCosmos.js';
import {cityWindow} from './RelationCloudBuiltAtlas.js';
import {release,townBatch,townObject,levelAt} from './RelationCloudTownView.js';
import {terrain} from './RelationCloudSurface.js';
import {hydroRevision} from './RelationCloudHydroAtlas.js';
import {districts} from './RelationCloudDistricts.js';
import {buildings,roads} from './RelationCloudStockholm.js';

// The OSM excerpt carries geometry only. All traffic and facade details
// are illustrative. Bake static geometry once in a local metre frame.
export function cityView(refresh){
    const group=new T.Group(),district=new T.Group(),light=new T.DirectionalLight();
    group.add(district,light,new T.AmbientLight(0xffffff,.52));
    const urban=cityFlight(refresh),global=districts(refresh,urban.covered,roadUsers),ambient=group.children[2];
    group.add(global.group,urban.group);
    const segments=[],v=new T.Vector3(),basis=new T.Matrix4(),centre=new T.Vector3();
    const stone=[0xe9c5a0,0xdfd5c6,0xc17e5b,0xb7b2ac,0xe3ac78];
    const car=new T.InstancedMesh(new T.BoxGeometry(1.7,1.34,4.2),new T.MeshLambertMaterial(),40);
    car.frustumCulled=false;
    const transform=new T.Object3D();
    let built=false;
    function build(){
        const positions=[],colours=[],c=new T.Color();
        function face(a,b,d,color){
            c.setHex(color);
            positions.push(...a,...b,...d);
            for(let i=0;i<3;i++)colours.push(c.r,c.g,c.b);
        }
        function quad(a,b,d,e,color){face(a,b,d,color);face(a,d,e,color);}
        for(const [i,[height,path]] of buildings.entries()){
            const h=height||12+3*(i%5);
            const roof=path.map(([x,z])=>[x,h,z]);
            const triangles=T.ShapeUtils.triangulateShape(path.map(p=>new T.Vector2(...p)),[]);
            for(const [a,b,d] of triangles)face(roof[a],roof[d],roof[b],0x746966);
            for(const [j,[x,z]] of path.entries()){
                const k=(j+1)%path.length,[a,b]=path[k];
                quad([x,-4,z],[a,-4,b],roof[k],roof[j],stone[i%stone.length]);
                const count=Math.floor(Math.hypot(a-x,b-z)/3);
                for(let l=0;l<count;l++)for(let y=2;y<h-1;y+=3.2){
                    const corner=(s,lift)=>[x+(a-x)*(l+s)/count,y+lift,z+(b-z)*(l+s)/count];
                    quad(corner(.26,0),corner(.74,0),corner(.74,1.65),corner(.26,1.65),0x445667);
                }
            }
        }
        for(const [kind,path] of roads){
            const walking=['footway','pedestrian','cycleway'].includes(kind);
            const w=walking?1.1:kind==='secondary'?5:3.1;
            for(let i=1;i<path.length;i++){
                const [x,z]=path[i-1],[a,b]=path[i],d=Math.hypot(a-x,b-z);
                if(d<.1)continue;
                const dx=w*(b-z)/d,dz=w*(x-a)/d;
                const y=walking?.42:.46;
                quad([x-dx,y,z-dz],[a-dx,y,b-dz],[a+dx,y,b+dz],[x+dx,y,z+dz],walking?0xa29886:0x414348);
                if(!walking&&d>21)segments.push([x,z,a,b,d,dx,dz]);
            }
        }
        const geom=new T.BufferGeometry();
        geom.setAttribute('position',new T.Float32BufferAttribute(positions,3));
        geom.setAttribute('color',new T.Float32BufferAttribute(colours,3));
        geom.computeVertexNormals();
        const material=new T.MeshLambertMaterial({vertexColors:true,side:T.DoubleSide});
        // Offset coplanar window quads slightly toward the camera.
        material.depthFunc=T.LessEqualDepth;
        const pavement=new T.Mesh(new T.PlaneGeometry(340,385),new T.MeshLambertMaterial({color:0x858782}));
        pavement.rotation.x=-Math.PI/2;pavement.position.y=.32;
        district.add(new T.Mesh(geom,material),pavement,car);
        car.count=Math.min(car.count,segments.length);
        for(let i=0;i<car.count;i++)car.setColorAt(i,c.setHex([0xced3df,0x283444,0xa83c2d,0x82858a][i%4]));
        built=true;
    }
    let revision=0;
    function update(o,space,time,sun,up,axes,altitude,life){
        group.visible=true;
        revision=urban.update(o,space,axes,up,altitude,time,life);
        global.update(o,space,time,axes,up,sun,urban.version,altitude,life);
        light.position.copy(sun);
        light.intensity=Math.max(0,Math.min(1,8*sun.dot(up)))*2.4;
        ambient.intensity=.14+light.intensity*.28;
        const frame=geoFrame(o,space,18.0635,59.3365);
        centre.fromArray(frame[1]).multiplyScalar(groundRadius(o,frame[1],space)).sub(v.fromArray(space.delta));
        district.visible=centre.length()<5400&&!urban.covered(18.0635,59.3365,0);
        if(!district.visible)return;
        if(!built)build();
        district.position.copy(centre);
        district.quaternion.setFromRotationMatrix(basis.makeBasis(...frame.map(x=>new T.Vector3(...x))));
        for(let i=0;i<car.count;i++){
            const [x,z,a,b,d,dx,dz]=segments[i];
            const f=T.MathUtils.euclideanModulo((time*(6+i%4)+i*13)/d,1);
            transform.position.set(x+(a-x)*f+.44*dx,1.15,z+(b-z)*f+.44*dz);
            transform.rotation.y=Math.atan2(a-x,b-z);
            transform.updateMatrix();car.setMatrixAt(i,transform.matrix);
        }
        car.instanceMatrix.needsUpdate=true;
    }
    return {group,update,area:urban.area,get revision(){return revision;}};
}

// A fixed tangent frame keeps the mesh still while the camera and Earth
// rotate. Only the final translation subtracts coordinates at planet scale.
export function cityFlight(refresh){
    const area=cityWindow(refresh),batch=townBatch();
    const group=new T.Group(),basis=new T.Matrix4(),v=new T.Vector3(),camera=new T.Vector3();
    const frame=[new T.Vector3(),new T.Vector3(),new T.Vector3()];
    const traffic=roadUsers(group);
    let generation=0,applied=0,wanted='',origin=null,shown=null,loading=false;
    const project=(lon,lat,o)=>{
        const a=lon*Math.PI/180,b=lat*Math.PI/180,sa=Math.sin(a),ca=Math.cos(a),sb=Math.sin(b),cb=Math.cos(b);
        return {lon,lat,radius:o.radius,east:[sa,0,ca],up:[-cb*ca,sb,cb*sa],south:[-sb*ca,-cb,sb*sa]};
    };
    function build(o,space,g){
        const {lon,lat,up,east,south,w}=g;
        const n=108,samples=new Float32Array((n+1)**2),wet=new Uint8Array(samples.length);
        const level=terrain(o,space,area),info={};
        for(let i=0,k=0;i<=n;i++)for(let j=0;j<=n;j++){
            const x=(j/n-.5)*w/o.radius,z=(i/n-.5)*w/o.radius,c=1-.5*(x*x+z*z);
            samples[k]=level(c*up[0]+x*east[0]+z*south[0],c*up[1]+z*south[1],
                c*up[2]+x*east[2]+z*south[2],info,w/n);
            wet[k++]=info.water?1:0;
        }
        const ticket=++generation;
        loading=true;
        batch.run({tiles:area.tiles,up,radius:o.radius,east:[1,0],w,n,samples,wet,style:3,minSize:w/770}).then(data=>{
            if(ticket!==generation)return;
            const obj=townObject(data);
            release(shown);shown=obj;
            if(shown)group.add(shown);
            g.samples=samples;g.settings=obj?.userData.settings;
            const city=network([...area.tiles].filter(t=>t?.layer===1||t?.layer===2),localTown(up,o.radius),w*.5);
            g.lines=city.lines;g.walks=city.walks;
            origin=g;applied++;loading=false;refresh();
        }).catch(()=>{
            if(ticket===generation){console.warn('Stadsgeometri saknas för vyn');loading=false;}
        });
    }
    const half=1050;
    function update(o,space,axes,up,altitude,time,life){
        v.copy(up).applyMatrix3(axes);
        const lon=Math.round(Math.atan2(v.z,-v.x)*180/Math.PI*200)/200;
        const lat=Math.round(Math.asin(T.MathUtils.clamp(v.y,-1,1))*180/Math.PI*200)/200;
        const w=2*half*(altitude>4100?2:1);
        const rev=area.update(lon,lat,w*.73,o.radius),key=[lon,lat,w,rev,hydroRevision()].join('/');
        if(!loading&&key!==wanted&&!area.pending){
            wanted=key;
            if([...area.tiles].some(Boolean))build(o,space,{...project(lon,lat,o),w});
            else if(shown){release(shown);shown=null;origin=null;applied++;}
        }
        if(shown){
            const triad=geoFrame(o,space,origin.lon,origin.lat);
            for(let i=0;i<3;i++)frame[i].fromArray(triad[i]);
            group.position.copy(frame[1]).multiplyScalar(o.radius).sub(camera.fromArray(space.delta));
            group.quaternion.setFromRotationMatrix(basis.makeBasis(...frame));
            shown.visible=group.position.length()<3*origin.w+Math.abs(altitude);
        }
        traffic(shown?.visible?origin:null,time,-group.position.dot(frame[0]),-group.position.dot(frame[2]),altitude,life);
        return rev;
    }
    function covered(lon,lat,layer){
        if(!shown?.visible||!area.contains(lon,lat,layer))return false;
        const k=radians*origin.radius;
        return Math.abs(((lon-origin.lon+540)%360-180)*Math.cos(lat*radians))*k<origin.w*.497&&
            Math.abs(lat-origin.lat)*k<origin.w*.497;
    }
    return {group,area,covered,update,get version(){return applied;}};
}
const radians=Math.PI/180;

// Lower detail, one draw per family in the moving district. Retain the
// silhouette, glass, running lights, axles and the tuner's spoiler.
function commuter(type){
    const truck=type===2,train=type===3,boat=type===4,plane=type===5;
    const g=new T.BufferGeometry(),points=[],colors=[],tint=new T.Color();
    const length=[4.15,4.41,8.73,17,5.1,14][type];
    const w=truck||train?2.45:1.83;
    function add(shape,x,y,z,c){
        tint.setHex(c);
        const p=shape.attributes.position;
        for(const i of shape.index.array){
            points.push(x+p.getX(i),y+p.getY(i),z+p.getZ(i));
            colors.push(tint.r,tint.g,tint.b);
        }
        shape.dispose();
    }
    const box=(x,y,z,l,h,b,c=0xffffff)=>add(new T.BoxGeometry(l,h,b),x,y,z,c);
    const window=0x203042,rubber=0x0a0c11,light=0xffefca;
    if(boat||plane){
        add(new T.SphereGeometry(1,12,8).scale(length*.56,.76,w*.56),0,.1,0,0xdddddc);
        box(.23,.82,0,2.1,.65,1.3,window);
        if(plane){
            box(0,.1,0,2.14,.28,14);
            box(-5.726,1.13,0,1.747,2.08,.24);
            box(-5.7,.32,0,1.37,.17,5.29);
        }else box(.23,1.19,0,2.25,.134,1.4);
    }else{
        box(0,.569,0,length,.643,w);
        box(0,.827,0,length*.936,.185,w+.014);
        const cab=truck?3.12:-.231,wide=truck?1.86:train?length*.99:2.5;
        box(cab,truck?1.509:train?1.803:1.145,0,wide,truck?1.5:train?2:.475,w-.16,window);
        box(cab,truck?2.36:train?2.866:1.404,0,wide,.12,w-.085);
        if(truck)box(-1.11,1.94,0,6.372,2.51,w,0xd4d8da);
        if(train)for(let k=-8;k<=8;k++)box(k,1.89,0,.129,1.92,w-.115);
        if(type===1)box(-2,1.21,0,.36,.13,w,rubber);
        for(const d of [-1,1]){
            box(.5*length,.592,d*.649,.092,.146,.451,light);
            box(-.5*length,.608,d*.639,.055,.237,.352,0xff1010);
            for(const sign of [-1,1]){
                const rim=new T.CylinderGeometry(.343,.343,.215,10).rotateX(Math.PI/2);
                add(rim,sign*.323*length,.343,d*(w/2-.038),rubber);
            }
        }
    }
    g.setAttribute('position',new T.Float32BufferAttribute(points,3));
    g.setAttribute('color',new T.Float32BufferAttribute(colors,3));g.computeVertexNormals();
    const m=new T.InstancedMesh(g,new T.MeshLambertMaterial({vertexColors:true}),type===5?1:72);
    m.count=0;m.frustumCulled=false;
    return m;
}
export function roadUsers(group){
    const fleet=Array.from({length:6},(_,i)=>commuter(i)),pose=new T.Object3D(),tint=new T.Color();
    group.add(...fleet);
    const palette=[0xfffafa,0x953038,0x617285,0x999596,0xdcd6cb,0x3d5768,0x475553];
    const walk=crowd(group),drive=dispatch();
    return (g,t,x,z,altitude,life)=>{
        walk(null);
        for(const mesh of fleet)mesh.count=0;
        if(g&&altitude<1250){
            const level=g.regional?(x,z,e)=>deckHeight(e,x,z):(x,z)=>levelAt(g.w,108,g.samples,x,z,g.radius);
            let player=null;
            if(g.settings)g.settings.lamp.value.w=0;
            if(altitude<290){
                const a=life?.player?.actor;
                if(a){
                    const heading=new T.Vector3();
                    const f=life.player.frame;
                    heading.fromArray(f[0]).multiplyScalar(Math.sin(a.yaw)).addScaledVector(
                        new T.Vector3().fromArray(f[2]),-Math.cos(a.yaw)).applyQuaternion(group.quaternion.clone().invert());
                    const look=a.ride==='car'?a.distance*1.35:0;
                    player={x:x+look*heading.x,z:z+look*heading.z,fleet:0,
                        vx:(a.velocity||0)*heading.x,vz:(a.velocity||0)*heading.z};
                    if(g.settings&&a.ride==='car'){
                        const c=a.car;
                        tint.setHex(c.street?c.accent:0);
                        g.settings.axle.value.set(player.x,player.z,heading.x,heading.z);
                        g.settings.lamp.value.set(tint.r,tint.g,tint.b,c.length*.5);
                    }
                }
            }
            const vehicles=drive(g.lines,t,x,z,player,({x,z,e,angle,fade,id,fleet:index})=>{
                const m=fleet[index];
                const y=level(x,z,e),height=y+(g.regional?0:index===4?.09:roadLift(e));
                pose.position.set(x,height,z);
                const slope=level(x+Math.cos(angle),z-Math.sin(angle),e)-y;
                pose.rotation.set(0,angle,index===4?0:Math.atan(slope),'YXZ');
                pose.scale.setScalar(fade);pose.updateMatrix();
                m.setColorAt(m.count,tint.setHex(index===1?(id%2?0xa032ef:0xff7822):palette[id%palette.length]));
                m.setMatrixAt(m.count++,pose.matrix);
            },life?.policy);
            if(altitude<290){
                walk(g.walks,t,x,z,player?[...vehicles,player]:vehicles,life,level);
            }
        }
        if(g&&!g.regional&&altitude<1250){
            const plane=fleet[5],u=(t*65%4800+4800)%4800-2400;
            pose.position.set(u,620+.05*u,.317*u);
            pose.rotation.set(0,-.309,.05);pose.scale.setScalar(1);pose.updateMatrix();
            plane.setMatrixAt(0,pose.matrix);plane.count=1;
        }
        for(const m of fleet){
            m.visible=!!m.count;
            if(m.visible)m.instanceMatrix.needsUpdate=true;
            if(m.visible&&m.instanceColor)m.instanceColor.needsUpdate=true;
        }
    };
}

function crowd(group){
    const cloth=[0x243650,0x965321,0x394135,0xddb878,0x6a2840,0x597789],skin=[0x794329,0xba7a50,0xe8b393];
    const pose=new T.Object3D(),color=new T.Color();
    const bodies=new T.InstancedMesh(new T.SphereGeometry(1,8,6),new T.MeshLambertMaterial(),960);
    bodies.frustumCulled=false;bodies.count=0;group.add(bodies);
    return (paths,t,x,z,vehicles,life,level)=>{
        bodies.count=0;
        if(paths)pedestrians(paths,t,x,z,vehicles,life,p=>{
            const {id,gait,angle}=p,y=level(p.x,p.z,p.e)+(p.e.k===11?.19:.035);
            const h=.88+id%11*.019,dx=Math.cos(angle),dz=-Math.sin(angle);
            function part(col,u,v,w,l,r,b,bend=0,yaw=angle){
                pose.position.set(p.x+h*(dx*u-dz*w),y+v*h,p.z+h*(dz*u+dx*w));
                pose.rotation.set(0,yaw,bend,'YXZ');
                pose.scale.set(l*h,r*h,b*h);pose.updateMatrix();
                bodies.setColorAt(bodies.count,color.setHex(col));
                bodies.setMatrixAt(bodies.count++,pose.matrix);
            }
            const top=cloth[id%cloth.length],face=skin[id%3];
            part(top,0,1.14,0,.172,.39,.244);
            part(face,0,1.627,0,.134,.173,.125,0,p.look??angle);
            part(0x302318,-.016,1.742,0,.145,.096,.134,0,p.look??angle);
            for(const d of [-1,1]){
                const step=d*gait;
                part(top,-step*.24,1.123,d*.246,.076,.336,.079,-step);
                part(face,-step*.49,.841,d*.246,.065,.093,.069);
                part(0x242739,step*.31,.508,d*.107,.099,.457,.105,step*.83);
                part(0x181615,.051+step*.655,.103,d*.107,.142,.077,.089);
            }
            if(id%5===0){
                const w=(.76+.45*p.attention)*p.side;
                const head=p.look??angle;
                part(0x834724,-.32,.425,w,.417,.193,.151);
                part(0x644331,.047,.587,w,.182,.162,.151,0,head);
                part(0x322118,.047+.134*Math.cos(head-angle),.562,w-.134*Math.sin(head-angle),.104,.071,.085,0,head);
                part(0x67391c,-.756,.591,w,.223,.043,.039,-.69);
                for(const d of [-1,1])for(const b of [-1,1])
                    part(0x744226,-.32+.246*b,.196,w+d*.102,.057,.206,.055,d*b*gait);
            }
        });
        bodies.visible=bodies.count>0;
        if(bodies.visible){bodies.instanceMatrix.needsUpdate=true;bodies.instanceColor.needsUpdate=true;}
    };
}
