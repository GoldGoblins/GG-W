// Coordinates follow the pinned Aquarius v5 Optics and World renderers.
// Field height is the coarse two-octave ss_cf_terrain_h used for ray marching
// (aquariuslab/computer, softspace_optics_wasm.c, CC BY 4.0, adapted to JS).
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
export const cottages=[[4.48,-4.76,1.05,3.04],[5.15,-1.7,1.15,2.77],
    [2.78,-7.95,.92,2.35],[4.78,5.87,1.22,2.86],[-15.27,13.3,.96,5.79]];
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
        if(view.y>islandHeight(g,cx,cz)+(tower?6.1:2.26))return;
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
            wall(cx,cz,1.01);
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

export function sceneNavigation(button,environment,changed){
    let scene=null,view=null,drag=null,suppressClick=false,raf=0,last=0,eye=0;
    const keys=new Set();
    let steering=false,freeLook=null,foot=1,prevX=0,prevZ=0;
    function stop(){
        keys.clear();cancelAnimationFrame(raf);raf=0;drag=null;steering=false;freeLook=null;
    }
    function reset(){
        eye=scene?.eyeHeight??0;
        view=scene?{...scene.home,moved:false}:null;
        if(scene?.island){
            prevX=view.x;prevZ=view.z;foot=1;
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
            const yaw=freeLook??view.yaw;
            const c=Math.cos(yaw),s=Math.sin(yaw);
            const edge=scene.island?64:32;
            const x=clamp(view.x+dx*c+dz*s,-edge,edge),z=clamp(view.z+dx*s-dz*c,-edge,edge);
            if(scene.island&&(dx||dz)){
                const x0=view.x,z0=view.z;
                const pieces=Math.ceil(Math.hypot(dx,dz)/.16);
                for(let i=0;i<pieces;i++)slideCoast(scene.ground,view,view.x+(x-x0)/pieces,view.z+(z-z0)/pieces);
            }else{view.x=x;view.z=z;}
            const surface=walkHeight(scene,view.x,view.z);
            // Walking follows the surface. While flying keep world altitude
            // until the ground catches up or the user lands.
            if(steering&&dz){
                dy+=dz*Math.tan(view.pitch);
                if(eye<=scene.eyeHeight&&dy<0&&!keys.has('control'))dy=0;
            }
            if(eye>scene.eyeHeight)eye=Math.max(scene.eyeHeight,view.y-surface+dy);
            else eye=clamp(eye+dy,.18,16);
            eye=Math.min(16,eye);
            view.y=surface+eye;
            if(scene.island)step();
        }
    }
    function update(){
        view.yaw=Math.atan2(Math.sin(view.yaw),Math.cos(view.yaw));
        view.moved=true;
        changed();
    }
    function tick(now){
        raf=0;
        if(!scene||!keys.size)return;
        const dt=clamp((now-last)/1000,0,.08);last=now;
        const down=(...labels)=>Number(labels.some(k=>keys.has(k)));
        const dx=down('d','arrowright')-down('a','arrowleft'),dz=down('w','arrowup')-down('s','arrowdown');
        const speed=dt*2.35/Math.max(1,Math.hypot(dx,dz));
        const dy=down('space')-down('control');
        if(dx||dz||dy){move(dx*speed,dz*speed*(steering?Math.cos(view.pitch):1),dy*dt*3.4);update();}
        raf=requestAnimationFrame(tick);
    }
    function input(kind,x=0,y=0,key=''){
        if(kind==='stop'){stop();return;}
        if(!scene||![x,y].every(Number.isFinite))return;
        if(kind==='reset'){stop();reset();changed();return;}
        if(kind==='steer'){
            steering=x>0&&!!scene.ground;
            freeLook=x<0?view.yaw:null;
            return;
        }
        if(kind==='key'){
            key=key.toLowerCase();
            if(key==='r'&&x){input('reset');return;}
            if(!/^(w|a|s|d|space|control|arrow(left|right|up|down))$/.test(key))return;
            if(!scene.ground&&(key==='space'||key==='control'))return;
            if(x)keys.add(key);else keys.delete(key);
            if(!raf&&keys.size){last=performance.now();raf=requestAnimationFrame(tick);}
            return;
        }
        const rates=environment()?.rates??{yaw:.225,pitch:.15,limit:75};
        if(kind==='look'){
            const orbit=scene.fire||!scene.ground,limit=rates.limit*radians;
            view.yaw+=(orbit?-1:1)*x*rates.yaw*radians;
            view.pitch=clamp(view.pitch-y*rates.pitch*radians,orbit?-.35:-limit,orbit?1.14:limit);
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
        if(!scene||!/^(w|a|s|d|space|control|r|arrow(left|right|up|down))$/.test(key))return;
        if(name==='keydown'&&(e.altKey||e.metaKey||key==='r'&&e.ctrlKey))return;
        if(!scene.ground&&(key==='space'||key==='control'||e.ctrlKey))return;
        e.preventDefault();e.stopPropagation();
        if(!e.repeat)input('key',Number(name==='keydown'),0,key);
    });
    button.addEventListener('blur',stop);window.addEventListener('blur',stop);
    return {get view(){return view;},input,stop,set(value){
        stop();scene=value;
        if(scene?.ground){
            const {x,y,z}=scene.home;
            scene.eyeHeight=clamp(y-walkHeight(scene,x,z),.45,3);
        }
        reset();
    }};
}
