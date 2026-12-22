import {lead} from './RelationCloudMotion.js';
// Ground interaction and synthetic traffic use the same local MVT segments
// as the atlas, in metres. Only category 12 is rail. No traffic feed.
import {cityWindow,localTown,visitTown} from './RelationCloudBuiltAtlas.js';
import {bodyFrame,geoFrame,groundRadius} from './RelationCloudCosmos.js';
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const widths=[7.5,4.5,2.7,0,1.05,0,4];
const key=(x,z)=>Math.round(x*2)+','+Math.round(z*2);
export function network(tiles,frame,half,solid=false){
    return assemble(solid,(lot,edge)=>visitTown(tiles,frame,half,0,lot,edge));
}
// The same continuous paths in districts without high-detail tiles.
// Keep the road deck's two measured elevations for each direction.
export function regionalNetwork(segments){
    const {lines,walks}=assemble(false,(_,edge)=>{
        for(const [x,z,u,v,y,dy,kind] of segments)edge([x,z],[u,v],kind,false,y,dy);
    });
    return {lines,walks,regional:true};
}
export function deckHeight(e,x,z){
    const t=((x-e.x)*e.dx+(z-e.z)*e.dz)/e.d;
    return e.y+e.dy*Math.min(1,Math.max(0,t))+.45;
}
function assemble(solid,visit){
    const walks=[],roads=[],edges=new Map(),lots=[],lines=[],seen=new Set();
    function attach(k,edge){
        if(!edges.has(k))edges.set(k,[]);
        edges.get(k).push(edge);
    }
    visit((rings,k,base,top)=>{
        if(!solid||k>=8||base>2||top<.5)return;
        const x=rings[0].map(p=>p[0]),z=rings[0].map(p=>p[1]);
        lots.push({rings,x0:Math.min(...x),x1:Math.max(...x),z0:Math.min(...z),z1:Math.max(...z)});
    },([x,z],[u,v],k,bridge,y,dy)=>{
        if(k!==11&&!widths[k-8]||solid&&k>=11&&k!==12)return;
        const d=Math.hypot(u-x,v-z);
        if(d<.6)return;
        const a=key(x,z),b=key(u,v),id=k+';'+(a<b?a+';'+b:b+';'+a);
        if(seen.has(id))return;
        seen.add(id);
        const dx=(u-x)/d,dz=(v-z)/d;
        const ab={x,z,u,v,dx,dz,d,k,bridge,id},ba={x:u,z:v,u:x,v:z,dx:-dx,dz:-dz,d,k,bridge,id};
        if(y!==undefined){ab.y=y;ab.dy=dy;ba.y=y+dy;ba.dy=-dy;}
        if(k>=9&&k<=11)walks.push(ab);
        if(k===11) return;
        attach(a,ab);attach(b,ba);roads.push(ab);
    });
    function contact(x,z,rail=false){
        let near=Infinity,edge=null,px=0,pz=0;
        for(const e of roads){
            if((e.k===12)!==rail)continue;
            const s=Math.max(0,Math.min(e.d,(x-e.x)*e.dx+(z-e.z)*e.dz));
            const a=e.x+s*e.dx,b=e.z+s*e.dz,r=(a-x)**2+(b-z)**2;
            if(r<near){near=r;edge=e;px=a;pz=b;}
        }
        let blocked=false;
        for(const l of lots){
            if(x<l.x0||x>l.x1||z<l.z0||z>l.z1)continue;
            let inside=false;
            for(const r of l.rings)for(let i=0,j=r.length-1;i<r.length;j=i++){
                const [a,b]=r[j],[u,v]=r[i];
                if((b>z)!==(v>z)&&x<(u-a)*(z-b)/(v-b)+a)inside=!inside;
            }
            if(inside){blocked=true;break;}
        }
        const on=edge&&near<=widths[edge.k-8]**2;
        return {near:Math.sqrt(near),edge,px,pz,blocked,on,lift:on?roadLift(edge):0};
    }
    if(!solid){
        // Join contiguous segments at junctions by least heading change.
        // Train paths and car paths never mix. Disconnected fragments end
        // their routes instead of drawing a straight line through a block.
        const used=new Set();
        function extend(first){
            const path=[];
            let e=first;
            while(e&&!used.has(e.id)&&path.length<240){
                used.add(e.id);path.push(e);
                let next=null,best=.17;
                for(const n of edges.get(key(e.u,e.v))||[]){
                    if(used.has(n.id)||(n.k>=12||e.k>=12)&&n.k!==e.k)continue;
                    const score=n.dx*e.dx+n.dz*e.dz-(n.k===e.k?0:.1);
                    if(score>best){next=n;best=score;}
                }
                e=next;
            }
            return path;
        }
        for(const e of roads){
            if(used.has(e.id))continue;
            const path=extend(e);
            const back=edges.get(key(e.u,e.v)).find(v=>v.id===e.id);
            used.delete(e.id);
            const other=extend(back).slice(1).reverse().map(v=>edges.get(key(v.u,v.v)).find(b=>b.id===v.id));
            path.unshift(...other);
            let d=0;
            for(const v of path){v.start=d;d+=v.d;}
            if(d>(e.k===12?130:44))lines.push({path,d,k:e.k});
        }
    }
    return {roads,contact,lines,walks};
}
export function roadLift(edge){
    return (edge.k===12?.36:edge.k<=9?.26:.18)+(edge.bridge?2.8:0);
}
// Long vehicles may pass abreast. Separate their width and length rather
// than hiding a lorry when a car enters the opposite lane.
const lengths=[4.15,4.41,8.73,17,5.1];
function overlap(a,b){
    const u=b.x-a.x,v=b.z-a.z;
    if(u*u+v*v>324)return false;
    const c=Math.cos(a.angle),s=Math.sin(a.angle);
    const cross=Math.abs(Math.sin(b.angle-a.angle)),same=Math.abs(Math.cos(b.angle-a.angle));
    return Math.abs(u*c-v*s)<(lengths[a.fleet]+same*lengths[b.fleet])/2+cross*1.22&&
        Math.abs(u*s+v*c)<1.22*(1+same)+cross*lengths[b.fleet]/2;
}
export function rides(lines,time,x,z,emit,driver,record){
    const candidates=[];
    for(const {path,d,k} of lines){
        const train=k===12,speed=k===14?4:train?17:k===8?22:k===9?13:8;
        const count=train?1:Math.min(11,Math.ceil(d/89));
        const first=path[0],phase=Math.abs(7*first.x+first.z*11);
        for(let i=0;i<count;i++){
            const start=(((i%2?-1:1)*time*speed+phase+i*d/count)%d+d)%d;
            const state=k<11&&driver?driver(path,i,speed,start,d):null;
            const along=state?.along??start;
            let j=0,end=path.length;
            while(end-j>1){
                const m=(j+end)>>1;
                if(path[m].start<=along)j=m;
                else end=m;
            }
            const e=path[j],u=along-e.start;
            const lane=train?0:(i%2?-1:1)*Math.min(2.85,widths[e.k-8]*.46);
            const px=e.x+u*e.dx-lane*e.dz,pz=e.z+u*e.dz+lane*e.dx;
            const dist=(x-px)**2+(z-pz)**2;
            if(dist>470**2)continue;
            const id=Math.floor(phase+i*41),fleet=k===14?4:train?3:k<10&&id%7===0?2:id%6===1?1:0;
            const v=(state?.speed??speed)*(i%2?-1:1);
            candidates.push({x:px,z:pz,e,dist,id,fleet,path,index:i,speed:Math.abs(v),along,vx:v*e.dx,vz:v*e.dz,angle:Math.atan2(-e.dz,e.dx)+(lane<0?Math.PI:0),
                fade:Math.min(1,along/7,(d-along)/7)});
        }
    }
    candidates.sort((a,b)=>a.dist-b.dist);
    const active=[];
    for(const c of candidates){
        record?.(c);
        if(active.some(a=>overlap(a,c)))continue;
        emit(c);active.push(c);
        if(active.length>=72)break;
    }
    return active;
}
// Keep an independent short range contact window on the navigation thread.
// All app atlas reads go through the existing checked reader.
export function streetMap(redraw){
    let centre=null,world=null,stamp=-1,net=null;
    const area=cityWindow(redraw);
    return {
        close(){area.close();centre=net=null;},
        locate(o,s,frame,rail){
            const up=frame[1],q=bodyFrame(o,s).map(b=>dot(b,up));
            const shifted=!centre||Math.hypot(...q.map((v,i)=>v-centre[i]))*o.radius>90;
            if(shifted){centre=q;world=localTown(q,o.radius);}
            const rev=area.update(world.lon,world.lat,390,o.radius);
            if(shifted||stamp!==rev){
                stamp=rev;
                net=network(area.tiles,world,220,true);
            }
            const [east,,south]=geoFrame(o,s,world.lon,world.lat);
            const x=dot(up,east)*o.radius,z=dot(up,south)*o.radius;
            const hit=net.contact(x,z,rail);
            const offset=(u,v)=>[dot(frame[0],east)*u+dot(frame[0],south)*v,
                dot(frame[2],east)*u+dot(frame[2],south)*v];
            const wet=area.wet(world.lon+(x/o.radius)*180/Math.PI/Math.cos(world.lat*Math.PI/180),
                world.lat-(z/o.radius)*180/Math.PI);
            return {...hit,wet,offset,ready:!area.pending,x,z,floor:groundRadius(o,up,s,area)+hit.lift};
        }
    };
}

