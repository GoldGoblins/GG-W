// Coordinates follow the pinned Aquarius v5 Optics and World renderers.
// Field height is the coarse two-octave ss_cf_terrain_h used for ray marching
// (aquariuslab/computer, softspace_optics_wasm.c, CC BY 4.0, adapted to JS).
import {localSite,localXZ,nearLagoon,planetFrame,travel,remoteGround,pace,radius,seaFloor,visit as destination} from './RelationCloudPlanet.js';

import {bodies,transfer,flightScale,fly,faceSun} from './RelationCloudCosmos.js';
const clamp=(x,a,b)=>Math.max(a,Math.min(x,b));
const radians=Math.PI/180;
function noise(x,z){
    const ix=Math.floor(x),iz=Math.floor(z);
    const hash=(i,j)=>{
        let n=(Math.imul(i,374761393)+Math.imul(j,668265263)+0x27d4eb2d)>>>0;
        n=Math.imul(n^(n>>>13),1274126177);
        return ((n^(n>>>16))>>>8)/16777216;
    };
    const smooth=t=>t*t*(3-2*t),u=smooth(x-ix),v=smooth(z-iz);
    return (1-v)*((1-u)*hash(ix,iz)+u*hash(ix+1,iz))+v*((1-u)*hash(ix,iz+1)+u*hash(ix+1,iz+1));
}
export function terrainHeight(g,x,z){
    if(!g||g[0]<.5)return 0;
    const frequency=g[2]>.01?g[2]:.30,ridge=clamp(g[3],0,1);
    x=x*frequency+g[31]*.25;z=z*frequency-g[31]*.18;
    const sample=(x,z)=>{
        const n=noise(x,z);
        return ridge>.01?n*(1-ridge)+ridge*(1-Math.abs(2*n-1))**2:n;
    };
    const detail=sample((.8*x-.6*z+13.7)*2.03,(.6*x+.8*z+7.3)*2.03);
    return (.52*(sample(x,z)+.49*detail)-.46)*2*g[1];
}
export function floorHeight(g,x,z){
    const h=terrainHeight(g,x,z);
    return g?.[16]>.5?Math.max(g[17],h):h;
}

// GG's island is a coastal envelope around the selected Sphere144 relief.
// One height function for the sampler, scenery placement and walking.
export const pier={start:-6.6,end:3.2,z:-4.6,half:.78,height:.48};
// Centres, wall radii and entrance headings in the same frame as the pier.
// Metres. The rendered meshes, contacts and camera all use the same landmarks.
export const eyeM=1.61, eaves=2.53;
export const beacon={foot:2.24,wall:y=>1.98-.063*y,gallery:12.9,top:17.4};
export const cottages=[[4.48,-4.76,1.36,3.04],[5.45,-1.38,1.47,2.77],
    [2.65,-8.22,1.38,2.35],[4.78,5.87,1.55,2.86],[-15.27,13.3,1.43,5.79]];
