// Local height differences in metres. The same edits drive walking,
// rendering and water depth. The finite work area has closed sides.
export const side=65,beachStep=144/768;
const half=32,area=side*side;
const rad=Math.PI/180;
const volume=r=>4*Math.PI*r**3/3;
const clamp=(v,l,h)=>Math.max(l,Math.min(h,v));
export function makeBed(x,z,step,material,g,floor){
    const base=new Float64Array(area);
    for(let i=0;i<area;i++)base[i]=floor(x+(i%side-half)*step,z+(Math.floor(i/side)-half)*step);
    return {x,z,step,base,material,g,change:new Float64Array(area),held:0,wet:false,
        stones:[],revision:0,fractures:0,remaining:0,added:0};
}
export function sampleBed(b,x,z,field=b.change){
    const u=(x-b.x)/b.step+half,v=(z-b.z)/b.step+half;
    if(u<0||v<0||u>=side-1||v>=side-1)return 0;
    const i=Math.floor(u)+side*Math.floor(v),a=u%1,c=v%1;
    return (field[i]*(1-a)+field[i+1]*a)*(1-c)+(field[i+side]*(1-a)+field[i+side+1]*a)*c;
}
function floor(b,x,z){
    return sampleBed(b,x,z,b.base)+sampleBed(b,x,z);
}
export function surfaceEdit(b,x,y,z){
    if(!b)return 0;
    const dx=(x-b.normal[0])*b.radius,dy=(y-b.normal[1])*b.radius,dz=(z-b.normal[2])*b.radius;
    const d=half*b.step*2;
    if(dx*dx+dy*dy+dz*dz>d*d)return 0;
    const project=a=>dx*a[0]+dy*a[1]+dz*a[2];
    return sampleBed(b,project(b.east),project(b.north));
}
// Signed volume. Normalise the discrete kernel, including between cells.
export function distribute(b,x,z,m3,radius){
    const dx=(x-b.x)/b.step+half,dz=(z-b.z)/b.step+half,r=Math.max(1.1,radius/b.step);
    let sum=0;
    const weights=[];
    for(let j=Math.max(1,Math.floor(dz-r));j<=Math.min(side-2,dz+r);j++){
        for(let i=Math.max(1,Math.floor(dx-r));i<=Math.min(side-2,dx+r);i++){
            const weight=1-((i-dx)**2+(j-dz)**2)/(r*r);
            if(weight>0){weights.push([j*side+i,weight]);sum+=weight;}
        }
    }
    if(!sum)return false;
    for(const [i,w] of weights)b.change[i]+=w*m3/(b.step*b.step*sum);
    b.revision++;
    return true;
}
export function scoop(b,x,z,drop=false){
    const amount=drop?b.held:Math.min(4*b.step**3,b.held+2*b.step**3)-b.held;
    if(amount<=0||!distribute(b,x,z,drop?amount:-amount,2.4*b.step))return false;
    b.held+=drop?-amount:amount;
    b.remaining=Math.max(b.remaining,1);
    return true;
}

