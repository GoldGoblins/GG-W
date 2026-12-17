// Mesh families are built once per active biome and shared by instances.
// Baked paint stays in the display worker's linear display palette.
import * as T from '../../knowledge-cell/vendor/three.module.js';

import {monumentMesh} from './RelationCloudLegends.js';
import {shipyard} from './RelationCloudShipyard.js';
import {astronomer} from './RelationCloudMerlin.js';
import {vine} from './RelationCloudVine.js';
import {localKit} from './RelationCloudEquipment.js';
import {monument} from './RelationCloudForum.js';
import {animal,profileKinds} from './RelationCloudWildlife.js';

// Bake sky visibility in the rest pose. Rasterize the actual triangles
// from ten directions into a reusable depth plane, then integrate at
// each vertex. Keep the incident sun live for wind, locomotion and dusk.
export function bakeSky(g){
    const {position,normal,paint}=g.attributes,idx=g.index.array;
    g.computeBoundingSphere();
    const {center,radius}=g.boundingSphere;
    if(!(radius>0))return g;
    const size=128,scale=(size/2-2)/radius,n=position.count;
    const u=new Float32Array(n),v=new Float32Array(n),d=new Float32Array(n);
    const total=new Float32Array(n),open=new Float32Array(n);
    const depth=new Float32Array(size*size);
    const p=new T.Vector3(),sun=p.clone(),side=p.clone(),top=p.clone();
    for(let k=0;k<10;k++){
        const angle=k*2.39996,y=(k+.5)/10,r=Math.sqrt(1-y*y);
        sun.set(r*Math.cos(angle),y,r*Math.sin(angle));
        side.set(-Math.sin(angle),0,Math.cos(angle));top.crossVectors(sun,side);
        depth.fill(-Infinity);
        for(let i=0;i<n;i++){
            p.fromBufferAttribute(position,i).sub(center).multiplyScalar(scale);
            u[i]=p.dot(side)+size*.5;v[i]=p.dot(top)+size*.5;d[i]=p.dot(sun);
        }
        for(let i=0;i<idx.length;i+=3){
            const a=idx[i],b=idx[i+1],c=idx[i+2];
            const x=u[a],y0=v[a],ax=u[b]-x,ay=v[b]-y0,bx=u[c]-x,by=v[c]-y0;
            const det=ax*by-bx*ay;
            if(Math.abs(det)<.01)continue;
            const x0=Math.ceil(Math.min(x,u[b],u[c])),x1=Math.max(x,u[b],u[c]);
            const y1=Math.max(y0,v[b],v[c]);
            for(let j=Math.ceil(Math.min(y0,v[b],v[c]));j<=y1;j++){
                for(let l=x0;l<=x1;l++){
                    const s=((l-x)*by-(j-y0)*bx)/det,t=(ax*(j-y0)-ay*(l-x))/det;
                    if(s<0||t<0||s+t>1)continue;
                    const z=d[a]+s*(d[b]-d[a])+t*(d[c]-d[a]);
                    const off=j*size+l;
                    if(z>depth[off])depth[off]=z;
                }
            }
        }
        for(let i=0;i<n;i++){
            const cos=p.fromBufferAttribute(normal,i).dot(sun);
            const weight=.24+.76*Math.max(0,cos);
            const z=depth[Math.round(v[i])*size+Math.round(u[i])];
            if(d[i]+1.6/Math.max(.35,Math.abs(cos))>=z)open[i]+=weight;
            total[i]+=weight;
        }
    }
    // Preserve the fraction separately. The shader can now distinguish
    // blocked sky from dark paint when applying a bright sun or a wet film.
    const sky=new Uint8Array(n);
    for(let i=0;i<n;i++){
        const occlusion=1-open[i]/total[i];
        sky[i]=Math.round(255*(1-occlusion));
        paint.setXYZ(i,paint.getX(i)*(1-.4*occlusion),paint.getY(i)*(1-.38*occlusion),
            paint.getZ(i)*(1-.315*occlusion));
    }
    g.setAttribute('skyAccess',new T.BufferAttribute(sky,1,true));
    return g;
}

