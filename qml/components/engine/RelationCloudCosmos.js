import {satelliteData} from './RelationCloudMoons.js';
import {data as hyg} from './RelationCloudStarData.js';

import {modelAddress,modelFields,resolveModel} from './RelationCloudModelStars.js';
import {hostGalaxy,stellarField} from './RelationCloudStellarFields.js';
import {survey,compact,labels} from './RelationCloudSurvey.js';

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
const earthElements=[1.00000261,.01671123,-.00001531,100.46457166,102.93768193,0];
const earth=orbit(...earthElements);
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
])body(name,orbit(...elements),r,type,c).elements=elements;
const earthBody=body('jorden',earth,6371000,5,0x2563a6);
earthBody.elements=earthElements;
const moon=body('månen',earth,1737400,2,0xb5b0aa);
// JPL Table 1, change per Julian century. Always evaluate from J2000.
// A view carries one signed epoch, never a history of rounded steps.
const rates={
    merkurius:[.00000037,.00001906,-.00594749,149472.67411175,.16047689,-.12534081],
    venus:[.00000390,-.00004107,-.00078890,58517.81538729,.00268329,-.27769418],
    jorden:[.00000562,-.00004392,-.01294668,35999.37244981,.32327364,0],
    mars:[.00001847,.00007882,-.00813131,19140.30268499,.44441088,-.29257343],
    jupiter:[-.00011607,-.00013253,-.00183714,3034.74612775,.21252668,.20469106],
    saturnus:[-.00125060,-.00050991,.00193609,1222.49362201,-.41897216,-.28867794],
    uranus:[-.00196176,-.00004397,-.00242939,428.48202785,.40805281,.04240589],
    neptunus:[.00026291,.00005105,.00035372,218.45945325,-.32241464,-.00508664]
};
const planets=bodies.filter(o=>o.elements);
const sunGM=1.3271244004127942e20;
export const lightSpeed=299792458;
const mapRange=68e9*ly;
// DE440, convert km³/s² to m³/s². Giant planets include their satellites.
// https://ssd.jpl.nasa.gov/astro_par.html
const gm={sol:sunGM,merkurius:22031.868551e9,venus:324858.592e9,jorden:398600.435507e9,
    månen:4902.800118e9,mars:42828.375816e9,jupiter:126712764.1e9,saturnus:37940584.8418e9,
    uranus:5794556.4e9,neptunus:6836527.10058e9};
// The satellite table describes mean orbits, not Horizons ephemerides.
// Freeze each reference pole at the tabulated orientation. The first
// axis points along the ascending node of that plane on the ICRS equator.
function referencePlane(ra,dec){
    const x=world([-sin(ra*rad),cos(ra*rad),0]);
    const north=world([cos(ra*rad)*cos(dec*rad),sin(ra*rad)*cos(dec*rad),sin(dec*rad)]);
    return [x,north,cross(x,north)];
}
function lunarOrbit(record){
    const [,,,,,a,e,w,M,i,node,period,ra,dec,epoch]=record;
    const [x,north,z]=referencePlane(ra,dec);
    const line=add(scale(x,cos(node*rad)),z,-sin(node*rad));
    const transverse=add(scale(cross(north,line),cos(i*rad)),north,sin(i*rad));
    const u=add(scale(line,cos(w*rad)),transverse,sin(w*rad));
    const v=add(scale(transverse,cos(w*rad)),line,-sin(w*rad));
    return {normal:cross(u,v),at(days){
        const m=M*rad+2*Math.PI*(((days-epoch)/period)%1);
        let E=m;
        for(let j=0;j<9;j++)E-=(E-e*sin(E)-m)/(1-e*cos(E));
        return add(scale(u,a*1000*(cos(E)-e)),v,a*1000*Math.sqrt(1-e*e)*sin(E));
    }};
}
export const moons=[];
const paths=new Map();
let lastDay;
const positions=[];
export function positionAt(o,space){
    const days=space.days;
    if(!days||o.index<0||o.index>moon.index&&!o.naif||o.index===solar.index)return o.p;
    if(days!==lastDay){
        const T=days/36525;
        for(const p of planets){
            const xyz=orbit(...p.elements.map((x,j)=>x+rates[p.name][j]*T));
            positions[p.index]=world(add(xyz,origin,-1));
        }
        positions[0]=add(positions[earthBody.index],earthBody.p,-1);
        for(const m of moons)positions[m.index]=add(positions[m.parentIndex],paths.get(m.index).at(days));
        lastDay=days;
    }
    return positions[o.index]??o.p;
}

// Body coordinates run along long, polar and intermediate axes. Assume
// the long axis faces the planet when a spin solution is unavailable.
export function bodyFrame(o,space){
    if(!o.naif)return o.axes;
    const radial=unit(add(positionAt(o,space),positionAt(bodies[o.parentIndex],space),-1));
    const normal=paths.get(o.index).normal;
    return [radial,normal,cross(radial,normal)];
}
export function surfaceRadius(o,direction,space){
    if(!o.semiaxes||!length(direction))return o.radius;
    const frame=bodyFrame(o,space);
    return length(direction)/Math.hypot(...frame.map((axis,i)=>dot(axis,direction)/o.semiaxes[i]));
}
// Irradiance in units of sunlight at 1 au. Use V-band absolute magnitude
// when available. Otherwise estimate bolometric luminosity from R and T.
export function luminosity(o){
    if(Number.isFinite(o.magnitude))return 10**(.4*(4.83-o.magnitude));
    return (o.radius/solar.radius)**2*((o.value||5772)/5772)**4;
}
export function starlight(o,range){
    return luminosity(o)*(au/Math.max(range,o.radius))**2;
}
function polar(ra,dec,distance){
    const a=ra*rad,b=dec*rad;
    return scale([cos(a)*cos(b),sin(a)*cos(b),sin(b)],distance*ly);
}
// Rounded ICRS bearings and representative distances. Distant redshifts
// are not a dynamical reconstruction of the expanding Universe.
export const schwarzschild=mSolar=>2*sunGM*mSolar/lightSpeed**2;
stellar(3983,'proxima',107e6,0xff8045);
stellar(1875,'sirius',1190e6,0xb1ceff);
body('orion',polar(83.822,-5.391,1344),12*ly,7,0xe75187);
body('krabban',polar(83.633,22.014,6500),5.5*ly,7,0xf89667);
body('vintergatan',polar(266.4168333333,-29.00780556,26670),53000*ly,6,0xeecf94);
body('andromeda',polar(10.685,41.269,2.54e6),110000*ly,6,0xffe6be,.32);
body('triangeln',polar(23.462,30.66,2.73e6),30000*ly,6,0x94cfff,69*rad).value=1000*cos(49*rad);
body('sgr',polar(266.4168333333,-29.00780556,26670),schwarzschild(4.3e6),8,0xffac54);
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
// The WFI mosaic is not centred on Sgr A*. Use its reference direction
// and a sampling sphere containing the far corner of the field.
const bulge=body('romanfältet',polar(266.4168333333,-29.00780556,26670),1280*ly,7,0xfab179,.1);
bulge.info='Roman WFI · 28 fält · 7–20 okt 2026 · stjärnljus och stoft · modellerat djup';
export const landmarks=bodies.slice();
export const starFor=o=>o.host??(o.type===1?o:bodies[o.primary??1]);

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
// The old bright-star subset carries the Hipparcos distance discrepancy
// in M45. Retain the bearings and apparent magnitudes. Use the VLBI
// cluster distance only when individual solutions are unreliable.
const originalNames=[];
for(const [row,id,parsecs,source] of [
    [912,'alcyone'],[908,'merope'],[901,'maia'],[894,'electra'],[898,'taygeta'],
    [893,'celaeno',1000/7.38524689],[902,'asterope',1000/7.30527536],
    [925,'pleione',1000/7.24137832],[924,'atlas',136.2,'Torres et al. 2025 · banparallax']
]){
    const star=sources.find(o=>o.row===row),offset=add(star.p,solar.p,-1);
    const ratio=(parsecs??136.2)*pc/length(offset);
    originalNames.push([star.name,star]);
    star.name=id;
    star.p=add(solar.p,offset,ratio);
    star.radius*=ratio;
    star.magnitude-=5*Math.log10(ratio);
    star.info=source??(parsecs?'Gaia DR3 · 1/π':'Plejadarnas VLBI-avstånd · individuellt djup osäkert');
}
// Append after HYG to preserve every existing navigation index.
for(const [name,equatorial,polarRadius,ra,dec] of [
    ['jupiter',71492,66854,268.056595,64.495303],['saturnus',60268,54364,40.589,83.537],
    ['uranus',25559,24973,257.311,-15.175],['neptunus',24764,24341,299.36,43.46]
]){
    const p=planets.find(b=>b.name===name);
    p.semiaxes=[equatorial*1000,polarRadius*1000,equatorial*1000];
    p.axes=referencePlane(ra,dec);
}
const moonColours={io:0xe9bd58,europa:0xd9bf9f,ganymede:0x9e9181,callisto:0x837977,
    titan:0xe4aa51,enceladus:0xf2f9ff,phobos:0x977762,deimos:0xb09884,triton:0xc2bdb8};
