import {lead} from './RelationCloudMotion.js';
// Bounded local simulation. One school guide can drive a packet of small
// fish. For larger wildlife each simulated body is one rendered animal.
// Positions and velocities are in a local habitat, with radius one.
export function flock(count,hunters,seed,{speed=.38,flat=false,habitat=null,spacing=0}={}){
    const total=count+hunters;
    const pos=new Float32Array(total*3),vel=new Float32Array(total*3),next=vel.slice();
    const panic=new Float32Array(count),alarmNext=panic.slice(),targets=new Int32Array(hunters).fill(-1);
    const head=new Int32Array(16*16*16),links=new Int32Array(count);
    const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
    const fits=(x,z)=>x*x+z*z<1&&(!habitat||habitat(x,z));
    const cell=(x,y,z)=>Math.floor(8+x*5)+16*Math.floor(8+y*5)+256*Math.floor(8+z*5);
    let time=0,last,acc=0;
    for(let i=0;i<total;i++){
        const j=i*3;
        let x,z;
        for(let q=0;q<80;q++){
            const angle=random()*6.283185,r=i<count?.14+.48*random():.87;
            x=r*Math.cos(angle);z=r*Math.sin(angle);
            if(fits(x,z))break;
        }
        if(!fits(x,z)){x=0;z=0;}
        pos.set([x,flat?0:random()-.5,z],j);
        vel.set([-z,0,x],j);
    }
    // Resolve overlap in habitat metres. Steering alone allows a pursuing
    // animal to walk through its target. Never push a foot through a bank.
    function separate(){
        for(let pass=0;pass<4;pass++)for(let i=0;i<pos.length;i+=3)for(let j=i+3;j<pos.length;j+=3){
            let x=(pos[j]-pos[i])*12,z=(pos[j+2]-pos[i+2])*8;
            const r2=x*x+z*z;
            if(r2>=spacing*spacing)continue;
            if(r2<1e-10){x=.001;z=0;}
            const delta=.5*(spacing/Math.hypot(x,z)-1);
            x*=delta/12;z*=delta/8;
            const left=fits(pos[i]-x,pos[i+2]-z),right=fits(pos[j]+x,pos[j+2]+z);
            if(left){pos[i]-=x;pos[i+2]-=z;}
            if(right){pos[j]+=x;pos[j+2]+=z;}
        }
    }
    if(flat&&spacing>0)separate();
    // game_engine_npc CRITTER perception in habitat metres. Only the
    // observer inside a local habitat can startle the nearby animals.
    function step(dt,life,track,observer){
        time+=dt;
        head.fill(-1);
        for(let i=0;i<count;i++){
            const j=i*3,id=cell(pos[j],pos[j+1],pos[j+2]);
            links[i]=head[id];head[id]=i;
        }
        for(let h=0;h<hunters;h++){
            const j=3*(count+h),x=pos[j],y=pos[j+1],z=pos[j+2];
            const phase=(time+h*4.2)%10;
            let tx=.82*Math.cos(time*.54+h*3),tz=.82*Math.sin(time*.54+h*3);
            let ty=flat?0:.71;
            if(phase<5.6){
                if(targets[h]<0){
                    let best=Infinity;
                    for(let i=0;i<count;i++){
                        const k=i*3,dx=pos[k]-x,dz=pos[k+2]-z;
                        const score=dx*dx+dz*dz+.24*(y-pos[k+1])**2;
                        if(score<best){best=score;targets[h]=i;}
                    }
                }
                const k=3*targets[h];
                const ahead=.22*lead(life?.policy,track);
                tx=pos[k]+vel[k]*ahead;ty=pos[k+1]+vel[k+1]*ahead;tz=pos[k+2]+vel[k+2]*ahead;
            }else targets[h]=-1;
            const gain=speed*(phase<5.6?1.82:.86)/Math.max(.09,Math.hypot(tx-x,tz-z,ty-y));
            next[j]=gain*(tx-x);next[j+1]=gain*(ty-y);next[j+2]=gain*(tz-z);
        }
        for(let i=0;i<count;i++){
            const j=i*3,x=pos[j],y=pos[j+1],z=pos[j+2],key=cell(x,y,z);
            let vx=0,vy=0,vz=0,neighbours=0,sx=0,sy=0,sz=0;
            let warning=0;
            for(let a=-1;a<=1;a++)for(let b=flat?0:-1;b<=(flat?0:1);b++)for(let c=-1;c<=1;c++){
                for(let m=head[key+a+b*16+c*256];m>=0;m=links[m]){
                    if(m===i)continue;
                    const k=m*3,dx=pos[k]-x,dy=pos[k+1]-y,dz=pos[k+2]-z;
                    const r2=dx*dx+dy*dy+dz*dz;
                    if(r2>.04)continue;
                    neighbours++;
                    // Read the previous tick only. Alarm can pass one
                    // neighbourhood per tick, independent of array order.
                    warning=Math.max(warning,panic[m]*(.93-2*r2));
                    vx+=vel[k]+1.5*dx;vy+=vel[k+1]+1.5*dy;vz+=vel[k+2]+1.5*dz;
                    const force=Math.max(0,.01/(r2+.0003)-1)*1.48;
                    sx-=force*dx;sy-=force*dy;sz-=force*dz;
                }
            }
            const align=.74/Math.max(1,neighbours),r=Math.hypot(x,z);
            const pull=1.94*(r-.41),turn=speed*(flat?.31:1.55);
            vx=align*vx+sx-turn*z-pull*x;
            vz=align*vz+sz+turn*x-pull*z;
            vy=flat?0:align*vy+sy-.48*y+.106*Math.sin(4*x-3*z+time*1.1+i*.36);
            let fear=Math.max(panic[i]*.942,warning);
            for(let h=count*3;h<pos.length;h+=3){
                const dx=x-pos[h],dy=y-pos[h+1],dz=z-pos[h+2];
                const d=Math.hypot(dx,dy*.58,dz),alarm=Math.max(0,1-d/.53);
                fear=Math.max(fear,alarm);
                const k=alarm*2.85/Math.max(.02,d);
                vx+=dx*k;vz+=dz*k;vy+=dy*k*.52;
            }
            if(observer){
                const dx=x*observer.w-observer.x,dz=z*observer.d-observer.z;
                const dy=y*observer.h-observer.y;
                const r2=dx*dx+dy*dy+dz*dz;
                if(r2<observer.range**2){
                    const d=Math.sqrt(r2),risk=1-d/observer.range;
                    if(!observer.visible||observer.visible(dx,dz,d)){
                        const push=3.1*risk/Math.max(.05,d);
                        vx+=dx*push;vz+=dz*push;
                        if(!flat)vy+=dy*push;
                        fear=Math.max(fear,risk);
                    }
                }
            }
            alarmNext[i]=fear;
            const gain=speed*((flat?.17:.87)+1.4*fear)/Math.max(.09,Math.hypot(vx,vy,vz));
            next[j]=vx*gain;next[j+1]=vy*gain;next[j+2]=vz*gain;
        }
        panic.set(alarmNext);
        for(let j=0;j<pos.length;j+=3){
            for(let k=j;k<j+3;k++)vel[k]+=(next[k]-vel[k])*(dt*6.4);
            const x=pos[j]+vel[j]*dt,z=pos[j+2]+vel[j+2]*dt;
            if(fits(x,z)){pos[j]=x;pos[j+2]=z;}
            else {vel[j]*=-.8;vel[j+2]*=-.8;}
            pos[j+1]=Math.min(.86,Math.max(-.86,pos[j+1]+vel[j+1]*dt));
        }
        if(flat&&spacing>0)separate();
    }
    return {pos,vel,targets,panic,advance(t,life,track=0,observer=null){
        if(life?.frozen){last=t;return;}
        if(last===undefined)last=t;
        acc+=Math.max(0,Math.min(.24,t-last));last=t;
        while(acc>=1/30){step(1/30,life,track,observer);acc-=1/30;}
    }};
}
