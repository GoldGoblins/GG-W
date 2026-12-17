// A two metre section of a trained vine. The three meshes share the same
// skeleton, petioles and cluster centres. Dimensions are in metres.
import * as T from '../../knowledge-cell/vendor/three.module.js';

const tau=2*Math.PI;
const skin=[0x48273c,0x563044,0x562b3e,0x392239,0x673046,0x41253e];
const leafGreens=[0x637b28,0x576a18,0x728631,0x485f21,0x405e25,0x809034];
const twig=0x726124;

// Open fan about a petiole. The polar coordinates are also used by the
// shader to grow veins from the same five lobes at every level of detail.
function lamina(res,length,bend){
    const cuts=[10,24,64][res],rings=[1,2,4][res];
    const g=new T.BufferGeometry(),pts=[0,0,0],uv=[0,0],idx=[];
    for(let j=1;j<=rings;j++)for(let i=0;i<=cuts;i++){
        const a=4.92*(i/cuts-.5),f=j/rings;
        const lobe=.5+.5*Math.cos(a*5.97);
        const tooth=res>0?.031*Math.cos(38*a):0;
        const extent=.78+.22*Math.cos(a)+tooth-.244*(1-lobe)**2;
        const r=f*extent,x=Math.sin(a)*r,y=Math.cos(a)*r;
        const fold=.21*Math.abs(x)+.046*r*lobe-.38*y*y*bend+.067*x*r;
        pts.push(x*length,-y*length,fold*length);
        uv.push(x,y);
        if(!i)continue;
        const k=pts.length/3-1,p=k-cuts-1;
        if(j===1)idx.push(0,k-1,k);
        else idx.push(p-1,k-1,k,p-1,k,p);
    }
    g.setAttribute('position',new T.Float32BufferAttribute(pts,3));
    g.setAttribute('uv',new T.Float32BufferAttribute(uv,2));
    g.setIndex(idx);g.computeVertexNormals();
    return g;
}

// Contact between berries is much finer than a texel in the canopy shadow.
// Store the fraction of light blocked by neighbours in the first UV channel.
function bunch(res,x,y,z,side,seed,{part,material,branch}){
    const points=[];
    const noise=i=>.5+.5*Math.sin(i*42.213+seed*357.21);
    const counts=[8,9,8,7,5,3,1];
    let level=0;
    for(const count of counts){
        const radius=count===1?0:.0204/Math.sin(Math.PI/count);
        for(let i=0;i<count;i++){
            const k=points.length,a=i*tau/count+.432*level+seed*5;
            const r=radius*(.94+.121*noise(k+8));
            points.push([x+r*Math.cos(a)+.0023*level,
                y-.035*level+.011*(noise(k+4)-.5),
                z+r*Math.sin(a)+.002*level*side,.019+.0039*noise(k)]);
        }
        level++;
    }
    if(!res){
        // A tapered outer hull only once a berry is smaller than two pixels.
        const profile=[[.001,-.234],[.044,-.177],[.071,-.116],[.088,-.03],[.058,.01],[.001,.018]];
        material(30);
        part(new T.LatheGeometry(profile.map(p=>new T.Vector2(...p)),8),skin[1],x,y,z);
        return;
    }
    const sphere=new T.SphereGeometry(1,res===2?18:7,res===2?12:4);
    for(let k=0;k<points.length;k++){
        const [u,v,w,r]=points[k];
        const mesh=sphere.clone().scale(r,r*1.105,r);
        const neighbours=[];
        for(const [a,b,c,rr] of points){
            const d=Math.hypot(u-a,v-b,w-c);
            if(d>.00001&&d<r*3.35)neighbours.push([(a-u)/d,(b-v)/d,(c-w)/d,(r+rr)/d]);
        }
        const {normal,uv}=mesh.attributes;
        for(let i=0;i<normal.count;i++){
            let shadow=0;
            for(const [a,b,c,q] of neighbours){
                const cosine=a*normal.getX(i)+b*normal.getY(i)+c*normal.getZ(i);
                shadow+=Math.max(0,cosine-.39)**2*q*q;
            }
            uv.setXY(i,Math.exp(-2.39*shadow),noise(k+181));
        }
        material(30);
        part(mesh,skin[Math.floor(noise(k+62)*5.999)],u,v,w);
        if(res===2){
            material(24);
            branch(twig,[x+.002*k/6,v+.023,z],[u,v+.009,w],.0017,.0011);
            // Flatten the base of each dew bead into the wax surface.
            if(noise(k+26)>.36){
                const az=5.1*noise(k+50)+.3,dy=.73*noise(k+22)-.42;
                const f=Math.sqrt(1-dy*dy),size=.0014+.0018*noise(k+37);
                material(31);
                part(new T.SphereGeometry(size,10,7),0xc7dded,
                    u+Math.cos(az)*r*f,v+dy*r*1.105,w+Math.sin(az)*r*f);
            }
        }
    }
    sphere.dispose();
}

