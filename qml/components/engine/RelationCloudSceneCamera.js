import {urban,townPlan} from './RelationCloudCities.js';
import {townContact} from './RelationCloudTraffic.js';
import {garage,vehicle,watercraft,airborne,gearbox} from './RelationCloudMotors.js';
import {streetMap} from './RelationCloudTraffic.js';
// Coordinates follow the pinned Aquarius v5 Optics and World renderers.
// Field height is the coarse two-octave ss_cf_terrain_h used for ray marching
// (aquariuslab/computer, softspace_optics_wasm.c, CC BY 4.0, adapted to JS).
import {localSite,localXZ,nearLagoon,planetFrame,travel,remoteGround,pace,radius,seaFloor,visit as destination} from './RelationCloudPlanet.js';

import {sand} from './RelationCloudGeology.js';
import {beachStep,makeBed,scoop,distribute,advanceBed,addStone,sampleBed,impactDiameter,crater} from './RelationCloudSediment.js';
import {scaleMode,zoomScale} from './RelationCloudScale.js';
import {bodyFrame,groundSite,current,transfer,flightScale,fly,faceSun,aim,guide,distantFlight,onBearing,resolveApproach,pickLight,relative,surfaceRadius,groundRadius,ridingRadius,setTimeSeconds,lightSpeed} from './RelationCloudCosmos.js';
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
    let surface=islandHeight(g,x,z)+(scene.soil?sampleBed(scene.soil,x,z):0);
    for(const [cx,cz,r] of cottages){
        if(Math.abs(x-cx)>1.5*r||Math.abs(z-cz)>1.5*r)continue;
        const ramp=clamp((1.45-Math.hypot(x-cx,z-cz)/r)*5,0,1);
        surface+=.16*ramp*ramp*(3-2*ramp);
    }
    const disturbed=scene.soil&&sampleBed(scene.soil,x,z);
    return disturbed&&deck===0?surface:Math.max(surface,g[17]+pier.height*deck);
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
    return a.distance*(a.ride==='boat'?2.36:a.ride==='car'?1.43+.002*Math.abs(a.velocity):a.ride?1.34+.16*Math.min(1,Math.abs(a.velocity)/100):a.lens?.54:.86);
}
export function followView(view,ground,blocked){
    const a=view.actor;
    if(!a||view.space||view.diving)return view;
    const ride=a.ride,boat=ride==='boat';
    const pitch=clamp(view.pitch-(boat?.33:ride?.215:.16)+(a.trim||0)*.62,-1.47,1.19);
    const distance=chase(a);
    const shoulder=ride||a.flight?0:Math.min(.62,distance*.25);
    const altitude=view.y-ground[17],scene={island:true,ground};
    const lagoon=blocked&&view.frame[1][1]>0&&Math.hypot(view.frame[1][0],view.frame[1][2])*radius<79;
    const steps=lagoon?Math.max(10,Math.ceil(distance/.15)):10;
    function boom(angle,side,azimuth=view.yaw){
        const sx=Math.sin(azimuth),cx=Math.cos(azimuth);
        const back=Math.cos(angle),s=Math.sin(angle);
        let frame=view.frame,y=view.y-.48,limit=0;
        for(let i=1;i<=steps;i++){
            const d=distance*i/steps,offset=side*i/steps;
            const next=travel(view.frame,-d*sx*back+offset*cx,d*cx*back+offset*sx,altitude);
            // Maintain headroom when a wall stops the rear arm short.
            const h=view.y-.48-d*s+.32*clamp((2.3-d)/1.2,0,1);
            const floor=support(scene,next)+.21;
            if(h<floor&&i>1)break;
            if(lagoon&&d>.84&&blocked(next[1][0]*radius,h,next[1][2]*radius))break;
            frame=next;y=Math.max(h,floor);limit=d;
        }
        return {frame,y,pitch:angle,limit,azimuth};
    }
    let best=boom(pitch,shoulder);
    // A tree behind the boot must not force a car camera inside the roof.
    if(a.car&&best.limit<distance*.83){
        let score=best.limit;
        outer:for(const rise of [.26,.5,.78,1.04]){
            for(const swivel of [0,.48,-.48,.93,-.93]){
                const alt=boom(Math.max(-1.43,pitch-rise),0,view.yaw+swivel);
                const weight=alt.limit-rise-.84*Math.abs(swivel);
                if(weight>score){best=alt;score=weight;}
                if(alt.limit>=distance*.97)break outer;
            }
        }
        if(best.limit<distance*.62){
            const angle=-1.24;
            best={frame:travel(view.frame,-distance*Math.sin(view.yaw)*Math.cos(angle),
                distance*Math.cos(view.yaw)*Math.cos(angle),altitude),
                y:view.y-.48-distance*Math.sin(angle),pitch:angle,azimuth:view.yaw};
        }
    }
    if(lagoon&&!ride&&!a.flight&&best.limit<Math.min(2.45,.82*distance)){
        // Prefer a small change of shoulder to putting the eye inside a
        // tree. No geometry is removed and the actor's pose is unchanged.
        let score=best.limit;
        for(const [rise,shift] of [[0,0],[0,-1],[.21,1],[.21,0],[.4,0],[.52,-1]]){
            const candidate=boom(Math.max(-1.47,pitch-rise),shoulder*shift);
            const quality=candidate.limit-.21*(1-shift)-.72*rise;
            if(quality>score){best=candidate;score=quality;}
            if(score>Math.min(2.8,.93*distance))break;
        }
    }
    const {frame,y}=best;
    return {...view,frame,x:frame[1][0]*radius,z:frame[1][2]*radius,y,yaw:best.azimuth,pitch:best.pitch,roll:-(a.bank||0)*.13};
}

// Limit the distance-based drive in metres per second. A linear blend with
// a galaxy-scale speed would cross light years on the first frame.
const normalSpeed=2.35,boostSeconds=3.5;
function spaceSpeed(cruise,seconds){
    const t=Math.min(1,seconds/boostSeconds);
    // Full throttle reaches the free-flight step limit at 32 Hz.
    // The approach limiter below still brakes as the range shrinks.
    return normalSpeed*Math.min(Math.exp(64*t*t*t),Math.max(1,cruise*(1+31*t)));
}

