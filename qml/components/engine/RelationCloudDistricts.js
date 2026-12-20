import * as T from '../../knowledge-cell/vendor/three.module.js';
import {geoFrame,groundRadius} from './RelationCloudCosmos.js';
import {nearbyPlaces,loadRoads} from './RelationCloudGeography.js';

// One reusable set of instances follows the camera. The regional roads
// are polylines. A schematic fill is available by explicit request.
export function districts(refresh,covered=()=>false){
    const group=new T.Group(),box=new T.BoxGeometry(),matrix=new T.Object3D();
    const material=new T.MeshLambertMaterial(),color=new T.Color();
    const light={value:new T.Vector3()};
    const facade=new T.ShaderMaterial({uniforms:{sun:light},vertexShader:`
        varying vec3 wall,point,tint;
        varying float id;
        void main(){
            vec3 size=vec3(length(instanceMatrix[0].xyz),length(instanceMatrix[1].xyz),length(instanceMatrix[2].xyz));
            point=(position+.5)*size;
            wall=mat3(instanceMatrix)*normal;
            wall=normalize(wall);
            tint=instanceColor;
            id=instanceMatrix[3].y;
            gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);
        }`,fragmentShader:`
        varying vec3 wall,point,tint;
        varying float id;
        uniform vec3 sun;
        void main(){
            vec3 n=normalize(wall);
            float day=smoothstep(-.18,.24,sun.y);
            vec2 grid=vec2((point.x+point.z)/3.45,point.y/3.3);
            float blur=smoothstep(.15,.83,length(fwidth(grid)));
            float window=mix(step(.24,fract(grid.x))*step(.34,fract(grid.y)),.50,blur);
            float rand=fract(sin(dot(floor(grid),vec2(54.76,31.71))+id)*177.31);
            float diffuse=max(0.,dot(n,sun.xyz));
            vec3 c=mix(tint,vec3(.047,.075,.105),window*.9);
            c*=.064+.36*day+.84*day*diffuse;
            c+=vec3(.82,.51,.19)*window*mix(step(.77,rand),.23,blur)*(1.-day);
            if(abs(n.y)>.89)c=tint*(.09+.57*day);
            float haze=smoothstep(350.,4400.,1./gl_FragCoord.w);
            gl_FragColor=vec4(mix(c,vec3(.11,.18,.24)*day,haze*.80),1.);
        }`});
    const blocks=new T.InstancedMesh(box,facade,5400);
    const ways=new T.InstancedMesh(box,material,3800);
    const traffic=new T.InstancedMesh(box,material,180);
    const moving=[];
    for(const m of [blocks,ways,traffic]){
        // Three compiles the material even for an empty batch at sea.
        // Allocate the attribute before the first compile.
        m.setColorAt(0,new T.Color(0xffffff));
        m.frustumCulled=false;m.count=0;group.add(m);
    }
    const v=new T.Vector3(),c=new T.Vector3(),basis=new T.Matrix4();
    let roads,cell='',centres=[],tile='',frame;
    loadRoads(fn=>{roads=fn;tile='';refresh();});
    function add(mesh,x,y,z,w,h,d,yaw,col){
        if(mesh.count>=mesh.instanceMatrix.count)return;
        matrix.position.set(x,y,z);matrix.scale.set(w,h,d);matrix.rotation.y=yaw;
        matrix.updateMatrix();
        mesh.setMatrixAt(mesh.count,matrix.matrix);
        mesh.setColorAt(mesh.count++,color.setHex(col));
    }
    function rebuild(o,space,lat,lon){
        const id=Math.floor(lat)+'/'+Math.floor(lon);
        if(cell!==id){centres=nearbyPlaces(lon,lat);cell=id;}
        const north=Math.PI*o.radius/180,east=north*Math.cos(lat*Math.PI/180);
        frame=geoFrame(o,space,lon,lat);
        const norm=frame[1];
        const local=(x,z)=>norm.map((a,i)=>a+(x*frame[0][i]+z*frame[2][i])/o.radius);
        const level=(x,z)=>groundRadius(o,local(x,z),space)-o.radius-(x*x+z*z)/(2*o.radius);
        blocks.count=ways.count=0;moving.length=0;
        const mapped=(x,z,layer)=>covered(lon+x/east,lat-z/north,layer);
        function road(x,z,a,b,w,real){
            if(mapped(.5*(x+a),.5*(z+b),1))return;
            const d=Math.hypot(a-x,b-z);
            if(d<1)return;
            const y=level(x,z),dy=level(a,b)-y;
            const yaw=Math.atan2(a-x,b-z);
            matrix.position.set((x+a)/2,y+dy/2+.24,(z+b)/2);
            matrix.rotation.set(-Math.atan2(dy,d),yaw,0,'YXZ');
            matrix.scale.set(w,.42,Math.hypot(d,dy)+.3);matrix.updateMatrix();
            if(ways.count>=ways.instanceMatrix.count)return;
            ways.setMatrixAt(ways.count,matrix.matrix);
            ways.setColorAt(ways.count++,color.setHex(real?0x858078:0x505054));
            if(moving.length<180&&d>=55&&Math.abs(z)+Math.abs(x)<1400)
                moving.push([x,z,a,b,y,dy,d,yaw]);
        }
        roads?.(lon,lat,(x,z,a,b)=>{
            x=(x-lon)*east;z=(lat-z)*north;a=(a-lon)*east;b=(lat-b)*north;
            if(Math.min(x,a)>5000||Math.max(x,a)<-5000||Math.min(z,b)>5000||Math.max(z,b)<-5000)return;
            const n=Math.min(120,Math.ceil(Math.hypot(a-x,b-z)/120));
            const dx=(a-x)/n,dz=(b-z)/n;
            for(let j=0;j<n;j++)road(x+j*dx,z+j*dz,x+(j+1)*dx,z+(j+1)*dz,14,true);
        });
        let best=0,town,ox,oz;
        for(const p of centres){
            const x=((p.lon-lon+540)%360-180)*east,z=(lat-p.lat)*north;
            const score=Math.sqrt(Math.max(1000,p.pop))*7.5+450-Math.hypot(x,z);
            if(score>best){best=score;town=p;ox=x;oz=z;}
        }
        if(town&&space.districtSketch){
            const size=Math.sqrt(Math.max(1000,town.pop))*7.5+450;
            const seed=Math.floor(town.lon*1e5)+Math.floor(town.lat*1e5);
            const startX=Math.round(-ox/88),startZ=Math.round(-oz/88);
            // Shared displaced corners keep each local road connected.
            const block=(i,j)=>[ox+i*88+26*Math.sin(.63*j+seed)+8*Math.cos(.92*i),
                oz+j*88+19*Math.sin(.35*i+seed)+9*Math.sin(.7*j)];
            // Real OSM geometry takes priority in the surveyed excerpt.
            const sx=(18.0635-lon)*east,sz=(lat-59.3365)*north;
            // Populate the nearest blocks first. Retain a deterministic
            // subset of the skyline past the detailed road network.
            for(let ring=0;ring<=50;ring++)for(let step=0;step<Math.max(1,8*ring);step++){
                const along=ring?step%(2*ring)-ring:0;
                const side=ring?Math.floor(step/(2*ring)):0;
                const i=startX+(side===0?along:side===1?ring:side===2?-along:-ring);
                const j=startZ+(side===0?-ring:side===1?along:side===2?ring:-along);
                const [x,z]=block(i,j);
                if(Math.hypot(i,j)*88>size||Math.abs(x-sx)<245&&Math.abs(z-sz)<250)continue;
                const range=Math.hypot(x,z);
                if(range>4310)continue;
                if(range<1840){
                    road(x,z,...block(i+1,j),9,false);road(x,z,...block(i,j+1),9,false);
                }
                let state=(seed^Math.imul(i,15485863)^Math.imul(j,105943))>>>0;
                const random=()=>((state=Math.imul(state,1664525)+1013904223>>>0)/4294967296);
                const density=Math.min(1,Math.sqrt(town.pop/1800000))*Math.exp(-Math.hypot(i,j)*570/size);
                const district=.5+.24*Math.cos(i*.64+seed)+.26*Math.sin(j*.55);
                const fade=T.MathUtils.smoothstep(range,1280,4150);
                if(district<.16||random()>.84*(1-fade))continue;
                for(const dx of [22,65])for(const dz of [24,64]){
                    const keep=random(),height=5+random()**2*(10+100*density*district);
                    const width=17+random()*15,depth=18+random()*13;
                    const tint=[0xa99681,0xd3c7b1,0x82919c,0xafa79f,0x9c7566][Math.floor(random()*5)];
                    if(mapped(x+dx,z+dz,0)||keep<.15+.62*T.MathUtils.smoothstep(range,940,2100))continue;
                    const h=height*(1-fade);
                    add(blocks,x+dx,level(x+dx,z+dz)+h*.5-2,z+dz,width,h+4,depth,0,tint);
                }
            }
        }
        for(const m of [blocks,ways]){
            m.instanceMatrix.needsUpdate=true;
            if(m.instanceColor)m.instanceColor.needsUpdate=true;
        }
    }
    function update(o,space,time,axes,up,sun,version=0){
        v.copy(up).applyMatrix3(axes);
        const lat=Math.asin(T.MathUtils.clamp(v.y,-1,1))*180/Math.PI,lon=Math.atan2(v.z,-v.x)*180/Math.PI;
        const x=Math.round(lon*320)/320,z=Math.round(lat*320)/320;
        const key=x+'/'+z+'/'+version+'/'+!!space.districtSketch;
        if(key!==tile){rebuild(o,space,z,x);tile=key;}
        const at=geoFrame(o,space,x,z);
        group.position.fromArray(at[1]).multiplyScalar(o.radius).sub(c.fromArray(space.delta));
        group.quaternion.setFromRotationMatrix(basis.makeBasis(...at.map(a=>new T.Vector3(...a))));
        light.value.copy(sun).applyQuaternion(group.quaternion.clone().invert());
        traffic.count=0;
        for(const [i,[x,z,a,b,y,dy,d,yaw]] of moving.entries()){
            const t=T.MathUtils.euclideanModulo((time*(8+i%6)+i*17)/d,1);
            add(traffic,x+(a-x)*t+1.6*Math.cos(yaw),y+dy*t+1.2,z+(b-z)*t-1.6*Math.sin(yaw),
                1.8,1.45,4.4,yaw,[0x8c3324,0xcacdd1,0x1d303b][i%3]);
        }
        traffic.instanceMatrix.needsUpdate=true;
        if(traffic.instanceColor)traffic.instanceColor.needsUpdate=true;
    }
    return {group,update};
}