// Optional extension of the *local* ground sample. Never modify the 96
// floats of the Aquarius program. The relief atlas, water basin, walker and
// survey all use this exact function, including after a display hand-off.
export const reefs=[[-3,22,5.7],[-21,-19,4.7]];
export function reefRadius(g,id,a){
    const seed=g[41]+id*2.7;
    return reefs[id][2]+.57*Math.sin(3*a+seed)+.34*Math.cos(5*a-seed*.7)+.19*Math.sin(8*a+seed);
}
export function reefPoint(g,id,a,offset=0){
    const [x,z]=reefs[id],r=reefRadius(g,id,a)+offset;
    return [x+r*Math.sin(a),z-r*Math.cos(a)];
}
export function beaconPoint(g,id){
    return reefPoint(g,id,id?-.55:.14,1.12);
}
function reefHeight(g,id,x,z,relief){
    const [cx,cz]=reefs[id],dx=x-cx,dz=z-cz;
    const a=Math.atan2(dx,-dz),radius=reefRadius(g,id,a),r=Math.hypot(dx,dz);
    // Interpolate the nine learned ridge displacements around the ring.
    const k=4.5+a*(4.5/Math.PI),i=Math.floor(k),f=k-i,u=f*f*(3-2*f);
    const lift=((1-u)*g[32+i%9]+u*g[32+(i+1)%9])*.012;
    const seaPass=id===0?clamp((Math.abs(a)-2.36)*2.1,0,1):0;
    const seed=g[41]+id*2.7;
    const ridge=.29+.18*Math.sin(a*4+seed)+.14*Math.sin(a*2-seed)+.19*relief+lift;
    const flank=r-radius;
    const headland=Math.exp(-((flank-1.42)**2)*1.5)*(1.45+1.29*Math.cos(3*a-seed))*
        (.54+.38*Math.cos(2*a+seed)+.2*relief);
    const bed=ridge-.13*flank*flank+headland-seaPass*1.35;
    return Math.max(-3,Math.min(bed-1.2*clamp(2-r,0,1),2*(reefs[id][2]+2.65-r)));
}
// The outer islands use the same height sampler as the walking surface,
// seabed and reflection. The last column selects the local landform.
export const outerIslands=[
    [-47,-36,10,8,'ridge'],[-11,-48,11,7,'crescent'],[22,-45,10,11,'caldera'],
    [48,-23,8,13,'ridge'],[45,8,9,7,'dunes'],[38,45,12,9,'crescent'],
    [4,48,9,7,'ridge'],[-29,46,12,9,'caldera'],[-49,16,8,11,'dunes'],
    [-47,-9,6,5,'stacks']
];
// Coordinates are bounded to the archipelago here. Use the same small
// distance function for walking and the 768² seabed samples.
const coastalRadius=(x,z)=>Math.sqrt(x*x+z*z);
function offshore(g,x,z,relief){
    let h=-3;
    for(let i=0;i<outerIslands.length;i++){
        const island=outerIslands[i],u=(x-island[0])/island[2],w=(z-island[1])/island[3];
        if(Math.abs(u)>1.55||Math.abs(w)>1.55)continue;
        // Deep water outside every shelf has no terrain noise contribution.
        relief??=terrainHeight(g,x,z);
        const type=island[4];
        const a=Math.atan2(w,u),s=(g[41]??g[31])+i*2.39;
        const r=coastalRadius(u,w),shape=.09*Math.sin(3*a+s)+.046*Math.sin(7*a-s);
        const rough=clamp(relief,-.6,.6);
        const coast=1-r+shape*Math.min(1,r*2)+.18*rough;
        const bank=clamp(coast*2.5,0,1);
        let y=1.62*coast;
        if(type==='ridge'){
            const spine=w+.24*Math.cos(4*u+s);
            y+=bank*(4.2+1.6*Math.cos(8*u)+1.4*rough)*Math.exp(-spine*spine*11);
        }else if(type==='caldera'){
            const rim=r-.51+shape*.4;
            y+=bank*(3.27+1.05*Math.cos(3*a+s)+rough)*Math.exp(-rim*rim*44);
            y=Math.min(y,(r-.28)*14);
        }else if(type==='crescent'){
            const c=Math.cos(s),d=Math.sin(s);
            y=Math.min(y,(coastalRadius(u-.54*c,w-.54*d)-.73)*2.6);
        }else if(type==='stacks'){
            const top=Math.max(.31-coastalRadius(u-.4,w+.3),.36-coastalRadius(u+.22,w-.33),
                .21-coastalRadius(u+.42,w+.36));
            y=Math.min(y*3.1,top*23+rough);
        }else y=.63*y+.15*bank*Math.sin(12*u+4*w+2*rough);
        // Ease the submerged shelf down to the deep bed before leaving
        // this island's sampling bounds. Never expose the bounding square.
        const drop=clamp((-coast-.04)/.43,0,1);
        const blend=clamp((r-1.18)/.36,0,1);
        const f=Math.max(blend,drop);
        h=Math.max(h,y-(y+3)*f*f*(3-2*f));
    }
    return h;
}
export function islandHeight(g,x,z){
    const sq=v=>v*v;
    const extent=Math.max(Math.abs(x),Math.abs(z));
    if(extent>=34)return g[17]+offshore(g,x,z);
    const relief=terrainHeight(g,x,z);
    const bay=-1.85+3.45*Math.exp(-sq((z+2)/4.7))+.32*Math.sin(z*.81+g[31])+.54*relief;
    const edge=16-coastalRadius(x-10,(z+2)*.74);
    const inland=Math.min(edge,x-bay);
    const hill=Math.exp(-sq((x-7)/5.5)-sq((z+12)/5.8));
    const ridge=Math.exp(-sq((x-14)/6)-sq((z+5)/12));
    const dunes=clamp((inland-1.6)*.35,0,1);
    const peak=hill*(5.6+1.55*g[1])+ridge*3.1;
    const main=.125*inland+dunes*(peak+relief*(.65+.54*peak));
    const reef=3.45-coastalRadius(x+13,(z+10)*1.3)+relief;
    const cape=6.7-coastalRadius((x+7)*.8,z+24)+1.2*relief;
    const spit=5.1-coastalRadius((x+15)*.64,z-12)+relief;
    const rock=4.8-coastalRadius(x+25,(z+2)*.74)+1.7*relief;
    // Keep every deck level even where the approaches of neighbouring
    // cottages overlap. Blend the slopes independently of placement order.
    let h=Math.max(-3,main,reef*.26,cape*(.57+.20*relief),spit*.24,rock*(.66+.3*relief)),weight=1;
    if(g.length===42){
        if(Math.abs(x+3)<10&&Math.abs(z-22)<10)h=Math.max(h,reefHeight(g,0,x,z,relief));
        if(Math.abs(x+21)<9&&Math.abs(z+19)<9)h=Math.max(h,reefHeight(g,1,x,z,relief));
    }
    // Give each submerged bank a rounded falloff before the chart ends.
    // The shallow grade of the main beach used to expose the square cut.
    if(h<-.24){
        const fall=clamp((-h-.24)/.78,0,1);
        const outer=clamp((coastalRadius(x,z)-14)/16,0,1);
        h+=(-3-h)*fall*fall*(3-2*fall)*outer*outer*(3-2*outer);
    }
    if(extent>31){
        const edge=(extent-31)/3;
        h+=(offshore(g,x,z,relief)-h)*edge*edge*(3-2*edge);
    }
    for(const [cx,cz,r] of cottages){
        const dx=x-cx,dz=z-cz;
        if(Math.abs(dx)>2.3*r||Math.abs(dz)>2.3*r)continue;
        const d=Math.hypot(dx,dz)/r,level=cx<0?.89:.36+.045*(cx-3);
        if(d<=1.30)return g[17]+level;
        if(d>=2.30)continue;
        const a=2.30-d,b=a*a*(3-2*a),w=b/Math.max(1e-10,1-b);
        h+=w*level;weight+=w;
    }
    return g[17]+h/weight;
}
export function walkHeight(scene,x,z){
    const g=scene.ground;
    if(!scene.island)return floorHeight(g,x,z);
    const dx=Math.max(0,pier.start-x,x-pier.end);
    const dz=Math.max(0,Math.abs(z-pier.z)-pier.half);
    const deck=clamp(1-Math.hypot(dx,dz)*2.5,0,1);
    let surface=islandHeight(g,x,z);
    for(const [cx,cz,r] of cottages){
        if(Math.abs(x-cx)>1.5*r||Math.abs(z-cz)>1.5*r)continue;
        const ramp=clamp((1.45-Math.hypot(x-cx,z-cz)/r)*5,0,1);
        surface+=.16*ramp*ramp*(3-2*ramp);
    }
    return Math.max(surface,g[17]+pier.height*deck);
}

