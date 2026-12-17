import {data as hyg} from './RelationCloudStarData.js';

// Metres, ICRS axes, J2000 snapshot. The imaginary archipelago remains a
// separate world, 1.8 million km from Earth. No global float32 coordinates.
export const au=149597870700, ly=9460730472580800, pc=au*648000/Math.PI;
// One metre throughout navigation, terrain, water and the star catalogue.
export const earthRadius=6371000, horizon=46.5e9*ly, transfer=2*earthRadius;
const rad=Math.PI/180;
const length=a=>Math.hypot(...a);
const unit=a=>a.map(x=>x/length(a));
const cross=(a,b)=>a.map((x,i)=>a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3]);
const add=(a,b,s=1)=>a.map((x,i)=>x+s*b[i]);
const scale=(a,s)=>a.map(x=>x*s);
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const {sin,cos}=Math;
// JPL approximate elements, Table 1 at T=0. Earth uses the EM barycentre.
// https://ssd.jpl.nasa.gov/planets/approx_pos.html
function orbit(a,e,inc,l,peri,node){
    const M=(l-peri)*rad,w=(peri-node)*rad,i=inc*rad,n=node*rad;
    let E=M;
    for(let k=0;k<6;k++)E-=(E-e*sin(E)-M)/(1-e*cos(E));
    const x=a*au*(cos(E)-e),y=a*au*Math.sqrt(1-e*e)*sin(E);
    const u=x*cos(w)-y*sin(w),v=x*sin(w)+y*cos(w);
    const b=u*sin(n)+v*cos(n)*cos(i),c=v*sin(i),ob=23.43928*rad;
    return [u*cos(n)-v*sin(n)*cos(i),b*cos(ob)-c*sin(ob),b*sin(ob)+c*cos(ob)];
}
const earth=orbit(1.00000261,.01671123,-.00001531,100.46457166,102.93768193,0);
const origin=add(earth,[0,0,1.8e9]);
// Orient the original shore so its local noon aims at the physical Sun.
function basis(z){
    const axis=unit(z),x=unit(cross(Math.abs(axis[1])>.999999?[0,0,1]:[0,1,0],axis));
    return [x,cross(axis,x),axis];
}
const from=basis(scale(origin,-1)),to=basis([-.48,.51,-.85]);
export const equator=from.map((_,k)=>to.map(axis=>axis[k])).map(row=>
    [0,1,2].map(j=>dot(row,from.map(axis=>axis[j]))));
