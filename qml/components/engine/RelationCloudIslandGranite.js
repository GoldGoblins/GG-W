// Extract a single closed surface from overlapping, eroded blocks of
// granite. Sample in world space before packing any vertices. The same
// surface is used for shadow, water contact, reflection and foreground.
import * as T from '../../knowledge-cell/vendor/three.module.js';

export function graniteMass(blocks,vertex,face){
    const bounds=new T.Box3();
    for(const {p,r,ry} of blocks){
        const d=new T.Vector3(1.7*r,1.4*ry,1.7*r);
        bounds.expandByPoint(p.clone().sub(d));
        bounds.expandByPoint(p.clone().add(d));
    }
    const size=bounds.getSize(new T.Vector3());
    const extent=Math.max(size.x,size.y,size.z);
    const step=extent/(extent>4?52:40);
    const min=bounds.min.addScalar(-2*step);
    const nx=Math.ceil(size.x/step)+5,ny=Math.ceil(size.y/step)+5,nz=Math.ceil(size.z/step)+5;
    const plane=nx*ny,total=plane*nz;
    const field=new Float32Array(total).fill(10);
    // Each block has a different bedding angle. Round off the corners
    // and carve inclined channels along the face rather than painting
    // streaks across an underlying sphere.
    for(const {p,r,ry,angle,stretch} of blocks){
        const c=Math.cos(angle),s=Math.sin(angle);
        const first=(x,d)=>Math.max(1,Math.floor((x-d)/step));
        const last=(x,d,n)=>Math.min(n-2,Math.ceil((x+d)/step));
        const a=p.x-min.x,b=p.y-min.y,d=p.z-min.z;
        const x0=first(a,1.7*r),x1=last(a,1.7*r,nx);
        const y0=first(b,1.4*ry),y1=last(b,1.4*ry,ny);
        const z0=first(d,1.7*r),z1=last(d,1.7*r,nz);
        for(let z=z0;z<=z1;z++)for(let y=y0;y<=y1;y++){
            const dz=(z*step-d)/r,h=(y*step-b)/ry;
            for(let x=x0,i=z*plane+y*nx+x;x<=x1;x++,i++){
                const dx=(x*step-a)/r;
                const u=dx*c+dz*s+.24*h,w=(dz*c-dx*s)/stretch-.17*h;
                const top=h+.16*u-.14*w;
                const wx=Math.abs(u),wy=Math.abs(top),wz=Math.abs(w);
                const slope=.92-.14*h;
                const edge=Math.max(wx-slope,wy-.97,wz-.84*slope);
                if(edge>.23)continue;
                const round=Math.sqrt(u*u+.92*top*top+1.24*w*w)-1.04;
                const ridge=Math.abs(Math.sin(6.7*u+2.6*w+.93*h+angle+.17*Math.sin(6.*h+3.*w)));
                const grooves=.17*Math.max(0,1-3.1*ridge)*(.73+.24*top);
                const chip=.027*Math.sin(10*u-6*w+3*h)*Math.sin(8*w+5*h);
                const value=(Math.max(edge,round)+grooves+chip)*r;
                field[i]=Math.min(field[i],value);
            }
        }
    }

    // Surface nets. A cell straddling zero contributes the centroid of its
    // edge crossings. Adjacent cells share vertices around every sign flip.
    const corners=[0,1,nx,nx+1,plane,plane+1,plane+nx,plane+nx+1];
    const ids=new Uint32Array(total);
    const f=new Float32Array(8),point=new T.Vector3(),n=new T.Vector3();
    const link=(i,a,b,reverse)=>{
        const c=ids[i],d=ids[i-a-b],u=ids[i-a],v=ids[i-b];
        if(reverse){face(c,v,d);face(c,d,u);}
        else{face(c,u,d);face(c,d,v);}
    };
    for(let z=0;z<nz-1;z++)for(let y=0;y<ny-1;y++){
        for(let x=0,i=z*plane+y*nx;x<nx-1;x++,i++){
            let mask=0;
            for(let j=0;j<8;j++){
                f[j]=field[i+corners[j]];
                if(f[j]<0)mask|=1<<j;
            }
            if(!mask||mask===255)continue;
            let u=0,v=0,w=0,count=0;
            for(let j=0;j<8;j++)for(let bit=1;bit<=4;bit*=2){
                if(j&bit)continue;
                const a=f[j],b=f[j|bit];
                if((a<0)===(b<0))continue;
                const t=a/(a-b);
                u+=bit===1?t:j&1;
                v+=bit===2?t:(j>>1)&1;
                w+=bit===4?t:j>>2;
                count++;
            }
            point.set(min.x+(x+u/count)*step,min.y+(y+v/count)*step,min.z+(z+w/count)*step);
            n.set(f[1]+f[3]+f[5]+f[7]-f[0]-f[2]-f[4]-f[6],
                  f[2]+f[3]+f[6]+f[7]-f[0]-f[1]-f[4]-f[5],
                  f[4]+f[5]+f[6]+f[7]-f[0]-f[1]-f[2]-f[3]).normalize();
            const mineral=Math.sin(point.x*3.1+point.y*1.6+Math.sin(point.z*2.7));
            ids[i]=vertex(point,0xc19e8d,.97+.13*mineral+.089*n.y,0,0,n);
            const inside=f[0]<0;
            if(inside!==(f[1]<0))link(i,nx,plane,!inside);
            if(inside!==(f[2]<0))link(i,plane,1,!inside);
            if(inside!==(f[4]<0))link(i,1,nx,!inside);
        }
    }
}
