// Coarse collisionless total matter in a periodic comoving cube.
// One equal-mass tracer per cell. Only x and the canonical momentum
// p=a² dx/d(H0 t) are dynamical, both on a fixed-point integer lattice.
// Inverse kicks/drifts subtract the *same* rounded increments in reverse
// order. This reverses an integration, not the physical history of a galaxy.
import {expansion,omegaM,H0,hubble,Mpc} from './RelationCloudCosmology.js';

export const side=16, size=side**3, first=.01;
const Q=2**22;
const xyz=[1,side,side**2],mask=side-1;
const frequency=Array.from({length:side},(_,k)=>2*Math.PI*k/side);
const sine=frequency.map(t=>Math.sin(t)),cosine=frequency.map(t=>Math.cos(t));
const reverse=frequency.map((_,k)=>((k&1)<<3)+((k&2)<<1)+((k&4)>>1)+((k&8)>>3));

// In-place 3-D radial Green function applied using separable radix-2 FFTs.
// The discrete Laplacian is diagonal in this basis. A symmetric gradient
// and identical deposit/interpolation weights suppress particle self-force.
function fft(re,im,dir){
    for(let stride of xyz){
        const width=stride*side;
        for(let base=0;base<size;base+=width)for(let l=base;l<base+stride;l++){
            for(let i=1;i<side;i++)if(i<reverse[i]){
                const a=l+i*stride,b=l+reverse[i]*stride;
                const x=re[a],y=im[a];
                re[a]=re[b];im[a]=im[b];re[b]=x;im[b]=y;
            }
            for(let d=1;d<side;d*=2)for(let j=0;j<side;j+=2*d)for(let k=0;k<d;k++){
                const w=k*side/(d*2),c=cosine[w],s=dir*sine[w],a=l+(j+k)*stride,b=a+d*stride;
                const r=c*re[b]-s*im[b],t=c*im[b]+s*re[b];
                re[b]=re[a]-r;im[b]=im[a]-t;re[a]+=r;im[a]+=t;
            }
        }
    }
}
const kernel=Float64Array.from({length:size},(_,i)=>i===0?0:
    1/(size*2*(cosine[i&mask]+cosine[(i>>4)&mask]+cosine[i>>8]-3)));