export const world=v=>equator.map(row=>dot(row,v));
export const bodies=[];
function body(name,position,radius,type,colour,angle=0){
    const p=world(add(position,origin,-1));
    const o={name,p,radius,type,colour,angle,index:bodies.length};
    bodies.push(o);
    return o;
}
body('hem',origin,earthRadius,0,0x217ea3);
const solar=body('sol',[0,0,0],695700000,1,0xffd989);
const stars=new Float32Array(Uint8Array.from(atob(hyg),c=>c.charCodeAt(0)).buffer);
// Zero-based rows in the bundled HYG subset, not public catalogue IDs.
const starPosition=row=>[0,1,2].map(j=>stars[5*row+j]*pc);
function stellar(row,name,radius,colour){
    const o=body(name,starPosition(row),radius,1,colour);
    o.row=row;
    return o;
}
for(const [name,r,type,c,...elements] of [
    ['merkurius',2439700,2,0xa7a19a,.38709927,.20563593,7.00497902,252.25032350,77.45779628,48.33076593],
    ['venus',6051800,3,0xeed193,.72333566,.00677672,3.39467605,181.9790995,131.60246718,76.67984255],
    ['mars',3389500,2,0xd9754b,1.52371034,.09339410,1.84969142,-4.55343205,-23.94362959,49.55953891],
    ['jupiter',69911000,3,0xe5bc91,5.202887,.04838624,1.30439695,34.39644051,14.72847983,100.47390909],
    ['saturnus',58232000,4,0xeac88b,9.53667594,.05386179,2.48599187,49.95424423,92.59887831,113.66242448],
    ['uranus',25362000,3,0x94e7e6,19.18916464,.04725744,.77263783,313.23810451,170.95427630,74.01692503],
    ['neptunus',24622000,3,0x567ede,30.06992276,.00859048,1.77004347,-55.12002969,44.96476227,131.78422574]
])body(name,orbit(...elements),r,type,c);
body('jorden',earth,6371000,5,0x2563a6);
body('månen',add(earth,[-291608000,-266716000,-76100000]),1737400,2,0xb5b0aa);
function polar(ra,dec,distance){
    const a=ra*rad,b=dec*rad;
    return scale([cos(a)*cos(b),sin(a)*cos(b),sin(b)],distance*ly);
}
// Rounded ICRS bearings and representative distances. Distant redshifts
// are not a dynamical reconstruction of the expanding Universe.
export const schwarzschild=mSolar=>2*1.32712440018e20*mSolar/(299792458**2);
stellar(3983,'proxima',107e6,0xff8045);
stellar(1875,'sirius',1190e6,0xb1ceff);
body('orion',polar(83.822,-5.391,1344),12*ly,7,0xe75187);
body('krabban',polar(83.633,22.014,6500),5.5*ly,7,0xf89667);
body('vintergatan',polar(266.417,-29.008,26670),53000*ly,6,0xeecf94);
body('andromeda',polar(10.685,41.269,2.54e6),110000*ly,6,0xffe6be,.32);
body('triangeln',polar(23.462,30.66,2.73e6),30000*ly,6,0x94cfff,.8);
body('sgr',polar(266.417,-29.008,26670),schwarzschild(4.3e6),8,0xffac54);
body('m87',polar(187.706,12.391,55e6),schwarzschild(6.5e9),8,0xff8a36);
body('kvasar',polar(187.278,2.052,2.5e9),schwarzschild(8e8),9,0xc0e8ff);
// Retain the individual HYG distance estimates, not a common 12 pc.
// The worlds, their orbital phases and all contacts are game fiction.
stellar(776,'zeta1',665e6,0xffd489);
stellar(781,'zeta2',680e6,0xffe6bc);
const z2=starPosition(781);
const primary=bodies.length-1;
for(const [name,r,type,paint,x,y,z] of [
    ['aska',4010000,2,0xd18d59,-.34,.28,.018],
    ['nara',earthRadius,5,0x12607a,.81,.56,-.01],
    ['silke',1810000,2,0xa9d2ce,.8122,.5608,-.01],
    ['väven',52800000,4,0x9264b4,-3.3,2.1,.07]
]){
    body(name,add(z2,[x,y,z],au),r,type,paint);
    bodies.at(-1).primary=primary;
}
export const landmarks=bodies.slice();
export const starFor=o=>o.type===1?o:bodies[o.primary??1];