// Project out only the component through a wall, preserving the tangent.
// The front two missing panels form the opening in the 16-sided cottages.
export function slideCoast(g,view,x,z){
    function wall(cx,cz,r,heading){
        const dx=x-cx,dz=z-cz;
        if(Math.abs(dx)>r+.16||Math.abs(dz)>r+.16)return;
        const d=Math.hypot(dx,dz),tower=heading===undefined;
        if(!d||d>=r+.13||!tower&&d<=r-.13)return;
        if(view.y>islandHeight(g,cx,cz)+(tower?beacon.top:eaves+.98))return;
        if(!tower&&(dx*Math.cos(heading)+dz*Math.sin(heading))/d>Math.cos(Math.PI/8-.12/r))return;
        const outside=tower||Math.hypot(view.x-cx,view.z-cz)>=r;
        const radius=r+(outside?.13:-.13);
        x=cx+dx*radius/d;z=cz+dz*radius/d;
    }
    for(const row of cottages)wall(...row);
    if(g.length===42){
        for(let id=0;id<2;id++){
            if(Math.abs(x-reefs[id][0])>10||Math.abs(z-reefs[id][1])>10)continue;
            const [cx,cz]=beaconPoint(g,id);
            const h=view.y-islandHeight(g,cx,cz)-eyeM;
            wall(cx,cz,h<.38?beacon.foot:h<beacon.gallery-2?beacon.wall(h):1.88);
        }
    }
    view.x=x;view.z=z;
}

// Reuse the native prepared perspective for the initial image, including
// special framing of mechanical parts. Check the v5 layout on every use.
// If it changes, only the public orbit uniforms are used.
export function fieldCamera(ex,w,h,view){
    const at=ex.ss_opt_harmonics_ptr()+107*4;
    if(at+72>ex.memory.buffer.byteLength)return null;
    const f=new Float32Array(ex.memory.buffer,at,15);
    const [width,height,mode]=new Uint32Array(ex.memory.buffer,at+60,3);
    const near=(a,b)=>Math.abs(a-b)<.002;
    if(width!==w||height!==h||mode!==2||!near(f[14],w/h)||!near(f[13],.55)||
        !near(f[12],3.15)||!near(f[0],.20578)||!near(f[2],2.59174)||!f.every(Number.isFinite)||
        !near(Math.hypot(f[3],f[4],f[5]),1)||!near(f[6],-f[5]/Math.hypot(f[3],f[5]))||
        !near(f[7],0)||!near(f[10],Math.hypot(f[3],f[5])))return null;
    const home={x:f[0],y:f[1],z:f[2],yaw:Math.atan2(f[3],-f[5]),pitch:Math.asin(clamp(f[4],-1,1))};
    if(view?.moved){
        const {x,y,z,yaw,pitch}=view;
        if(![x,y,z,yaw,pitch].every(v=>Number.isFinite(v)&&Math.abs(v)<=64))throw Error('CAMERA_INVALID');
        const s=Math.sin(yaw),c=Math.cos(yaw),a=Math.sin(pitch),b=Math.cos(pitch);
        // Only the eye and the three orthonormal basis vectors of SsPreparedScene.
        f.set([x,y,z,s*b,a,-c*b,c,0,s,-s*a,b,c*a]);
    }
    return home;
}

// Interaction, collision and motion sampling always use the walker.
// Only the render eye is displaced. Reduce boom length at steep ridges.
// The mould of the sloop is 2.66 by .90. Scale about the waterline.
const scale=2.3;
export const sloop={scale,length:2.66*scale,beam:.9*scale,keel:scale,
    waterline:.065*scale,deck:(.065+.239)*scale,helm:.525*scale,draft:.155*scale};