for(const row of satelliteData){
    const [code,label,a,b,c,d,,,,,,period,,,,mu,r]=row;
    const host=planets.find(o=>o.name===['jorden','mars','jupiter','saturnus','uranus','neptunus'][Math.floor(code/100)-3]);
    const name=code===301?'månen':['atlas','janus','pandora'].includes(label)?'saturnus '+label:label;
    const path=lunarOrbit(row),mean=(r||Math.cbrt(a*b*c))*1000;
    const o=code===301?moon:body(name,origin,mean,2,moonColours[name]??0xafa79f);
    if(o!==moon)landmarks.push(o);
    o.p=add(host.p,path.at(0));o.naif=code;o.parentIndex=host.index;
    if(a!==c||b!==c)o.semiaxes=[a*1000,c*1000,b*1000];
    o.info='Måne vid @'+host.name+' · JPL '+code+' · '+(o.semiaxes?'halvaxlar '+[a,b,c].join(' × ')+' km':'sfärisk modell')+
        ' · medelbana '+d+' km · '+period+' dygn · simulerad fas';
    if(mu&&o!==moon){
        gm[name]=mu*1e9;
        gm[host.name]-=gm[name]; // system GM already contains the moons
    }
    paths.set(o.index,path);moons.push(o);
}
const byName=new Map([...originalNames,...bodies.map(o=>[o.name,o])]);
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
export const bands=['cmb','ir','uv','halfa','gamma','jämför'];
export const atlas='@'+landmarks.slice(1).map(o=>o.name).join(' · @')+
    ' · @kosmos · @sök · @sikta · @nätet · @orions bälte · @alnilam · @karlavagnen · @stjärntecken'+
    ' · @tid · @fysik · @universum · @horisont · @ir · @uv · @halfa · @gamma · @jämför · @cmb · @synligt · @avstånd · R hem';