// Each field points at one HYG star. North is up and east is left when
// viewed from Earth. No line drawing or constellation-shaped sky texture.
const fields=new Map(),names=new Map();
for(const [row,name,field] of [
    [495,'hamal','väduren'],[1151,'aldebaran','oxen'],[2239,'pollux','tvillingarna'],
    [2408,'altarf','kräftan'],[2928,'regulus','lejonet'],[3729,'spica','jungfrun'],
    [4078,'zubenelgenubi','vågen'],[4545,'antares','skorpionen'],[5091,'kaus australis','skytten'],
    [6092,'deneb algedi','stenbocken'],[6022,'sadalsuud','vattumannen'],[472,'alrescha','fiskarna'],
    [1481,'alnilam','orions bälte'],[3605,'alioth','karlavagnen'],[580,'polstjärnan','lilla björnen'],
    [1448,'mintaka'],[1514,'alnitak'],[1602,'betelgeuse'],[1342,'rigel'],
    [1403,'bellatrix'],[1553,'saiph'],[5156,'vega']
]){
    names.set(row,name);
    if(field)fields.set(field,name);
}
// Photometry supplies an approximate radius for the close-up only.
// Ballesteros B−V temperature and V luminosity as a bolometric proxy.
// The catalogue position and magnitude are never inferred from this size.
function visualStar(i,m,bv){
    const b=.92*Math.max(-.4,Math.min(2,bv));
    const temp=4600*(1/(b+1.7)+1/(b+.62));
    const r=solar.radius*10**(.2*(4.83-m))*(5772/temp)**2;
    const o=stellar(i,names.get(i)??'stjärna '+(i+1),r,
        bv<.1?0xb7d2ff:bv<.48?0xe5edff:bv<.8?0xffeed3:bv<1.24?0xffcd94:0xff9056);
    o.estimated=true;
    return o;
}
const known=new Map(landmarks.filter(o=>o.row!==undefined).map(o=>[o.row,o]));
export const sources=[];
function source(o,m,bv){
    o.point=sources.length;
    o.magnitude=m;
    o.bv=bv;
    sources.push(o);
}
source(solar,4.83,.65);
for(let i=0;i<stars.length/5;i++){
    const j=i*5,m=stars[j+3],bv=stars[j+4];
    // The local extract contains an unresolved pair at identical XYZ.
    // Combine its light instead of creating two colliding photospheres.
    if(i>0&&stars[j]===stars[j-5]&&stars[j+1]===stars[j-4]&&stars[j+2]===stars[j-3]){
        const prev=sources.at(-1);
        prev.magnitude-=2.5*Math.log10(1+10**(.4*(prev.magnitude-m)));
        continue;
    }
    source(known.get(i)??visualStar(i,m,bv),m,bv);
}
const byName=new Map(bodies.map(o=>[o.name,o]));
const starXYZ=new Float64Array(sources.length*3);
for(const o of sources)starXYZ.set(o.p,3*o.point);
function starField(name){
    const target=byName.get(fields.get(name));
    const observer=byName.get('jorden'),back=unit(add(observer.p,target.p,-1));
    const right=unit(cross(world([0,0,1]),back));
    const space={anchor:observer.index,delta:scale(back,-1.06*observer.radius),band:0,field:name};
    return {space,frame:[right,cross(back,right),back],pitch:0,lift:transfer};
}
// Line-of-sight comoving distance in a flat matter + lambda model,
// H0 67.4 km/s/Mpc and Omega_m=.315. This is only used for measured z<7.
export function comoving(z){
    const step=z/64;
    let sum=0;
    for(let i=0;i<64;i++)sum+=1/Math.sqrt(.315*(1+(i+.5)*step)**3+.685);
    return 299792.458/67.4*1e6*pc*step*sum;
}
export const bands=['cmb','ir','uv'];
export const atlas='@'+landmarks.slice(1).map(o=>o.name).join(' · @')+
    ' · @orions bälte · @alnilam · @karlavagnen · @stjärntecken'+
    ' · @universum · @horisont · @ir · @uv · @cmb · @synligt · @avstånd · R hem';