export function vine(kind,tools){
    const {part,tube,branch,material,random}=tools;
    const res=kind==='vine'?2:kind==='vine-mid'?1:0;
    material(24);
    tube(0x865f3f,-.95,.71,0,.043,.039,1.94,res?10:6);
    for(const y of [.72,1.23,1.54]){
        material(27);
        branch(0x887568,[-1,y,0],[1,y,0],.0032,.0032);
    }
    material(24);
    const trunk=[[0,-.16,.037],[.039,.26,.022],[-.04,.47,.045],[.07,.72,.033]];
    for(let i=1;i<trunk.length;i++)branch(0x50321f,trunk[i-1],trunk[i],.054-.008*i,.048-.008*i);
    for(const side of [-1,1])branch(0x55391c,trunk[3],[side*.96,.762,.025],.032,.014);
    for(let i=0;i<8;i++){
        const x=(i-3.5)*.24,dx=(random()-.5)*.135;
        const tip=1.56+.31*random(),z=.14*random()-.033;
        const elbow=[x+dx,1.174,z];
        const point=t=>[x+dx+.14*Math.sin(t*5+i)*t,1.174+(tip-1.174)*t,z+.086*t*Math.cos(i)];
        material(24);
        branch(0x60421e,[x,.736,.026],elbow,.012,.007);
        const mid=point(.45);
        branch(0x75802a,elbow,mid,.007,.0047);
        branch(0x75802a,mid,point(1),.005,.0028);
        if(res===2&&i%2){
            const tendril=[];
            for(let j=0;j<=32;j++){
                const t=j/32,r=.023*Math.sin(t*2.7);
                tendril.push(new T.Vector3(mid[0]+.186*t,mid[1]+.067*t+r*Math.cos(15*t),mid[2]+r*Math.sin(15*t)));
            }
            part(new T.TubeGeometry(new T.CatmullRomCurve3(tendril),32,.00102,4),0x92a142,0,0,0);
        }
        for(let j=0;j<8;j++){
            const a=j*2.39996+i*1.69,side=Math.sin(a)>0?1:-1;
            const root=point(j/8),reach=.068+.065*random();
            const top=[root[0]+Math.cos(a)*reach,root[1]+.032,root[2]+reach*Math.sin(a)];
            const length=.144+.083*random()-.035*(j/8);
            const c=leafGreens[Math.floor(random()*6)],bend=.22+random();
            const roll=.97*Math.cos(a)+.48*random();
            if(!res&&j%2)continue;
            if(res){
                material(24);
                branch(0x6d7732,root,top,.0028,.0019);
            }
            material(32);
            part(lamina(res,length*(res?1:1.28),bend),c,...top,-side*(.57+.39*Math.cos(a)),.52*Math.cos(3*a),roll);
        }
    }
    for(const [i,x] of [-.7,-.39,.09,.38,.69,-.17].entries()){
        const side=i===1||i===3||i===5?-1:1;
        const y=i===2?1.102:.95+.16*random();
        const z=side*(i===2?.213:.137+.068*random());
        const from=[Math.round(x/.24+.5)*.24-.12,1.18,.042];
        const bend=[x-.036,y+.095,z*.82];
        material(24);
        branch(twig,from,bend,.0061,.0044);
        branch(twig,bend,[x,y-.012,z],.0044,.0032);
        bunch(res,x,y,z,side,random(),tools);
    }
}