// Fantasy racer. Start at triple the ordinary acceleration. Each interval
// uses dv/dt = a0 + k (v - v0), carrying acceleration across the join.
// Choose k so a0*expm1(k*t)/k gives 12,000 km/h at 30 s, then c at 180 s.
const accelerationMps2=19;
const boostCurve=[[12000/3.6,.04045599393237969],[lightSpeed,.07807887487534877]];
function accelerateRacer(a,dt){
    let start=0,acceleration=3*accelerationMps2,path=0;
    for(const [limit,k] of boostCurve){
        if(a.velocity<limit){
            const rate=acceleration+k*(a.velocity-start);
            const remaining=Math.log1p(k*(limit-a.velocity)/rate)/k;
            const step=Math.min(remaining,dt),x=k*step;
            // Integrate distance as well as velocity. A frame can cross the
            // boundary at either speed even when the refresh rate changes.
            path+=a.velocity*step+rate*(Math.expm1(x)-x)/(k*k);
            a.velocity=step===remaining?limit:a.velocity+rate*Math.expm1(x)/k;
            dt-=step;
            if(!dt)return path;
        }
        acceleration+=k*(limit-start);
        start=limit;
    }
    // Constant acceleration above c avoids exponential numerical overflow.
    path+=(a.velocity+.5*acceleration*dt)*dt;
    a.velocity+=acceleration*dt;
    return path;
}

// Camera controls belong to the view, including paused and detached views.
// Distances use axial metres in the middle of the frame. Positive shift
// looks up without pitching the camera. Positive tilt tips the lens down.
const photoSettings={
    zoom:['zoom',1,6,'×'],tilt:['tilt',-8,8,'°'],shift:['shift',-35,35,'%'],
    bländare:['stop',1.4,22,''],fokus:['focus',.06,10000,'m']
};
export function photoControl(name,view){
    const match=/^(objektiv|zoom|bländare|fokus|tilt|shift)(?:\s+(.*))?$/.exec(name.trim());
    if(!match)return null;
    const [,kind,input='']=match;
    if(!view||view.space&&kind!=='zoom')return 'Öppna @strand eller en annan vy på marken för att använda objektivet.';
    if(view.space?.span)return 'Avsluta längdskalan med @skala av före optisk zoom.';
    if(kind==='objektiv'){
        if(/^(auto|återställ|normal)$/.test(input))delete view.photo;
        else if(input)return 'Använd @objektiv eller @objektiv återställ.';
    }else if(input){
        const [key,min,max,unit]=photoSettings[kind],next={...view.photo};
        if(input==='auto')delete next[key];
        else{
            const value=kind==='bländare'?input.replace(/^f\/?/,''):input.replace(
                kind==='zoom'?/[×x]$/:new RegExp(unit+'$'),'').trim();
            const n=Number(value.replace(',','.'));
            if(!/^[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)$/.test(value)||!(min<=n&&n<=max))
                return 'Välj @'+kind+' '+min+' till '+max+' '+unit+' eller @'+kind+' auto.';
            next[key]=n;
        }
        view.photo=next;
    }
    const p=view.photo??{};
    if(view.space)return 'Rymdvy · '+(p.zoom??1)+'× · @zoom 1–6 · @zoom nätet för 3D-kartan';
    return 'Objektiv · '+(p.zoom??1)+'× · f/'+(p.stop??2.4)+' · fokus '+(p.focus?p.focus+' m':'auto')+
        ' · tilt '+(p.tilt==null?'auto':p.tilt+'°')+' · shift '+(p.shift??0)+' %\n'+
        '@zoom 2 · @bländare 4 · @fokus 0,6 m · @tilt -2° · @shift 10 % · @objektiv återställ';
}