// Advance analytically on the same simulation clock as the vehicles. Walking
// resumes from the same route after scrubbing time or leaving a district.
// The resident predictor supplies a lead time for looking at oncoming
// traffic and moving away from a kerb, not an unconstrained destination.
export function pedestrians(paths,t,x,z,traffic,life,emit){
    const future=.46+.52*lead(life?.policy,13);
    const nearby=[];
    for(const e of paths){
        if(e.d<10||e.k===8||e.k>=12)continue;
        if(Math.abs(x-e.x)>e.d+172||Math.abs(z-e.z)>e.d+172)continue;
        const id=Math.abs(Math.floor(e.x*31+e.z*17));
        const count=Math.min(8,1+Math.floor(e.d/25));
        for(let i=0;i<count;i++){
            const speed=.93+(id+i*13)%47/67;
            const walk=(e.d-2)/speed,period=2*walk+6;
            const clock=((t+id+i*period/count)%period+period)%period;
            const dir=clock<walk+3?1:-1,elapsed=dir>0?clock:clock-walk-3;
            const along=1+speed*Math.min(walk,elapsed);
            const at=dir>0?along:e.d-along;
            const side=(id+i)%2?1:-1;
            const lane=(e.k===11?.34:widths[e.k-8]+.65)*side;
            const u=e.x+e.dx*at-e.dz*lane,v=e.z+e.dz*at+e.dx*lane;
            const distance=(x-u)**2+(z-v)**2;
            if(distance>165**2)continue;
            nearby.push({id:id+i,x:u,z:v,e,side,dir,distance,
                gait:elapsed<walk?Math.sin(along*4.85)*.61:0});
        }
    }
    nearby.sort((a,b)=>a.distance-b.distance);
    for(const p of nearby.slice(0,48)){
        const {e,side,dir}=p;
        p.angle=Math.atan2(-dir*e.dz,dir*e.dx);
        p.attention=0;
        for(const a of traffic){
            if(a.fleet>2)continue;
            const dx=a.x-p.x+future*a.vx,dz=a.z-p.z+future*a.vz;
            const attention=Math.max(0,1-Math.hypot(dx,dz)/5.5);
            if(attention>p.attention){
                p.attention=attention;
                const change=Math.atan2(-dz,dx)-p.angle;
                p.look=p.angle+Math.atan2(Math.sin(change),Math.cos(change))*attention;
            }
        }
        p.x-=side*.79*p.attention*e.dz;
        p.z+=side*.79*p.attention*e.dx;
        p.gait*=1-p.attention;
        emit(p);
    }
    // A stable identity is mandatory. Never train across a change of subject.
    const courier=nearby[0];
    if(courier)life?.samples?.observe(13,t,courier.x,0,courier.z,courier.e.id+'/'+courier.id);
}