export const berth={x:-8.65,z:-2.12,yaw:-1.08};
const probes=[[0,0],[-1.28,0],[1.28,0],[-.82,.31],[-.82,-.31],[.82,.31],[.82,-.31],[0,.44],[0,-.44]];
function navigable(g,frame,yaw){
    const s=Math.sin(yaw),c=Math.cos(yaw);
    for(const [u,w] of probes){
        const up=travel(frame,scale*(u*s+w*c),scale*(w*s-u*c),0)[1];
        const x=up[0]*radius,z=up[2]*radius;
        if(nearLagoon(up)){
            if(x>pier.start-.15&&x<pier.end+.15&&Math.abs(z-pier.z)<pier.half+.14)return false;
            if(islandHeight(g,x,z)-g[17]>-sloop.draft-.035)return false;
        }else if(seaFloor(up)>-sloop.draft-.035)return false;
    }
    return true;
}
function support(scene,frame){
    const up=frame[1];
    if(nearLagoon(up))return walkHeight(scene,up[0]*radius,up[2]*radius);
    const h=scene.ground[17]+remoteGround(up),site=localSite(up);
    if(site?.kind==='roman'){
        const [u,v]=localXZ(site,up);
        // The Forum slab is centred two metres south of the temple axis.
        if(Math.abs(u)<16&&Math.abs(v-2)<28)return h+.116;
    }
    return h;
}
export function chase(a){
    return a.distance*(a.ride==='boat'?2.36:a.ride?1.34+.16*Math.min(1,Math.abs(a.velocity)/100):a.lens?.54:.86);
}
export function followView(view,ground){
    const a=view.actor;
    if(!a||view.space||view.diving)return view;
    const ride=a.ride,boat=ride==='boat';
    const pitch=clamp(view.pitch-(boat?.33:ride?.215:.16)+(a.trim||0)*.62,-1.47,1.19),back=Math.cos(pitch);
    const distance=chase(a);
    const shoulder=ride||a.flight?0:Math.min(.62,distance*.25);
    const dx=-Math.sin(view.yaw)*back,dz=Math.cos(view.yaw)*back;
    const altitude=view.y-ground[17],scene={island:true,ground};
    let frame=view.frame,y=view.y-.48;
    for(let i=1;i<=10;i++){
        const d=distance*i/10,offset=shoulder*i/10;
        const next=travel(view.frame,d*dx+offset*Math.cos(view.yaw),d*dz+offset*Math.sin(view.yaw),altitude);
        const h=view.y-.48-d*Math.sin(pitch),floor=support(scene,next)+.21;
        if(h<floor&&i>1)break;
        frame=next;y=Math.max(h,floor);
    }
    return {...view,frame,x:frame[1][0]*radius,z:frame[1][2]*radius,y,pitch,roll:-(a.bank||0)*.13};
}