const aliases={zeta:'zeta2','zeta reticuli':'zeta2',sagittarius:'sgr','sgr a*':'sgr','svart hål':'sgr',solen:'sol',måne:'månen',jord:'jorden',m31:'andromeda',svartahål:'sgr','3c273':'kvasar'};
export function relative(o,space){
    // Subtract origins first. A local centimetre must survive even at 3C 273.
    return add(add(o.p,bodies[space.anchor].p,-1),space.delta,-1);
}
export function approach(name){
    if(Object.hasOwn(aliases,name))name=aliases[name];
    if(fields.has(name))return starField(name);
    const band=bands.indexOf(name)+1;
    const edge=name==='horisont'||name==='universum';
    const anchor=band||edge?0:byName.get(name)?.index;
    if(anchor===undefined||name==='hem')return null;
    const o=bodies[anchor];
    const back=o.type>=8?19:o.type===4?4.6:o.type>=6?2.45:3.05;
    let direction=[0,0,1];
    if(o.type>=2&&o.type<=5){
        const sun=unit(add(starFor(o).p,o.p,-1));
        direction=unit(add(sun,basis(sun)[0],.72));
    }
    const delta=scale(direction,edge?(name==='horisont'?horizon:32e9*ly):band?transfer*2:back*o.radius);
    return {space:{anchor,delta,band},frame:basis(direction),pitch:0,lift:transfer};
}
export function location(space){
    const r=length(relative(bodies[0],space));
    if(space.band)return ['','WMAP · temperatur i mikrovågor','IRAS · 100 µm · svart visar luckor','GALEX · nära UV · svart visar luckor'][space.band];
    if(fields.has(space.field))return 'Från jordens omloppsbana · '+space.field+' · flyg till @'+fields.get(space.field);
    const o=bodies[space.anchor],d=length(space.delta);
    const fmt=v=>v>=.01*ly?(v/ly).toLocaleString('sv-SE',{maximumSignificantDigits:5})+' ljusår':
        v>1e10?(v/au).toFixed(4)+' AU':Math.round(v/1000).toLocaleString('sv-SE')+' km';
    const hint=o.name==='nara'?'E landa i Lyshamn · ':o.name==='zeta2'||o.name==='zeta1'?'Zeta Reticuli · @nara för de grås hemvärld · ':'';
    return hint+'Från hemvärlden '+fmt(r)+(space.anchor?' · till centrum av @'+o.name+' '+fmt(d):'')+
        (o.estimated?' · uppskattad stjärnradie':'');
}
// Reorient in place. Keep the floating origin and the observer's range.
export function faceSun(space){
    return basis(scale(relative(starFor(bodies[space.anchor]),space),-1));
}
export function flightScale(space){
    // Limit a step by the nearest solid surface. Crossing a luminous volume
    // should not turn its bounding sphere into an invisible wall.
    let nearest=horizon;
    for(const o of landmarks){
        const d=length(relative(o,space));
        nearest=Math.min(nearest,o.type>=6?Math.max(d,o.radius):Math.max(1,d-o.radius));
    }
    // Ease into a close pass to keep a star in view. Far from its
    // photosphere the full distance-scaled cruise speed is available.
    const sun=starFor(bodies[space.anchor]),range=length(relative(sun,space)),distance=range/sun.radius;
    nearest=Math.min(nearest,Math.max(1,range-sun.radius));
    const k=Math.max(0,Math.min(1,(distance-2)/12));
    return Math.max(.25,nearest*.28*(.24+.76*k*k*(3-2*k)));
}
export function fly(space,vector){
    if(space.field&&length(vector)>0)delete space.field;
    let delta=add(space.delta,vector);
    const anchor=bodies[space.anchor];
    let position=add(anchor.p,delta);
    if(length(position)>horizon){
        position=scale(unit(position),horizon);
        delta=add(position,anchor.p,-1);
    }
    let next=anchor,best=.8*length(delta);
    for(const o of landmarks){
        const d=length(add(position,o.p,-1));
        if(d<best){best=d;next=o;}
    }
    // Search only on movement, never per draw. Use squared metres and
    // flat storage so the catalogue adds no per-star allocations.
    if(length(position)<2000*pc){
        let best2=best*best;
        for(let i=0;i<starXYZ.length;i+=3){
            const x=position[0]-starXYZ[i],y=position[1]-starXYZ[i+1],z=position[2]-starXYZ[i+2];
            const d2=x*x+y*y+z*z;
            if(d2<best2){next=sources[i/3];best2=d2;}
        }
    }
    if(next!==anchor){
        space.anchor=next.index;
        delta=add(position,next.p,-1);
    }
    if(next.type<6&&length(delta)<next.radius+1)
        delta=scale(unit(length(delta)?delta:[0,0,1]),next.radius+1);
    space.delta=delta;
    return !space.band&&next===bodies[0]&&length(delta)<transfer;
}