export function townContact(plan,x,z){
    let street=false;
    for(const {a,b,main} of plan.links){
        const dx=b[0]-a[0],dz=b[1]-a[1];
        const f=Math.max(0,Math.min(1,((x-a[0])*dx+(z-a[1])*dz)/(dx*dx+dz*dz||1)));
        if((x-a[0]-dx*f)**2+(z-a[1]-dz*f)**2<(main?6.6:3.85)**2){street=true;break;}
    }
    const blocked=!street&&plan.lots.some(p=>{
        const c=Math.cos(p.angle),s=Math.sin(p.angle),dx=x-p.x,dz=z-p.z;
        return Math.abs(dx*c-dz*s)<10*p.size&&Math.abs(dx*s+dz*c)<10*p.size;
    });
    return {street,blocked};
}
// The generated home towns use metre links rather than MVT tiles. Reuse
// the same lane and separation rules, retaining only the active plan.
let activePlan,activeRoutes;
export function townRoutes(plan){
    if(plan!==activePlan){
        activePlan=plan;
        activeRoutes=[];
        for(const {a:[x,z],b:[u,v],main} of plan.links){
            const d=Math.hypot(u-x,v-z),k=main?9:10;
            if(d<48)continue;
            const e={x,z,u,v,d,k,dx:(u-x)/d,dz:(v-z)/d,start:0};
            activeRoutes.push({path:[e],d,k});
        }
    }
    return activeRoutes;
}
export function attend(p,vehicles,policy){
    let best=0;
    const future=.42+.47*lead(policy,13);
    for(const a of vehicles){
        const dx=a.x-p.x+future*a.vx,dz=a.z-p.z+future*a.vz;
        const w=Math.max(0,1-Math.hypot(dx,dz)/7.5);
        if(w<=best)continue;
        best=w;
        const delta=Math.atan2(-dz,dx)-p.yaw;
        p.look=p.yaw+Math.atan2(Math.sin(delta),Math.cos(delta))*w;
    }
    if(best>0){
        p.yaw=p.look;
        p.speed*=1-best;
        p.wave=Math.max(p.wave||0,best*.41);
    }
    return p;
}
// Hold back a driver approaching the player or a slower car on the
// same lane. State belongs to the active district, never to the atlas.
// A time jump resynchronises all traffic to the analytic schedule.
export function dispatch(){
    let last,previous=[],cars=new Map(),routes;
    return (lines,time,x,z,player,draw,policy)=>{
        // The resident predictor adjusts how far ahead a driver anticipates
        // a crossing. Never extrapolate further than the stopping horizon.
        const horizon=1.1+.68*lead(policy,13);
        const h=time-last;
        if(routes!==lines||!(h>=0&&h<.6)){cars.clear();previous=[];}
        last=time;routes=lines;
        const obstacles=player?[...previous,player]:previous;
        const dt=h>0&&h<.6?h:0;
        const visible=[];
        const now=rides(lines,time,x,z,draw,(path,i,cruise,along,length)=>{
            let lane=cars.get(path);
            if(!lane){lane=[];cars.set(path,lane);}
            const c=lane[i];
            if(!c||!dt)return c??{along,speed:cruise};
            const dx=Math.cos(c.angle),dz=-Math.sin(c.angle);
            let request=cruise;
            for(const a of obstacles){
                if(a===c||a.fleet>2)continue;
                const u=a.x-c.x,v=a.z-c.z,head=u*dx+v*dz;
                if(head<=0||head>50)continue;
                const side=v*dx-u*dz;
                if(Math.abs(side)>1.95){
                    // Give way to crossing traffic from the right and to
                    // the player from either side. Ignore receding traffic.
                    if(side<0&&a!==player)continue;
                    const cross=(a.vz||0)*dx-(a.vx||0)*dz;
                    if(cross*side>=0)continue;
                    const wait=-side/cross;
                    if(wait>horizon)continue;
                    const gap=head+wait*((a.vx||0)*dx+(a.vz||0)*dz-c.speed);
                    if(Math.abs(gap)<(a.fleet===2||c.fleet===2?8:5))request=0;
                    continue;
                }
                const free=head-(a.fleet===2||c.fleet===2?8:5.35);
                const limit=Math.max(0,free/1.26);
                request=Math.min(request,limit);
            }
            const speed=Math.max(0,c.speed+Math.max(-8*dt,Math.min(3.2*dt,request-c.speed)));
            return {speed,along:(c.along+(i%2?-1:1)*dt*speed+length)%length};
        },c=>{if(c.fleet<3)visible.push(c);});
        for(const row of cars.values())row.length=0;
        // A vehicle hidden at a junction still has a speed and route.
        for(const c of visible)cars.get(c.path)[c.index]=c;
        previous=now;
        return now;
    };
}