function neighbour(i,s,d){
    const j=Math.floor(i/s)&mask;
    return i+s*(((j+d)&mask)-j);
}
export function potential(density,short=false){
    const a=Float64Array.from(density),b=new Float64Array(size);
    fft(a,b,-1);
    for(let i=0;i<size;i++){const w=kernel[i]*(short?soft[i]:1);a[i]*=w;b[i]*=w;}
    fft(a,b,1);
    return a;
}
const acceleration=(p,i,s)=>.5*(p[neighbour(i,s,-1)]-p[neighbour(i,s,1)]);
const rate=16/Math.log(10);
export const meshTime=a=>Math.max(0,Math.log(a/first)*rate);
export const scaleOf=j=>first*Math.exp(j/rate);
export const stepOf=a=>Math.max(0,Math.round(Math.log(a/first)*rate));
// Midpoint quadrature in log a for the two half kicks and one drift.
const coeff=j=>{
    const f=u=>{
        const a=scaleOf(j+u),E=hubble(a)*Mpc/(H0*1000);
        return .75*omegaM/(a*E*rate);
    };
    const a=scaleOf(j+.5);
    return [f(.25),H0*1000/(Mpc*hubble(a)*a*a*rate),f(.75)];
};
// A child divides the central 2×2×2 *Lagrangian* parent cells into
// 8³ subcells each. The coarse particles they replace are removed. A leaf
// deposits onto every coarser mesh, with the exact same mass at all times.
// Short-range corrections have zero k=0 mode. The coarse solve alone
// supplies the long waves. Subtract the origin's acceleration at each
// spacing to use a comoving freely falling frame centred here.
export const refinement=8;
const soft=Float64Array.from(kernel,(x,i)=>{
    const k2=-1/(x*size);
    return i?1-Math.exp(-4*k2):0;
});
function flux(field,depth){
    const phi=potential(field,depth>0),f=new Float64Array(3*size);
    for(let i=0;i<size;i++)for(let d=0;d<3;d++){
        f[3*i+d]=acceleration(phi,i,xyz[d]);
    }
    const mid=3*(size+side*side+side)/2;
    const ax=f[mid],ay=f[mid+1],az=f[mid+2];
    for(let j=0;j<f.length;j+=3){f[j]-=ax;f[j+1]-=ay;f[j+2]-=az;}
    return f;
}
function edge(x,y,z){
    const v=Math.max(Math.abs(x-8),Math.abs(y-8),Math.abs(z-8));
    const s=Math.max(0,Math.min(1,(8-v)/2));
    return s*s*(3-2*s);
}
function scatter(out,x,y,z,weight){
    const a=Math.floor(x),b=Math.floor(y),c=Math.floor(z);
    const u=x-a,v=y-b,w=z-c;
    for(let k=0;k<8;k++){
        const l=((a+(k&1))&15)+16*(((b+((k>>1)&1))&15)+16*((c+(k>>2))&15));
        out[l]+=weight*(k&1?u:1-u)*(k&2?v:1-v)*(k&4?w:1-w);
    }
}
function interpolate(f,x,y,z,p,j,mul){
    const a=Math.floor(x),b=Math.floor(y),c=Math.floor(z);
    const u=x-a,v=y-b,w=z-c;
    let fx=0,fy=0,fz=0;
    for(let k=0;k<8;k++){
        const l=3*(((a+(k&1))&15)+16*(((b+((k>>1)&1))&15)+16*((c+(k>>2))&15)));
        const weight=(k&1?u:1-u)*(k&2?v:1-v)*(k&4?w:1-w);
        fx+=weight*f[l];fy+=weight*f[l+1];fz+=weight*f[l+2];
    }
    p[j]+=mul*fx;p[j+1]+=mul*fy;p[j+2]+=mul*fz;
}
function deposit(level,x){
    const out=new Float64Array(size);
    for(const {start,stop,ratio,mass} of level.sources){
        const scale=1/(Q*ratio),shift=8-8/ratio;
        for(let j=start;j<stop;j+=3){
            scatter(out,x[j]*scale+shift,x[j+1]*scale+shift,x[j+2]*scale+shift,mass);
        }
    }
    return out;
}
function perturbation(level,x){
    const y=deposit(level,x);
    for(let j=0;j<size;j++)y[j]-=level.reference[j];
    return y;
}
function forces(mesh,init){
    const {levels,x,deltas}=mesh;
    deltas.fill(0);
    for(const [i,l] of levels.entries()){
        const F=flux(init?init[i]:perturbation(l,x),i);
        for(const {start,stop,ratio} of l.sources){
            const scale=1/(Q*ratio),shift=8-8/ratio;
            for(let j=start;j<stop;j+=3){
                const a=x[j]*scale+shift,b=x[j+1]*scale+shift,c=x[j+2]*scale+shift;
                const f=i?edge(a,b,c):1;
                if(f)interpolate(F,a,b,c,deltas,j,ratio*f);
            }
        }
    }
    return deltas;
}
export function meshSystem(seeds){
    if(!seeds.length||seeds.length>4||seeds.some(x=>x.length!==size||!x.every(Number.isFinite)))
        throw RangeError('cosmic initial field');
    const levels=[],q=[];
    for(let i=0;i<seeds.length;i++){
        const start=q.length;
        for(let c=0;c<16;c++)for(let b=0;b<16;b++)for(let a=0;a<16;a++){
            if(i<seeds.length-1&&[a,b,c].every(x=>x===7||x===8))continue;
            q.push(Q*(a+.5),Q*(b+.5),Q*(c+.5));
        }
        levels.push({start,stop:q.length});
    }
    const x=Float64Array.from(q),p=new Float64Array(q.length);
    for(const [i,level] of levels.entries()){
        level.sources=levels.slice(i).map(({start,stop},j)=>
            ({start,stop,ratio:8**j,mass:1/512**j}));
        level.reference=deposit(level,x);
    }
    const mesh={x,p,levels,deltas:p.slice(),step:0};
    const initial=forces(mesh,seeds).slice(),a=expansion(first);
    for(let j=0;j<x.length;j++){
        const offset=a.growth*initial[j];
        x[j]+=Math.round(Q*offset);
        p[j]=Math.round(Q*first**2*(a.hubble/H0)*a.rate*offset);
    }
    return mesh;
}
export function meshMass(mesh){
    return mesh.levels.reduce((s,l,i)=>s+(l.stop-l.start)/(3*512**i),0);
}
export function gridStates(mesh){
    return mesh.levels.map(l=>perturbation(l,mesh.x));
}
function cosmicKick(m,k,dir){
    const F=forces(m);
    for(let j=0;j<F.length;j++)m.p[j]+=dir*Math.round(Q*k*F[j]);
}
export function evolveMesh(mesh,step){
    if(!Number.isInteger(step)||step<0||step>stepOf(512))throw RangeError('cosmic step');
    const dir=mesh.step<step?1:-1;
    while(step!==mesh.step){
        const [a,b,c]=coeff(dir>0?mesh.step:mesh.step-1);
        cosmicKick(mesh,dir>0?a:c,dir);
        for(let j=0;j<mesh.x.length;j++)mesh.x[j]+=dir*Math.round(b*mesh.p[j]);
        cosmicKick(mesh,dir>0?c:a,dir);
        mesh.step+=dir;
    }
    mesh.deltas.fill(0);
    return mesh;
}