export function model(kind){
    if(profileKinds.includes(kind)||['bird','hawk','deer','doe','wolf'].includes(kind))return bakeSky(animal(kind));
    let seed=762971;
    const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
    const points=[],normals=[],colors=[],roles=[],uv=[],indices=[],layers=[];
    const sprays=[];
    const color=new T.Color(),matrix=new T.Matrix4(),v=new T.Vector3(),n=new T.Vector3();
    const transform=new T.Object3D(),normalMatrix=new T.Matrix3();
    let role=0,recline=kind==='broom';
    // The primitive builder is shared by props, architecture and vegetation.
    // Preserve explicit animated roles and give untagged surfaces a material.
    const building=['house','adobe','villa','pyramid','temple','hellas','wall','arches','palace'].includes(kind);
    const tree=['pine','poplar','broad','palm','jungle'].includes(kind);
    function surface(c){
        if(role)return role;
        if(tree)return 33;
        if(kind==='cow'||kind==='penguin'&&c!==0xc78222)return 38;
        if(kind==='ice')return 34;
        if(kind==='cactus')return 35;
        if(kind==='fungi')return 36;
        if(!building)return 0;
        if(c===0xe4ac44||c===0xeaac38)return 27;
        if(c===0x258587||c===0x3f5855)return 37;
        if(c===0xaa5134||c===0x9d462d)return 21;
        if(c===0x613d29||c<0x500000)return 24;
        if(kind==='adobe'||kind==='villa'||kind==='house')return c===0xad9171?20:22;
        return 20;
    }
    function part(g,c,x,y,z,rx=0,ry=0,rz=0){
        const materialId=surface(c);
        transform.position.set(x,y,z);transform.rotation.set(rx,ry,rz);
        transform.updateMatrix();matrix.copy(transform.matrix);
        normalMatrix.getNormalMatrix(matrix);
        color.setHex(c,T.LinearSRGBColorSpace);
        const {position,normal}=g.attributes;
        const start=points.length/3;
        for(let i=0;i<(g.index?.count??position.count);i++)indices.push(start+(g.index?g.index.array[i]:i));
        for(let k=0;k<position.count;k++){
            v.fromBufferAttribute(position,k).applyMatrix4(matrix);
            n.fromBufferAttribute(normal,k).applyNormalMatrix(normalMatrix);
            if(recline){
                // Seat coordinates rotate about the hip. The grip and stirrups stay in broom space.
                const c=.945519,s=.325568,x=v.x,h=v.y-.85,nx=n.x;
                v.set(c*x-s*h,.85+s*x+c*h,v.z);
                n.set(c*nx-s*n.y,s*nx+c*n.y,n.z);
            }
            points.push(v.x,v.y,v.z);normals.push(n.x,n.y,n.z);
            colors.push(color.r,color.g,color.b);roles.push(materialId);layers.push(0);
            const st=g.attributes.uv;uv.push(st?.getX(k)??0,st?.getY(k)??0);
        }
        g.dispose();
    }
    const box=(c,x,y,z,w,h,d,...angle)=>part(new T.BoxGeometry(w,h,d),c,x,y,z,...angle);
    const tube=(c,x,y,z,b,t,h,s=10,...angle)=>part(new T.CylinderGeometry(t,b,h,s),c,x,y,z,...angle);
    // A fluted shaft shares one indexed surface. Keep the end rings inside
    // the capital and plinth. Analytic tangents keep the last flute seamless.
    function shaft(c,x,y,z,b,t,h){
        const g=new T.CylinderGeometry(t,b,h,64,1,true);
        const {position:p,normal:n}=g.attributes;
        for(let i=0;i<p.count;i++){
            const a=(i%65)*Math.PI/32,s=Math.sin(a),q=Math.cos(a);
            const f=.975+.025*Math.cos(16*a),d=-.4*Math.sin(16*a);
            p.setXYZ(i,p.getX(i)*f,p.getY(i),p.getZ(i)*f);
            v.set(s*f-q*d,(b-t)*f*f/h,q*f+s*d).normalize();
            n.setXYZ(i,v.x,v.y,v.z);
        }
        part(g,c,x,y,z);
    }
    const oval=(c,x,y,z,a,b,d,s=9,...angle)=>part(new T.SphereGeometry(1,s,Math.max(4,s>>1)).scale(a,b,d),c,x,y,z,...angle);
    function branch(c,a,b,width,tip){
        const dir=new T.Vector3(...b).sub(new T.Vector3(...a));
        const l=dir.length(),q=new T.Quaternion().setFromUnitVectors(new T.Vector3(0,1,0),dir.normalize());
        part(new T.CylinderGeometry(tip,width,l,6).applyQuaternion(q),c,
            (a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2);
    }
    // Whole image rectangles on a swept centre line. The image base is
    // rooted at the wood. Each strip retains the tip and both outer edges.
    function spray(layer,c,stem,lateral,steps=1,fold=0){
        const first=points.length/3,cols=fold?3:2;
        const w=new T.Vector3(...lateral),span=w.length();
        const tangent=new T.Vector3().subVectors(new T.Vector3(...stem(.9)),new T.Vector3(...stem(0)));
        const face=new T.Vector3().crossVectors(w,tangent).normalize();
        if(face.y<0)face.negate();
        const side=w.clone().normalize();
        color.setHex(c,T.LinearSRGBColorSpace);
        for(let j=0;j<=steps;j++){
            const t=j/steps,pos=stem(t);
            for(let k=0;k<cols;k++){
                const s=k/(cols-1),d=2*s-1;
                const sag=span*fold*Math.abs(d)*(.35+.65*Math.sin(Math.PI*t));
                v.set(...pos).addScaledVector(w,d).addScaledVector(face,-sag);
                n.copy(face).addScaledVector(side,d*fold).normalize();
                points.push(v.x,v.y,v.z);normals.push(n.x,n.y,n.z);
                roles.push(role);uv.push(s,t);layers.push(layer+1);
                colors.push(color.r,color.g,color.b);
                if(j&&k){
                    const end=points.length/3-1;
                    indices.push(end-cols-1,end-cols,end,end-cols-1,end,end-1);
                }
            }
        }
        sprays.push({first,cols,steps,layer});
    }
    function fan(layer,c,a,b,width,tilt,fold=0){
        const theta=Math.atan2(b[2]-a[2],b[0]-a[0]);
        const across=[-Math.sin(theta)*width,tilt*width,Math.cos(theta)*width];
        spray(layer,c,t=>a.map((x,k)=>x+(b[k]-x)*t),across,1,fold);
    }
    function tuft(x,z,h,w,a,c,layer=5,steps=2){
        for(let i=0;i<3;i++){
            const q=a+1.0472*i,u=Math.cos(q),v=Math.sin(q);
            spray(layer,c,t=>[x-v*.21*h*t*t,h*t*(.9+.08*i)-.035,z+u*.21*h*t*t],
                [w*u,0,w*v],steps);
        }
    }
    function leaf(c,a,b,width){
        const dx=b[0]-a[0],dz=b[2]-a[2],f=width/(Math.hypot(dx,dz)||1);
        const m=a.map((p,i)=>(p+b[i])*.5);
        const left=[m[0]+dz*f,m[1],m[2]-dx*f],right=[m[0]-dz*f,m[1],m[2]+dx*f];
        m[1]+=.45*width;
        const g=new T.BufferGeometry();
        g.setAttribute('position',new T.Float32BufferAttribute([...a,...left,...m,...left,...b,...m,...b,...right,...m,...right,...a,...m],3));
        g.setAttribute('uv',new T.Float32BufferAttribute([
            .5,0,0,.5,.5,.5, 0,.5,.5,1,.5,.5, .5,1,1,.5,.5,.5, 1,.5,.5,0,.5,.5],2));
        g.computeVertexNormals();part(g,c,0,0,0);
    }
    const wood=0x613d29,rock=0xad9171,cream=0xeed4a1,white=0xf5eddc,red=0x9d462d;
    if(kind==='bough'){
        role=33;
        branch(0x5d3925,[0,-.17,0],[.09,2.1,0],.16,.11);
        branch(0x5d3925,[.09,2.09,0],[.63,2.74,0],.115,.067);
        branch(0x59402b,[.63,2.74,0],[1.68,2.81,0],.074,.042);
        branch(0x59402b,[.98,2.76,0],[1.36,3.31,.45],.043,.014);
        branch(0x67452e,[.05,1.63,0],[-.63,2.11,-.16],.07,.031);
    }else if(kind.startsWith('kit-')){
        const item=kind.slice(4),bronze=0xd79445,steel=0x9dabb1,ink=0x294455,leather=0x613720;
        if(/^(shield|weapon|craft)-/.test(item)){
            const [type,idx]=item.split('-');
            localKit(Number(idx),type,{T,part,tube,box,branch,oval,role:r=>role=r});
        }else if(item==='tricorn'||item==='blackbeard'||item==='kerchief'){
            const band=item==='kerchief',dark=0x291e1a;
            role=40;
            oval(band?0xb3291d:dark,-.013,1.718,0,.138,.113,.139,20);
            if(band){
                for(const s of [-1,1])branch(0x9b2b1d,[-.11,1.69,0],[-.195,1.5,.061*s],.046,.029);
            }else{
                for(let i=0;i<3;i++){
                    const a=(i+.5)*Math.PI*2/3,X=Math.cos(a),Z=Math.sin(a);
                    oval(dark,.111*X,1.738,.111*Z,.069,.089,.223,20,0,-a,.39);
                    oval(bronze,.108*X,1.825,.108*Z,.018,.012,.191,20,0,-a,.39);
                }
                oval(bronze,.151,1.774,0,.023,.049,.043);
                if(item==='blackbeard')for(let j=-5;j<=5;j++){
                    const z=j*.016;
                    branch(0x221814,[.11,1.512,z],[.188,1.23+z*z*19,z*1.52],.036,.012);
                    oval(bronze,.187,1.24+z*z*19,z*1.5,.014,.025,.014);
                }
            }
        }else if(item==='helm'){
            role=44;
            oval(steel,-.016,1.728,0,.14,.116,.14,18);
            tube(bronze,-.016,1.734,0,.154,.152,.022,24);
        }else if(item==='ears'){
            role=40;
            for(const s of [-1,1]){
                branch(0xd19c7e,[-.008,1.592,s*.089],[-.093,1.703,s*.176],.033,.001);
                oval(bronze,0,1.576,.104*s,.012,.021,.012);
            }
            tube(0xf2dfa7,0,1.69,0,.131,.129,.024,24);
            oval(0x5abac3,.136,1.698,0,.013,.024,.016);
        }else if(item==='satchel'){
            role=44;
            box(leather,-.193,.916,-.138,.118,.24,.231);
            box(0x96512a,-.259,.947,-.138,.024,.128,.235);
            branch(leather,[-.147,1.382,.147],[-.203,.947,-.138],.024,.027);
            oval(bronze,-.281,.917,-.138,.013,.027,.023);
        }else{
            role=43;
            if(item==='hammer'||item==='pick'){
                branch(wood,[.091,.621,.255],[.202,1.079,.282],.019,.017);
                if(item==='hammer')box(steel,.2,1.062,.282,.24,.089,.076,0,0,-.19);
                else for(const s of [-1,1])branch(steel,[.203,1.061,.282],[.203+s*.188,1.012,.282],.042,.002);
            }else if(item==='staff'){
                tube(bronze,.096,.871,-.277,.021,.014,1.659);
                part(new T.TorusGeometry(.098,.014,6,26),bronze,.096,1.813,-.277);
                oval(0x93dbca,.096,1.813,-.277,.035,.057,.032);
            }else if(item==='scroll'){
                tube(cream,.109,.761,-.268,.037,.037,.318,12,0,0,-1.23);
                tube(red,.109,.761,-.268,.041,.041,.046,12,0,0,-1.23);
            }else if(item==='book'){
                box(ink,.117,.711,-.284,.166,.228,.062,0,0,.146);
                box(cream,.12,.713,-.284,.167,.211,.041,0,0,.146);
                box(bronze,.13,.71,-.319,.064,.064,.009,0,0,.87);
            }else if(item==='lamp'){
                part(new T.TorusGeometry(.064,.007,5,18),bronze,.111,.707,-.281);
                for(const h of [.499,.636])tube(ink,.111,h,-.281,.083,.074,.032,8);
                for(const s of [-1,1])tube(bronze,.111+s*.059,.568,-.281,.007,.007,.149,6);
                tube(0xffcd6b,.111,.571,-.281,.055,.055,.118,8);
            }
        }
    }else if(kind==='smithy'||kind==='clothier'){
        role=24;
        const smith=kind==='smithy';
        for(const s of [-1,1]){
            for(const end of [-1,1]){
                tube(wood,s*.88,1.24,end*1.52,.053,.044,2.52,9);
                tube(0xcd9743,s*.88,2.49,end*1.52,.091,.012,.22,9);
            }
            box(wood,0,2.26,s*1.52,2.03,.15,.13);
            box(wood,s*.88,2.28,0,.097,.12,3.15);
        }
        for(let i=0;i<11;i++){
            const dye=i%2?0xd4b674:smith?0x224575:0x9a3321,z=(i-5)*.312;
            box(dye,0,2.416,z,2.53,.036,.311,0,0,.18);
            box(dye,-1.23,2.111,z,.037,.199,.31);
        }
        box(wood,.12,.828,0,1.44,.102,2.55);
        for(const x of [-.42,.65])for(const z of [-1,1])box(wood,x,.412,z,.13,.86,.12);
        if(smith){
            role=27;
            box(0x474242,-.46,.95,0,.22,.21,.53);
            box(0x31343b,-.46,1.087,0,.34,.104,.71);
            for(let j=0;j<4;j++)tube(0x615e52,.16,.98,.85,.39,.39,.035,24);
            tube(0xeaad52,.16,1.045,.85,.105,.061,.084,12);
            for(let j=0;j<4;j++)box(0xba7844,.28,.922+j*.048,-.82,.47,.047,.115,0,j*.32);
        }else for(let i=0;i<7;i++){
            const c=[0x724573,0xc97928,0x446440,0x7d263b][i%4];
            tube(c,.05,1.,i*.34-1,.137,.137,1.19,16,0,0,Math.PI/2);
            tube(cream,.05,1.,i*.34-1,.14,.14,.036,16,0,0,Math.PI/2);
        }
    }else if(kind==='cathedral'){
        // Nave runs from +Z to the choir. Keep the centre aisle open.
        const grey=0x93867a,trim=0xc9afa0,slate=0x544041,glass=0x245074;
        role=20;
        for(const s of [-1,1]){
            box(grey,s*9,8,0,.83,16,30);
            box(grey,s*5.58,8,15.2,7.2,16,.91);
            for(let i=-2;i<=2;i++){
                const z=i*6;
                box(trim,s*9.68,6.6,z,1.31,13.2,1.66);
                tube(trim,s*9.68,14.4,z,1.1,.033,3.8,5);
                tube(trim,s*5.49,6,z,.74,.56,12,12);
                for(const y of [.46,10.96,11.44])tube(grey,s*5.49,y,z,.91,.84,.42,12);
                branch(trim,[s*5.49,11.5,z],[0,16,z],.41,.2);
                for(const side of [-1,1]){
                    branch(trim,[s*5.49,10.9,z],[s*5.49,13.81,z+3*side],.38,.29);
                    box(glass,s*9.43,9.21,z+side*2.35,.2,6.9,.98);
                }
            }
            role=21;
            box(slate,s*4.85,19.5,0,12.67,.62,32,0,0,-s*.67);
            role=20;
            box(trim,s*2.38,4,15.81,.65,8,.52);
            branch(trim,[s*2.38,7.72,15.81],[0,10.84,15.81],.37,.35);
        }
        box(grey,0,8,-15,18,16,1);
        box(grey,0,13,15.2,4,6,.86);
        part(new T.CircleGeometry(2.84,32),glass,0,12.82,15.77);
        for(let i=0;i<12;i++){
            const a=i*Math.PI/6;
            branch(trim,[0,12.82,15.84],[2.78*Math.cos(a),12.82+2.78*Math.sin(a),15.84],.113,.088);
            oval(i%2?0xa73b37:0xf7b557,1.95*Math.cos(a+.26),12.82+1.95*Math.sin(a+.26),15.86,.39,.39,.09);
        }
        for(const r of [1.32,2.77])part(new T.TorusGeometry(r,.158,6,36),trim,0,12.82,15.93);
        // An octagonal lantern over a square belfry.
        box(grey,-12,16,9,8.6,32,8.6);
        for(const y of [2,12,19,30,31.8])box(trim,-12,y,9,9.31,.64,9.31);
        for(const s of [-1,1]){
            for(const q of [-1,1])box(trim,-12+4.16*s,16,9+4.16*q,.92,32,.92);
            for(const q of [-1,0,1]){
                box(0x261d1e,-12+q*1.72,26,9+s*4.36,1.02,4.36,.26);
                box(0x261d1e,-12+4.36*s,26,9+q*1.72,.26,4.36,1.02);
            }
        }
        tube(grey,-12,36.5,9,4.32,4,9,8);
        tube(0x356764,-12,47,9,4.83,.07,14,8);
        box(0xe4b244,-12,55.4,9,.31,4,.32);box(0xe4b244,-12,56,9,2.1,.31,.32);
        box(grey,0,.44,4,3.02,1.03,1.27);
        box(trim,0,1.03,4,3.4,.21,1.63);
        role=39;
        oval(0x384043,0,1.55,4,.52,.52,.48,18);
        for(let i=0;i<13;i++){
            role=i===12?47:27;
            const a=i*Math.PI*2/13;
            oval(i===12?0x5de9c1:0xefad50,.67*Math.sin(a),1.55+.67*Math.cos(a),4.48,.05,.058,.046);
        }
        for(const s of [-1,1])for(let i=0;i<3;i++){
            const x=s*(.87+.28*i);
            role=27;tube(0xffe6aa,x,1.41,4,.054,.047,.55);
            role=47;oval(0xffb051,x,1.77,4,.04,.12,.04);
        }
    }else if(kind==='starslab'||kind==='woodcut'){
        const cave=kind==='starslab';
        role=39;
        box(cave?0x614334:0x573526,0,1.29,0,3.26,3.66,.47);
        if(cave){
            role=48;
            const rock=new T.PlaneGeometry(3,3,28,28);
            const pos=rock.attributes.position;
            for(let i=0;i<pos.count;i++){
                const x=pos.getX(i),y=pos.getY(i);
                pos.setZ(i,.065+.035*Math.sin(5*x+y)+.013*Math.cos(4*y)+.014*random());
            }
            rock.computeVertexNormals();
            part(rock,0xeec499,0,1.535,.245);
            role=39;
            for(const s of [-1,1])for(let i=0;i<6;i++)
                oval(0x875130,1.78*s,i*.58,-.32,.34+.21*random(),.64,.73,10);
        }else{
            role=24;
            box(0xffde9f,0,1.68,.243,2.95,2.04,.064);
            oval(0xf19e32,0,1.85,.29,.43,.43,.028,24);
            for(let i=0;i<25;i++){
                const x=-1.38+i*.114,h=.08+.21*random();
                box(0x634733,x,.7+h*.5,.31,.12,h,.026);
                if(i%4===0)box(0x784128,x,.73+h,.31,.09,.13,.024,0,0,.76);
                const a=i*.913;
                oval(i%3?0x992d17:0x1e1f28,1.23*Math.sin(a),1.85+.68*Math.cos(a),.325,.056,.056,.03);
            }
            box(0x241719,.46,1.28,.315,1.25,.04,.031,0,0,-.17);
            role=47;oval(0x7adfc5,.94,1.17,.339,.073,.073,.042);
        }
    }else if(kind==='visitor'){
        role=40;
        const skin=0x9ca5a1;
        oval(skin,.014,1.455,0,.146,.191,.159,24);
        oval(skin,.065,1.34,0,.081,.09,.067,18);
        for(const s of [-1,1]){
            oval(0x0b1621,.126,1.443,.081*s,.021,.036,.065,20,-s*.3,-s*.32);
            oval(0xd0faff,.144,1.461,.082*s,.005,.006,.008);
        }
        role=41;
        oval(0x466775,0,.993,0,.119,.391,.174,19);
        for(const s of [-1,1]){
            role=43;
            branch(skin,[0,1.22,.131*s],[.064,.627,.229*s],.046,.023);
            oval(skin,.075,.59,.229*s,.041,.087,.022);
            role=42;
            branch(0x344653,[0,.78,.08*s],[0,.058,.094*s],.073,.036);
            oval(0x27343a,.051,.056,.091*s,.101,.054,.053);
        }
    }else if(kind==='portal'){
        role=39;
        const shaft=new T.CylinderGeometry(9.92,4.1,8,64,1,true);
        const ix=shaft.index.array;
        for(let i=0;i<ix.length;i+=3)[ix[i],ix[i+1]]=[ix[i+1],ix[i]];
        shaft.computeVertexNormals();
        part(shaft,0x1a4652,0,-3.73,0);
        tube(0x172b32,0,-7.65,0,4.35,4.35,.24,64);
        for(let i=0;i<32;i++){
            const a=i*Math.PI/16;
            box(0x4c7180,10.15*Math.sin(a),.33,10.15*Math.cos(a),1.96,.79,1.04,0,a);
        }
        for(let i=0;i<7;i++){
            role=47;
            part(new T.TorusGeometry(9.51-i*.86,.068,6,64),0x51cfe6,0,.39-i*1.11,0,Math.PI/2);
        }
    }else if(/^(block|distant|hall)-/.test(kind)){
        const [type,style,count]=kind.split('-'),publicHall=type==='hall',near=type!=='distant';
        const round=['round','camp','dome'].includes(style),tower=style==='spire';
        const stone=({terrace:0xc79568,step:0xc89357,spire:0x9eaeae,round:0xcfc29e,
            hall:0x955330,camp:0xddc395,dome:0xe3c4a4})[style];
        const roof=style==='dome'||tower?0x348782:style==='camp'?0xe4c6a1:0x813a29;
        role=20;
        const size=publicHall?1.31:1;
        const build=(x,z,h)=>{
            const r=7.6*size;
            if(round)tube(stone,x,h*.5,z,r,r*.93,h,near?20:8);
            else box(stone,x,h*.5,z,r*2,h,r*1.79);
            if(!near){
                role=21;
                if(style==='hall'){
                    for(const s of [-1,1])box(roof,x+s*r*.54,h+2,z,r*1.39,.53,1.99*r,0,0,-s*.63);
                }else if(round||tower)tube(roof,x,h+1.79,z,r*1.04,tower?.66:r*.48,3.8,8);
                else box(roof,x,h,z,2.07*r,.58,r*1.86);
                return;
            }
            role=21;
            if(style==='dome'||tower){
                oval(roof,x,h,z,r*.95,r*.91,r*.95,20);
                tube(0xb7924d,x,h+r,z,.24,.048,3,8);
            }else if(style==='step'){
                for(let j=0;j<4;j++)box(stone,x,h+.75+j*1.43,z,r*(1.71-.37*j),1.53,r*(1.57-.35*j));
            }else if(style==='hall'){
                for(const s of [-1,1])box(roof,x+s*r*.54,h+2,z,r*1.39,.47,1.99*r,0,0,-s*.63);
            }else if(round)tube(roof,x,h+1.36,z,r*1.13,.37,3.8,20);
            else box(roof,x,h,z,2.1*r,.46,1.9*r);
            role=24;
            for(let j=0;j<4;j++){
                const a=j*Math.PI/2,d=round?.991:j%2?1.006:.903;
                const front=(c,u,y,w,l,depth,project=0)=>{
                    const v=(round?Math.sqrt(Math.max(.001,r*r-u*u)):r)*d+project;
                    box(c,x+u*Math.cos(a)+v*Math.sin(a),y,z-u*Math.sin(a)+v*Math.cos(a),w,l,depth,0,a);
                };
                const floors=publicHall?2:Number(count||1);
                const door=publicHall?3.9:2.24;
                front(0x372318,0,door*.5,1.56,door,.3);
                front(0xaf8450,0,door,2.1,.23,.55);
                for(const sign of [-1,1])front(wood,sign*.84,door*.5,.16,door,.36);
                // Project the head, hinges and handle beyond the door skin.
                // All details are part of the building's instanced geometry.
                const reveal=round?.14:0;
                for(let q=0;q<3;q++){
                    front(0x563928,0,door*(.17+.32*q),1.52,.083,.05,.164+reveal);
                }
                role=27;
                front(0xc2863c,.49,1.04,.094,.28,.078,.208+reveal);
                front(0xe4b352,.49,1.04,.17,.055,.076,.24+reveal);
                role=20;
                for(let i=0;i<2;i++)front(i?cream:stone,0,.063+i*.115,2.52-i*.32,.127,1.2-.48*i,.31);
                if(round||tower){
                    // voussoirs follow the arch, with a projecting keystone
                    for(let i=-4;i<=4;i++){
                        const t=i*.328,u=.94*Math.sin(t),y=door+.97*Math.cos(t);
                        const v=r*d+.1;
                        box(i?stone:cream,x+u*Math.cos(a)+v*Math.sin(a),y,z-u*Math.sin(a)+v*Math.cos(a),
                            .316,i?.24:.42,.39,0,a,-t);
                    }
                }
                role=24;
                for(let level=0;level<floors;level++){
                    const y=(level+.49)*h/floors;
                    if(!round)front(wood,0,(level+1)*h/floors-.11,r*2.08,.22,.35);
                    for(const sign of [-1,1])for(let q=1;q<=2;q++){
                        const u=q*sign*r*.34;
                        role=(level+j+q+(sign>0?1:0))%5===0?47:24;
                        front(role===47?0xf9a347:0x273337,u,y,1.21,1.64,.42);
                        role=24;
                        front(wood,u,y,.084,1.73,.46);
                        front(wood,u,y+.21,1.26,.092,.48);
                        front(0xcca875,u,y-.88,1.55,.15,.61);
                        front(wood,u,y+.88,1.51,.13,.55);
                        // Hinged shutters on timber courts, carved stone
                        // surrounds on temples. Leave the lit panes exposed.
                        const timber=style==='hall'||style==='terrace';
                        role=timber?24:20;
                        for(const edge of [-1,1]){
                            if(round&&q===2)continue;
                            front(timber?0x573626:stone,u+edge*.679,y,.126,1.76,.49);
                            if(timber&&q===1){
                                front(style==='hall'?0x36554b:0x834328,u+edge*.965,y,.421,1.64,.24);
                                for(const t of [-1,1])front(0x43281c,u+edge*.965,y+.52*t,.43,.075,.29);
                            }
                        }
                        role=24;
                        if(style==='hall')front(0x492c1b,u+sign*1.26,y,.21,3.81,.36);
                        if(q===2&&!round&&(level+j+(sign>0?1:0))%3===0){
                            front(0x794329,u,y-.749,1.24,.25,.36,.25);
                            role=7;
                            for(let t=-1;t<=1;t++){
                                const sx=x+(u+t*.34)*Math.cos(a)+(r*d+.34)*Math.sin(a);
                                const sz=z-(u+t*.34)*Math.sin(a)+(r*d+.34)*Math.cos(a);
                                fan(t?1:12,t?0x577733:0xd77969,[sx,y-.68,sz],
                                    [sx+.099*Math.sin(a),y-.26+.088*t,sz+.099*Math.cos(a)],.28,.2,.11);
                            }
                            role=24;
                        }
                    }
                }
            }
            role=20;
        };
        if(publicHall){
            build(0,0,11);
            for(let i=-4;i<=4;i++)tube(0xeee1c1,2.31*i,4.2,11,.59,.45,8.4,16);
            box(stone,0,8.5,11,21.5,1.2,4.1);
            for(let i=0;i<6;i++)box(stone,0,i*.16,15-i*.62,23,.32,1.54);
        }else{
            // A street house with a recessed rear wing and an open court.
            build(0,-5,3.8*Number(count||1));
            role=20;
            box(stone,-6.7,2.22,7.44,9.4,4.44,10.3);
            role=21;
            if(round||tower)tube(roof,-6.7,5.37,7.44,6.38,1.08,2.6,10);
            else box(roof,-6.7,4.59,7.44,10.48,.5,11.09,0,0,.12);
            if(near){
                role=24;
                for(let i=-1;i<=1;i++)box(0x34281a,-6.7+i*2.7,2.29,12.64,1.35,2.3,.19);
                for(const s of [-1,1])box(wood,s*7.52,2.84,-11.7,.32,5.68,.37);
            }
        }
    }else if(kind.startsWith('vault-')||kind.startsWith('pillar-')){
        // A swept, closed rock cross-section provides both the ceiling and
        // the outer crest. The terrain itself remains a single-valued bed.
        const vault=kind.startsWith('vault'),ice=kind.endsWith('ice'),rust=kind.endsWith('rust');
        role=ice?34:39;
        const colour=ice?0xb7dcf3:rust?0xbb7041:0x716b61;
        const span=vault?64:26,sides=44;
        const geo=new T.PlaneGeometry(1,1,sides,span),p=geo.attributes.position;
        for(let i=0;i<=span;i++){
            const t=i/span,a=Math.PI*t;
            const band=.47*Math.sin(29*t)+.21*Math.sin(65*t)+.06*Math.sin(143*t);
            for(let j=0;j<=sides;j++){
                const w=j/sides*Math.PI*2,c=Math.cos(w),s=Math.sin(w);
                const chip=.36*Math.sin(7*w+3*t)+.19*Math.sin(13*w+8*t)+.11*random();
                const signed=x=>Math.sign(x)*Math.abs(x)**.49;
                const fracture=.46*Math.floor(4.4*Math.sin(6*w+1.6*t))+.23*Math.floor(3.1*Math.sin(21*w+9*t));
                const f=band+chip+.45*fracture;
                let x,y,z;
                if(vault){
                    const radial=16.8+(6.5+f)*signed(c);
                    x=radial*Math.cos(a)+.9*Math.sin(a*4);
                    const roof=ice?1.12:rust?1.36:1.67;
                    y=(roof*radial+1.45*Math.cos(4*a)+2.4*Math.sin(3*a+.6))*Math.sin(a)-3.4;
                    x+=2.08*Math.sin(2.31*a)+.87*Math.sin(6*t+1.23*c);
                    z=signed(s)*((ice?22:rust?13:10)+f+2.2*Math.sin(7*a))+2*Math.sin(3*a);
                    z+=.47*Math.floor(.42*y+chip*.24);
                }else{
                    const r=5.1+f+1.12*Math.sin(2*a)-2.5*t;
                    const top=1-T.MathUtils.smoothstep(t,.89,1);
                    x=signed(c)*r*top+t*1.17;
                    y=t*42-9+chip;
                    z=signed(s)*r*top*.84;
                }
                p.setXYZ(i*(sides+1)+j,x,y,z);
            }
        }
        geo.computeVertexNormals();part(geo,colour,0,0,0);
    }else if(kind==='racer'){
        // A low saddle behind two independent ducted fans. +X is the nose.
        const steel=0x51606b,ceramic=0xf5ebcf,copper=0xc47a36,teal=0x13666b;
        role=46;
        oval(teal,0,.81,0,.94,.33,.46,28);
        oval(steel,-.22,.954,0,.71,.24,.374,22);
        oval(0x291e1a,-.06,1.066,0,.56,.14,.27,20);
        oval(ceramic,.51,.968,0,.58,.235,.355,22);
        for(const s of [-1,1]){
            oval(copper,0,.84,s*.412,.78,.073,.064,16);
            branch(steel,[-.39,.93,.27*s],[-.54,1.36,.32*s],.074,.042);
            branch(copper,[.41,1.09,.21*s],[.25,1.27,.19*s],.035,.023);
            const z=1.48*s;
            for(const h of [.72,1.02]){
                branch(steel,[.51,h,.26*s],[2.7,h+.13,z],.086,.053);
                branch(copper,[.51,h+.08,.26*s],[2.74,h+.19,z],.022,.025);
            }
            const duct=(x,r,tip,l,c)=>tube(c,x,1.04,z,r,tip,l,32,0,0,-Math.PI/2);
            duct(3.21,.405,.49,1.93,teal);
            duct(2.23,.32,.418,.46,steel);
            duct(3.64,.498,.51,.59,ceramic);
            duct(4.21,.516,.46,.25,copper);
            for(const x of [2.04,2.38,2.63,3.37,3.94,4.27]){
                const r=x<2.2?.36:x<3?.452:.514;
                duct(x,r,r,.062,steel);
            }
            for(let i=0;i<12;i++){
                const a=i*Math.PI/6;
                box(i%3?steel:copper,2.59,1.04+.43*Math.cos(a),z+.43*Math.sin(a),.58,.072,.049,a);
            }
            role=47;duct(1.989,.307,.294,.06,0x55efff);
            role=46;duct(1.952,.164,.164,.047,steel);
            role=47;duct(1.926,.103,.106,.022,0xffddb5);
            role=46;
            box(teal,3.06,1.42,z+.29*s,.91,.46,.069,s*.66,0,.26);
        }
    }else if(kind==='mount'){
        astronomer(true,{part,branch,tube,oval,random,material:r=>role=r,seat:v=>recline=v},true);
    }else if(kind==='citizen'||kind==='merlin'||kind==='broom'){
        // Linen drape in elliptical cross sections. Roles 40..44 split
        // skin, fabric, sandals and the two articulated limbs at the hips.
        const wizard=kind!=='citizen';
        // Swept limb cross sections. Rows carry height, two radii and
        // centre offsets, so elbows, calves and shoulders remain joined.
        function sweep(c,rows,s,fold=0){
            const g=new T.LatheGeometry(rows.map(([y,r])=>new T.Vector2(r,y)),18);
            const p=g.attributes.position;
            for(let i=0;i<p.count;i++){
                const [y,a,b,x,z]=rows[i%rows.length],angle=Math.atan2(p.getX(i),p.getZ(i));
                const wave=1+fold*(Math.sin(angle*7+y*9)+.6*Math.cos(angle*5-y*12));
                p.setXYZ(i,x+a*Math.sin(angle)*wave,y,z*s+b*Math.cos(angle)*wave);
            }
            g.computeVertexNormals();part(g,c,0,0,0);
        }
        const skin=0xcf956f,hair=wizard?0xd5ccaf:0x39251d,sandal=0x59321f;
        // Front portrait projection with a modelled brow, sockets, nose,
        // upper lip and jaw. The profile closes continuously at the ears.
        role=45;
        const rows=46;
        const head=new T.LatheGeometry(Array.from({length:rows+1},(_,i)=>
            new T.Vector2(.1,1.446+i*.288/rows)),60);
        const hp=head.attributes.position,st=head.attributes.uv;
        for(let i=0;i<hp.count;i++){
            const y=hp.getY(i),h=(y-1.446)/.288;
            const angle=Math.atan2(hp.getZ(i),hp.getX(i)),f=Math.cos(angle);
            const r=Math.pow(Math.max(.00001,Math.sin(h*Math.PI)),.38);
            const z=.087*Math.sin(angle)*r*(.78+.22*T.MathUtils.smoothstep(h,.08,.45));
            const hill=(dy,w,d)=>Math.exp(-((y-dy)**2/(d*d)+z*z/(w*w)));
            const sockets=Math.exp(-(((Math.abs(z)-.034)/.017)**2+((y-1.596)/.011)**2));
            const feature=.022*hill(1.553,.014,.014)+.014*hill(1.577,.01,.036)+.007*hill(1.515,.03,.009)
                +.01*hill(1.48,.032,.019)+.006*hill(1.613,.066,.013)-.007*sockets;
            const x=.017+.104*f*r+.045*(1-r)*(1-h)+feature*Math.max(0,f);
            hp.setXYZ(i,x,y,z);
            st.setXY(i,.512+z/.247,(1.713-y)/.269);
        }
        head.computeVertexNormals();part(head,skin,0,0,0);
        role=40;
        oval(hair,-.009,1.685,0,.115,.065,.096,24);
        oval(hair,-.052,1.629,0,.068,.091,.088,18);
        for(let i=0;i<22;i++){
            const t=i/21-.5,z=.172*t,d=.014*Math.cos(t*9);
            const path=new T.CatmullRomCurve3([
                new T.Vector3(.076-2.6*z*z,1.658-.24*z*z,z),
                new T.Vector3(.04,1.728+d,z*1.04),
                new T.Vector3(-.052,1.73+d,z*1.04),
                new T.Vector3(-.115+3.1*z*z,1.598+random()*.043,z*.95)]);
            part(new T.TubeGeometry(path,6,.009+random()*.009,5,false),
                wizard?hair:i%4?0x31221b:0x493122,0,0,0);
        }
        tube(skin,0,1.426,0,.072,.054,.163,16);
        if(wizard)astronomer(kind==='broom',{part,branch,tube,oval,random,material:r=>role=r,seat:v=>recline=v});
        else{
            for(const s of [-1,1]){
                oval(skin,.003,1.566,.082*s,.019,.032,.012,12);
                oval(0xa5654a,.011,1.568,.092*s,.009,.018,.004,10);
                role=42;
                sweep(0x584033,[[.085,.052,.045,.009,.102],[.168,.047,.045,0,.101],
                    [.32,.064,.057,-.014,.1],[.457,.059,.055,-.002,.097],[.53,.066,.059,.013,.096],
                    [.65,.078,.073,.005,.099],[.86,.098,.091,0,.095]],s,.035);
                sweep(sandal,[[.015,.145,.058,.052,.102],[.039,.146,.059,.052,.102],
                    [.078,.129,.054,.047,.102],[.124,.068,.054,.011,.102],[.177,.054,.05,0,.101],
                    [.32,.069,.061,-.013,.1],[.37,.071,.066,-.009,.1]],s,.017);
                for(const y of [.139,.324,.351])tube(0x9b6b3b,-.004,y,s*.1,.074,.073,.012,16);
                role=43;
                sweep(skin,[[.754,.031,.023,.09,.248],[.8,.038,.029,.08,.251],
                    [.939,.054,.045,.039,.249],[1.028,.051,.041,.002,.245],
                    [1.12,.06,.052,.003,.232],[1.25,.066,.061,0,.213]],s);
                sweep(0x553623,[[.773,.039,.034,.086,.25],[.872,.052,.044,.061,.251],
                    [.93,.058,.047,.04,.249]],s,.026);
                for(const [x,y,z] of [[.084,.787,.251],[.042,.92,.249]])tube(0xc39651,x,y,z*s,
                    y<.8?.042:.056,y<.8?.041:.055,.012,14,0,0,.29);
                sweep(cream,[[1.093,.079,.065,.003,.238],[1.119,.08,.071,0,.234],
                    [1.175,.083,.073,0,.23],[1.231,.095,.073,0,.22],[1.32,.097,.083,0,.191],
                    [1.373,.071,.06,.003,.164],[1.4,.039,.028,0,.131]],s,.048);
                for(const y of [1.097,1.123])tube(0x865131,0,y,s*.237,.081,.082,.012,16);
                oval(skin,.094,.73,.247*s,.044,.052,.024,14,0,0,.13);
                for(let j=0;j<4;j++){
                    const x=.065+.018*j,d=.006*Math.abs(1-j);
                    branch(skin,[x,.724,.247*s],[x+.009,.662+d,.235*s],.011,.008);
                    branch(skin,[x+.009,.662+d,.235*s],[x+.003,.651+d,.22*s],.008,.006);
                }
                branch(skin,[.12,.756,.248*s],[.141,.694,.223*s],.015,.009);
                role=40;
            }
            role=41;
            const rings=[[.535,.218,.268],[.57,.218,.268],[.69,.195,.251],[.95,.157,.211],
                [1.01,.148,.197],[1.08,.162,.213],[1.29,.152,.213],[1.371,.118,.185],[1.431,.075,.09]];
            const robe=new T.LatheGeometry(rings.map(([h,r])=>new T.Vector2(r,h)),48);
            const p=robe.attributes.position;
            for(let i=0;i<p.count;i++){
                const [y,rx,rz]=rings[i%rings.length],a=Math.atan2(p.getX(i),p.getZ(i));
                const fold=.037*Math.sin(a*16+1.5*y)+.026*Math.cos(a*11-y*2.7);
                p.setXYZ(i,rx*(1+fold)*Math.sin(a),y+.015*Math.sin(a*3+2*y),rz*(1+fold)*Math.cos(a));
            }
            robe.computeVertexNormals();part(robe,cream,0,0,0);
            role=44;
            sweep(sandal,[[.982,.167,.224,0,0],[1.004,.166,.222,0,0],[1.043,.161,.216,0,0]],1);
            for(const y of [.986,1.039])sweep(0xd0a361,[[y,.168,.226,0,0],[y+.005,.168,.226,0,0]],1);
            box(sandal,.11,.921,-.172,.119,.145,.067,0,.44);
            box(0x98603c,.121,.966,-.18,.124,.057,.073,0,.44);
            oval(0xe4be6c,.153,.944,-.213,.013,.013,.01);
            tube(0x775227,0,1.411,0,.112,.088,.035,24);
            oval(0xdbae51,.165,1.014,0,.014,.036,.047,16);
            // Woven trim follows the drape instead of crossing the torso.
            for(const side of [-1,1]){
                const sash=new T.PlaneGeometry(1,1,7,30),v=sash.attributes.position;
                for(let i=0;i<v.count;i++){
                    const a=(i%8)/7-.5,t=Math.floor(i/8)/30;
                    const z=-.192+.394*t+.038*a;
                    const y=1.383-.346*t+.097*a;
                    const x=Math.sqrt(Math.max(.001,.043-z*z))*(.87+.02*Math.cos(a*17));
                    v.setXYZ(i,side*x,y,z);
                }
                sash.computeVertexNormals();part(sash,0x972d26,0,0,0);
            }
            for(const y of [.57,.592])tube(0x9d542c,0,y,0,.222,.222,.011,32);
            oval(0xe5bc69,.137,1.345,-.169,.036,.03,.035,16);
        }
    }else if(kind.startsWith('legend-')){
        monumentMesh(kind.slice(7),{box,oval,tube,branch,shaft,material:r=>role=r});
    }else if(kind.startsWith('ship-')){
        shipyard(kind.slice(5),{T,box,tube,branch,oval,part,material:r=>role=r});
    }else if(kind.startsWith('civic-')){
        monument(kind.slice(6),{box,tube,oval,part,random,material:r=>role=r});
    }else if(kind.startsWith('crown-')){
        // Multi-plane impostors stay fixed in world space. A crown cross
        // section keeps it visible in a vertical flyover and in sun maps.
        const type=kind.slice(6),tall=type==='poplar',pine=type==='pine',palm=type==='palm';
        const height=pine?10:tall?11:type==='jungle'?10:palm?7:6.7;
        const radius=pine?2.54:tall?1.44:type==='jungle'?4.56:palm?3:3.56;
        const c=pine?0x405e34:tall?0x60843e:0x55722e;
        if(palm){
            role=33;tube(wood,0,3.33,0,.24,.093,7.3,6);
            role=9;
            for(let i=0;i<11;i++){
                const q=i*2.4,x=Math.cos(q),z=Math.sin(q);
                spray(3,c,t=>[x*3*t,7+2.6*t-(2.3+i%3)*t*t,z*3*t],[-z*.84,0,x*.84],2);
            }
        }else{
            role=9;
            for(let i=0;i<3;i++){
                const q=i*1.0472,x=Math.cos(q),z=Math.sin(q);
                spray(pine?6:7,c,t=>[0,height*t*(1+.035*i)-.16,0],
                    [radius*x,0,radius*z],1,.14);
            }
            const y=height*(pine?.41:.73);
            spray(pine?0:1,c,t=>[0,y+.34*Math.sin(3.14*t),(2*t-1)*radius],[radius,0,0],2);
        }
    }else if(['scree','frost','pebbles'].includes(kind)){
        // The small fragments follow a fan below the larger core.
        const winter=kind==='frost',sand=kind==='pebbles';
        role=winter?34:39;
        for(let i=0;i<6;i++){
            const t=2.4*i,r=i?.18+.4*random():0,s=i?.023+.097*random():.24;
            const size=s*(winter?2.36:sand?.78:1);
            const g=new T.IcosahedronGeometry(1,0);
            const p=g.attributes.position;
            for(let j=0;j<p.count;j++){
                const x=p.getX(j),y=p.getY(j),z=p.getZ(j);
                p.setXYZ(j,x+.31*y+.09*z,y+.12*Math.sin(6*x+z*2),z-.29*x);
            }
            g.scale(size*1.3,size*(winter?.96:.61),size*.87);g.computeVertexNormals();
            part(g,winter?(i%2?0xaac7d2:0xdeeff1):sand?(i%2?0xbf9470:0xc2a17d):
                (i%2?0x766658:0x968673),r*Math.sin(t),-.009,r*Math.cos(t),0,t);
        }
    }else if(['straw','tuft','rush'].includes(kind)){
        role=16;
        const straw=kind==='straw',reed=kind==='rush';
        const h=reed?.87:straw?.56:.41;
        const tint=straw?0xb89c54:reed?0x687a42:0x77873e;
        tuft(0,0,h,reed?.42:.335,.91,tint,straw?11:5,1);
        // A low fringe hides the star-shaped contact of crossed cards.
        for(let i=0;i<(straw?2:3);i++){
            const a=i*2.4,u=Math.cos(a),v=Math.sin(a),l=h*(.41+.36*random());
            spray(straw?11:5,tint,t=>[.32*u-.14*v*t*t,l*t-.04,.32*v+.14*u*t*t],
                [.352*u,0,.352*v],1);
        }
    }else if(kind==='sprigs'){
        role=16;
        for(let i=0;i<29;i++){
            const x=random()-.5,z=random()-.5,h=.17+.23*random(),a=random()*6.28;
            leaf(i%4?0x708735:0xbac264,[x,-.03,z],[x+.126*Math.sin(a),h,z+.12*Math.cos(a)],.006+random()*.008);
        }
        role=32;
        for(let i=0;i<3;i++){
            const x=.2*random(),z=.14*random(),h=.31+.23*random();
            branch(0x47612e,[x,0,z],[x+.08,h,z+.06],.006,.002);
            // Small flowers carry a bowl of overlapping, folded petals,
            // a separate pollen disc and two lanceolate leaves at the nodes.
            const petals=[9,7,5][i],tone=[0xfff6dc,0xeea236,0xb79aea][i];
            for(let j=0;j<petals;j++){
                const a=j*2*Math.PI/petals+i,r=.037+.009*Math.sin(13*a+.1);
                leaf(tone,[x+.08,h,z+.06],[x+.08+r*Math.cos(a),h+.014+.009*Math.sin(a),z+.06+r*Math.sin(a)],.014);
            }
            oval(0xe19722,x+.08,h+.013,z+.06,.014,.009,.014,6);
            for(const sign of [-1,1]){
                const t=.51+.14*sign;
                leaf(0x6a913b,[x+.08*t,h*t,z+.06*t],[x+.08*t+.096*sign,h*t+.078,z+.098],.024);
            }
        }
    }else if(kind==='thicket'){
        for(let i=0;i<9;i++){
            const a=2.4*i,h=.51+random()*.77,u=Math.sin(a),v=Math.cos(a);
            role=33;
            branch(wood,[0,-.08,0],[.59*u,h,.59*v],.031,.007);
            role=7;
            for(let j=0;j<6;j++){
                const t=.39+j*.115,b=2.4*j+a,l=.32+random()*.23;
                const origin=[.59*u*t,h*t,.59*v*t];
                fan(2,[0x37542a,0x557a36,0x719342][j%3],origin,
                    [origin[0]+l*Math.sin(b),origin[1]+.09+random()*.24,origin[2]+l*Math.cos(b)],.21,.56*Math.sin(3*b));
            }
        }
    }else if(kind==='relic'){
        role=20;
        for(let i=0;i<5;i++){
            const s=i?random()*.49+.21:1;
            box(i%2?0xc1ac8e:0xaf9879,i?random()*2-1:0,s*.14,i?random()*2-1:0,
                1.14*s,.59*s,.79*s,random()*.43,random()*2,random()*.27);
        }
    }else if(kind==='obelisk'){
        role=20;
        for(let i=0;i<3;i++)box(rock,0,i*.32,0,3.2-.51*i,.41,3.2-.51*i);
        tube(0xcd9663,0,5.1,0,1.22,.71,8.6,4,0,.785);
        role=27;tube(0xdfad56,0,10,0,.71,0,1.23,4,0,.785);
    }else if(kind==='urns'){
        for(let i=0;i<3;i++){
            const x=i*.49-.49,z=i===1?.26:0,s=[.69,1.,.53][i];
            const c=[0xbd6b40,0xb87a51,0xa95333][i];
            role=29;
            const profile=[[.1,0],[.11,.07],[.23,.37],[.234,.5],[.18,.58],[.09,.64],
                [.073,.81],[.108,.82],[.108,.85],[.067,.85],[.058,.79],[.06,.56]];
            part(new T.LatheGeometry(profile.map(([r,y])=>new T.Vector2(r*s,y*s)),14),c,x,0,z);
            for(const sign of [-1,1])
                part(new T.TorusGeometry(.117*s,.018*s,5,12).scale(.61,1.29,1),
                    c,x+sign*.144*s,.644*s,z,0,0,-.42*sign);
        }
    }else if(kind==='pavers'){
        role=23;
        // The paving shader already resolves individual stone courses.
        // Overlapping faces on top of a second slab flickered at low angles.
        box(0xc8b699,0,.026,0,3.24,.32,1.884);
    }else if(kind==='fern'){
        // Full pinnae come from the image. Real folds remain along the
        // rachis, preserving the silhouette even from the side.
        role=7;
        for(let i=0;i<11;i++){
            const angle=2.4*i,x=Math.cos(angle),z=Math.sin(angle),age=(i+.3)/11;
            const r=.18+.43*age,h=(.76-.26*age)*(.84+.3*random());
            const stem=t=>[r*x*t,h*t*(1.72-(.75+.76*age)*t)-.015,r*z*t];
            spray(9,i%2?0x6a8c32:0x425f28,stem,[z*.181,.034*Math.sin(i),-x*.181],7,.33);
        }
    }else if(kind==='sorrel'){
        role=7;
        for(let i=0;i<6;i++){
            const a=i*2.4,x=Math.cos(a),z=Math.sin(a);
            fan(10,0x597733,[0,-.013,0],[.14*x,.11+.135*random(),.14*z],.11,.32*Math.cos(i),.19);
        }
    }else if(kind==='rosette'){
        role=7;
        for(let i=0;i<15;i++){
            const a=i*2.4,x=Math.cos(a),z=Math.sin(a),s=Math.sqrt((i+.5)/15);
            const stem=t=>[x*s*t,(1.48-.34*s)*t*(1.-s*.87*t*t)-.04,z*s*t];
            spray(4,i%2?0x31582c:0x748e33,stem,[z*.246,.048*Math.cos(i),-x*.246],4,.31);
        }
    }else if(kind==='sward'){
        role=16;
        for(let i=0;i<14;i++){
            const a=i*2.4,r=1.44*Math.sqrt(random()),h=.16+random()*.21;
            tuft(r*Math.cos(a),r*Math.sin(a),h,.18+h*.39,a,i%2?0x788839:0x637039);
        }
    }else if(['pine','broad','poplar','jungle','palm'].includes(kind)){
        const palm=kind==='palm',pine=kind==='pine',tall=kind==='poplar',jungle=kind==='jungle';
        const height=palm?7:pine?10:tall?11:jungle?9:5.7;
        const trunk=new T.CylinderGeometry(pine?.021:.085,.24,height*1.1,20,16);
        const bark=trunk.attributes.position;
        for(let i=0;i<bark.count;i++){
            const x=bark.getX(i),z=bark.getZ(i),t=bark.getY(i)/height+.44;
            const a=Math.atan2(z,x);
            const flare=1+Math.exp(-Math.abs(t)*14)*(.44+.32*Math.sin(a*5.))+.049*Math.sin(a*7.+t);
            bark.setXYZ(i,x*flare+.074*Math.sin(5*t),bark.getY(i),z*flare+.049*Math.sin(t*9.));
        }
        trunk.computeVertexNormals();
        part(trunk,wood,0,height*.44,0);
        for(let i=0;i<5;i++){
            const a=i*2.4;
            const x=Math.cos(a),z=Math.sin(a);
            const knee=[x*.32,.091+.058*Math.cos(4*a),z*.32];
            branch(wood,[0,.69+.26*Math.cos(a),0],knee,.151,.093);
            branch(wood,knee,[x*.88,-.169,z*.88],.098,.023);
            branch(wood,knee,[x*.55+z*.26,-.125,z*.55-x*.26],.057,.011);
        }
        if(palm){
            role=7;
            for(let i=0;i<19;i++){
                const a=i*2.4,x=Math.cos(a),z=Math.sin(a);
                const age=i/18,r=1.45+age*1.66+.23*random();
                const along=t=>[-.07+r*x*t,6.93+(3.87-.98*age)*t-(1.4+4.05*age)*t*t,r*z*t];
                spray(3,i>16?0x8c792a:i%2?0x557831:0x86a33c,along,[-z*.84,0,x*.84],6,.49);
            }
        }else if(pine){
            role=6;
            for(let i=0;i<5;i++){
                const a=i*2.4,x=Math.cos(a),z=Math.sin(a);
                fan(0,0x597531,[-.064,8.7,0],[.16*x,10.47-.084*i,.16*z],.43,.2);
            }
            for(let j=0;j<12;j++)for(let i=0;i<8;i++){
                const angle=i*2.4+j*.81+.29*Math.sin(j+5*i),x=Math.cos(angle),z=Math.sin(angle);
                const y=.96+j*.754+.66*random(),w=(10.48-y)*(.184+.162*random());
                const paint=[0x4c652e,0x426434,0x678441,0x275335][(j+i)%4];
                const drop=(.19+.44*random())*w;
                const along=t=>[.074*Math.sin(.5*y)+x*w*t,y+.18-drop*t+.28*w*t*(t-.95),.049*Math.sin(.9*y)+z*w*t];
                if(i%2===0&&j<7){
                    role=0;branch(wood,along(0),along(.78),.043,.009);role=6;
                }
                spray(0,paint,along,[z*w*.452,.08*w*Math.sin(angle*4),-x*w*.452],2,.44);
                // Drooping secondary shoots on alternating sides of the limb.
                for(const sign of [-1,1]){
                    const a=along(.32+.19*random()),b=along(.83+.17*random());
                    b[0]+=sign*z*w*.225;b[2]-=sign*x*w*.225;b[1]-=w*(.14+.26*random());
                    fan(0,paint,a,b,.237*w,sign*.77);
                }
            }
        }else{
            for(let j=0;j<12;j++){
                const a=j*2.4,u=Math.cos(a),w=Math.sin(a),f=(j+.5)/12;
                const y=height*((tall?.29:.58)+(tall?.72:.46)*f);
                const r=(tall?.68:jungle?3.43:2.4)*Math.sin(Math.PI*(.34+.66*f));
                const x=r*u,z=r*w;
                role=0;
                const elbow=[x*.49+.16*w,y-.47-.23*f,z*.49-.16*u];
                branch(wood,[0,y-1.6,0],elbow,.116,.068);
                branch(wood,elbow,[x,y,z],.069,.029);
                const fork=[x*.80+.41*w,y+.23,z*.80-.41*u];
                branch(wood,elbow,fork,.052,.014);
                role=7;
                for(let i=0;i<4;i++){
                    const angle=a+i*2.39;
                    fan(tall?8:jungle?2:1,0x719240,fork,
                        [fork[0]+.51*Math.sin(angle),fork[1]+.28+.17*Math.sin(angle),fork[2]+.51*Math.cos(angle)],.33,.4,.18);
                }
                role=1;
                const m=tall?.63:jungle?1.64:1.15;
                const paint=[0x497329,0x2d5a28,0x547e31,0x698c2f][j%4];
                role=7;
                for(let k=0;k<22;k++){
                    const a=k*2.4,b=m*(.72+random()*.72),dx=b*Math.cos(a),dz=b*Math.sin(a);
                    const offset=(random()-.38)*m*(tall?3.5:1.75);
                    const tip=[x+dx,y+offset,z+dz];
                    const root=[x+dx*.08,y-.16*m,z+dz*.08];
                    if(k%6===0){
                        role=0;branch(wood,[x,y,z],root,.033,.011);role=7;
                    }
                    fan(tall?8:jungle?2:1,k%3?paint:0x7d9b3a,root,tip,m*(.52+.22*random()),
                        .92*Math.sin(a*3.1),k%3===0?.34:0);
                }
            }
        }
    }else if(kind==='cactus'){
        tube(0x598042,0,1.08,0,.18,.13,2.38);
        for(const s of [-1,1]){
            tube(0x467245,.42*s,1.24+.21*s,0,.105,.093,.88);
            branch(0x547940,[0,.57+.2*s,0],[.42*s,.85+.21*s,0],.112,.105);
            oval(0xd75729,.42*s,1.7+.21*s,0,.082,.07,.07);
            for(let j=0;j<7;j++){
                const a=j*.8976;
                leaf(j%2?0xfbb33d:0xef7444,[.42*s,1.7+.21*s,0],
                     [.42*s+.12*Math.cos(a),1.81+.21*s,.12*Math.sin(a)],.054);
            }
        }
    }else if(kind==='fungi'){
        for(let j=0;j<6;j++){
            const x=random()-.5,z=random()-.5,h=.09+random()*.16;
            tube(cream,x,h*.43,z,.032,.021,h,6);
            oval(j%3?0xb54323:0x983f1a,x,h,z,.112,.063,.112,8);
            for(let i=0;i<5;i++)oval(white,x+.064*Math.sin(i*2.4),h+.052,z+.065*Math.cos(i*2.4),.011,.008,.01,4);
        }
    }else if(kind==='flowers'||kind==='oats'||kind==='dry'){
        role=16;
        const oats=kind==='oats',flower=kind==='flowers';
        for(let i=0;i<(oats?8:5);i++){
            const x=random()-.5,z=random()-.5,h=(oats?.97:.47)*(.63+.52*random());
            tuft(x,z,h,oats?.28:.24,2.4*i,flower?0x739045:0xb89a46,flower?12:11);
        }
    }else if(kind==='vine'||kind==='vine-mid'||kind==='vine-far'){
        vine(kind,{part,tube,branch,material:r=>role=r,random});
    }else if(kind==='wall'){
        for(let j=0;j<4;j++)for(let i=0;i<4;i++){
            box([0x917d69,0xb7a58d,0x817566][(i+j)%3],i*.48-.79+j%2*.136,.215*j,.02*random(),.476,.218,.44+random()*.11,0,random()*.11,random()*.04);
        }
    }else if(kind==='ice'){
        for(let i=0;i<7;i++){
            const size=.41+random()**2*1.16;
            const ice=new T.IcosahedronGeometry(1,1);
            const pos=ice.attributes.position;
            for(let k=0;k<pos.count;k++){
                const x=pos.getX(k),z=pos.getZ(k),y=pos.getY(k);
                pos.setXYZ(k,1.58*x+.43*y,Math.min(.57+.36*x,y)+.14*Math.sin(z*5.+x),.83*z-.21*y);
            }
            ice.scale(size,size,size).computeVertexNormals();
            part(ice,i%3?0xc1e1ed:0x84b9d1,random()*4-2,.14,random()*3-1.5,.18,random()*2,.14);
        }
    }else if(kind==='pyramid'||kind==='temple'){
        const step=kind==='temple',levels=step?9:39;
        for(let i=0;i<levels;i++){
            const half=15*(1-i/(step?13:levels)),h=step?1.24:.476;
            tube(step?0x948267:i%2?0xd9a363:0xe5b579,0,i*h+.14,0,half*1.414,(half-(step?.14:.34))*1.414,h+.045,4,0,Math.PI/4);
        }
        if(step){
            box(rock,0,12.5,0,8,4,6);
            box(0x281e17,0,12.15,3.015,2.25,3.45,.12);
            box(0x80715a,0,14.55,0,9,.65,7);
            for(let j=0;j<42;j++)box(0xb09d78,0,.257*j,18-j*.32,4,.34,.38);
            for(const s of [-1,1])box(rock,s*2.27,5.32,11.44,.55,.72,17.92,.68);
        }else{
            // The entrance sits on a sloping course, clear of the steps.
            box(0x37221c,0,1.19,14.21,1.77,3.72,.59,-.68);
            for(const s of [-1,1]){
                box(0x258587,s*1.13,1.21,14.31,.48,3.77,.84,-.68);
                box(0xe4ac44,s*1.15,1.41,14.67,.121,3.66,.08,-.68);
            }
            box(cream,0,2.81,13.07,3.94,.53,1.2,-.68);
            oval(0xe4ac44,0,3.04,13.62,.36,.36,.19,16,-.68);
            tube(0xe4ac44,0,18.48,0,1.07,.01,.95,4,0,Math.PI/4);
        }
    }else if(kind==='hellas'){
        for(let i=0;i<4;i++)box(cream,0,i*.32,0,19-i*.81,.38,26-i*.81);
        for(let i=0;i<6;i++)for(let j=0;j<9;j++){
            if(i&&i<5&&j&&j<8)continue;
            const x=(i-2.5)*2.74,z=(j-4)*2.63;
            shaft(white,x,5,z,.71,.535,8);
            tube(0xe4ac44,x,8.35,z,.565,.572,.098,16);
            for(const h of [1.32,8.74]){
                box(cream,x,h,z,1.64,.34,1.64);
                tube(white,x,h<2?h+.21:h-.21,z,.81,.76,.22);
            }
        }
        box(rock,0,4.7,0,9,7.44,15);box(0x46382a,0,4,7.55,2.5,5,.3);
        box(cream,0,9.37,0,16.3,1.03,23.5);
        for(const s of [-1,1]){
            box(0xaa5134,s*4.11,11,0,8.97,.55,24,0,0,-s*.287);
            box(white,s*4.11,10.64,0,8.94,.26,24,0,0,-s*.287);
        }
        // One solid gable instead of overlapping vertical blocks. Blue
        // triglyphs, a central gilded star and a moulding on both elevations.
        const end=new T.Shape();
        end.moveTo(-8.1,0);end.lineTo(8.1,0);end.lineTo(0,2.38);end.closePath();
        part(new T.ExtrudeGeometry(end,{depth:23.1,bevelEnabled:false}),0xba693e,0,9.74,-11.55);
        for(const s of [-1,1]){
            box(white,0,9.83,s*11.78,16.76,.21,.53);
            box(0xe4ac44,0,9.06,s*11.77,16.58,.092,.13);
            for(let i=-5;i<=5;i++){
                box(0x505878,i*1.37,9.4,s*11.8,.51,.61,.16);
                for(const j of [-1,1])box(white,i*1.37+j*.148,9.4,s*11.9,.073,.53,.06);
            }
            for(const sign of [-1,1])box(white,sign*4.05,10.81,s*11.95,8.69,.2,.29,0,0,-sign*.287);
            role=27;
            oval(0xe4ac44,0,10.65,s*11.59,.396,.396,.104,16);
            for(let i=0;i<16;i++){
                const a=i*Math.PI/8;
                box(0xe4ac44,.61*Math.sin(a),10.65+.61*Math.cos(a),s*11.59,.086,i%2?.28:.47,.14,0,0,-a);
            }
            role=0;
        }
        tube(0xaa5134,0,12.25,0,.208,.208,24.21,12,Math.PI/2);
        for(const s of [-1,1]){
            box(cream,1.42*s,4.16,7.65,.32,5.78,.53);
            for(let i=0;i<4;i++){
                box(wood,.63*s,2.15+i*1.21,7.74,1.04,1.06,.112);
                oval(0xe4ac44,.63*s,2.15+i*1.21,7.81,.141,.141,.061);
            }
        }
        box(cream,0,6.99,7.69,3.8,.36,.78);
    }else if(kind==='arches'){
        for(let j=0;j<2;j++)for(let i=-5;i<=5;i++){
            const x=i*4.7,y=j*6.28;
            box(rock,x-2.35,y+1.85,0,1.26,4.15,3.65);
            box(cream,x-2.35,y+3.78,0,1.58,.38,3.86);
            for(let k=0;k<15;k++){
                const a=(k+.5)*Math.PI/15;
                box(k%2?0xc38662:0xd9a880,x+2.06*Math.cos(a),y+3.78+2.06*Math.sin(a),0,.514,.73,3.68,0,0,a-Math.PI/2);
            }
            box(rock,x,y+6.16,0,4.72,.47,3.68);
            if(i===5)box(rock,x+2.35,y+1.85,0,1.26,4.15,3.65);
        }
    }else if(kind==='palace'){
        const turquoise=0x258587;
        box(cream,0,3.65,0,20,7.8,14);
        tube(white,0,8,0,5.7,5.7,2.1,24);
        oval(turquoise,0,9,0,5.64,4.6,5.64,24);
        tube(0xe4ac44,0,13.8,0,.36,0,2.2);
        for(const x of [-10,10])for(const z of [-7,7]){
            tube(cream,x,6.32,z,1.38,.94,13.4,14);
            for(const y of [8.8,11.82,12.82])tube(white,x,y,z,1.44,1.36,.41,14);
            oval(turquoise,x,13.1,z,1.28,1.49,1.28);
            tube(0xeaac38,x,15,z,.14,0,1.85);
        }
        for(let i=-3;i<=3;i++){
            const x=i*2.48,y=i?3.18:4.71;
            box(0x39211a,x,y*.5,7.02,1.75,y,.1);
            oval(0x39211a,x,y,7.02,.87,.91,.086);
            for(let j=0;j<11;j++){
                const a=(j+.5)*Math.PI/11;
                box(j%2?white:turquoise,x+.99*Math.cos(a),y+.99*Math.sin(a),7.15,.33,.238,.32,0,0,a-Math.PI/2);
            }
            for(let j=-2;j<=2;j++)box(0xe4ac44,x+j*.323,y*.51,7.118,.041,y,.061);
            for(let j=1;j<=4;j++)box(0xe4ac44,x,j*y/4,7.122,1.74,.048,.061);
            box(white,x+1.19,3.38,7.09,.24,7,.35);
        }
    }else if(kind==='adobe'||kind==='villa'){
        const villa=kind==='villa';
        const paint=villa?0xeed6aa:0xce935c;
        box(rock,0,-.8,0,8.34,2,6.54);
        box(paint,0,2.66,0,8,5.48,6.2);
        for(const s of [-1,1]){
            if(villa){
                box(red,0,5.93,s*1.64,8.72,.28,3.55,s*.34);
                for(let j=0;j<4;j++)box(cream,0,5.43+j*.25,0,8,.28,6.1-j*1.54);
            }else{
                box(cream,0,5.64,s*3,8.22,.42,.29);
                box(cream,s*3.94,5.64,0,.33,.42,6.23);
            }
            for(let i=0;i<3;i++)for(let j=0;j<2;j++){
                const x=(i-1)*2.56,y=j*2.35+1.54;
                box(0x34281e,x,y,s*3.135,1.08,1.59,.102);
                box(white,x,y+.83,s*3.23,1.38,.16,.28);
                box(wood,x,y,s*3.19,.065,1.59,.07);
                box(wood,x,y+.28,s*3.19,1.08,.085,.07);
            }
        }
        box(wood,0,1.18,3.19,1.36,2.39,.16);
        box(villa?red:0x307079,0,2.64,3.71,2.08,.12,1.38,.27);
    }else if(kind==='house'){
        box(cream,0,1.66,0,8,4.8,6);
        for(const s of [-1,1]){
            box(red,0,4.75,s*1.6,9,.32,3.89,s*.49);
            box(0x3f5855,s*2.45,2.16,3.01,1.13,1.4,.15);
        }
        for(let j=0;j<8;j++)box(cream,0,4+j*.2,0,8,.22,6-j*.72);
        box(wood,0,1.35,3.01,1.42,2.76,.18);
        box(rock,2.7,5.29,-1.1,.71,2.1,.68);
    }else if(kind==='insect'){
        oval(0x331f14,0,0,0,.108,.023,.023,9);
        for(const s of [-1,1]){
            role=4;
            for(let j=0;j<7;j++){
                const dx=.105-.033*j;
                leaf(j%2?0xb54a10:0xfeb632,[0,0,0],[dx,.023,.15*s*(1-.38*(j/7)**2)],.026);
                oval(cream,dx*.85,.017,.127*s*(1-.38*(j/7)**2),.006,.003,.006,5);
            }
        }
    }else{
        const bird=kind==='penguin';
        const c=bird?0x151d27:0x805038;
        if(bird){
            oval(c,0,.4,0,.18,.41,.178);oval(white,.08,.37,0,.137,.31,.16);
            oval(c,.032,.777,0,.141,.15,.142);
            branch(0xc78222,[.141,.759,0],[.27,.735,0],.036,.01);
            for(const s of [-1,1])oval(c,0,.4,s*.18,.093,.187,.041,6,0,0,-.39);
        }else{
            const h=1;
            oval(c,0,h,0,.84,.42,.338,22);
            for(let k=0;k<4;k++)oval(white,.24*k-.45,h+.031,0,.149,.335,.325,14);
            for(const s of [-1,1])for(const x of [-.51,.49]){
                role=5;
                oval(c,x,.72,.188*s,.167,.381,.137,14);
                branch(c,[x,.61,.189*s],[x-.083,.374,.19*s],.119,.083);
                branch(c,[x-.083,.374,.19*s],[x,.115,.187*s],.084,.055);
                oval(0x39251a,x+.026,.077,.19*s,.102,.083,.073);
            }
            role=0;
            branch(c,[-.65,h,0],[-.85,h-.45,0],.061,.026);
            role=3;
            oval(c,.631,1.093,0,.412,.267,.239,16,0,0,.39);
            oval(c,.949,1.184,0,.24,.207,.166,18);
            oval(0xb77355,1.126,1.097,0,.164,.109,.126,14);
            oval(0x563325,1.259,1.112,0,.059,.06,.098,14);
            for(const s of [-1,1]){
                oval(0x211c14,1.049,1.223,s*.138,.027,.027,.019);
                oval(c,.871,1.321,s*.137,.063,.046,.129,11,.36*s);
            }
        }
    }
    const g=new T.BufferGeometry();
    for(const [name,array,size] of [['position',points,3],['normal',normals,3],['uv',uv,2],['paint',colors,3],['motionType',roles,1]]){
        g.setAttribute(name,new T.Float32BufferAttribute(array,size));
    }
    if(sprays.length){
        g.setAttribute('botanical',new T.Uint8BufferAttribute(layers,1));
        g.userData.sprays=sprays;
    }
    g.setIndex(indices);
    return bakeSky(g);
}
