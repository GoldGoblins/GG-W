import * as T from '../../knowledge-cell/vendor/three.module.js';
import {geoFrame,groundRadius} from './RelationCloudCosmos.js';
import {cityWindow} from './RelationCloudBuiltAtlas.js';
import {release,townBatch,townObject} from './RelationCloudTownView.js';
import {terrain} from './RelationCloudSurface.js';
import {hydroRevision} from './RelationCloudHydroAtlas.js';
import {districts} from './RelationCloudDistricts.js';
import {buildings,roads} from './RelationCloudStockholm.js';

// The OSM excerpt carries geometry only. All traffic and facade details
// are illustrative. Bake static geometry once in a local metre frame.
export function cityView(refresh){
    const group=new T.Group(),district=new T.Group(),light=new T.DirectionalLight();
    group.add(district,light,new T.AmbientLight(0xffffff,.52));
    const urban=cityFlight(refresh),global=districts(refresh,urban.covered),ambient=group.children[2];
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
    function update(o,space,time,sun,up,axes,altitude){
        group.visible=true;
        revision=urban.update(o,space,axes,up,altitude);
        global.update(o,space,time,axes,up,sun,urban.version);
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
            origin=g;applied++;loading=false;refresh();
        }).catch(()=>{
            if(ticket===generation){console.warn('Stadsgeometri saknas för vyn');loading=false;}
        });
    }
    const half=1050;
    function update(o,space,axes,up,altitude){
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