// Negative indices identify survey rows, planets and local model objects.
// Carry only the current row in
// the view so an asynchronous worker can draw it before its index is ready.
export const current=space=>space.deep??bodies[space.anchor];
export const surveyEye=space=>{
    const v=relative(solar,space);
    return [0,1,2].map(j=>-(v[0]*equator[0][j]+v[1]*equator[1][j]+v[2]*equator[2][j])/ly);
};
const shortcuts={
    m1:'krabban',ngc1952:'krabban',m42:'orion',ngc1976:'orion',m33:'triangeln',
    ngc598:'triangeln',ngc224:'andromeda',orionnebulosan:'orion',orionnebula:'orion',
    crabnebula:'krabban',krabbnebulosan:'krabban',nebulosa:'orion',
    ringnebulosan:'m57',örnnebulosan:'m16',pelarna:'pillarsofcreation',skapelsenspelare:'pillarsofcreation',
    ngc4676:'ngc4676a',mice:'ngc4676a',ghost:'ic63',keyhole:'ngc1999',twinjet:'m2-9',
    galaxparet:'ngc2207',roman:'romanfältet',romancarina:'ngc3372',galaktiskacentrum:'romanfältet',galacticcenter:'romanfältet',rosetten:'ngc2237',rosette:'ngc2237',
    lejonnebulosan:'lejonetshalo',lion:'lejonetshalo',centaurusa:'ngc5128',flamman:'ngc2024',
    betapictoris:'betpic',betapictorisb:'betpicb',betapictorisc:'betpicc',betapictorisd:'betpicd',
    macs0454:'macsj0454.1-0300',pismis24:'ngc6357',hummernebulosan:'ngc6357',södraringen:'södraringenshalo',
    lagunnebulosan:'m8',trifidnebulosan:'m20',helixnebulosan:'ngc7293',helix:'ngc7293',
    hästhuvudnebulosan:'b33',
    carina:'ngc3372',taranteln:'ngc2070',southernring:'södraringenshalo',kattögat:'ngc6543',
    galax:'m51',malströmsgalaxen:'m51',sombrero:'m104',fishheadnebula:'fishhead',fiskhuvudnebulosan:'fishhead',hjärtnebulosan:'ic1805',själsnebulosan:'ic1848',virgocluster:'virgo',virgohopen:'virgo',plejaderna:'m45',sterope:'asterope',steropei:'asterope',
    stjärnhop:'m13',galaxhop:'abell2744',pandora:'abell2744',abell1656:'coma',
    pulsar:'j0534+2200',krabbpulsaren:'j0534+2200',vela:'j0835-4510',
    magnetar:'j1808-2024','sgr1806-20':'j1808-2024',nova:'tcrb',supernova:'sn1987a',
    hypernova:'sn1998bw',kilonova:'gw170817',gammablixt:'grb221009a',grb:'grb221009a',
    casa:'cassiopeiaa',quasar:'kvasar','3c273.0':'kvasar','m87*':'m87',
    'sagittariusa*':'sgr',svartahal:'sgr',webb:'cosmiccliffs',hubble:'m16'
};
const hygByRow=new Map(sources.slice(1).map(o=>[o.row,o]));
function fromRow(row){
    row.p=add(solar.p,world(scale(row.xyz,ly)));
    return row;
}
const recent=new Map();
export function observed(i){
    if(!recent.has(i)){
        if(recent.size>=96)recent.delete(recent.keys().next().value);
        recent.set(i,fromRow(survey.read(i)));
    }
    return recent.get(i);
}
// Modelled components are discovered by physical position, regardless
// of whether the pilot ever selected a target or changed anchors.
export function modelHost(o){
    const radius=o.name==='kvasar'?47000:survey?.hosts[-o.index-1];
    if(!radius)return null;
    return hostGalaxy(o,radius*ly);
}
function population(o){
    const frame=o.name==='vintergatan'?
        [[-.05487556,-.87343709,-.48383502],[-.86766615,-.19807637,.45598378],[.49410943,-.44482963,.74698224]].map(world):
        observationFrame(o);
    return stellarField(o,frame,survey?.lggs.get(o.name)??survey?.profile);
}
function modelLookup(name){
    const parts=name.split(' / ');
    let o=lookup(parts.shift());
    for(const part of parts){
        if(!o||o.address||o.type===1)return null;
        if(part==='värd'){o=modelHost(o);continue;}
        if(!/^[gs][1-9]\d{0,5}$/.test(part)||(part[0]==='g'?o.type!==14:![6,12,13,22].includes(o.type)))return null;
        o=population(o).point(Number(part.slice(1))-1);
    }
    return o;
}
const ramp=x=>{x=Math.max(0,Math.min(1,x));return x*x*(3-2*x);};
export function localFields(space){
    if(space.band)return [];
    const list=[];
    function addField(o){
        if(![6,12,13,14,22].includes(o.type))return;
        const centre=scale(relative(o,space),1/o.radius);
        const d=length(centre);
        if(d>=6)return;
        let weight=ramp((6-d)/3.5);
        // Keep the solar neighbourhood for catalogue stars. Continue
        // through the far side of the Milky Way with model stars.
        if(o.name==='vintergatan')weight*=ramp((length(relative(solar,space))/ly-3000)/5000);
        if(weight===0)return;
        list.push({o,centre,d,weight});
    }
    for(const o of landmarks){
        if(o.type===9)addField(modelHost(o));
        else if(o.type===6)addField(o);
    }
    if(survey)survey.query(surveyEye(space),0,6,i=>{
        if(!survey.hosts[i]&&![6,12,13,14,22].includes(survey.words[i*7+5]&255))return;
        const o=observed(i);
        addField(modelHost(o)??o);
    },true);
    // Expand only nearby cluster members. Keep their centres available
    // for selection even before individual stars become visible.
    const groups=list.filter(item=>item.o.type===14).sort((a,b)=>a.d-b.d).slice(0,2);
    for(const item of groups){
        item.field=population(item.o);
        for(const g of item.field.galaxies)addField(g);
    }
    // Keep an approached member active while flying through overlapping
    // clusters, even if a different core is momentarily closer.
    const focus=current(space);
    const lock=space.guide??space.course;
    const rank=item=>lock&&(item.o.index===lock.fieldIndex||item.o.index===lock.index||item.o.root?.index===lock.index)?-2:
        item.o.index===focus.fieldIndex||item.o.index===focus.index?-1:item.d;
    const fields=list.filter(item=>item.o.type!==14).sort((a,b)=>rank(a)-rank(b)).slice(0,4);
    for(const item of fields)item.field=population(item.o);
    const mapped=groups.concat(fields);
    // Fade distant, simulated structure as the actual host's own sky
    // resolves. Keep a selected simulation branch on a continuous path.
    const blend=focus.address||space.course?.address||space.guide?.address?1:
        ramp((mapped.reduce((d,item)=>Math.min(d,item.d),6)-3)/3);
    if(!blend)return mapped;
    const models=modelFields(space,survey,observed,ly,surveyEye(space),relative,focus,world,sources,observationFrame);
    for(const item of models)item.weight*=blend;
    return mapped.concat(models);
}

// Linear, allocation-free inner loop on a bounded local set. Materialise
// just one object when switching the floating origin.
function nearestModel(space,range){
    let hit=null,slot=-1;
    for(const {o,field,centre} of localFields(space)){
        const [x,y,z]=centre,p=field.pos;
        let best=(range/o.radius)**2;
        if(field.nearest){
            const i=field.nearest(x,y,z,best);
            if(i>=0){hit=field;slot=i;range=o.radius*Math.hypot(x+p[3*i],y+p[3*i+1],z+p[3*i+2]);}
            continue;
        }
        for(let i=0;i<p.length;i+=3){
            const dx=x+p[i],dy=y+p[i+1],dz=z+p[i+2];
            const d=dx*dx+dy*dy+dz*dz;
            if(d<best){best=d;hit=field;slot=i/3;}
        }
        range=Math.min(range,Math.sqrt(best)*o.radius);
    }
    return hit?.point(slot);
}