export function sceneNavigation(button,environment,changed,action){
    let scene=null,view=null,drag=null,suppressClick=false,raf=0,last=0,eye=0;
    let visitId=0;
    const gear={merlin:true,boots:false,lens:false,tool:0,shield:false,outfit:5,tint:0};
    const keys=new Set();
    let steering=false,freeLook=null,foot=1,prevX=0,prevZ=0;
    function stop(){
        if(view?.actor){Object.assign(view.actor,{hold:null,tap:null,speed:0,velocity:0,bank:0,
            trim:view.space?view.actor.trim||0:0,climb:0,boost:false});}
        keys.clear();cancelAnimationFrame(raf);raf=0;drag=null;steering=false;freeLook=null;
    }
    function reset(){
        eye=scene?.eyeHeight??0;
        view=scene?{...scene.home,moved:false}:null;
        if(scene?.island){
            prevX=view.x;prevZ=view.z;foot=1;
            view.visitId=++visitId;
            view.frame=planetFrame(view.x,view.z);
            view.prints=new Float32Array(16*4);
            view.ripples=new Float64Array(12);
        }
    }
    // Keep the last few steps with the shared view, so both displays see
    // the same impressions even if one of them skips a camera update.
    function step(){
        const {x,z,prints}=view;
        const dist=Math.hypot(x-prevX,z-prevZ);
        if(dist<.51)return;
        const s=(x-prevX)/dist,c=(prevZ-z)/dist;
        prevX=x;prevZ=z;
        const height=islandHeight(scene.ground,x,z)-scene.ground[17];
        if(eye>scene.eyeHeight+.01||dist>.86||height>.41||
           x>pier.start&&x<pier.end&&Math.abs(z-pier.z)<pier.half)return;
        if(height<.022){
            view.ripples.copyWithin(3,0,9);
            view.ripples.set([x,z,performance.timeOrigin+performance.now()]);
            return;
        }
        prints.copyWithin(4,0,prints.length-4);
        prints.set([x+foot*.096*c,z+foot*.096*s,s,c]);
        foot=-foot;
    }
    function move(dx,dz,dy=0){
        if(!scene)return;
        if(scene.fire||!scene.ground){
            view.yaw+=dx*.8;
            view.zoom=clamp(view.zoom*Math.exp(dz*.56),.4,3.3);
        }else{
            const pilot=view.space&&view.actor;
            const yaw=freeLook!==null&&pilot?pilot.yaw:freeLook??view.yaw;
            const c=Math.cos(yaw),s=Math.sin(yaw);
            const aim=view.space&&(steering||freeLook===null||pilot);
            const pitch=pilot&&freeLook!==null?pilot.trim||0:view.pitch;
            const reach=aim?dz*Math.cos(pitch):dz;
            const east=dx*c+reach*s,south=dx*s-reach*c;
            if(view.space){
                const [right,up,back]=view.frame;
                const vertical=dy+(aim?dz*Math.sin(pitch):0);
                // Fly in the inertial frame. The old early return skipped
                // the actor's entire heading update after leaving Earth.
                if(pilot&&(dx||dz||dy)&&freeLook===null){
                    if(dx||dz)pilot.yaw=yaw+Math.atan2(dx,reach);
                    pilot.trim=Math.atan2(vertical,Math.hypot(dx,reach));
                }
                if(fly(view.space,right.map((v,i)=>east*v+vertical*up[i]+south*back[i]))){
                    const d=view.space.delta,r=Math.hypot(...d),n=d.map(x=>x/r);
                    const x=n[0]*radius,z=n[2]*radius;
                    // Keep the sight line when reattaching to the ground
                    // frame, including a return to the southern hemisphere.
                    const forward=right.map((v,i)=>
                        (Math.sin(view.yaw)*v-Math.cos(view.yaw)*back[i])*Math.cos(view.pitch)+
                        up[i]*Math.sin(view.pitch));
                    view.frame=planetFrame(x,z,n[1]<0?-1:1);
                    const project=axis=>axis.reduce((sum,v,i)=>sum+v*forward[i],0);
                    view.yaw=Math.atan2(project(view.frame[0]),-project(view.frame[2]));
                    view.pitch=Math.asin(clamp(project(n),-1,1));
                    if(pilot){pilot.yaw=view.yaw;pilot.trim=0;pilot.bank=0;}
                    prevX=view.x=x;prevZ=view.z=z;
                    view.y=scene.ground[17]+r-radius;eye=r-radius;
                    delete view.space;
                }
                return;
            }
            let surface,local=false;
            if(scene.island){
                const sea=scene.ground[17];
                const frame=travel(view.frame,east,south,view.y-sea);
                const x=frame[1][0]*radius,z=frame[1][2]*radius;
                local=nearLagoon(frame[1]);
                if(local&&view.y-sea<15&&(dx||dz)){
                    const x0=view.x,z0=view.z;
                    const pieces=Math.ceil(Math.hypot(dx,dz)/.16);
                    for(let i=0;i<pieces;i++)slideCoast(scene.ground,view,view.x+(x-x0)/pieces,view.z+(z-z0)/pieces);
                    view.frame=Math.hypot(view.x-x,view.z-z)>1e-7?planetFrame(view.x,view.z):frame;
                }else{view.x=x;view.z=z;view.frame=frame;}
                surface=local?walkHeight(scene,view.x,view.z):support(scene,frame);
            }else{
                view.x=clamp(view.x+east,-32,32);view.z=clamp(view.z+south,-32,32);
                surface=walkHeight(scene,view.x,view.z);
            }
            // Walking follows the surface. While flying keep world altitude
            // until the ground catches up or the user lands.
            if(steering&&dz&&(!view.actor||view.actor.flight)){
                dy+=dz*Math.tan(view.pitch);
                if(!view.diving&&eye<=scene.eyeHeight&&dy<0&&!keys.has('control'))dy=0;
            }
            if(scene.island){
                const sea=scene.ground[17];
                const floor=local?islandHeight(scene.ground,view.x,view.z):sea+seaFloor(view.frame[1]);
                // A deck remains walkable. Once immersed the seabed, not a
                // deck above the swimmer, defines the lower bound.
                if(view.diving||surface<=sea+.001&&floor<sea-.18&&view.y+dy<sea+.18){
                    const level=Math.max(floor+.18,view.y+dy);
                    view.diving=level<sea;
                    view.y=level;
                    eye=level-(view.diving?sea:surface);
                    prevX=view.x;prevZ=view.z;
                    return;
                }
            }
            const actor=view.actor;
            if(actor){
                const walking=!actor.flight&&!actor.jumps;
                eye=walking?eyeM:Math.max(eyeM,view.y-surface+dy);
                if(eye<=eyeM&&dy<=0&&!actor.flight){
                    actor.jumps=0;actor.vy=0;actor.hold=null;
                }
                if(dx||dz){
                    actor.yaw=yaw+Math.atan2(dx,dz);
                    actor.stride+=Math.hypot(dx,dz)*4.5;
                }
            }else if(eye>scene.eyeHeight)eye=Math.max(scene.eyeHeight,view.y-surface+dy);
            else eye=Math.max(.18,eye+dy);
            if(!scene.island)eye=Math.min(16,eye);
            view.y=surface+eye;
            if(view.nara&&(view.y-scene.ground[17]>1450||localSite(view.frame[1])?.name!=='lyshamn')){
                api.visit('nara');return;
            }
            if(view.inside)view.y=Math.min(view.y,scene.ground[17]+radius-100);
            else if(scene.island&&radius+view.y-scene.ground[17]>=transfer){
                const r=radius+view.y-scene.ground[17];
                if(view.actor)Object.assign(view.actor,{flight:true,jumps:0,hold:null,tap:null,
                    trim:view.actor.ride?view.actor.trim:view.pitch,bank:0});
                view.space={anchor:0,delta:view.frame[1].map(x=>r*x),band:0};
            }
            if(local&&!view.actor?.jumps&&!view.actor?.flight)step();
            else if(scene.island){prevX=view.x;prevZ=view.z;}
        }
    }
    function update(){
        view.yaw=Math.atan2(Math.sin(view.yaw),Math.cos(view.yaw));
        view.moved=true;
        changed();
    }
    function tick(now){
        raf=0;
        const a=view?.actor;
        if(!scene||(!keys.size&&!a?.jumps&&!a?.speed&&!a?.velocity&&!a?.vy&&!a?.bank&&!a?.climb&&!a?.trim))return;
        // A delayed frame is not an instruction to catch up a whole
        // sprint. Drop the backlog, including after a shader compilation.
        const dt=clamp((now-last)/1000,0,view.space ? .05 : .08);last=now;
        const down=(...labels)=>Number(labels.some(k=>keys.has(k)));
        const dx=down('d','arrowright')-down('a','arrowleft'),dz=down('w','arrowup')-down('s','arrowdown');
        if(a?.ride&&!view.space){
            drive(a,dx,dz,dt,down('space')-down('control'));
            update();
            if(keys.size||a.velocity||a.vy||a.bank||a.climb||a.trim)raf=requestAnimationFrame(tick);
            return;
        }
        const boost=view.space?flightScale(view.space)*(keys.has('shift')?4:1):scene.island?pace(eye,keys.has('shift')):1;
        const speed=dt*boost*2.35*(a?.boots&&!a.flight?1.25:1)/Math.max(1,Math.hypot(dx,dz));
        let vertical=(down('space')-down('control'))*dt*3.4*boost;
        if(a){
            a.speed=(dx||dz)&&!a.flight&&!a.jumps?1:0;
            if(a.hold!==null&&keys.has('space')&&now-a.hold>=950){
                a.flight=true;a.jumps=0;a.hold=null;a.vy=0;a.tap=null;
            }
            if(!a.flight&&!view.space){
                vertical=0;
                if(a.jumps){
                    vertical=a.vy*dt-4.905*dt*dt;
                    a.vy=Math.max(-65,a.vy-9.81*dt);
                    if(a.vy<=-65)vertical=-65*dt;
                }
            }
        }
        if(dx||dz||vertical||a){
            move(dx*speed,dz*speed*(steering&&!view.space&&(!a||a.flight)?Math.cos(view.pitch):1),vertical);
            update();
        }
        if(keys.size||a?.jumps)raf=requestAnimationFrame(tick);
    }
    function board(kind){
        if(!scene.island||view.space||view.diving)return false;
        if(!view.actor)toggleWalker();
        const a=view.actor;
        if(a.ride){
            const boat=a.ride==='boat';
            if(boat){
                // Step out on the pier when moored. Away from the pier
                // use the same sea-level support as a walking visitor.
                const {x,z}=view.boat;
                const near=view.frame[1][1]>0&&Math.hypot(x-berth.x,z-berth.z)<2.8;
                view.frame=near?planetFrame(pier.start+.41,pier.z):
                    travel(view.boat.frame,1.47*Math.cos(a.yaw),1.47*Math.sin(a.yaw),0);
                view.x=view.frame[1][0]*radius;view.z=view.frame[1][2]*radius;
            }
            Object.assign(a,{ride:null,velocity:0,bank:0,trim:0,climb:0,boost:false});
            const floor=support(scene,view.frame);
            a.flight=!boat&&view.y>floor+3;
            eye=a.flight?view.y-floor:eyeM;view.y=floor+eye;
        }else{
            const b=view.boat??berth;
            if(kind==='boat'&&(Math.hypot(...view.frame[1].map((v,i)=>v-(b.frame??planetFrame(b.x,b.z))[1][i]))*radius>3.7||
                view.y-scene.ground[17]>3.5))return false;
            if(kind==='racer'&&eye>8&&!a.flight)return false;
            Object.assign(a,{ride:kind,velocity:0,bank:0,trim:0,climb:0,boost:false,speed:0,flight:false,hold:null,tap:null,jumps:0,vy:0});
            if(kind==='boat'){
                view.boat={...b,frame:b.frame??planetFrame(b.x,b.z)};a.yaw=b.yaw;view.yaw=b.yaw+.51;
                a.distance=Math.max(a.distance,3.8);
            }else a.yaw=view.yaw;
            view.pitch=-.045;
            drive(a,0,0,0);
        }
        update();return true;
    }
    function drive(a,turn,throttle,dt,vertical=0){
        const boat=a.ride==='boat',boost=keys.has('shift');
        // W is a throttle. Shift adds thrust. Coasting, braking and reverse
        // have different response times, including on slow frames.
        a.boost=boost&&throttle>0;
        const target=throttle>0?(boat?(boost?9:4.7):(boost?148:59)):throttle*(boat?2.4:16);
        const braking=throttle&&a.velocity*throttle<0;
        const acceleration=boat?(braking?7:boost?4.8:2.9):braking?76:!throttle?24:boost?43:19;
        const delta=acceleration*dt;
        a.velocity+=clamp(target-a.velocity,-delta,delta);
        const speed=Math.abs(a.velocity);
        const spin=turn*dt*(boat?1.06:1.88/(1+.012*speed));
        const yaw=a.yaw+spin;
        const trim=boat?0:clamp((steering?view.pitch:0)+vertical*.69,-.88,.88);
        a.trim+=(trim-a.trim)*(1-Math.exp(-4.3*dt));
        const climb=boat?0:speed*Math.sin(a.trim)+vertical*(boost?43:12);
        a.climb+=(climb-a.climb)*(1-Math.exp(-5.4*dt));
        if(!trim&&Math.abs(a.trim)<.001)a.trim=0;
        if(!vertical&&!a.trim&&Math.abs(a.climb)<.04)a.climb=0;
        const path=dt*a.velocity*Math.cos(a.trim);
        if(boat){
            const b=view.boat;
            const next=travel(b.frame,path*Math.sin(yaw),-path*Math.cos(yaw),0);
            if(!navigable(scene.ground,next,yaw)){a.velocity=0;a.bank=0;return;}
            Object.assign(b,{frame:next,x:next[1][0]*radius,z:next[1][2]*radius,yaw});
            view.frame=travel(next,-sloop.helm*Math.sin(yaw),sloop.helm*Math.cos(yaw),0);
            view.x=view.frame[1][0]*radius;view.z=view.frame[1][2]*radius;
            eye=eyeM+sloop.deck;view.y=scene.ground[17]+eye;
        }else{
            const parts=Math.max(1,Math.ceil(Math.abs(path)/.72));
            for(let i=0;i<parts;i++){
                const next=travel(view.frame,path*Math.sin(yaw)/parts,-path*Math.cos(yaw)/parts,view.y-scene.ground[17]);
                const floor=support(scene,next);
                // Brake at a wall. Carry momentum over the lip of a drop.
                if(floor>view.y-1.11&&path){a.velocity=0;break;}
                const x=next[1][0]*radius,z=next[1][2]*radius;
                if(nearLagoon(next[1])){
                    slideCoast(scene.ground,view,x,z);
                    if(Math.hypot(view.x-x,view.z-z)>.002){a.velocity=0;view.frame=planetFrame(view.x,view.z);break;}
                }
                view.x=x;view.z=z;view.frame=next;
                const wanted=floor+1.84;
                const hovering=!vertical&&!trim&&Math.abs(a.climb)<.04&&view.y-wanted>.55;
                if(hovering||vertical||trim||a.climb){
                    a.vy=0;
                    view.y=Math.max(wanted,view.y+a.climb*dt/parts);
                    if(view.y===wanted&&a.climb<0)a.climb=0;
                    eye=view.y-floor;
                    continue;
                }
                a.vy=Math.max(-48,a.vy-16*dt/parts);
                view.y=Math.max(wanted,view.y+a.vy*dt/parts);
                if(view.y===wanted)a.vy=0;
                eye=view.y-floor;
            }
        }
        if(!boat&&radius+view.y-scene.ground[17]>=transfer){
            view.space={anchor:0,delta:view.frame[1].map(x=>(radius+view.y-scene.ground[17])*x),band:0};
            Object.assign(a,{flight:true,velocity:0,climb:0,bank:0,trim:0,boost:false});
        }
        a.bank+=((boat?0:turn*clamp(speed/24,0,1))-a.bank)*(1-Math.exp(-5*dt));
        a.yaw=yaw;view.yaw+=spin;
        if(!turn&&Math.abs(a.bank)<.01)a.bank=0;
    }
    function toggleWalker(){
        if(view.diving)return;
        if(view.space){
            if(view.actor)delete view.actor;
            else view.actor={...gear,yaw:view.yaw,trim:view.pitch,distance:3.85,stride:0,speed:0,jumps:0,flight:true,hold:null};
            update();return;
        }
        if(view.actor){
            if(view.actor.ride)board(null);
            delete view.actor;
        }else{
            const ground=support(scene,view.frame);
            eye=Math.max(eyeM,view.y-ground);
            if(eye<eyeM+.6)eye=eyeM;
            view.y=ground+eye;
            view.actor={...gear,yaw:view.yaw,distance:3.85,stride:0,speed:0,vy:0,
                jumps:0,hold:null,tap:null,flight:eye>eyeM};
        }
        update();
    }
    function jump(a,now){
        if(a.flight){
            if(a.tap!==null&&now-a.tap<=360){
                a.flight=false;a.jumps=2;a.vy=0;a.tap=null;
            }else a.tap=now;
        }else if(a.jumps<2){
            a.vy=++a.jumps===1?5.55:6.25;
            if(a.jumps===2)a.hold=now;
        }
    }
    function input(kind,x=0,y=0,key=''){
        if(kind==='stop'){stop();return;}
        if(!scene||![x,y].every(Number.isFinite))return;
        if(kind==='gear'&&Object.hasOwn(gear,key)){
            if(key==='outfit'||key==='shield'||key==='tool'){
                gear.merlin=false;
                if(view.actor)view.actor.merlin=false;
            }
            const limit={tool:8,outfit:71,tint:7}[key];
            gear[key]=limit?Math.max(0,Math.min(limit,x|0)):!!x;
            if(view.actor){view.actor[key]=gear[key];update();}
            return;
        }
        if(kind==='reset'){stop();reset();changed();return;}
        if(kind==='steer'){
            steering=x>0&&!!scene.ground;
            freeLook=x<0?view.yaw:null;
            return;
        }
        if(kind==='key'){
            key=key.toLowerCase();
            if(key==='e'&&x&&view.space&&!view.space.band&&bodies[view.space.anchor].name==='nara'&&
                Math.hypot(...view.space.delta)<radius*8){
                api.visit('lyshamn');action?.('arrive');return;
            }
            if(scene.island&&key==='e'&&x&&!view.actor?.ride&&!view.space&&!view.diving){
                const site=localSite(view.frame[1]);
                if(site?.name==='nordpolen'||site?.name==='agartha'&&view.inside){
                    const [u,v]=localXZ(site,view.frame[1]);
                    if(site.name==='nordpolen'&&Math.hypot(u,v-27)<24||view.inside&&Math.hypot(u,v-29)<5){
                        const player=!!view.actor;
                        api.visit(view.inside?'porten':'agartha');
                        if(player)toggleWalker();
                        action?.('arrive');
                        return;
                    }
                }
            }
            if(scene.island&&key==='p'){if(x)board('racer');return;}
            if(scene.island&&key==='e'&&view.actor&&x&&board('boat'))return;
            if(scene.island&&key==='g'){if(x)toggleWalker();return;}
            if(scene.island&&/^[ebnv]$/.test(key)){
                if(x)action?.(key);
                return;
            }
            if(key==='r'&&x){input('reset');return;}
            if(key==='f'&&view.space&&x){
                stop();view.frame=faceSun(view.space);view.pitch=view.yaw=0;
                if(view.actor){view.actor.yaw=0;view.actor.trim=0;}
                update();return;
            }
            if(!/^(w|a|s|d|space|control|shift|arrow(left|right|up|down))$/.test(key))return;
            if(key==='shift'&&!scene.island)return;
            if(!scene.ground&&(key==='space'||key==='control'))return;
            if(view.actor&&!view.space&&!view.actor.ride&&key==='space'){
                if(x&&!keys.has(key))jump(view.actor,performance.now());
                if(!x)view.actor.hold=null;
            }
            if(x)keys.add(key);else keys.delete(key);
            if(!raf&&keys.size){last=performance.now();raf=requestAnimationFrame(tick);}
            return;
        }
        const rates=environment()?.rates??{yaw:.225,pitch:.15,limit:75};
        if(kind==='look'){
            const orbit=scene.fire||!scene.ground,limit=(scene.island?89.99:rates.limit)*radians;
            view.yaw+=(orbit?-1:1)*x*rates.yaw*radians;
            view.pitch=clamp(view.pitch-y*rates.pitch*radians,orbit?-.35:-limit,orbit?1.14:limit);
            if(view.space&&view.actor&&steering){
                view.actor.yaw=view.yaw;view.actor.trim=view.pitch;
            }
        }else if(kind==='wheel'&&view.actor){
            view.actor.distance=clamp(view.actor.distance*Math.exp(-y*.16),1.25,8);
        }else if(kind==='wheel')move(0,clamp(y,-3,3)*.35);
        else return;
        update();
    }
    button.addEventListener('pointerdown',e=>{
        if(!scene||e.button!==0&&e.button!==2)return;
        button.focus({preventScroll:true});
        input('steer',e.button===2?1:-1);
        suppressClick=false;drag={x:e.clientX,y:e.clientY,id:e.pointerId};
        button.setPointerCapture(e.pointerId);
    });
    button.addEventListener('pointermove',e=>{
        if(e.pointerId!==drag?.id)return;
        const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
        if(!suppressClick&&Math.hypot(dx,dy)<3)return;
        suppressClick=true;drag.x=e.clientX;drag.y=e.clientY;
        input('look',dx,dy);
    });
    button.addEventListener('lostpointercapture',()=>{drag=null;input('steer',0);});
    button.addEventListener('contextmenu',e=>{if(scene)e.preventDefault();});
    button.addEventListener('click',e=>{
        if(suppressClick&&e.detail){e.preventDefault();e.stopImmediatePropagation();}
        suppressClick=false;
    },true);
    button.addEventListener('wheel',e=>{
        if(!scene||document.activeElement!==button||e.ctrlKey)return;
        e.preventDefault();input('wheel',0,-e.deltaY/(e.deltaMode?3:100));
    },{passive:false});
    for(const name of ['keydown','keyup'])button.addEventListener(name,e=>{
        const key=e.key===' '?'space':e.key.toLowerCase();
        if(!scene||!/^(w|a|s|d|space|control|shift|r|f|e|b|n|v|g|p|arrow(left|right|up|down))$/.test(key))return;
        if(/^[ebnvgp]$/.test(key)&&(!scene.island||e.ctrlKey))return;
        if(key==='f'&&(!view.space||e.ctrlKey))return;
        if(key==='shift'&&!scene.island)return;
        if(name==='keydown'&&(e.altKey||e.metaKey||key==='r'&&e.ctrlKey))return;
        if(!scene.ground&&(key==='space'||key==='control'||e.ctrlKey))return;
        e.preventDefault();e.stopPropagation();
        if(!e.repeat)input('key',Number(name==='keydown'),0,key);
    });
    button.addEventListener('blur',stop);window.addEventListener('blur',stop);
    const api={get view(){return view;},input,stop,visit(name){
        const target=scene?.island&&destination(name);
        if(!target)return false;
        stop();reset();
        const {frame,pitch,lift}=target,up=frame[1];
        eye=lift;
        if(target.space)view.space=target.space;
        if(target.inside)view.inside=true;
        if(target.nara)view.nara=true;
        if(name==='stim')view.diving=true;
        view.frame=frame;view.pitch=pitch;view.yaw=name==='båt'?-2.38:0;
        prevX=view.x=up[0]*radius;prevZ=view.z=up[2]*radius;
        view.y=(target.ashore?islandHeight(scene.ground,view.x,view.z):scene.ground[17]+remoteGround(up))+lift;
        if(name==='båt'){toggleWalker();view.actor.distance=5.1;view.pitch=.13;}
        update();
        return true;
    },set(value){
        stop();scene=value;
        if(scene?.ground){
            const {x,y,z}=scene.home;
            scene.eyeHeight=clamp(y-walkHeight(scene,x,z),.45,3);
        }
        reset();
    }};
    return api;
}