// A finite, body-fixed surface sample. Grains leave the bed when picked
// and return with the same identity and radius. Coordinates are in metres.
export function sandSample(material,noise,seed,gravity=9.81){
    const step=material.grain,half=20,edge=(half+.5)*step,grains=[];
    // Fit large grains first, then fill the remaining pores with smaller
    // grains. The buckets accelerate contact checks, not placement.
    const n=2*half+1,bins=Array.from({length:n*n},()=>[]);
    for(let i=0;i<n*n;i++){
        const wanted=step*(.5-.185*i/(n*n));
        let x=0,z=0,r=0,cell=0;
        for(let trial=0;trial<48&&r<wanted;trial++){
            const point=k=>i?(2*noise(i,trial,seed+k)-1)*(edge-wanted):0;
            const u=point(2),v=point(3),a=Math.floor((u+edge)/step),b=Math.floor((v+edge)/step);
            let room=wanted;
            for(let j=Math.max(0,b-1);j<=Math.min(n-1,b+1);j++)
                for(let l=Math.max(0,a-1);l<=Math.min(n-1,a+1);l++)
                    for(const q of bins[j*n+l])room=Math.min(room,Math.hypot(u-q.x,v-q.z)-q.r);
            if(room>r){r=room;x=u;z=v;cell=b*n+a;}
        }
        if(r<=0)continue;
        const p={x,z,y:r,r,tint:noise(i,1,seed+4),yaw:noise(i,1,seed+5)*2*Math.PI,
            held:false,falling:false,vy:0};
        grains.push(p);bins[cell].push(p);
    }
    let held=[],falling=0;
    function lift(id,many){
        const c=grains[id];
        if(!c||held.length||c.falling)return 0;
        held=many?grains.filter(p=>!p.falling&&Math.hypot(p.x-c.x,p.z-c.z)<4.8*step):[c];
        for(const p of held){p.held=true;p.y+=step*(many?4:2);}
        return held.length;
    }
    function drop(x,z){
        if(!held.length||!Number.isFinite(x+z))return false;
        for(const key of ['x','z']){
            const a=held.map(p=>p[key]),lo=Math.min(...a),hi=Math.max(...a);
            const d=clamp((key==='x'?x:z)-(lo+hi)/2,-edge+step/2-lo,edge-step/2-hi);
            for(const p of held)p[key]+=d;
        }
        for(const p of held){p.held=false;p.falling=true;p.vy=0;falling++;}
        held=[];
        return true;
    }
    function advance(dt){
        if(!falling)return;
        // Sweep vertically against resting spheres. The highest contact
        // prevents tunnelling even if a frame was delayed.
        for(const p of grains)if(p.falling){
            let floor=p.r;
            for(const q of grains){
                if(q.falling||q.held||Math.abs(q.x-p.x)>step)continue;
                const h=(p.r+q.r)**2-(p.x-q.x)**2-(p.z-q.z)**2;
                if(h>0)floor=Math.max(floor,q.y+Math.sqrt(h));
            }
            p.y+=dt*(p.vy-.5*dt*gravity);
            p.vy-=gravity*dt;
            if(p.y<=floor){p.y=floor;p.vy=0;p.falling=false;falling--;}
        }
    }
    return {grains,step,lift,drop,advance,get held(){return held.length;},get moving(){return falling>0;}};
}
// A reduction to Coulomb slope failure. Pairwise fluxes cancel exactly
// apart from roundoff. No relaxation of intact, unmodified terrain.
function slide(b,dt){
    const limit=b.step*Math.tan(rad*(b.wet?9:b.material.repose));
    const rate=Math.min(.25,dt*Math.sqrt(b.g/b.step)*(b.wet?1.35:.94));
    const h=b.change,base=b.base;
    let moved=false;
    function exchange(i,j){
        if(!h[i]&&!h[j])return;
        const dh=base[i]-base[j]+h[i]-h[j];
        const from=dh>0?i:j,to=dh>0?j:i;
        const excess=Math.abs(dh)-limit;
        if(excess<=0)return;
        // Only loose material can move, or a wall fail into a dug hole.
        const q=Math.min(excess*rate,Math.max(0,h[from],-h[to]));
        if(q>b.step*1e-6){h[from]-=q;h[to]+=q;moved=true;}
    }
    for(let j=1;j<side-1;j++)for(let i=1;i<side-1;i++){
        const k=i+j*side;
        if(i<side-2)exchange(k,k+1);
        if(j<side-2)exchange(k,k+side);
    }
    if(moved)b.revision++;
}
export function addStone(b,x,z,r,vx=0,vz=0,lift=0){
    if(b.stones.length>=32)return false;
    const mass=volume(r)*2650;
    b.stones.push({x,z,r,y:floor(b,x,z)+r+lift,vx,vz,vy:0,mass});
    b.added+=mass;
    b.remaining=Math.max(b.remaining,3);
    return true;
}
function collide(b,a,c){
    const dx=c.x-a.x,dy=c.y-a.y,dz=c.z-a.z;
    const distance=Math.hypot(dx,dy,dz);
    if(distance>=a.r+c.r||!distance)return;
    const approach=((a.vx-c.vx)*dx+(a.vy-c.vy)*dy+(a.vz-c.vz)*dz)/distance;
    if(approach<=0)return;
    const mu=a.mass*c.mass/(a.mass+c.mass);
    const small=a.mass<c.mass?a:c;
    // Effective crushing work per kg for a friable clast (model input).
    if(.5*mu*approach**2>small.mass*12&&Math.max(a.mass,c.mass)>4*small.mass){
        if(distribute(b,small.x,small.z,small.mass/b.material.density,2*b.step)){
            small.broken=true;b.fractures++;
        }
    }
    const impulse=(small.broken?1:1.28)*mu*approach/distance;
    for(const [p,sign] of [[a,-1],[c,1]]){
        p.vx+=sign*impulse*dx/p.mass;p.vy+=sign*impulse*dy/p.mass;p.vz+=sign*impulse*dz/p.mass;
    }
}
export function advanceBed(b,seconds){
    if(!b.remaining)return false;
    let time=Math.min(seconds,b.remaining);
    while(time>1e-9){
        const dt=Math.min(.008,time);
        time-=dt;
        for(const p of b.stones){
            p.x+=dt*p.vx;p.z+=dt*p.vz;p.y+=dt*(p.vy-.5*dt*b.g);p.vy-=dt*b.g;
            for(const k of ['x','z']){
                const end=b.step*(half-2)-p.r;
                if(Math.abs(p[k]-b[k])>end){
                    p[k]=b[k]+clamp(p[k]-b[k],-end,end);p['v'+k]*=-.2;
                }
            }
        }
        for(let i=0;i<b.stones.length;i++)for(let j=0;j<i;j++){
            const a=b.stones[i],c=b.stones[j];
            if(!a.broken&&!c.broken)collide(b,a,c);
        }
        if(b.stones.some(s=>s.broken))b.stones=b.stones.filter(s=>!s.broken);
        for(const p of b.stones){
            const level=floor(b,p.x,p.z)+p.r;
            if(p.y<=level){
                p.y=level;
                if(p.vy<0)p.vy=p.vy<-.3?-p.vy*(b.wet?.08:.32):0;
                const f=Math.exp(-dt*(b.wet?11:6));
                p.vx*=f;p.vz*=f;
            }
        }
        slide(b,dt);
    }
    b.remaining=Math.max(0,b.remaining-seconds);
    return true;
}
// Vertical transient diameter (Collins, Melosh & Marcus 2005, eq. 21).
// Impact speed at the surface. No trajectory through atmosphere or breakup.
export function impactDiameter(material,g,diameter,speed){
    return 1.161*Math.cbrt(600/material.density)*diameter**.78*speed**.44*g**(-.22);
}
export function crater(b,diameter,speed){
    const radius=impactDiameter(b.material,b.g,diameter,speed)/2;
    if(radius*1.6>(half-1)*b.step||radius<2*b.step)return false;
    const weights=[];
    let excavated=0,total=0;
    for(let i=0;i<area;i++){
        const r=b.step*Math.hypot(i%side-half,Math.floor(i/side)-half)/radius;
        if(r<1){
            const depth=.56*radius*(1-r*r);
            b.change[i]-=depth;excavated+=depth;
        }else if(r<1.6){
            const w=(1.6-r)**2;
            weights.push([i,w]);total+=w;
        }
    }
    for(const [i,w] of weights)b.change[i]+=excavated*w/total;
    b.revision++;b.remaining=3;
    return {radius,excavated:excavated*b.step**2,energy:.5*600*volume(diameter/2)*speed**2};
}