// The NASA archive provides the scale, not a simultaneous ephemeris.
// Keep the nominal circular offsets in metres, even for distant systems.
export function satellites(o){
    const host=o.host??o;
    if(!survey||host.type!==1||host.address||host.lggs)return [];
    const key=host.index<0?host.name:'#'+host.row;
    if(!Object.hasOwn(survey.systems,key))return [];
    const [x,y,z]=basis(host.p);
    return survey.systems[key].map(([name,a,r,inc,period,year,index],j)=>{
        const phase=.77+2.4*j;
        const axis=add(scale(y,cos(inc*rad)),z,sin(inc*rad));
        const offset=scale(add(scale(x,cos(phase)),axis,sin(phase)),a*au);
        return {name,index,host,offset,p:add(host.p,offset),radius:r*earthRadius,
            type:r>=3?3:2,colour:r>=3?0x9abace:0xc78766,method:1,angle:phase,
            info:'NASA Exoplanet Archive '+year+' · '+a+' AU'+(period?' · '+period+' dygn':'')+' · illustrerad fas och yta'};
    });
}
export function lookup(name){
    name=name.trim().toLowerCase();
    const address=modelAddress(name);
    if(address)return resolveModel(address,survey,observed,ly,world,sources,observationFrame);
    if(survey&&/^lggs j0[01]/.test(name)){
        const key=name.startsWith('lggs j00')?'andromeda':'triangeln';
        return population(byName.get(key)).find?.(name)??null;
    }
    if(name.includes(' / '))return modelLookup(name);
    if(name.startsWith('post ')){
        const row=survey?.find(name.slice(5))[0];
        return row?fromRow(row):null;
    }
    const raw=compact(name);
    if(raw==='m31')return byName.get('andromeda');
    if(Object.hasOwn(shortcuts,raw))name=shortcuts[raw];
    if(Object.hasOwn(aliases,name))name=aliases[name];
    const base=byName.get(name);
    if(base||!survey)return base;
    const k=compact(name);
    const star=hygByRow.get(survey.legacy[k]);
    if(star)return star;
    const link=survey.planets.get(k);
    if(link){
        const [tag,i]=link;
        const parent=tag[0]==='#'?hygByRow.get(Number(tag.slice(1))):survey.find(tag)[0];
        if(parent)return satellites(parent.p?parent:fromRow(parent))[i];
    }
    const hit=survey.find(k)[0];
    if(hit)return fromRow(hit);
}
export function moonList(name){
    const hosts=name?[lookup(name)]:planets;
    const lines=[];
    for(const host of hosts){
        if(!host)continue;
        const names=moons.filter(o=>o.parentIndex===host.index).map(o=>'@'+o.name);
        if(names.length)lines.push('@'+host.name+' ('+names.length+') · '+names.join(' · '));
    }
    return lines.join('\n')||'Inga månar för detta objekt i urvalet. Prova @månar.';
}
export function catalogue(query){
    if(query==='månar')return moonList();
    if(!survey)return 'Rymdkatalogen kunde inte öppnas.';
    const count=survey.n.toLocaleString('sv-SE');
    if(query==='kalender')return 'ESA/Hubble & Webb 2027 · '+calendar.map((name,i)=>
        (i===0?'Omslag':i===13?'Baksida':i)+' @'+name).join(' · ');
    if(!query)return count+' katalogposter + 514 469 LGGS-källor · modell med 10²⁴ stjärnor · @modellstjärna 1 · @modell · '+survey.planets.size+' exoplaneter · @sök ngc · @post Carina · @sikta m57 · @avstånd\n'+
        '@omloppsbana · @månar · @tid · @fysik · @nätet · @nära · @identifiera · @dit 1 · @filter · @splat · @pelarna · @pelartoppen\n'+
        'Flyg mot ljuset med W eller ↑ · modellområden · @3c 279 / värd · @abell2744 / g45 · @cartwheel / s10\n'+
        '@Taffy · @Pennans front · @Mystic Mountain · @Klipporna · @Kattögat · @ESO 480-G11 · @SN 2023ono · @m16 · @m57 · @orion\n'+
        '@virgo · @NGC4522 · @NGC4402 · @orion a · @omc-2\n'+
        '@fiskhuvudet · @IC1795 · @NGC896 · @plejaderna · @merope\n'+
        '@kalender · @roman · @irs3 · @sgr · @ir · @uv · @halfa · @gamma · @jämför · @synligt\n'+
        '@carina · @carinas hjärta · @m77 centrum · @södra ringens halo · @lejonets halo\n'+
        '@katthuvudet · @skattkistan · @lion · @m77 · @frb · @beta pictoris d\n'+
        '@cartwheel · @pelarna · @southernring · @rosetten · @pismis24 · @mice · @galaxparet\n'+
        '@TRAPPIST-1 e · @ngc1999 · @ic63 · @n44 · @twinjet · @ic486 · @webb · @hästhuvudet · @ringnebulosan · @casa · @plejaderna · @m13\n'+
        '@pulsar · @magnetar · @nova · @supernova · @hypernova · @kilonova · @gammablixt\n'+
        '@m51 · @m87 galax · @galaxhop · @coma · @3c 279 · @cygnus x-1';
    const target=lookup(query);
    if(target)return describe(target);
    const hits=survey.find(query,10,false);
    return hits.length?hits.map(o=>'@'+o.name+' · '+labels[o.type]).join('\n'):
        'Ingen träff med känt avstånd. Prova @kosmos.';
}
export const calendar=['IC348','NGC5134','N44','OMC-2','NGC6543','NGC7722','NGC6723','Centaurus A','MACS J0553.4-3342','M82','Krabban','M88','Westerlund 2','Helix'];
const amount=x=>x.toLocaleString('sv-SE',{maximumSignificantDigits:5});
export const measure=x=>x>=.001*ly?amount(x/ly)+' ljusår':x>1e10?amount(x/au)+' AU':amount(x/1000)+' km';
export function describe(o){
    const info=o.info?' · '+o.info:'';
    const size=o.name===bulge.name?'bildvolym':o.index<0?['från vinkelmått','katalog','fotometri','illustrativ','2GM/c²'][o.method]:
        o.estimated?'fotometri':'cirka';
    const label=o===bulge?'Vintergatans centrum':labels[o.type]||'himlakropp';
    const event=(o.type>=17&&o.type<=21||o.type===25)?' · tidskomprimerat förlopp':'';
    return '@'+o.name+' · '+label+info+' · från solen ≈'+measure(length(add(o.p,solar.p,-1)))+
        ' · radie ('+size+') '+measure(o.radius)+event+(o.type===1?satellites(o).map(p=>' · @'+p.name).join(''):'');
}
// A command-time angular/metric search, never in the render loop.
// A projected association is a candidate, not an image cross-identification.
// The same YXZ rotation and 16:9 vertical half field as spaceView.
// Coordinates are normalized to the image, excluding letterboxing.
export function screenRay(view,x=0,y=0){
    const {frame,pitch=0,yaw=0}=view;
    const h=.55*x*16/9,v=.55*y;
    const f=cos(pitch)-v*sin(pitch);
    return unit(add(add(scale(frame[0],sin(yaw)*f+h*cos(yaw)),frame[1],sin(pitch)+v*cos(pitch)),
        frame[2],-cos(yaw)*f+h*sin(yaw)));
}
export function pickLight(view,x,y){
    if(!view?.space||view.space.band||!survey||!Number.isFinite(x+y)||Math.max(Math.abs(x),Math.abs(y))>1)return null;
    return neighbours(view,true,1,screenRay(view,x,y));
}
export function neighbours(view,angular,selection=0,pick=null,aperture=pick?.00012:.00122,automatic=false){
    if(!view?.space||!survey)return 'Öppna @rymd och vänta tills katalogen laddats.';
    // The survey maps are angular measurements from the Solar System.
    const space=angular&&view.space.band?{anchor:1,delta:[0,0,0]}:view.space;
    const eye=surveyEye(space);
    const ray=pick??screenRay(view);
    const fields=localFields(space),observer=length(eye);
    const layer=ramp((observer-5e8)/8.5e9)*ramp((fields.reduce((r,f)=>f.o.sector?r:Math.min(r,f.d),6)-3.8)/2.2);
    const [a,b,c]=[0,1,2].map(j=>ray[0]*equator[0][j]+ray[1]*equator[1][j]+ray[2]*equator[2][j]);
    const picks=[];
    function candidate(index,x,y,z,o,field=null,slot=0){
        const d2=x*x+y*y+z*z;
        if(!d2)return;
        let score=d2;
        if(angular){
            const forward=a*x+b*y+c*z;
            if(forward<=0)return;
            score=((b*z-c*y)**2+(c*x-a*z)**2+(a*y-b*x)**2)/d2;
            if(score>aperture)return;
            // Do not steal a click with a row too faint for the point
            // shader, e.g. a distant quasar behind a resolved star field.
            if(!field&&!o){
                const i=-index-1,k=i*7,code=survey.words[k+5],type=code&255;
                const d=Math.sqrt(d2),ratio=f[k+3]/(ly*d);
                if(type===1){
                    if(1.46e8*ratio*((code>>>16)/5772)**2/(1+.003*d)<.001)return;
                }else if(pick&&!(type===18&&d<1e6)){
                    const power=.18*layer+ratio*66+.24/(1+.007*d)+65*survey.hosts[i]/d;
                    if(power<.001)return;
                    // Inside a resolved galaxy a barely visible background
                    // tracer can be a pixel closer than a foreground star.
                    // Keep exact bearings and explicit clicks unchanged.
                    if(automatic&&fields.length)score*=Math.max(1,.03/power);
                }
            }else if(pick&&o&&o!==host&&o.type<6){
                if(d2>1e12)return;
                if(o.type>1&&Math.sqrt(d2)*ly>o.radius*(o.naif?1.5e5:o.host?1000:2e6))return;
                if(o.point!==undefined&&(observer>1e5*pc/ly||luminosity(o)*(pc/ly)**2/d2<1e-7))return;
            }
            // All the nearby sky fits in a fraction of a pixel at the
            // apex. The Milky Way is its first navigable scale.
            if(o?.name==='vintergatan'&&d2>1e16&&score<1e-9)score=0;
        }else if(space.anchor===index)return;
        if(picks.length===6&&score>=picks[5].score)return;
        picks.push({score,index,d:Math.sqrt(d2)*ly,o:o??field?.point(slot)});
        picks.sort((x,y)=>x.score-y.score);
        if(picks.length>6)picks.pop();
    }
    const f=survey.f;
    // At stellar radii subtracting the distant, rounded survey eye
    // would lose the entire local offset. Use the anchor's metre frame.
    const host=current(space).host??current(space);
    // Reject directions outside the sight before entering the mixed
    // catalogue / local-field code. The mouse can be moving continuously.
    const cone=1-aperture-1e-12;
    for(let i=0,k=0;i<survey.n;i++,k+=7){
        const x=f[k]-eye[0],y=f[k+1]-eye[1],z=f[k+2]-eye[2];
        if(angular){
            const along=a*x+b*y+c*z;
            if(along<=0||along*along<cone*(x*x+y*y+z*z))continue;
        }
        if(-i-1!==host.index)candidate(-i-1,x,y,z,null);
    }
    const local=host.index<0?[host]:[];
    const fixed=angular&&length(eye)>1.5e6?landmarks:bodies;
    for(const o of fixed.concat(local,satellites(host))){
        const v=relative(o,space);
        candidate(o.index,...[0,1,2].map(j=>(v[0]*equator[0][j]+v[1]*equator[1][j]+v[2]*equator[2][j])/ly),o);
    }
    for(const {o,field,centre,d} of fields){
        if(!angular&&!field.group&&d>1.5)continue;
        const p=field.pos,unit=o.radius/ly;
        for(let i=0,k=0;i<field.count;i++,k+=3){
            if(host.fieldIndex===o.index&&host.slot===i||field.galaxies[i]?.index===host.index)continue;
            const x=(p[k]+centre[0])*unit,y=(p[k+1]+centre[1])*unit,z=(p[k+2]+centre[2])*unit;
            if(angular){
                const along=x*ray[0]+y*ray[1]+z*ray[2];
                if(along<=0||along*along<cone*(x*x+y*y+z*z))continue;
            }
            candidate(null,
                x*equator[0][0]+y*equator[1][0]+z*equator[2][0],
                x*equator[0][1]+y*equator[1][1]+z*equator[2][1],
                x*equator[0][2]+y*equator[1][2]+z*equator[2][2],null,field,i);
        }
    }
    if(selection){
        const hit=picks[selection-1];
        return hit?(hit.o??observed(-hit.index-1)):null;
    }
    if(!picks.length)return 'Ingen katalogpost inom 2° från siktlinjen.';
    return (angular?'Närmast siktlinjen · möjliga träffar':'Närmaste objekt')+'\n'+picks.map((hit,i)=>{
        const o=hit.o??observed(-hit.index-1);
        const angle=angular?' · '+amount(hit.score<1e-17?0:Math.asin(Math.sqrt(hit.score))/rad)+'°':'';
        return (i+1)+' · @'+o.name+angle+' · '+measure(hit.d)+(o.lggs?' · modelldjup':o.root?' · modell':'');
    }).join('\n');
}
export function aim(space,name){
    const o=typeof name==='string'?lookup(name):name;
    if(!o)return null;
    const v=relative(o,space);
    if(!length(v))return null;
    space.course=o;space.band=0;
    if(o.address)space.model=true;
    delete space.field;
    return basis(scale(v,-1));
}

