// Cube coordinates stay integral through the last subdivision. A quarter
// point of a coarse edge is the midpoint of its finer neighbour, even
// across cube faces. Collapse alternate boundary indices onto that lattice.
import * as T from '../../knowledge-cell/vendor/three.module.js';
import {radius,divisions,finest,terrain} from './RelationCloudPlanet.js';

const side=16,width=side+1,N=divisions*finest;
function cube(a,s,i,j){
    const p=[];
    p[a]=s*N;p[(a+1)%3]=2*i-N;p[(a+2)%3]=2*j-N;
    return p;
}
function edgeKey(a,s,i,j){
    const p=cube(a,s,i,j);
    // Morton packing here would exceed the 53-bit integer mantissa.
    return p.join(':');
}
const indexSets=new Map();
function indices(sign,mask){
    const key=mask+16*sign;
    if(indexSets.has(key))return indexSets.get(key);
    const list=[];
    function vertex(i,j){
        if((i===0&&mask&1)||(i===side&&mask&2))j-=j%2;
        if((j===0&&mask&4)||(j===side&&mask&8))i-=i%2;
        return j*width+i;
    }
    function triangle(a,b,c){
        if(a!==b&&b!==c&&a!==c)list.push(a,sign>0?b:c,sign>0?c:b);
    }
    for(let i=0;i<side;i++)for(let j=0;j<side;j++){
        const a=vertex(i,j),b=vertex(i+1,j),c=vertex(i,j+1),d=vertex(i+1,j+1);
        triangle(a,b,d);triangle(a,d,c);
    }
    indexSets.set(key,list);
    return list;
}

export function tilesFor(up,clearance,altitude=clearance){
    // Occluded by the spherical ocean even at the upper relief bound.
    const arc=Math.acos(radius/(radius+Math.max(0,altitude)))+Math.acos(radius/(radius+12000));
    const tiles=[],quarters=new Set();
    function select(a,s,i,j,step){
        const size=step*side,half=size/2,p=cube(a,s,i+half,j+half);
        const length=Math.hypot(...p);
        const cosine=(up.x*p[0]+up.y*p[1]+up.z*p[2])/length;
        // The same square occupies less solid angle near a cube corner.
        // Use the local metric when deciding the sampling density.
        const span=2*radius*size/length;
        // Conservative bound, including mountains beyond the sea horizon.
        if(cosine<Math.cos(arc+span/radius))return;
        // The entire near cap belongs to the archipelago.
        if(p[1]>0&&Math.hypot(p[0],p[2])*radius/length+span<4400)return;
        // At most one level difference. A child's centre on the other
        // side of an edge lies at most sqrt(10)/4 parent spans away.
        if(step>1&&2*radius*radius*(1-cosine)+(.69*clearance)**2<(span*1.67)**2){
            for(const x of [i,i+half])for(const y of [j,j+half])select(a,s,x,y,step/2);
            return;
        }
        const key=[a,s,i,j,step].join('/');
        tiles.push({a,s,i,j,step,key,mask:0});
        if(step===1)return;
        for(const t of [0,size])for(const u of [half/2,half*1.5]){
            quarters.add(edgeKey(a,s,i+t,j+u));
            quarters.add(edgeKey(a,s,i+u,j+t));
        }
    }
    for(let a=0;a<3;a++)for(const s of [-1,1])
        for(let i=0;i<N;i+=side*finest)for(let j=0;j<N;j+=side*finest)select(a,s,i,j,finest);
    for(const t of tiles){
        const {a,s,i,j,step}=t,h=step*side/2;
        const coarse=(x,y)=>Number(quarters.has(edgeKey(a,s,i+x,j+y)));
        t.mask=coarse(0,h)+2*coarse(2*h,h)+4*coarse(h,0)+8*coarse(h,2*h);
    }
    return tiles;
}

function patch(tile,material){
    // Subtract in double precision before the Float32 upload. Each tile
    // retains its build origin so a chart crossing only moves the mesh.
    const origin=material.uniforms.chartOrigin.value;
    const {a,s,i,j,step}=tile;
    const count=width*width,pos=new Float32Array(count*3),bed=new Float32Array(count);
    const biome=new Float32Array(count*4),mix=[0,0,0,0,0],soil=new Float32Array(count);
    let peak=-Infinity;
    for(let y=0,k=0;y<width;y++)for(let x=0;x<width;x++,k++){
        const p=cube(a,s,i+x*step,j+y*step),l=Math.hypot(...p);
        p[0]/=l;p[1]/=l;p[2]/=l;
        const elevation=terrain(p,mix),r=radius+Math.max(0,elevation);
        peak=Math.max(peak,elevation);
        pos[3*k]=r*p[0]-origin.x;pos[3*k+1]=r*p[1]-origin.y;pos[3*k+2]=r*p[2]-origin.z;
        bed[k]=elevation;soil[k]=mix[4];
        for(let l=0;l<4;l++)biome[4*k+l]=mix[l];
    }
    if(peak<=-12&&step>8)return null;
    const geo=new T.BufferGeometry();
    geo.setAttribute('position',new T.BufferAttribute(pos,3));
    geo.setAttribute('bed',new T.BufferAttribute(bed,1));
    geo.setAttribute('biome',new T.BufferAttribute(biome,4));
    geo.setAttribute('moisture',new T.BufferAttribute(soil,1));
    geo.setIndex(indices(s,0));geo.computeVertexNormals();
    const mesh=new T.Mesh(geo,material.forPeak?.(peak)??material);
    mesh.userData.origin=origin.clone();mesh.renderOrder=.8;
    mesh.name=tile.key;
    return mesh;
}

export function planetSurface(scene,material,sea){
    const group=new T.Group();
    group.name='Planet';scene.add(group);
    let active=new Map(),height=-1e9;
    const last=new T.Vector3(),prior=new T.Vector3();
    return (up,clearance,altitude)=>{
        const tolerance=Math.max(2.4,.039*clearance);
        const origin=material.uniforms.chartOrigin.value;
        if(prior.equals(origin)&&Math.abs(height-clearance)<tolerance&&last.distanceToSquared(up)<(tolerance/radius)**2)return;
        prior.copy(origin);last.copy(up);height=clearance;
        const next=new Map();
        for(const t of tilesFor(up,clearance,altitude)){
            let mesh=active.get(t.key);
            if(mesh===undefined){
                mesh=patch(t,material);
                if(mesh)group.add(mesh);
            }
            if(mesh){
                mesh.position.copy(mesh.userData.origin).sub(origin);
                mesh.position.y+=sea;
            }
            if(mesh&&mesh.userData.mask!==t.mask){
                // Reuse the index allocation. Unused triangles are degenerate.
                const index=mesh.geometry.index,list=indices(t.s,t.mask);
                index.array.set(list);index.array.fill(0,list.length);index.needsUpdate=true;
                mesh.geometry.setDrawRange(0,list.length);
                mesh.userData.mask=t.mask;
            }
            next.set(t.key,mesh);
        }
        for(const [key,mesh] of active)if(mesh&&!next.has(key)){
            group.remove(mesh);mesh.geometry.dispose();
        }
        active=next;
    };
}