export function sceneNavigation(button,environment,changed,action){
    let scene=null,view=null,drag=null,suppressClick=false,raf=0,last=0,eye=0;
    let visitId=0,acquireAfter=0,thrustTime=0,lastLook=0;
    const gear={merlin:true,boots:false,lens:false,tool:0,shield:false,outfit:5,tint:0};
    const keys=new Set();
    let steering=false,freeLook=null,foot=1,prevX=0,prevZ=0;
    function stop(){
        acquireAfter=0;thrustTime=0;lastLook=0;
        if(view?.space){
            const s=view.space;
            delete s.guide;delete s.steering;delete s.tracking;delete s.preview;delete s.boostProgress;delete s.fine;
        }
        if(view?.actor){Object.assign(view.actor,{hold:null,tap:null,speed:0,velocity:0,bank:0,
            trim:view.space?view.actor.trim||0:0,climb:0,boost:false});}
        keys.clear();cancelAnimationFrame(raf);raf=0;drag=null;steering=false;freeLook=null;
    }
    let sedimentFrame=0,sedimentTime=0;
    function animateSediment(){
        if(sedimentFrame)return;
        sedimentTime=performance.now();
        function stepBed(now){
            sedimentFrame=0;
            const b=(view?.space??view)?.soil;
            if(!b)return;
            const dt=clamp((now-sedimentTime)/1000,0,.1);
            sedimentTime=now;
            if(advanceBed(b,dt)){
                changed();
                if(b.remaining)sedimentFrame=requestAnimationFrame(stepBed);
            }
        }
        sedimentFrame=requestAnimationFrame(stepBed);
    }
    function earthwork(tool,arg,mouse){
        if(!scene?.island||!view)return 'Öppna @strand eller @yta månen först.';
        const s=view.space,owner=s??view;
        if(tool==='återställ mark'){
            delete owner.soil;
            if(!s)delete scene.soil;
            changed();return 'Marken vid arbetsplatsen är återställd.';
        }
        if(s&&(!s.skimming||scaleMode({...s,span:1})!=='land'))
            return 'Välj fast mark, till exempel @yta månen eller @jorden london.';
        if(!s&&(!nearLagoon(view.frame[1])||view.actor?.ride))return 'Gå till sanden vid @strand.';
        const site=s?groundSite(s):{gravity:9.81,material:sand};
        const {material,gravity:g}=site;
        let b=owner.soil;
        const comet=tool==='komet';
        let size=0,speed=0;
        if(comet){
            if(!s)return 'Öppna exempelvis @yta månen för ett lokalt nedslag.';
            const values=(arg||'20 20').trim().replaceAll(',','.').split(/\s+/).map(Number);
            if(values.length!==2||!(values[0]>=1&&values[0]<=500&&values[1]>=1&&values[1]<=70))
                return '@komet 20 20 · diameter 1–500 m och nedslagshastighet 1–70 km/s';
            size=values[0];speed=values[1]*1000;
            const diameter=impactDiameter(material,g,size,speed);
            if(diameter*2>current(s).radius*.2)return 'Nedslaget överskrider den lokala kratermodellens skala.';
            if(b)return 'Använd @återställ mark för att frigöra den lokala ytan före nedslaget.';
            s.span=2*diameter;
        }
        if(s&&b&&b.step*56>20)return 'Kraterprov · använd @återställ mark för att byta till handverktyg.';
        const ahead=2.2,sin=Math.sin(view.yaw),cos=Math.cos(view.yaw);
        let x=s?0:view.x+ahead*sin,z=s?0:view.z-ahead*cos;
        if(!s&&(Math.abs(x)>62||Math.abs(z)>62||Math.abs(islandHeight(scene.ground,x,z)-scene.ground[17])>.55))
            return 'Rikta dig mot strandkanten från ungefär två meters håll.';
        if(!b){
            if(s){
                const o=current(s),axes=bodyFrame(o,s),up=view.frame[1],R=o.radius;
                const axis=Math.abs(up[1])>.97?[0,0,1]:[0,1,0];
                const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
                const right=cross(axis,up),length=Math.hypot(...right);
                const east=right.map(q=>q/length),north=cross(up,east);
                const body=v=>axes?axes.map(a=>a.reduce((t,q,i)=>t+q*v[i],0)):v.slice();
                if(!comet&&!(s.span>=.25&&s.span<=20))s.span=8;
                b=makeBed(0,0,s.span/56,material,g,(x,z)=>{
                    const ray=up.map((q,i)=>q+(east[i]*x+north[i]*z)/R);
                    return groundRadius(o,ray,s)-R;
                });
                Object.assign(b,{normal:body(up),east:body(east),north:body(north),radius:R,body:o.name});
            }else{
                const snap=a=>(Math.floor(a/beachStep)+.5)*beachStep;
                b=makeBed(snap(x),snap(z),beachStep,material,g,(x,z)=>islandHeight(scene.ground,x,z));
                scene.soil=b;
            }
            owner.soil=b;
        }
        const h=b.step;
        if(s){
            const axes=bodyFrame(current(s),s),vertical=view.frame[1];
            const up=axes?axes.map(a=>a.reduce((d,q,i)=>d+q*vertical[i],0)):vertical;
            const delta=up.map((v,i)=>(v-b.normal[i])*b.radius);
            if(current(s).name!==b.body||Math.hypot(...delta)>h*32)
                return 'Utanför arbetsytan. Gå tillbaka eller använd @återställ mark för en ny yta.';
            if(!s.span)s.span=h*56;
            if(mouse){x=mouse[0]*s.span/2;z=mouse[1]*s.span*9/32;}
            else if(tool==='släpp')x=6*h;
            x+=delta.reduce((d,q,i)=>d+q*b.east[i],0);
            z+=delta.reduce((d,q,i)=>d+q*b.north[i],0);
        }else view.pitch=-.56;
        if(Math.max(Math.abs(x-b.x),Math.abs(z-b.z))>28*h)
            return 'Utanför arbetsytan. Gå tillbaka eller använd @återställ mark för en ny yta.';
        let msg;
        if(comet){
            const result=crater(b,size,speed);
            msg='Modell · vertikalt nedslag · '+result.energy.toExponential(3)+' J · initial krater ≈ '+
                Math.round(2*result.radius)+' m · utkast på kanten · utan atmosfär';
        }else if(tool==='gräv'||tool==='släpp'){
            const drop=tool==='släpp';
            if(!scoop(b,x,z,drop))return drop?'Ingen sand i handen. Prova @gräv.':'Full hand · @släpp för att lägga ner materialet.';
            msg=drop?'Materialet är nedlagt.':(b.held*b.material.density).toPrecision(3)+' kg uppgrävt · @släpp lägger ner materialet';
        }else if(tool==='lavin'||tool==='lera'){
            b.wet=tool==='lera';
            const amount=230*h**3;
            distribute(b,x,z,amount,3.8*h);
            b.added+=amount*b.material.density;b.remaining=5;
            msg='Modell · tillförd volym '+amount.toPrecision(3)+' m³ · '+(b.wet?'våt massa med lägre rasvinkel':'torrt ras');
        }else{
            const r=tool==='sten'?.42*h:1.04*h;
            const lift=tool==='sten'?0:Math.min(2,8*h);
            const flight=Math.sqrt(2*lift/g);
            const v=flight?Math.min(12,9*h/flight):0;
            const dx=s?1:sin,dz=s?0:-cos;
            if(!addStone(b,x-dx*v*flight,z-dz*v*flight,r,v*dx,v*dz,lift))
                return '32 stenar på arbetsytan. @återställ mark tömmer den.';
            msg='Sten · '+b.stones.at(-1).mass.toPrecision(3)+' kg · '+v.toPrecision(3)+' m/s · g ≈ '+g.toPrecision(3)+' m/s²';
        }
        changed();animateSediment();
        return b.material.name+' · '+msg;
    }
    function reset(){
        streets.close();
        if(scene)delete scene.soil;
        if(sedimentFrame){cancelAnimationFrame(sedimentFrame);sedimentFrame=0;}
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
    // Adopt a local tangent frame once, including at a pole or a head-on
    // arrival. Keep the course projected on the surface whenever possible.
    function enterSurface(o,yaw,pitch,orbit=false){
        const {space,frame,actor}=view;
        const unit=a=>{const n=Math.hypot(...a);return a.map(x=>x/n);};
        const cross=(a,b)=>a.map((x,i)=>a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3]);
        const up=unit(space.delta),c=Math.cos(yaw),s=Math.sin(yaw);
        const forward=frame[1].map((x,i)=>x*Math.sin(pitch)+(s*frame[0][i]-c*frame[2][i])*Math.cos(pitch));
        let right=cross(forward,up);
        if(Math.hypot(...right)<.001)right=frame[0].map((x,i)=>c*x+s*frame[2][i]);
        const back=unit(cross(right,up));
        view.frame=[cross(up,back),up,back];
        view.pitch=Math.asin(clamp(forward.reduce((n,x,i)=>n+x*up[i],0),-1,1));
        view.yaw=0;
        if(actor)actor.yaw=actor.trim=0;
        if(orbit){
            view.pitch=-.44;
            leaveSurface();
        }else{
            const r=ridingRadius(o,up,space);
            space.delta=up.map(x=>x*r);
            delete space.remainder;
            space.skimming=true;
            space.level=true;
        }
        freeLook=null;acquireAfter=0;
        delete space.guide;delete space.course;delete space.tracking;delete space.preview;
    }
    function leaveSurface(){
        if(view?.space){delete view.space.span;delete view.space.skimming;delete view.space.level;delete view.space.clearance;delete view.space.site;delete view.space.lowFlight;}
    }
    function move(dx,dz,dy=0,dt=0){
        if(!scene)return;
        if(scene.fire||!scene.ground){
            view.yaw+=dx*.8;
            view.zoom=clamp(view.zoom*Math.exp(dz*.56),.4,3.3);
        }else{
            const pilot=view.space&&view.actor;
            if(view.space?.skimming){
                if(dz<0||dy>0){
                    // Reverse flies away from the limb even after looking up.
                    if(dz<0)view.pitch=Math.min(view.pitch,-.32);
                    leaveSurface();
                }else{
                    const o=current(view.space),r=Math.hypot(...view.space.delta);
                    const yaw=freeLook===null||!pilot?view.yaw:pilot.yaw,s=Math.sin(yaw),c=Math.cos(yaw);
                    view.frame=travel(view.frame,dx*c+dz*s,dx*s-dz*c,0,r);
                    if(dy<0){
                        view.space.lowFlight=true;
                        if(view.space.clearance)view.space.clearance=Math.max(0,view.space.clearance+dy*15);
                    }
                    const next=ridingRadius(o,view.frame[1],view.space);
                    view.space.delta=view.frame[1].map(x=>next*x);
                    if(view.space.level){
                        view.pitch+=(-.22-view.pitch)*(1-Math.exp(-dt*5));
                        if(Math.abs(view.pitch+.22)<.001)delete view.space.level;
                    }
                    if(pilot){
                        if(freeLook===null)pilot.yaw=yaw;
                        pilot.trim=0;
                    }
                    return;
                }
            }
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
                if(pilot&&(dx||dz)&&freeLook===null){
                    pilot.yaw=yaw+Math.atan2(dx,reach);
                    pilot.trim=Math.atan2(aim?dz*Math.sin(pitch):0,Math.hypot(dx,reach));
                }
                // Lift uses the local up axis. It does not pitch the rider or
                // add thrust to a diagonal. Only Shift changes cruise speed.
                const size=Math.hypot(east,vertical,south);
                const norm=size?Math.hypot(dx,dz,dy)/size:0;
                if(fly(view.space,right.map((v,i)=>norm*(east*v+vertical*up[i]+south*back[i])))){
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
                    if(view.space.days!==undefined)view.orbitDays=view.space.days;
                    if(view.space.physics)view.physics=view.space.physics;
                    delete view.space;
                }else if((dx||dz||dy)&&dz>=0&&dy<=0){
                    const o=current(view.space);
                    if(o.type>=1&&o.type<=5&&Math.hypot(...view.space.delta)<=ridingRadius(o,view.space.delta,view.space))
                        enterSurface(o,yaw,pitch);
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
                const floor=local?islandHeight(scene.ground,view.x,view.z)+
                    (scene.soil?sampleBed(scene.soil,view.x,view.z):0):sea+seaFloor(view.frame[1]);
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
                view.space={anchor:0,delta:view.frame[1].map(x=>r*x),band:0,days:view.orbitDays,physics:view.physics};
                // A right drag may have started on the ground. Keep a
                // straight outbound climb free until the next turn or W.
                if(steering)view.space.steering=true;
                acquireAfter=Infinity;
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
        const s=view?.space;
        if(!scene||(!keys.size&&!s?.steering&&!s?.level&&!a?.jumps&&!a?.speed&&!a?.velocity&&!a?.vy&&!a?.bank&&!a?.climb&&!a?.trim))return;
        // Count time held separately from the capped simulation step.
        // Never catch up a whole sprint after a shader compilation.
        const elapsed=clamp((now-last)/1000,0,.1);last=now;
        const dt=Math.min(elapsed,s ? .05 : .08);
        const down=(...labels)=>Number(labels.some(k=>keys.has(k)));
        const dx=down('d','arrowright')-down('a','arrowleft'),dz=down('w','arrowup')-down('s','arrowdown');
        if(a?.ride){
            drive(a,dx,dz,dt,down('space')-down('control'));
            update();
            if(keys.size||a.velocity||a.vy||a.bank||a.climb||a.trim)raf=requestAnimationFrame(tick);
            return;
        }
        if(s?.captured){
            if(dz<0){
                s.delta=s.delta.map(x=>x*8);
                delete s.captured;thrustTime=0;
                update();
            }
            if(keys.size)raf=requestAnimationFrame(tick);
            return;
        }
        const lift=down('space')-down('control');
        const fine=keys.has('alt')&&!!(s||a?.flight);
        // A right drag can line up a point at rest. Sample once per frame,
        // then reuse that very point when the pilot presses W.
        if(s?.steering&&!s.skimming&&!dx&&!dz&&!lift&&!s.course&&!s.preview&&now>=acquireAfter){
            s.preview=guide(view);
            acquireAfter=now+90;
            if(!a)update();
        }
        const forward=s&&!s.skimming&&!s.captured&&!s.band&&freeLook===null&&dz===1&&!dx&&!lift;
        if(forward&&s.preview){
            s.guide=s.preview;
            delete s.preview;
        }
        // The mouse changes heading. Forward flight owns the approach, so
        // releasing the button cannot strand us at an unresolved group.
        if(s)s.tracking=!!(forward&&a?.flight&&!s.course&&acquireAfter!==Infinity&&
            (s.guide||distantFlight(s)));
        if(forward){
            if(s.steering||s.tracking){
                // Resample an empty sight even without new mouse events.
                if(!s.guide&&!s.course&&now>=acquireAfter){
                    s.guide=guide(view);
                    acquireAfter=now+90;
                }
                const parent=s.guide??s.course;
                const child=!fine&&parent&&resolveApproach(s,parent);
                if(child){
                    delete s.course;
                    s.guide=child;
                }
                // Follow a member immediately at a change of scale. Ease the
                // camera onto an off-centre light once the mouse is still.
                if(!fine&&(child||s.guide&&now-lastLook>120)){
                    const ray=relative(s.guide,s);
                    const [x,y,z]=view.frame.map(axis=>axis[0]*ray[0]+axis[1]*ray[1]+axis[2]*ray[2]);
                    const turn=Math.atan2(x,-z)-view.yaw;
                    const mix=child?1:1-Math.exp(-dt*9);
                    view.yaw+=mix*Math.atan2(Math.sin(turn),Math.cos(turn));
                    view.pitch+=mix*(Math.atan2(y,Math.hypot(x,z))-view.pitch);
                }
            }else if(acquireAfter&&now>=acquireAfter){
                s.guide=guide(view);
                acquireAfter=0;
            }
        }
        // Shift increases the selected throttle only while moving. Alt
        // overrides it without charging or draining it. Approach limits
        // still follow the remaining range, including changes of origin.
        const moving=dx||dz||lift;
        if(!moving)thrustTime=0;
        else if(!fine&&keys.has('shift'))thrustTime+=s?elapsed:dt;
        else if(!s&&!a?.flight)thrustTime=0;
        if(s){
            thrustTime=Math.min(thrustTime,boostSeconds);
            s.boostProgress=thrustTime/boostSeconds;
            s.fine=fine;
        }
        const thrust=!fine&&thrustTime>0;
        const lock=view.space&&dz===1&&!dx&&!lift&&(view.space.guide??view.space.course);
        // Follow the selected range across changes of origin. A foreground
        // neighbour must not throttle a distant flight to its local speed.
        const remaining=lock?Math.hypot(...relative(lock,view.space)):0;
        const cruise=s&&thrust?flightScale(s,lock):1;
        const boost=s?(thrust?spaceSpeed(cruise,thrustTime)/normalSpeed:1):
            scene.island?pace(a?.flight&&!thrust?0:eye,a?.flight?thrust:keys.has('shift'))*(a?.flight&&thrust?1+thrustTime:1):1;
        const flight=view.space||a?.flight;
        // Bound free flight on every axis before splitting off lift. A slow
        // frame must not carry a vertical descent past the entire planet.
        const throttle=view.pace??1;
        const stride=dt*boost*normalSpeed*(a?.boots&&!a.flight?1.25:1)*throttle;
        const speed=(s&&!lock&&!s.skimming?Math.min(stride,cruise*normalSpeed):stride)/
            Math.max(1,Math.hypot(dx,dz,flight?lift:0));
        let vertical=lift*(flight?speed:dt*3.4*boost);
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
        if(dx||dz||vertical||a||s?.level){
            // Leave time to see the stellar disc grow at high boost.
            // A free approach also gets a fresh bearing before crossing
            // the nearest light, even after a long uninterrupted burn.
            const close=lock&&remaining<180*lock.radius;
            const searching=s?.tracking||s?.steering&&acquireAfter!==Infinity;
            const step=lock?Math.min(speed,(close?Math.min(.27,dt*3):.27)*remaining):
                searching&&forward?Math.min(speed,cruise*.5):speed;
            move(dx*step,dz*step*(steering&&!view.space&&(!a||a.flight)?Math.cos(view.pitch):1),vertical,dt);
            update();
        }
        if(keys.size||a?.jumps||view.space?.level)raf=requestAnimationFrame(tick);
    }
    const streets=streetMap(()=>{
        if(view?.space&&view.actor?.ride==='car'){
            driveCar(view.actor,0,0,0,false);
            update();
        }
    });
    let serial=0;
    function summon(code){
        if(!scene?.island||view.diving||view.space?.span)return 'Välj en plats på marken först.';
        const s=view.space,car=vehicle(code),water=watercraft.includes(car.kind),air=airborne.includes(car.kind);
        if(s&&(s.band||current(s)?.name!=='jorden'&&!air||current(s)?.type>5))return 'Välj hemvärlden eller en plats på jorden.';
        if(car.kind==='tåg'&&!s)return 'Välj en järnväg på jorden först, till exempel @jorden stockholm.';
        // Commit the new pose once, without submitting an intermediate
        // standing character or another cold character material.
        if(view.actor?.ride==='boat')board(null);
        if(s&&view.actor?.car)streets.close();
        stop();
        if(water&&!s&&!navigable(scene.ground,view.frame,view.yaw)){
            api.visit('båt');
            view.frame=planetFrame(berth.x,berth.z);
        }
        if(!view.actor)view.actor={...gear};
        const a=view.actor;
        if(s)enterSurface(current(s),view.yaw,view.pitch,true);
        const zoom=({motorcykel:3.26,cross:3.39,fartyg:9,skepp:10,flygplan:8,glidare:9,rymdskepp:8,tåg:9,lastbil:7,kite:6,fallskärm:6})[car.kind]||4.65;
        Object.assign(a,{ride:air?'racer':'car',car,velocity:0,climb:0,vy:0,trim:0,bank:0,speed:0,
            yaw:view.yaw,boost:false,flight:false,jumps:0,hold:null,tap:null,distance:zoom,
            gear:1,cut:0,turbo:0,steer:0,spin:0,slip:0,stride:0,slope:0,brake:false,rpm:1030,
            surface:'',pendingRoad:!!s&&!water,wet:0});
        view.pitch=air?-.06:-.105;
        if(air){
            if(!s)view.y=Math.max(view.y,support(scene,view.frame)+1.84);
        }else driveCar(a,0,0,0,false);
        update();
        return car.name+' · WASD · '+(air?'Space / Ctrl höjd':water?'håll dig på vatten':car.tyreRadius?'Space broms':'Space handbroms')+' · I ny variant · G kliv av';
    }
    function driveCar(a,turn,gas,dt,brake){
        const s=view.space,car=a.car,sea=scene.ground[17],o=s&&current(s);
        const rail=car.kind==='tåg',water=watercraft.includes(car.kind);
        const offset=(frame,dx,dz)=>travel(frame,dx,dz,0,s?o.radius:radius);
        let hit=s&&streets.locate(o,s,view.frame,rail);
        if(hit&&a.pendingRoad&&hit.ready){
            a.pendingRoad=false;
            if(hit.near<(rail?205:85)){
                const e=hit.edge,lane=rail?0:e.k===10?1.17:1.75;
                view.frame=offset(view.frame,...hit.offset(hit.px-hit.x-lane*e.dz,hit.pz-hit.z+lane*e.dx));
                const [x,z]=hit.offset(e.dx,e.dz);
                a.yaw=view.yaw=Math.atan2(x,-z);
                hit=streets.locate(o,s,view.frame,rail);
            }
        }
        let floor=hit?hit.floor:support(scene,view.frame);
        const frequency=car.tyreRadius?180:70;
        const parts=Math.max(1,Math.ceil(dt*Math.max(frequency,Math.abs(a.velocity)/.56)));
        for(let i=0;i<parts&&dt;i++){
            const up=view.frame[1],place=s?null:localSite(up),sand=nearLagoon(up)||['desert','oasis'].includes(place?.kind);
            const town=urban(place),plan=town?townPlan(town):null;
            const city=plan&&townContact(plan,...localXZ(place,up));
            const surface=hit?.on||city?.street?'asfalt':sand?'sand':place?.kind==='ice'?'is':
                place?.kind==='alpine'?'snö':place?.kind==='meadow'?'gräs':'grus';
            if(a.pendingRoad||rail&&!hit?.on){a.surface=rail?'Söker spår':'Läser vägar';a.velocity=0;break;}
            const h=dt/parts;
            a.wet=view.showers?1:0;
            let spin=gearbox(a,car,h,rail?0:turn,gas,brake,surface,a.slope,Math.min(1,view.pace??1));
            if(water)spin=turn*.82*h*clamp(a.velocity/3,-1,1);
            if(rail){
                const [x,z]=hit.offset(hit.edge.dx,hit.edge.dz);
                const delta=Math.atan2(x,-z)-a.yaw;
                spin=Math.atan2(Math.sin(2*delta),Math.cos(2*delta))*.5;
            }
            const heading=a.yaw+spin-(water||rail?0:a.slip),path=a.velocity*h;
            const candidate=offset(view.frame,path*Math.sin(heading),-path*Math.cos(heading));
            const test=s&&streets.locate(o,s,candidate,rail);
            const x=candidate[1][0]*radius,z=candidate[1][2]*radius;
            const low=nearLagoon(candidate[1]);
            const next=test?test.floor:support(scene,candidate);
            const deep=test?test.wet>0&&!test.on:low?islandHeight(scene.ground,x,z)<sea-.14:next<sea-.14;
            const wall=!s&&low&&cottages.some(([u,v,r])=>Math.hypot(u-x,v-z)<r+.42);
            const building=plan&&townContact(plan,...localXZ(place,candidate[1])).blocked;
            if(path&&(wall||building||test?.blocked||rail&&!test?.on||(!water&&deep)||
                (water&&(test?test.wet===0:!navigable(scene.ground,candidate,heading)))||
                !water&&next-floor>.4+.74*Math.abs(path)&&!test?.on)){
                a.velocity=a.spin=a.bank=a.slip=0;a.brake=true;break;
            }
            const slope=path&&Math.abs(next-floor)<.42?Math.atan((next-floor)/path):0;
            a.slope=water?0:clamp(slope,-.65,.65);
            floor=next;hit=test;
            view.frame=candidate;view.yaw+=spin;a.yaw+=spin;
            if(water)a.surface='Vatten';
            if(rail)a.surface='Räls';
        }
        eye=eyeM;
        if(water&&!s)floor=sea;
        view.x=view.frame[1][0]*radius;view.z=view.frame[1][2]*radius;
        view.y=(s?sea+floor-o.radius:floor)+eye;
        if(s)s.delta=view.frame[1].map(x=>(floor+eye)*x);
        a.boost=a.turbo>.82&&car.street;
        if(!gas&&Math.abs(a.velocity)<.09){
            a.velocity=a.spin=a.bank=a.trim=a.steer=a.slip=0;
            a.turbo=0;a.rpm=1030;a.boost=false;
        }
    }
    function board(kind){
        if(!scene.island||view.diving)return false;
        if(view.space){
            const o=current(view.space);
            if((kind!=='racer'&&!view.actor?.ride)||view.space.band||o.type>5)return false;
            if(!view.actor)toggleWalker();
            const a=view.actor;
            stop();
            if(a.ride){streets.close();delete a.car;a.ride=null;a.flight=true;a.distance=3.85;}
            else{
                enterSurface(o,view.yaw,view.pitch,true);
                a.ride='racer';a.flight=false;
            }
            update();return true;
        }
        if(!view.actor)toggleWalker();
        const a=view.actor;
        if(a.ride){
            const boat=a.ride==='boat';
            if(a.car){delete a.car;a.distance=3.85;}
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
        if(a.ride==='car')return driveCar(a,turn,throttle,dt,vertical>0);
        const aircraft=a.car&&['fallskärm','glidare','flygplan'].includes(a.car.kind);
        const boat=a.ride==='boat',boost=keys.has('shift')&&!aircraft;
        // W is a throttle. Shift adds thrust. Coasting, braking and reverse
        // have different response times, including on slow frames.
        a.boost=boost&&throttle>0;
        const motor=Math.min(1,view.pace??1);
        const airspeed=aircraft?({fallskärm:9,glidare:38,flygplan:93})[a.car.kind]:59;
        const target=motor*(throttle>0?(boat?(boost?9:4.7):airspeed):throttle*(boat?2.4:16));
        const braking=throttle&&a.velocity*throttle<0;
        let displacement;
        if(!boat&&a.boost&&!braking&&motor===1){
            displacement=accelerateRacer(a,dt);
        }else{
            const acceleration=boat?(braking?7:boost?4.8:2.9):braking?76:!throttle?24:accelerationMps2;
            const delta=acceleration*dt+(!boat&&a.velocity>59?
                (a.velocity-59)*(1-Math.exp(-(braking?10:4)*dt)):0);
            a.velocity+=clamp(target-a.velocity,-delta,delta);
            displacement=a.velocity*dt;
        }
        const speed=Math.abs(a.velocity);
        const spin=turn*dt*(boat?1.06:Math.max(.5,1.88/(1+.012*speed)));
        const yaw=a.yaw+spin;
        if(view.space){
            // Transport the local frame on the sphere analytically, including
            // multiple complete turns per frame. Only lift changes height.
            const s=view.space,o=current(s),r=Math.hypot(...s.delta);
            const clearance=r-surfaceRadius(o,s.delta,s);
            a.climb=vertical*(boost?1e5:1e4);
            const path=displacement;
            view.frame=travel(view.frame,path*Math.sin(yaw),-path*Math.cos(yaw),0,r);
            const surface=surfaceRadius(o,view.frame[1],s);
            const next=Math.max(groundRadius(o,view.frame[1],s)+2.4,surface+clearance+dt*a.climb);
            s.delta=view.frame[1].map(x=>next*x);
            a.yaw=yaw;view.yaw+=spin;
            a.bank+=(turn*clamp(speed/24,0,1)-a.bank)*(1-Math.exp(-5*dt));
            if(!turn&&Math.abs(a.bank)<.01)a.bank=0;
            return;
        }
        const trim=boat?0:clamp(steering?view.pitch:0,-.88,.88);
        a.trim+=(trim-a.trim)*(1-Math.exp(-4.3*dt));
        const climb=boat?0:speed*Math.sin(a.trim)+vertical*(boost?43:12);
        a.climb+=(climb-a.climb)*(1-Math.exp(-5.4*dt));
        if(!trim&&Math.abs(a.trim)<.001)a.trim=0;
        if(!vertical&&!a.trim&&Math.abs(a.climb)<.04)a.climb=0;
        const path=displacement*Math.cos(a.trim);
        if(boat){
            const b=view.boat;
            const next=travel(b.frame,path*Math.sin(yaw),-path*Math.cos(yaw),0);
            if(!navigable(scene.ground,next,yaw)){a.velocity=0;a.bank=0;return;}
            Object.assign(b,{frame:next,x:next[1][0]*radius,z:next[1][2]*radius,yaw});
            view.frame=travel(next,-sloop.helm*Math.sin(yaw),sloop.helm*Math.cos(yaw),0);
            view.x=view.frame[1][0]*radius;view.z=view.frame[1][2]*radius;
            eye=eyeM+sloop.deck;view.y=scene.ground[17]+eye;
        }else{
            // Sub-metre contact checks near the ground. Above the terrain
            // one exact great-circle step replaces millions of samples.
            const high=view.y-scene.ground[17]>12000;
            const parts=high?1:clamp(Math.ceil(Math.abs(path)/.72),1,96);
            for(let i=0;i<parts;i++){
                const next=travel(view.frame,path*Math.sin(yaw)/parts,-path*Math.cos(yaw)/parts,view.y-scene.ground[17]);
                const floor=support(scene,next);
                // Brake at a wall. Carry momentum over the lip of a drop.
                if(floor>view.y-1.11&&path){a.velocity=0;break;}
                const x=next[1][0]*radius,z=next[1][2]*radius;
                if(!high&&nearLagoon(next[1])){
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
            view.space={anchor:0,delta:view.frame[1].map(x=>(radius+view.y-scene.ground[17])*x),band:0,days:view.orbitDays,physics:view.physics};
            Object.assign(a,{flight:false,climb:0,bank:0,trim:0});
        }
        a.bank+=((boat?0:turn*clamp(speed/24,0,1))-a.bank)*(1-Math.exp(-5*dt));
        a.yaw=yaw;view.yaw+=spin;
        if(!turn&&Math.abs(a.bank)<.01)a.bank=0;
    }
    function toggleWalker(){
        if(view.diving)return;
        if(view.space){
            if(view.actor){streets.close();leaveSurface();delete view.actor;}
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
        if(kind==='pace'&&view){
            view.pace=clamp(x,.0625,view.actor?.ride?1:16);update();return;
        }
        if(kind==='lens'&&view&&!view.space?.span){
            view.photo={...view.photo,zoom:clamp(x,1,6)};update();return;
        }
        if(view?.space?.span){
            if(kind==='wheel'){zoomScale(view.space,clamp(y,-3,3));update();return;}
            if(kind==='pick'&&scaleMode(view.space)==='land'){
                earthwork(view.space.soil?.held?'släpp':'gräv',null,[x,y]);
                return;
            }
            if(kind==='look'||kind==='pick'||kind==='steer')return;
            if(kind==='key'&&x&&/^(w|a|s|d|p|g|space|control|arrow(left|right|up|down))$/i.test(key))
                delete view.space.span;
        }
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
        if(kind==='pick'){
            const target=pickLight(view,x,y);
            if(target)api.aim(target,true);
            return;
        }
        if(kind==='steer'){
            steering=x>0&&!!scene.ground;
            freeLook=x<0?view.yaw:null;
            if(view.space&&!view.space.band){
                if(steering){
                    view.space.steering=true;
                    if(!raf){last=performance.now();raf=requestAnimationFrame(tick);}
                }else{
                    delete view.space.steering;
                    if(freeLook!==null)delete view.space.preview;
                }
                acquireAfter=0;
                update();
            }
            return;
        }
        if(kind==='key'){
            key=key.toLowerCase();
            if(key==='e'&&x&&view.space&&!view.space.band&&current(view.space).name==='nara'&&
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
            if(scene.island&&key==='k'){
                if(x){
                    const i=garage.findIndex(c=>c.id===view.actor?.car?.code);
                    summon(garage[(i+1)%garage.length].id);
                }
                return;
            }
            if(scene.island&&key==='i'){
                if(x){
                    const car=view.actor?.car;
                    if(car?.seed===String(serial+1))serial++;
                    summon((car?.kind||'rally')+':'+(++serial));
                }
                return;
            }
            if(scene.island&&key==='p'){
                if(x){
                    if(view.actor?.ride==='car'){delete view.actor.car;view.actor.ride=null;streets.close();}
                    board('racer');
                }
                return;
            }
            if(scene.island&&key==='e'&&view.actor&&x&&board('boat'))return;
            if(scene.island&&key==='g'){if(x)toggleWalker();return;}
            if(scene.island&&/^[ebnv]$/.test(key)){
                if(x)action?.(key);
                return;
            }
            if(key==='r'&&x){input('reset');return;}
            if(key==='f'&&view.space&&x&&!view.actor?.ride){
                stop();leaveSurface();delete view.space.course;view.frame=faceSun(view.space);view.pitch=view.yaw=0;
                if(view.actor){view.actor.yaw=0;view.actor.trim=0;}
                update();return;
            }
            if(!/^(w|a|s|d|space|control|shift|alt|arrow(left|right|up|down))$/.test(key))return;
            if((key==='shift'||key==='alt')&&!scene.island)return;
            if(!scene.ground&&(key==='space'||key==='control'))return;
            if(view.actor&&!view.space&&!view.actor.ride&&key==='space'){
                if(x&&!keys.has(key))jump(view.actor,performance.now());
                if(!x)view.actor.hold=null;
            }
            if(x&&view.space&&!['w','arrowup','shift','alt'].includes(key)){
                delete view.space.course;delete view.space.guide;delete view.space.tracking;delete view.space.preview;
                acquireAfter=0;
            }
            if(!view.actor?.ride&&view.space&&!view.space.skimming&&(key==='arrowup'||key==='w')){
                if(!x){delete view.space.guide;delete view.space.tracking;acquireAfter=0;}
                else if(!keys.has(key)&&freeLook===null)acquireAfter=performance.now();
            }
            if(x)keys.add(key);else keys.delete(key);
            if(!x&&![...keys].some(k=>k!=='shift'&&k!=='alt')){
                thrustTime=0;
                if(view.space)view.space.boostProgress=0;
            }
            if(key==='alt'&&view.space&&!view.actor?.ride){
                view.space.fine=!!x;
                if(x&&acquireAfter===Infinity)acquireAfter=0;
                update();
            }
            if(!raf&&keys.size){last=performance.now();raf=requestAnimationFrame(tick);}
            return;
        }
        const rates=environment()?.rates??{yaw:.225,pitch:.15,limit:75};
        if(kind==='look'){
            const orbit=scene.fire||!scene.ground,limit=(scene.island?89.99:rates.limit)*radians;
            const gain=keys.has('alt')&&!view.actor?.ride&&(view.space||view.actor?.flight) ? .25 : 1;
            view.yaw+=(orbit?-1:1)*x*rates.yaw*radians*gain;
            view.pitch=clamp(view.pitch-y*rates.pitch*radians*gain,orbit?-.35:-limit,orbit?1.14:limit);
            if(view.space&&(x||y)){
                const s=view.space;
                delete s.preview;
                lastLook=performance.now();
                if(y)delete s.level;
                if(s.steering){
                    if(!keys.has('w')&&!keys.has('arrowup')){
                        acquireAfter=0;
                        if(!raf){last=lastLook;raf=requestAnimationFrame(tick);}
                    }else if(acquireAfter===Infinity)acquireAfter=0;
                    if(s.course){s.guide=s.course;delete s.course;}
                    if(s.guide&&(!onBearing(view,s.guide)||(keys.has('alt')||!thrustTime)&&distantFlight(s))){
                        delete s.guide;
                        acquireAfter=0;
                    }
                }else{
                    delete s.guide;delete s.course;
                    acquireAfter=s.skimming?0:performance.now()+150;
                }
            }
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
        if(button.dataset.atlas){e.preventDefault();e.stopImmediatePropagation();return;}
        if(suppressClick&&e.detail){e.preventDefault();e.stopImmediatePropagation();}
        else if(e.detail&&view?.space&&!view.space.band){
            const r=button.getBoundingClientRect(),width=Math.min(r.width,r.height*16/9);
            input('pick',2*(e.clientX-r.left-r.width/2)/width,-2*(e.clientY-r.top-r.height/2)/(width*9/16));
            e.preventDefault();e.stopImmediatePropagation();
        }
        suppressClick=false;
    },true);
    button.addEventListener('wheel',e=>{
        if(!scene||document.activeElement!==button||e.ctrlKey)return;
        e.preventDefault();input('wheel',0,-e.deltaY/(e.deltaMode?3:100));
    },{passive:false});
    for(const name of ['keydown','keyup'])button.addEventListener(name,e=>{
        const key=e.key===' '?'space':e.key.toLowerCase();
        if(!scene||!/^(w|a|s|d|space|control|shift|alt|r|f|e|b|n|v|g|p|i|k|arrow(left|right|up|down))$/.test(key))return;
        if(/^[ebnvgpki]$/.test(key)&&(!scene.island||e.ctrlKey))return;
        if(key==='f'&&(!view.space||e.ctrlKey))return;
        if((key==='shift'||key==='alt')&&!scene.island)return;
        const altFlight=scene.island&&!view.actor?.ride&&(view.space||view.actor?.flight)&&
            /^(alt|w|a|s|d|space|control|shift|arrow(left|right|up|down))$/.test(key);
        if(name==='keydown'&&(e.altKey&&!altFlight||e.metaKey||key==='r'&&e.ctrlKey))return;
        if(!scene.ground&&(key==='space'||key==='control'||e.ctrlKey))return;
        e.preventDefault();e.stopPropagation();
        if(!e.repeat)input('key',Number(name==='keydown'),0,key);
    });
    button.addEventListener('blur',stop);window.addEventListener('blur',stop);
    const api={earthwork,summon,get view(){return view;},input,stop,aim(name,keepThrust=false){
        if(!view?.space)return false;
        if(view.actor?.ride)board('racer');
        delete view.space.preview;
        const frame=aim(view.space,name);
        if(!frame)return false;
        if(keepThrust){
            delete view.space.guide;
            acquireAfter=0;
        }else stop();
        leaveSurface();view.frame=frame;view.pitch=view.yaw=0;
        if(view.actor)view.actor.trim=view.actor.yaw=0;
        update();return true;
    },timeView(){
        return view&&scene?.island?{scene,view,eye,soil:scene.soil}:null;
    },restoreTimeView(saved,physics,days){
        if(!saved||!scene?.island||saved.scene!==scene)return false;
        stop();reset();view=saved.view;eye=saved.eye;
        if(saved.soil)scene.soil=saved.soil;
        if(view.space)view.space.physics=physics;
        else{view.physics=physics;view.orbitDays=days;}
        view.visitId=++visitId;
        if(view.space&&days!==(view.space.days??0))setTimeSeconds(view.space,Math.round(days*86400),view);
        prevX=view.x;prevZ=view.z;
        update();return true;
    },visit(name){
        const target=scene?.island&&destination(name);
        if(!target)return false;
        if(target.space&&view?.space?.splats)target.space.splats=true;
        if(target.space&&view?.space?.ultra)target.space.ultra=true;
        if(target.space&&view?.space?.gaiaMode){
            target.space.gaiaMode=view.space.gaiaMode;
            target.space.gaiaWeights=view.space.gaiaWeights;
        }
        if(target.space&&!target.space.deep?.address&&view?.space?.model===false)target.space.model=false;
        const weather=target.shoot&&view?{storm:view.storm,showers:view.showers}:null;
        const days=view?.space?.days??view?.orbitDays;
        const physics=view?.space?.physics??view?.physics;
        if(target.space&&physics)target.space.physics=physics;
        if(target.space?.cosmicMap&&view?.space?.timeline)target.space.timeline=true;
        if(!target.space?.cosmicMap&&physics?.epoch)delete physics.epoch;
        if(target.space&&days!==undefined)setTimeSeconds(target.space,Math.round(days*86400),target);
        stop();reset();
        const {frame,pitch,lift}=target,up=frame[1];
        eye=lift;
        if(target.space)view.space=target.space;
        else{
            if(physics)view.physics=physics;
            if(days!==undefined)view.orbitDays=days;
        }
        if(target.inside)view.inside=true;
        if(target.nara)view.nara=true;
        if(name==='stim'||target.diving)view.diving=true;
        view.frame=frame;view.pitch=pitch;view.yaw=target.yaw??(name==='båt'?-2.38:0);
        prevX=view.x=up[0]*radius;prevZ=view.z=up[2]*radius;
        view.y=(target.ashore?islandHeight(scene.ground,view.x,view.z):scene.ground[17]+remoteGround(up))+lift;
        if(target.shoot){
            view.shoot=target.shoot;
            Object.assign(view,weather);
            if(target.diving)view.y=islandHeight(scene.ground,target.shoot.x,target.shoot.z)+lift;
            view.photo={focus:target.shoot.distance,stop:5.6};
        }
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