// Aim tolerance is measured in screen space. At 720p the outer survey
// accepts a point within 36 px, retaining it through another 10 px of drift.
// Keep the narrow cone around the Sun where a flyby is more common.
export const distantFlight=space=>length(relative(solar,space))>=3000*ly;
export const sightRadius=space=>distantFlight(space) ? .055 : .02;
function holdCosine(space){
    return distantFlight(space) ? .99755 : .99955;
}
export function guide(view){
    const space=view.space;
    if(!survey||!space||space.band||(!space.steering&&!distantFlight(space)))return;
    if(space.course){
        const aim=relative(space.course,space);
        if(dot(aim,view.frame[2])<-.99999999*length(aim)&&!view.yaw&&!view.pitch)return;
    }
    const forward=screenRay(view);
    if(space.steering||space.tracking)return neighbours(view,true,1,forward,sightRadius(space)**2,true)??undefined;
    const target=neighbours(view,true,1);
    if(!target)return;
    const offset=relative(target,space);
    if(dot(forward,offset)>.999995*length(offset))return target;
}

// Hold a moving sight over the same physical point through small mouse
// corrections. The larger release cone prevents oscillation between close
// pairs. A deliberate turn releases the guide immediately.
export function onBearing(view,target){
    const v=relative(target,view.space);
    return dot(screenRay(view),v)>holdCosine(view.space)*length(v);
}

// A manually steered approach into a group must not brake to zero at
// its mathematical centre. Follow a resolved member on the incoming ray.
// Only use the selected parent's own buffer, even in overlapping fields.
export function resolveApproach(space,target){
    if(!survey||target.type<6)return;
    // A distant transient can be the only visible point of its host.
    // Aiming again from inside the galaxy reaches the event or nucleus.
    const host=modelHost(target);
    if(!host&&![6,12,13,14,22].includes(target.type))return;
    const ray=relative(target,space),range=length(ray);
    if(!range||range>1.8*(host??target).radius||host&&range<.6*host.radius)return;
    const key=(host??target).index;
    const item=localFields(space).find(f=>f.o.index===key&&f.weight>0);
    if(!item)return;
    const {centre,field}=item,u=scale(ray,1/range),p=field.pos;
    let best=-1,slot=-1;
    for(let i=0,k=0;i<field.count;i++,k+=3){
        const x=centre[0]+p[k],y=centre[1]+p[k+1],z=centre[2]+p[k+2];
        const along=u[0]*x+u[1]*y+u[2]*z;
        if(along<=0)continue;
        const score=along*along/(x*x+y*y+z*z);
        if(score>best){best=score;slot=i;}
    }
    return slot>=0?field.point(slot):undefined;
}

const aliases={moon:'månen',ganymedes:'ganymede',kallisto:'callisto',fobos:'phobos',zeta:'zeta2','zeta reticuli':'zeta2',sagittarius:'sgr','sgr a*':'sgr','svart hål':'sgr',solen:'sol',måne:'månen',jord:'jorden',m31:'andromeda',svartahål:'sgr','3c273':'kvasar'};
export function relative(o,space){
    // Subtract origins first. A local centimetre must survive even at 3C 273.
    const here=current(space);
    // Never reconstruct a short separation by subtracting two rounded
    // cosmological positions. Keep the root and its local offsets apart.
    if((o.root||here.root)&&(o.root??o).index===(here.root??here).index){
        // Cancel common offsets before adding any smaller-scale terms.
        // Never subtract two absolute cosmological positions near a star.
        const a=o.path??(o.local?[o.local]:[]),b=here.path??(here.local?[here.local]:[]);
        let v=[0,0,0];
        for(let i=0;i<Math.max(a.length,b.length);i++)
            for(let j=0;j<3;j++)v[j]+=(a[i]?.[j]??0)-(b[i]?.[j]??0);
        return add(v,space.delta,-1);
    }
    if((o.host||here.host)&&(o.host??o).index===(here.host??here).index)
        return add(add(o.offset??[0,0,0],here.offset??[0,0,0],-1),space.delta,-1);
    return add(add(positionAt(o,space),positionAt(here,space),-1),space.delta,-1);
}
// Project the separation vector on the observed line of centres. Both
// members share a fixed basis as the observer flies around the pair.
const frames=new Map();
export function pairFrame(o){
    if(!survey)return;
    const pair=o.name==='NGC2207'||o.name==='IC2163'?['NGC2207','IC2163',Math.atan2(.286*792,.246*960)]:
        o.name==='NGC4676A'||o.name==='NGC4676B'?['NGC4676A','NGC4676B',Math.atan2(.012*530,.19*1134)]:null;
    if(!pair)return;
    if(!frames.has(pair[0])){
        const a=lookup(pair[0]),b=lookup(pair[1]);
        if(!a||!b)return;
        const x=unit(add(a.p,b.p,-1)),y=unit(cross(scale(a.p,-1),x)),t=pair[2];
        frames.set(pair[0],[add(scale(x,cos(t)),y,sin(t)),add(scale(y,cos(t)),x,-sin(t)),cross(x,y)]);
    }
    return frames.get(pair[0]);
}
// North angle, positive to the right in the released frame. Zero is
// the north-up convention for fields without an orientation solution.
const northAngles=new Map([
    ['Taffy',90],['UGC12914',90],['UGC12915',90],['NGC2736',-5],['Pennans front',-5],['Cosmic Cliffs',103],
    ['ESO 480-G11',151.85693],['Mystic Mountain',-165.5],['NGC4522',-56.7],['OMC-2',77.4],['Fish Head',3.94849],['Mel022',90.76],['IRS 3 Field',14.9],['romanfältet',120.81694],['ESO 350-40',-28],['M77 centrum',-26.5],['Carinas hjärta',51.9],
    ['Treasure Chest',-18.2],["Cat's Head",-.5],['Pillars of Creation',-35],
    ['Södra ringens halo',112],['NGC3132',112],['Lejonets halo',-167.5],
    ['NGC2392',-167.5],['M2-9',-92.9],['NGC1999',24.8]
]);
export function observationFrame(o){
    const paired=pairFrame(o);
    if(paired)return paired;
    const back=unit(add(solar.p,o.p,-1));
    const west=unit(cross(world([0,0,1]),back)),north=cross(back,west);
    const t=(northAngles.get(o.name)??0)*rad;
    return [add(scale(west,cos(t)),north,sin(t)),add(scale(north,cos(t)),west,-sin(t)),back];
}
export function approach(name){
    if(name==='omloppsbana'||name==='låg omloppsbana'){
        // Start on the day side, looking along a tangent in low Earth orbit.
        const up=unit(add(solar.p,earthBody.p,-1)),east=basis(up)[0];
        return {space:{anchor:earthBody.index,band:0,delta:scale(up,earthBody.radius+400000)},
            frame:[east,up,cross(east,up)],pitch:-.44,lift:transfer};
    }
    if(name==='pelartoppen'){
        const v=approach('pelarna');
        if(!v)return null;
        const r=current(v.space).radius;
        v.space.delta=add(add(scale(v.frame[2],.48*r),v.frame[0],-.29*r),v.frame[1],.695*r);
        return v;
    }
    const bearing=/^nätet (\d{1,3}(?:\.\d+)?) ([+-]?\d{1,2}(?:\.\d+)?)$/.exec(name);
    if(bearing||['nätet','cosmicweb','kosmiska nätet','cosmic web'].includes(name)){
        if(bearing&&(Number(bearing[1])>=360||Math.abs(Number(bearing[2]))>90))return null;
        const direction=bearing?polar(Number(bearing[1]),Number(bearing[2]),1):[0,0,1];
        const frame=basis(world(direction));
        // A map observer outside the data, with the entire survey inside
        // the frustum from every bearing. All positions remain unchanged.
        return {space:{anchor:1,band:0,delta:scale(frame[2],mapRange)},frame,pitch:0,lift:transfer};
    }
    if(Object.hasOwn(aliases,name))name=aliases[name];
    if(fields.has(name))return starField(name);
    const band=bands.indexOf(name)+1;
    const edge=name==='horisont'||name==='universum';
    const o=band||edge?bodies[0]:lookup(name);
    if(!o||name==='hem')return null;
    const anchor=o.index;
    const back=o.name==='Taffy'?1.91:o===bulge?1.49:o.name==='Fish Head'?1.78:o.name==='Mel022'?1.23:[8,9,24].includes(o.type)?19:[15,16].includes(o.type)?8:o.type===4?4.6:o.type>=6?2.45:3.05;
    const pair=o.type>=6&&![8,9,24].includes(o.type)&&o.name!=='vintergatan'?observationFrame(o):null;
    let direction=pair?.[2]??[0,0,1];
    if(o.type>=2&&o.type<=5){
        const sun=unit(add(starFor(o).p,o.p,-1));
        direction=unit(add(sun,basis(sun)[0],.72));
    }
    const delta=scale(direction,edge?(name==='horisont'?horizon:32e9*ly):band?transfer*2:back*o.radius);
    const space={anchor,delta,band};
    if(anchor<0)space.deep=o;
    if(o.name==='NGC2736'){
        const front=lookup('Pennans front');
        if(front){
            space.delta=add(scale(pair[2],3.7*o.radius),add(front.p,o.p,-1));
            return {space,frame:pair,pitch:0,lift:transfer};
        }
    }
    return {space,frame:pair??basis(direction),pitch:0,lift:transfer};
}
export function location(space){
    const r=length(relative(bodies[0],space));
    if(space.band)return 'Solens himmel · '+['','WMAP · temperatur i mikrovågor','IRAS · 100 µm · svart visar luckor','GALEX · nära UV · svart visar luckor',
        'WHAM · Hα · joniserat väte','Fermi LAT · gamma · flödesviktade källor',
        'IR orange · UV blå · Hα röd · gamma grön'][space.band];
    if(fields.has(space.field))return 'Från jordens omloppsbana · '+space.field+' · flyg till @'+fields.get(space.field);
    const o=current(space),d=length(space.delta);
    if(space.skimming)return '@'+o.name+' · '+(o.type===1?'fotosfär':o.type===3||o.type===4?'molntoppar':'yta')+
        ' · höjd ≈ '+measure(d-surfaceRadius(o,space.delta,space))+' · S eller mellanslag för att lyfta';
    const fmt=v=>v>=.01*ly?(v/ly).toLocaleString('sv-SE',{maximumSignificantDigits:5})+' ljusår':
        v>1e10?(v/au).toFixed(4)+' AU':Math.round(v/1000).toLocaleString('sv-SE')+' km';
    const hint=o.name==='nara'?'E landa i Lyshamn · ':o.name==='zeta2'||o.name==='zeta1'?'Zeta Reticuli · @nara för de grås hemvärld · ':'';
    const courseTarget=space.guide??space.course;
    const course=courseTarget?'Mot @'+courseTarget.name+' · '+measure(length(relative(courseTarget,space)))+' · ':'';
    if(r>5e8*ly)return course+'Kosmiska nätet · modellerad gas och katalogens täckning · '+fmt(r)+' från hemvärlden'+(space.deep?' · '+describe(o):'');
    if(o.name===bulge.name||space.deep||o.info)return course+describe(o)+' · till centrum '+measure(d);
    return course+hint+'Från hemvärlden '+fmt(r)+(space.anchor?' · till centrum av @'+o.name+' '+fmt(d):'')+
        (o.estimated?' · uppskattad stjärnradie':'');
}
// A day is 60 scene ticks at the accelerated playback setting. Keep
// signed ticks as integers so a forward/backward pair restores the orbit.
export function setOrbitTick(space,tick){
    if(!Number.isSafeInteger(tick)||tick< -73048*60||tick>18262*60)return false;
    space.days=tick/60;
    return true;
}
export function timeLabel(space){
    return 'Planetbanor · J2000 '+((space.days??0)>=0?'+':'')+(space.days??0).toFixed(2)+' dygn';
}

// Use the measured Solar System GMs. For generated stars only, estimate
// the field using a main-sequence mass-luminosity approximation.
// The redshift diagnostic is a separate, single-source static approximation.
export function localPhysics(space){
    const gravity=[0,0,0],target=current(space);
    let dominant=null,compactness=0;
    for(const o of [solar,...planets,...moons]){
        if(!gm[o.name])continue;
        const v=relative(o,space),r=length(v);
        if(r<o.radius)continue;
        const mu=gm[o.name],factor=mu/(r*r*r);
        for(let i=0;i<3;i++)gravity[i]+=factor*v[i];
        const strength=2*mu/(r*lightSpeed**2);
        if(strength>compactness){compactness=strength;dominant=o;}
    }
    const distance=length(relative(solar,space));
    if([8,9,24].includes(target.type)){
        const ratio=target.radius/length(space.delta);
        if(ratio>compactness){dominant=target;compactness=ratio;}
    }
    const star=starFor(target),ray=relative(star,space),range=length(ray);
    const power=luminosity(star)*3.828e26;
    // Energy equivalent if all the luminosity were due to H -> He.
    // No claim about the actual fuel, stellar age or neutrino losses.
    const hydrogen=power/(.007*lightSpeed**2);
    let modelGravity=null;
    if(star.address&&range>=star.radius){
        const mu=sunGM*luminosity(star)**(1/3.5);
        modelGravity=mu/range**2;
        for(let i=0;i<3;i++)gravity[i]+=modelGravity*ray[i]/range;
        const strength=2*mu/(range*lightSpeed**2);
        if(strength>compactness){compactness=strength;dominant=star;}
    }
    return {gravity,dominant,distance,star,range,power,hydrogen,modelGravity,flux:starlight(star,range),
        clock:compactness<1?Math.sqrt(1-compactness):null,
        lag:compactness<1?compactness/(1+Math.sqrt(1-compactness)):null};
}
export function physicsLabel(space){
    const {gravity,dominant,distance,star,range,power,hydrogen,modelGravity,flux,clock,lag}=localPhysics(space);
    const out=[timeLabel(space)];
    if(range<pc)out.push('@'+star.name+' · '+(range/au).toPrecision(5)+' AU',
        'ljusgång ≈ '+(range/lightSpeed).toPrecision(5)+' s',
        'flöde ≈ '+flux.toPrecision(4)+' × sol vid 1 AU');
    if(range<pc)out.push('uppskattad effekt '+power.toPrecision(4)+' W',
        'motsvarar H → He med '+hydrogen.toPrecision(4)+' kg väte/s');
    if(modelGravity!==null)out.push('g enligt huvudseriemodell ≈ '+modelGravity.toPrecision(4)+' m/s²');
    if(distance<pc)out.push('solsystemets g ≈ '+length(gravity).toPrecision(4)+' m/s²');
    if(dominant&&(distance<pc||dominant.index===current(space).index))
        out.push('modell för stillastående klocka vid @'+dominant.name+' · '+(clock===null?'innanför horisonten':
            'förlust ≈ '+(lag*1e6).toPrecision(4)+' µs/s mot oändligheten'));
    if(out.length===1)out.push('Lokala massdata saknas här. Prova @jorden eller @sgr.');
    return out.join(' · ');
}
// Reorient in place. Keep the floating origin and the observer's range.
export function faceSun(space){
    return basis(scale(relative(starFor(current(space)),space),-1));
}
export function flightScale(space,lock=space.guide??space.course){
    // A selected course follows its own range through intervening
    // fields. Manual flight instead tracks the nearest solid surface.
    if(lock){
        const distance=length(relative(lock,space));
        if(lock.type>=1&&lock.type<=5)return Math.max(lock.radius*.085,(distance-lock.radius)*.28);
        return distance*.28;
    }
    // Limit a step by the nearest solid surface. Crossing a luminous volume
    // should not turn its bounding sphere into an invisible wall.
    let nearest=horizon;
    for(const o of landmarks){
        const d=length(relative(o,space));
        nearest=Math.min(nearest,o.type>=6?Math.max(d,o.radius):Math.max(1,d-o.radius));
    }
    // Ease into a close pass to keep a star in view. Far from its
    // photosphere the full distance-scaled cruise speed is available.
    const sun=starFor(current(space)),range=length(relative(sun,space)),distance=range/sun.radius;
    nearest=Math.min(nearest,Math.max(1,range-sun.radius));
    if(survey){
        const local=survey.query(surveyEye(space),nearest/ly);
        if(local.hit>=0){
            const o=observed(local.hit),r=length(relative(o,space));
            nearest=Math.min(nearest,o.type===1?Math.max(1,r-o.radius):Math.max(o.radius,r));
        }
    }
    const model=nearestModel(space,nearest);
    if(model){
        const d=length(relative(model,space));
        nearest=Math.min(nearest,model.type===1?Math.max(1,d-model.radius):Math.max(model.radius,d));
    }
    const a=space.deep;
    if(a)nearest=Math.min(nearest,a.type===1?Math.max(1,length(space.delta)-a.radius):Math.max(a.radius,length(space.delta)));
    for(const planet of satellites(sun))
        nearest=Math.min(nearest,Math.max(1,length(relative(planet,space))-planet.radius));
    const k=Math.max(0,Math.min(1,(distance-2)/12));
    const cruise=Math.max(.25,nearest*.28*(.24+.76*k*k*(3-2*k)));
    const o=current(space);
    if(o.type<1||o.type>5)return cruise;
    // At one metre of clearance the old speed scale took minutes
    // to clear a photosphere. Keep fine steering and a radial escape.
    const r=length(space.delta)/o.radius;
    const floor=o.radius*.085*(1-Math.max(0,Math.min(1,(r-2)/2)));
    return Math.max(cruise,floor);
}
export function fly(space,vector){
    if(space.field&&length(vector)>0)delete space.field;
    if(length(vector)){
        const target=space.guide??space.course;
        if(target){
            const aim=relative(target,space),r=length(aim);
            if(r&&dot(aim,vector)>(space.guide?holdCosine(space):.99999999)*r*length(vector)){
                const limit=target.type<6?surfaceRadius(target,aim,space)+1:
                    space.guide&&[8,9,24].includes(target.type)?6*target.radius:
                    space.guide&&[15,16].includes(target.type)?2*target.radius:0;
                vector=scale(aim,Math.min(length(vector),Math.max(0,r-limit))/r);
            }
            else delete space.guide;
        }
    }
    const anchor=current(space);
    // Use the entry side even for a long step through the centre. All
    // arithmetic stays relative to the body, also in remote galaxies.
    if(anchor.type>=1&&anchor.type<=5){
        const r=length(space.delta),limit=surfaceRadius(anchor,space.delta,space)+1;
        if(r<limit)space.delta=scale(unit(r?space.delta:length(vector)?vector:[0,0,1]),limit);
        const speed2=dot(vector,vector),inward=-dot(space.delta,vector);
        if(inward>0&&inward<speed2){
            const h2=dot(space.delta,space.delta)-limit*limit;
            const disc=inward*inward-speed2*h2;
            if(disc>=0)vector=scale(vector,Math.max(0,h2)/(inward+Math.sqrt(disc)));
        }
    }
    // Metre-sized steps can be smaller than one ULP of a sector offset.
    // Carry the low part of each sum until it can move the high part.
    const step=space.remainder?add(vector,space.remainder):vector;
    let delta=add(space.delta,step);
    const remainder=step.map((v,i)=>Math.abs(v)<=Math.abs(space.delta[i])?
        v-(delta[i]-space.delta[i]):space.delta[i]-(delta[i]-v));
    const initial=positionAt(anchor,space);
    let position=add(initial,delta);
    const clipped=length(position)>mapRange;
    if(clipped){
        position=scale(unit(position),mapRange);
        delta=add(position,initial,-1);
    }
    let next=anchor,best=.8*length(delta);
    for(const o of landmarks){
        const d=length(add(position,positionAt(o,space),-1));
        if(d<best){best=d;next=o;}
    }
    // Search only on movement, never per draw. Use squared metres and
    // flat storage so the catalogue adds no per-star allocations.
    if(length(position)<2000*pc||best>length(position)-2000*pc){
        let best2=best*best;
        for(let i=0;i<starXYZ.length;i+=3){
            const x=position[0]-starXYZ[i],y=position[1]-starXYZ[i+1],z=position[2]-starXYZ[i+2];
            const d2=x*x+y*y+z*z;
            if(d2<best2){next=sources[i/3];best2=d2;best=Math.sqrt(d2);}
        }
    }
    if(survey){
        const {hit}=survey.query(surveyEye({...space,delta}),best/ly);
        if(hit>=0&&-hit-1!==anchor.index){next=observed(hit);best=length(add(position,next.p,-1));}
        for(const planet of satellites(next)){
            const d=length(relative(planet,{...space,delta}));
            if(d<best&&planet.index!==anchor.index){next=planet;best=d;}
        }
    }
    const nearby=nearestModel({...space,delta},best);
    if(nearby&&nearby.index!==anchor.index)next=nearby;
    // A small moon may be closer to the eye than its planet's centre
    // while still far above us. Give the closest solid surface priority.
    if(anchor.index>=0&&length(position)<80*au){
        let clearance=Infinity;
        for(const o of landmarks){
            if(o.type>=6)continue;
            const off=add(position,positionAt(o,space),-1),r=length(off);
            if(r>4*o.radius)continue;
            const gap=r-surfaceRadius(o,off,space);
            if(gap<clearance){next=o;clearance=gap;}
        }
    }
    // Hand the last part of a guided flight to the exact target frame,
    // including unresolved pairs that share an apparent sky position.
    const locked=space.guide??space.course;
    if(locked&&locked.index!==anchor.index&&length(relative(locked,{...space,delta}))<locked.radius*(locked.type===1?5000:8))
        next=locked;
    if(next!==anchor){
        delta=scale(relative(next,{...space,delta}),-1);
        if(next.index<0)space.deep=next;
        else delete space.deep;
        space.anchor=next.index;
    }
    if(next.type<6){
        const normal=unit(length(delta)?delta:[0,0,1]);
        const floor=surfaceRadius(next,normal,space)+1;
        if(length(delta)<floor)delta=scale(normal,floor);
    }
    if(next===anchor&&!clipped&&remainder.some(x=>x))space.remainder=remainder;
    else delete space.remainder;
    space.delta=delta;
    return !space.band&&next===bodies[0]&&length(delta)<transfer;
}
