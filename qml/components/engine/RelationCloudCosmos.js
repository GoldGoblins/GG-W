import {epochOf,epochLabel} from './RelationCloudCosmology.js';
import {coastReading,sourceText,seaLevel} from './RelationCloudCoastalHistory.js';
import {mouthText} from './RelationCloudEstuary.js';
import {seaSurface,seaSource,atDepth,depthColumn,oceanPressure} from './RelationCloudOceanAtlas.js';
import {datedAir,historyLabel,localGauge,weatherHistory} from './RelationCloudHistory.js';
import {solarState,cometState,cometInfo,stellarVelocity,dateOf,lunarState,forecastOrbit} from './RelationCloudEphemeris.js';
import {stellarMass} from './RelationCloudStellarEvolution.js';
import {sunlight,solarSource,solarInterior} from './RelationCloudSolar.js';
import {solarLabel} from './RelationCloudFields.js';
import {surfaceEdit} from './RelationCloudSediment.js';
import {geologicalReport,substrate} from './RelationCloudGeology.js';
import {findWater,waterSite,basinOf,gaugeFor} from './RelationCloudWaterways.js';
import {hydraulicState,lakeReference,setWater,evolveWater,evolveAll,weatherChanged,precomputeWater,localRun,startWave,wavePatch} from './RelationCloudHydrosphere.js';
import {lakeTemperatureLabel} from './RelationCloudLakeTemperature.js';
import {surfacePrior} from './RelationCloudCatchment.js';
import {thermalLabel,zeroC,phaseDiagram,waterAt,background,radiantEquilibrium,radiantSample} from './RelationCloudThermodynamics.js';
import {terrain,envelope,surfaceLabel,elevation} from './RelationCloudSurface.js';
import {ocean,tide,cloudColumn,radiation,solarPower,irradiance,sunAtOneAU} from './RelationCloudMatter.js';
import {photosphere} from './RelationCloudPlasma.js';
import {climate,meteorTrack,dailyMean,solarMean} from './RelationCloudClimate.js';
import {findPlace} from './RelationCloudGeography.js';
import {belt} from './RelationCloudBelt.js';
import {satelliteData} from './RelationCloudMoons.js';
import {data as hyg} from './RelationCloudStarData.js';

import {modelAddress,modelFields,resolveModel,dr1Fields,dr1Object} from './RelationCloudModelStars.js';
import {hostGalaxy,stellarField,profiles} from './RelationCloudStellarFields.js';
import {forming,cloudCores,flowSpeed,sightline,neighbourhood,cloudAxes,orionEnvironment,omcAngle} from './RelationCloudNebula.js';
import {survey,surveyStatus,compact,labels} from './RelationCloudSurvey.js';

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
// The planet and Earth-centred lunar trajectories use DE440 throughout
// the lab clock. Keep JPL elements for other bodies and standalone estimates.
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
const earth=solarState("jorden",0).slice(0,3);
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
solar.axes=[[1,0,0],[0,1,0],[0,0,1]];solar.spin=25.38;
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
])body(name,solarState(name,0).slice(0,3),r,type,c).elements=elements;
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
for(const o of planets)o.periodDays=360*36525/rates[o.name][3];
const sunGM=1.3271244004127942e20;
export const lightSpeed=299792458;
const mapRange=68e9*ly,wholeRange=106e9*ly;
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
const paths=new Map(),dwarfOrbit=new Map();
export const dwarfs=[];
let lastDay;
const positions=[];
export function positionAt(o,space){
    const days=space.days;
    if(o.host&&days)return add(positionAt(o.host,space),planetOffset(o,space));
    if(o.motion&&days)return add(o.p,o.motion,days);
    if(days&&dwarfOrbit.has(o.index)){
        const orbit=dwarfOrbit.get(o.index);
        if(orbit.day!==days){orbit.day=days;orbit.point=orbit(days);}
        return orbit.point;
    }
    if(!days||o.index<0||o.index>moon.index&&!o.satellite||o.index===solar.index)return o.p;
    if(days!==lastDay){
        const T=days/36525;
        for(const p of planets){
            const xyz=solarState(p.name,days)?.slice(0,3)??orbit(...p.elements.map((x,j)=>x+rates[p.name][j]*T));
            positions[p.index]=world(add(xyz,origin,-1));
        }
        positions[0]=add(positions[earthBody.index],earthBody.p,-1);
        // Materially cheaper for the water clock. Evaluate a satellite
        // only if a requested position or tide actually uses it.
        lastDay=days;
    }
    if(o.satellite){
        const path=paths.get(o.index);
        if(path&&path.day!==days){
            const lunar=o===moon&&lunarState(days);
            positions[o.index]=add(positions[o.parentIndex],lunar?world(lunar.slice(0,3)):path.at(days));
            path.day=days;
        }
    }
    return positions[o.index]??o.p;
}

// Body coordinates run along long, polar and intermediate axes. Assume
// the long axis faces the planet when a spin solution is unavailable.
export function bodyFrame(o,space){
    const days=space.days??0;
    if(o===earthBody){
        // Greenwich mean sidereal angle, neglecting nutation and polar motion.
        const a=(280.46061837+360.98564736629*days)*rad;
        return [world([-cos(a),-sin(a),0]),world([0,0,1]),world([-sin(a),cos(a),0])];
    }
    if(!o.satellite){
        if(!o.spin||!days)return o.axes;
        const [x,y,z]=o.axes,a=days*2*Math.PI/o.spin;
        return [add(scale(x,cos(a)),z,-sin(a)),y,add(scale(z,cos(a)),x,sin(a))];
    }
    const radial=unit(add(positionAt(o,space),positionAt(bodies[o.parentIndex],space),-1));
    const normal=paths.get(o.index).normal;
    // The ephemeris radius need not lie in the mean orbital plane.
    // Keep the planet-facing axis; remove the normal's radial component
    // so using the transpose really is the inverse even for the Moon.
    const transverse=unit(cross(radial,normal));
    return [radial,cross(transverse,radial),transverse];
}
export function surfaceRadius(o,direction,space){
    if(!o.semiaxes||!length(direction))return o.radius;
    const frame=bodyFrame(o,space);
    return length(direction)/Math.hypot(...frame.map((axis,i)=>dot(axis,direction)/o.semiaxes[i]));
}
// The mathematical ellipsoid stays available for orbit calculations.
export function groundSite(space){
    const o=current(space),p=unit(space.delta),frame=bodyFrame(o,space);
    const [x,y,z]=frame?frame.map(a=>dot(p,a)):p;
    const u=.5+Math.atan2(z,-x)/(2*Math.PI),v=.5-Math.asin(Math.max(-1,Math.min(1,y)))/Math.PI;
    const gravity=gm[o.name]?gm[o.name]/o.radius**2:4*Math.PI*6.67430e-11*2800*o.radius/3;
    return {lon:(u-.5)*360,lat:90-180*v,material:substrate(o.name,u,v),gravity,measured:!!gm[o.name]};
}
export function geologyLabel(space,arg){
    const help='@geologi 67.84 20.22 · latitud och longitud, eller @geologi på en yta';
    if(arg){
        const coords=arg.trim().replaceAll(',','.').split(/\s+/).map(Number);
        const [lat,lon]=coords;
        return coords.length===2&&Math.abs(lat)<=90&&Math.abs(lon)<=180?geologicalReport(lon,lat):help;
    }
    if(!space?.skimming||envelope(current(space)))return help;
    const {lon,lat,material,gravity,measured}=groundSite(space);
    const description=current(space)===earthBody?geologicalReport(lon,lat):current(space).name+' · '+material.name+' · modell';
    return description+'\nTyngdacceleration ≈ '+gravity.toPrecision(4)+' m/s² · '+(measured?'GM och medelradie':'antagen medeldensitet');
}
export function groundRadius(o,direction,space,area){
    const length0=length(direction);
    const r=surfaceRadius(o,direction,space);
    if(!length0||o.type<2||o.type>5||envelope(o))return r;
    const v=scale(direction,1/length0),frame=bodyFrame(o,space);
    const q=frame?frame.map(axis=>dot(v,axis)):v;
    return r+terrain(o,space,area)(...q)+(space?.soil?.body===o.name?surfaceEdit(space.soil,...q):0);
}
export function ridingRadius(o,direction,space){
    const r=groundRadius(o,direction,space);
    return r+(space.clearance||0)+(envelope(o)?Math.max(2.4,r*(space.lowFlight?.0011:.003)):2.4);
}
// Irradiance in units of sunlight at 1 au. Use V-band absolute magnitude
// when available. Otherwise estimate bolometric luminosity from R and T.
export function luminosity(o){
    if(o.bolometric>0)return o.bolometric;
    if(Number.isFinite(o.magnitude))return 10**(.4*(4.83-o.magnitude));
    return (o.radius/solar.radius)**2*((o.value||5772)/5772)**4;
}
function stellarPower(o,space){
    if(o===solar&&space)return sunlight(space.days??0,space.physics?.projection).value*(4*Math.PI*au**2);
    return luminosity(o)*solarPower;
}
export function starlight(o,range,space=null){
    return irradiance(stellarPower(o,space),Math.max(range,o.radius))/sunAtOneAU;
}
function polar(ra,dec,distance){
    const a=ra*rad,b=dec*rad;
    return scale([cos(a)*cos(b),sin(a)*cos(b),sin(b)],distance*ly);
}
// Rounded ICRS bearings and representative distances. Distant redshifts
// are not a dynamical reconstruction of the expanding Universe.
export const schwarzschild=mSolar=>2*sunGM*mSolar/lightSpeed**2;
// Preserve catalogue V photometry for visible rendering. Surface heating
// needs total power. Ribas et al. 2017 and Bond et al. 2017.
Object.assign(stellar(3983,'proxima',.146*solar.radius,0xff8045),
    {bolometric:.00151,mass:.120,value:2980,ageYears:4.8e9});
Object.assign(stellar(1875,'sirius',1.7144*solar.radius,0xb1ceff),
    {bolometric:24.74,mass:2.063,value:9845,ageYears:242e6});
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
function colourTemperature(bv){
    const b=.92*Math.max(-.4,Math.min(2,bv));
    return 4600*(1/(b+1.7)+1/(b+.62));
}
function visualStar(i,m,bv){
    const temp=colourTemperature(bv);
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
// Mean rotations in Earth days. Longitude zero is modelled except on Earth.
for(const [name,period,ra,dec] of [
    ['merkurius',58.646,281.01,61.45],['venus',-243.025,272.76,67.16],
    ['mars',1.025957,317.68,52.89],['jupiter',.41354],['saturnus',.444],
    ['uranus',-.71833],['neptunus',.67125]
]){
    const p=planets.find(o=>o.name===name);
    p.axes??=referencePlane(ra,dec);p.spin=period;
}
const moonColours={io:0xe9bd58,europa:0xd9bf9f,ganymede:0x9e9181,callisto:0x837977,
    titan:0xe4aa51,enceladus:0xf2f9ff,phobos:0x977762,deimos:0xb09884,triton:0xc2bdb8};
for(const row of satelliteData){
    const [code,label,a,b,c,d,,,,,,period,,,,mu,r]=row;
    const number=code===0?6:Math.floor(code/(code>999?10000:100));
    const host=planets.find(o=>o.name===['jorden','mars','jupiter','saturnus','uranus','neptunus'][number-3]);
    const name=code===301?'månen':['atlas','janus','pandora'].includes(label)?'saturnus '+label:label;
    const path=lunarOrbit(row),mean=(r||Math.cbrt(a*b*c))*1000;
    const o=code===301?moon:body(name,origin,mean,2,moonColours[name]??0xafa79f);
    if(o!==moon)landmarks.push(o);
    o.p=add(host.p,o===moon?world(lunarState(0).slice(0,3)):path.at(0));o.naif=code||null;o.parentIndex=host.index;
    o.satellite=true;o.inclination=row[9];o.eccentricity=row[6];o.periodDays=period;
    if(a!==c||b!==c)o.semiaxes=[a*1000,c*1000,b*1000];
    const size=o.semiaxes?'halvaxlar '+[a,b,c].join(' × ')+' km':
        code===65304?'antagen radie':'sfärisk modell';
    const reference=code?'JPL '+code:'modellbana i B-ringen';
    const plane=row[12]===270&&row[13]===66.56072?'ekliptikan':'lokalt referensplan';
    o.info='Måne vid @'+host.name+' · '+reference+' · '+size+
        ' · a '+d+' km · e '+o.eccentricity+' · i '+o.inclination+'° ('+plane+') · '+period+
        ' dygn · '+(o===moon?'DE440':'beräknad fas');
    if(mu&&o!==moon){
        gm[name]=mu*1e9;
        gm[host.name]-=gm[name]; // system GM already contains the moons
    }
    paths.set(o.index,path);moons.push(o);
}
// JPL SBDB osculating ecliptic elements at JD 2461200.5. Propagate
// mean anomaly in a two-body model. Pluto uses JPL Table 1 at J2000.
for(const [name,radius,colour,a,e,i,node,w,M,n] of [
    ['ceres',469700,0x928982,2.765552595034094,.07969229514816586,10.58802780183462,80.24862682043221,73.29421453021587,274.4193463761342,.21430445064843],
    ['eris',1163000,0xdddbe4,67.93394687853566,.4382385347971672,43.9258279471791,36.00477044417249,150.7949235840312,211.774434275007,.001760247770619088],
    ['makemake',715000,0xbb7d62,45.57093317300052,.1588889953992523,29.02785603743067,79.2948338209406,297.0922733397207,169.9379962048232,.003203850120050116],
    ['haumea',797500,0xcacdd6,43.06029023650952,.1944430148898797,28.20847393040364,121.7860561329425,240.6905472508661,223.2104118812299,.003488097731816818],
    ['pluto',1188300,0xc39d89,39.48211675,.24882730,17.14001206,110.30393684,224.06891629-110.30393684,238.92903833-224.06891629,145.20780515/36525]
]){
    const epoch=name==='pluto'?0:9655.5;
    const at=days=>world(add((name==='pluto'&&solarState(name,days)?.slice(0,3))||
        orbit(a,e,i,node+w+M+(days-epoch)*n,node+w,node),origin,-1));
    const o=body(name,origin,radius,2,colour);
    o.p=at(0);o.periodDays=360/n;
    if(name==='haumea'){
        o.semiaxes=[1161000,513000,852000];
        o.axes=referencePlane(282.6,-10.25); // fixed orientation, spin phase unknown
    }
    o.info='Dvärgplanet · banelement från JPL · beräknad position och modellerad yta';
    dwarfOrbit.set(o.index,at);dwarfs.push(o);landmarks.push(o);
}
// Hubble circumstellar disk catalogue, J2000, JPL entry 78.
const hh30=body('hh30',polar(67.906125,18.20688889,140*pc/ly),1.25*solar.radius,1,0xffbb87);
hh30.young=true;hh30.value=4060;hh30.mass=.45;
hh30.info='HH 30 · 140 pc · skiva 420 AU · uppskattad stjärnradie och temperatur';
landmarks.push(hh30);
const byName=new Map([...originalNames,...bodies.map(o=>[o.name,o])]);
// Append to the address table only. All belt points share one draw call.
export const asteroids=[];
const minorNames=new Map();
for(const [spk,id,label,a,e,i,node,w,M,n,epoch,diameter] of belt){
    const at=days=>world(add(orbit(a,e,i,node+w+M+(days+2451545-epoch)*n,node+w,node),origin,-1));
    const o=body('asteroid '+id,origin,diameter*500,2,0xa5998f);
    o.p=at(0);o.periodDays=360/n;o.spk=spk;o.label=label;
    o.info='JPL SBDB · '+id+' '+label+' · '+diameter+' km · beräknad bana, modellerad form';
    dwarfOrbit.set(o.index,at);asteroids.push(o);
    minorNames.set(o.name,o);minorNames.set('asteroid '+label.toLowerCase(),o);
    if(['Vesta','Pallas','Hygiea'].includes(label))minorNames.set(label.toLowerCase(),o);
}
// Append comet nuclei after the former address range. Positions come
// from JPL Horizons and the sizes and colours are approximate.
export const comets=[];
for(const [id,name,r,other] of [
    ['1P','halley',5500,['halleys komet','komet','1p']],
    ['67P','67p',1650,['churyumov-gerasimenko','tjurjumov-gerasimenko']],
    ['C/1995 O1','hale-bopp',30000,['hale bopp','c/1995 o1']]
]){
    const at=days=>world(add(cometState(id,days).slice(0,3),origin,-1));
    const o=body(name,origin,r,2,0xa69b85);
    o.p=at(0);o.comet=id;
    const info=cometInfo(id);
    o.info='Komet · JPL Horizons · observationsbåge '+info.arc+' · interpolerad bana och antagen kärnradie';
    dwarfOrbit.set(o.index,at);comets.push(o);landmarks.push(o);
    for(const alias of [name,'komet '+name,...other])byName.set(alias,o);
}
const starXYZ=new Float64Array(sources.length*3),starRates=new Float64Array(sources.length*3);
for(const o of sources){
    starXYZ.set(o.p,3*o.point);
    if(o.row!==undefined){
        o.motion=scale(world(stellarVelocity(o.row)),86400);
        starRates.set(o.motion,3*o.point);
    }
}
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
export const bands=['cmb','ir','uv','halfa','gamma','jämför','linsning'];
export const atlas='@'+landmarks.slice(1).filter(o=>!o.satellite||o===moon).map(o=>o.name).join(' · @')+
    ' · @månar · @månar jupiter · @månar saturnus · @månar uranus · @månar neptunus'+
    ' · @kosmos · @sök · @sikta · @nätet hela · @nätdata · @början · @epok · @kurva universum · @historik · @vatten Vänern · @orions bälte · @alnilam · @karlavagnen · @stjärntecken'+
    ' · @jorden tokyo · @jorden 59.33 18.06 · @yta månen · @tycho · @vesta · @tid · @fysik · @solfläck · @solstorm · @plasma · @åska · @hav · @geologi · @gräv · @kasta · @komet · @skala 1 m · @bindningar · @universum · @horisont · @ir · @uv · @halfa · @gamma · @jämför · @cmb · @linsning · @synligt · @avstånd · R hem';

// Negative indices identify survey rows, planets and local model objects.
// Carry only the current row in
// the view so an asynchronous worker can draw it before its index is ready.
export const current=space=>space.deep??bodies[space.anchor];
export const surveyEye=space=>{
    const v=add(relative(solar,space),drift(space),-1);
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
    const radius=o.name==='kvasar'?47000:o.drHost??survey?.hosts[-o.index-1];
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
        if(!/^[gs][1-9]\d{0,5}$/.test(part)||(part[0]==='g'?o.type!==14:![6,12,13,22].includes(o.type)&&!forming(o)))return null;
        o=population(o).point(Number(part.slice(1))-1);
    }
    return o;
}
const ramp=x=>{x=Math.max(0,Math.min(1,x));return x*x*(3-2*x);};
export function localFields(space){
    if(space.band)return [];
    const list=[];
    // Resolve the outskirts gradually beyond the measured solar vicinity.
    const clusterReach=6+18*ramp((length(relative(solar,space))/ly-25)/250);
    function addField(o){
        if(![6,12,13,14,22].includes(o.type)&&!(space.model!==false&&forming(o)))return;
        const centre=scale(relative(o,space),1/o.radius);
        const d=length(centre);
        const stellarCluster=o.type===12||o.type===13;
        if(d>=(stellarCluster?clusterReach:6))return;
        if(o.type===7&&!cloudCores(o,profiles).some(c=>c.ratio>1))return;
        let weight=stellarCluster?ramp((clusterReach-d)/(.75*clusterReach)):ramp((6-d)/3.5);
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
    if(survey)survey.query(surveyEye(space),0,clusterReach,(i,ratio)=>{
        const kind=survey.words[i*7+5]&255;
        if(ratio<1/6&&kind!==12&&kind!==13)return;
        if(!survey.hosts[i]&&![6,7,12,13,14,22].includes(survey.words[i*7+5]&255))return;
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
    const eye=surveyEye(space);
    const tiles=dr1Fields(survey,eye,lock,focus,ly,world,sources);
    // Keep an approaching DR1 host visible at the exact same position
    // when the tile, renderer or local stellar buffer changes.
    for(const obj of [lock,focus]){
        const root=obj?.root??obj;
        if(!root?.dr1||root.type===1)continue;
        const galaxy=modelHost(root)??root;
        if(!list.some(f=>f.o.index===galaxy.index))addField(galaxy);
    }
    const rank=item=>lock&&(item.o.index===lock.fieldIndex||item.o.index===lock.index||item.o.root?.index===lock.index)?-2:
        item.o.index===focus.fieldIndex||item.o.index===focus.index?-1:item.d;
    const fields=list.filter(item=>item.o.type!==14).sort((a,b)=>rank(a)-rank(b)).slice(0,4);
    for(const item of fields)item.field=population(item.o);
    const mapped=groups.concat(fields.filter(f=>f.field.count));
    // Fade distant, simulated structure as the actual host's own sky
    // resolves. Keep a selected simulation branch on a continuous path.
    const blend=focus.address||space.course?.address||space.guide?.address?1:
        ramp((mapped.reduce((d,item)=>Math.min(d,item.d),6)-3)/3);
    // Galactic foreground stars remain visitable inside the Milky Way.
    if(!blend)return mapped.concat(tiles.filter(t=>!t.field.group));
    const models=modelFields(space,survey,observed,ly,eye,relative,focus,world,sources,observationFrame);
    for(const item of models)item.weight*=blend;
    for(const tile of tiles)if(tile.field.group)tile.weight*=blend;
    return mapped.concat(models,tiles);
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
        return {name,index,host,offset,period,quadrature:scale(add(scale(axis,cos(phase)),x,-sin(phase)),a*au),
            p:add(host.p,offset),radius:r*earthRadius,
            type:r>=3?3:2,colour:r>=3?0x9abace:0xc78766,method:1,angle:phase,
            info:'NASA Exoplanet Archive '+year+' · '+a+' AU'+(period?' · '+period+' dygn':'')+' · illustrerad fas och yta'};
    });
}
export function lookup(name){
    name=name.trim().toLowerCase();
    name=name.replace(/^s\/?(\d{4})[ _]*([jsun])[ _]*(\d+)$/,'s/$1 $2 $3');
    const address=modelAddress(name);
    // Let the workbench finish its pending catalogue read before choosing a
    // position. An unavailable survey can still serve simulated addresses.
    if(address)return !survey&&surveyStatus==='loading'?null:
        resolveModel(address,survey,observed,ly,world,sources,observationFrame);
    if(survey&&/^lggs j0[01]/.test(name)){
        const key=name.startsWith('lggs j00')?'andromeda':'triangeln';
        return population(byName.get(key)).find?.(name)??null;
    }
    if(name.includes(' / '))return modelLookup(name);
    const dr=/^dr1 ([1-9]\d{0,7})(?: \(trolig\))?$/.exec(name);
    if(dr)return dr1Object(Number(dr[1]),survey,observed,ly,world,sources);
    if(name.startsWith('post ')){
        const row=survey?.find(name.slice(5))[0];
        return row?fromRow(row):null;
    }
    const raw=compact(name);
    if(raw==='m31'||/^cf4(pgc)?2557$/.test(raw))return byName.get('andromeda');
    if(/^cf4(pgc)?5818$/.test(raw))return byName.get('triangeln');
    if(Object.hasOwn(shortcuts,raw))name=shortcuts[raw];
    if(Object.hasOwn(aliases,name))name=aliases[name];
    const base=byName.get(name)??minorNames.get(name);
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
    if(!survey)return 'Rymdkatalogen saknas. 512-byteprofilen genererar modellområden · @modellstjärna 1 · @modell';
    const count=survey.n.toLocaleString('sv-SE');
    if(query==='kalender')return 'ESA/Hubble & Webb 2027 · '+calendar.map((name,i)=>
        (i===0?'Omslag':i===13?'Baksida':i)+' @'+name).join(' · ');
    if(!query)return count+' katalogposter + 514 469 LGGS-källor · modell med 10²⁴ stjärnor · @modellstjärna 1 · @modell · '+survey.planets.size+' exoplaneter · @sök ngc · @post Carina · @sikta m57 · @avstånd\n'+
        (survey.dr1?'DESI DR1 · 20 415 123 observationer · @DR1 1–20415123 · @sök DR1 · @sikta DR1 3000000\n':'')+
        (survey.redshifts?'@sök DESI · @sök CF4 · @sök SDSS · @sök Euclid · trolig = en katalog eller läge inom mätcell · @sök följt av namnet visar mätningarna\n':'')+
        '@omloppsbana · @månar · @tid · @fysik · @nätet · @nära · @identifiera · @dit 1 · @filter · @gasdata · @splat · @pelarna · @pelartoppen\n'+
        'Rymdvy · @4k för hög detalj · @720p för lägre belastning\n'+
        'Flyg mot ljuset med W eller ↑ · modellområden · @3c 279 / värd · @abell2744 / g45 · @cartwheel / s10\n'+
        '@Taffy · @Pennans front · @Mystic Mountain · @Klipporna · @Kattögat · @ESO 480-G11 · @SN 2023ono · @m16 · @m57 · @orion\n'+
        '@virgo · @NGC4522 · @NGC4402 · @orion a · @omc-2 · @orionsida · @orionbak · @orionfilament · @stoftskiva\n'+
        '@fiskhuvudet · @IC1795 · @NGC896 · @plejaderna · @merope\n'+
        '@kalender · @roman · @irs3 · @sgr · @ir · @uv · @halfa · @gamma · @jämför · @synligt\n'+
        '@carina · @carinas hjärta · @m77 centrum · @södra ringens halo · @lejonets halo\n'+
        '@katthuvudet · @skattkistan · @lion · @m77 · @frb · @beta pictoris d\n'+
        '@cartwheel · @pelarna · @southernring · @rosetten · @pismis24 · @mice · @galaxparet\n'+
        '@TRAPPIST-1 e · @ngc1999 · @ic63 · @n44 · @twinjet · @ic486 · @webb · @hästhuvudet · @ringnebulosan · @casa · @plejaderna · @m13\n'+
        '@pulsar · @magnetar · @nova · @supernova · @hypernova · @kilonova · @gammablixt\n'+
        '@m51 · @m87 galax · @galaxhop · @coma · @3c 279 · @cygnus x-1 · @vitt hål (hypotes)';
    if(survey.dr1&&query.toLowerCase()==='dr1')return 'DESI DR1 · 20 415 123 observationer · '+survey.dr1.direct.length.toLocaleString('sv-SE')+
        ' med individuella katalognummer, resten inom uppmätta områden. DR1-numren är lokala i den här utgåvan.\n'+
        'Prova @DR1 3000000 · @DR1 20000000 · @sök DESI 39628096101421346 · @sök DESI 39627077367893298';
    const target=lookup(query);
    if(target)return describe(target);
    const hits=survey.find(query,10,false);
    return hits.length?hits.map(o=>{
        const extra=-o.index>survey.baseCount;
        const links=extra?o.names.split('|').slice(1).filter(alias=>!o.name.startsWith(alias)):[];
        return '@'+o.name+' · '+labels[o.type]+(links.length?' · @'+links.join(' · @'):'');
    }).join('\n'):
        'Ingen träff med känt avstånd. Prova @kosmos.';
}
export const calendar=['IC348','NGC5134','N44','OMC-2','NGC6543','NGC7722','NGC6723','Centaurus A','MACS J0553.4-3342','M82','Krabban','M88','Westerlund 2','Helix'];
const amount=x=>x.toLocaleString('sv-SE',{maximumSignificantDigits:5});
export const measure=x=>x>=.001*ly?amount(x/ly)+' ljusår':x>1e10?amount(x/au)+' AU':amount(x/1000)+' km';
export function describe(o){
    let info=o.info?' · '+o.info:'';
    if(o.xyz&&survey?.redshifts&&-o.index>survey.baseCount){
        const [x,y,z]=o.xyz;
        const ra=(Math.atan2(y,x)/rad+360)%360,dec=Math.atan2(z,Math.hypot(x,y))/rad;
        info+=' · RA '+ra.toFixed(5)+'° · Dec '+dec.toFixed(5)+'°';
    }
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
    const half=.55/(view.photo?.zoom??1),h=half*x*16/9,v=half*y;
    const f=cos(pitch)-v*sin(pitch);
    return unit(add(add(scale(frame[0],sin(yaw)*f+h*cos(yaw)),frame[1],sin(pitch)+v*cos(pitch)),
        frame[2],-cos(yaw)*f+h*sin(yaw)));
}
export function pickLight(view,x,y){
    if(!view?.space||view.space.band||!Number.isFinite(x+y)||Math.max(Math.abs(x),Math.abs(y))>1)return null;
    return neighbours(view,true,1,screenRay(view,x,y));
}
export function neighbours(view,angular,selection=0,pick=null,aperture=pick?.00012:.00122,automatic=false){
    if(!view?.space)return 'Öppna @rymd först.';
    // The survey maps are angular measurements from the Solar System.
    const space=angular&&view.space.band?{anchor:1,delta:[0,0,0]}:view.space;
    const eye=surveyEye(space);
    const ray=pick??screenRay(view);
    const fields=localFields(space),observer=length(eye);
    const layer=ramp((observer-5e8)/8.5e9)*ramp((fields.reduce((r,f)=>f.o.sector||f.o.drTile?r:Math.min(r,f.d),6)-3.8)/2.2);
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
                    if(automatic&&fields.length)score*=Math.max(1,.08/power);
                }
            }else if(pick&&o&&o!==host&&o.type<6){
                if(d2>1e12)return;
                if(o.type>1&&Math.sqrt(d2)*ly>o.radius*(o.satellite?1.5e5:o.host?1000:2e6))return;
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
    const f=survey?.f;
    // At stellar radii subtracting the distant, rounded survey eye
    // would lose the entire local offset. Use the anchor's metre frame.
    const host=current(space).host??current(space);
    // Reject directions outside the sight before entering the mixed
    // catalogue / local-field code. The mouse can be moving continuously.
    const cone=1-aperture-1e-12;
    for(let i=0,k=0;i<(survey?.n??0);i++,k+=7){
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
    if(!space||space.band||(!space.steering&&!distantFlight(space)))return;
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
    if(target.type<6)return;
    // A distant transient can be the only visible point of its host.
    // Aiming again from inside the galaxy reaches the event or nucleus.
    const host=modelHost(target);
    if(!host&&![6,12,13,14,22].includes(target.type)&&!forming(target))return;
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

const aliases={'hh 30':'hh30',moon:'månen',ganymedes:'ganymede',kallisto:'callisto',fobos:'phobos',zeta:'zeta2','zeta reticuli':'zeta2',sagittarius:'sgr','sgr a*':'sgr','svart hål':'sgr',solen:'sol',måne:'månen',jord:'jorden',m31:'andromeda',svartahål:'sgr','3c273':'kvasar'};
export function planetOffset(o,space){
    if(!o.period||!space.days||!o.quadrature)return o.offset??[0,0,0];
    const a=2*Math.PI*(space.days%o.period)/o.period;
    return add(scale(o.offset,cos(a)),o.quadrature,sin(a));
}
// Local linearisation of the Solar orbit along Galactic longitude 90°.
// Keep the offset separate from metre-scale solar coordinates.
const galacticMotion=world([.49410943,-.44482963,.74698224]);
const solarMember=o=>o.index===0||o.index===1||o.motion||o.host?.motion||o.elements||o.satellite||dwarfOrbit.has(o.index)?1:0;
export function drift(space){
    return scale(galacticMotion,(space.days??0)*86400*250000);
}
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
        return add(add(planetOffset(o,space),planetOffset(here,space),-1),space.delta,-1);
    const v=add(add(positionAt(o,space),positionAt(here,space),-1),space.delta,-1);
    const direction=solarMember(o)-solarMember(here);
    return space.days&&direction?add(v,drift(space),direction):v;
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
    ['ESO 480-G11',151.85693],['Mystic Mountain',-165.5],['NGC4522',-56.7],['OMC-2',omcAngle],['Fish Head',3.94849],['Mel022',90.76],['IRS 3 Field',14.9],['romanfältet',120.81694],['ESO 350-40',-28],['M77 centrum',-26.5],['Carinas hjärta',51.9],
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
export function geoFrame(o,space,longitude,latitude){
    const [x,y,z]=bodyFrame(o,space)??[[1,0,0],[0,1,0],[0,0,1]];
    const a=longitude*rad,b=latitude*rad,east=add(scale(x,sin(a)),z,cos(a));
    const up=add(scale(add(scale(x,-cos(a)),z,sin(a)),cos(b)),y,sin(b));
    return [east,up,cross(east,up)];
}
export function approach(name){
    const hydrology=/^(?:vatten|sjö|å|bäck|älv|flod|vattendrag)(?: +(.+))?$/.exec(name);
    if(hydrology){
        const body=findWater(name.startsWith('sjö ')?name:hydrology[1]??name);
        if(!body)return null;
        const {lon,lat}=body,site=waterSite(lon,lat,elevation('jorden',lon,lat));
        if(!site)return null;
        const named=site.source==='RiverATLAS'&&body.key===site.key;
        const space={anchor:earthBody.index,band:0,skimming:true,site:named?body.name:site.name,
            ...(named?{reachName:{key:site.key,name:body.name,snap:body.snap}}:{}),
            clearance:site.width?Math.max(4,Math.min(260,site.width*.7)):130};
        const frame=geoFrame(earthBody,space,lon,lat);
        space.delta=scale(frame[1],ridingRadius(earthBody,frame[1],space));
        return {space,frame,pitch:-.74,yaw:site.width?Math.atan2(site.east,site.north):0,lift:transfer};
    }
    if(name.startsWith('jorden ')&&name!=='jorden stockholm'){
        const place=findPlace(name.slice(7));
        if(!place)return null;
        const space={anchor:earthBody.index,band:0,skimming:true,site:place.name,clearance:530};
        const frame=geoFrame(earthBody,space,place.lon,place.lat);
        space.delta=scale(frame[1],ridingRadius(earthBody,frame[1],space));
        return {space,frame,pitch:-.59,lift:transfer};
    }
    if(name==='hh30'||name==='hh 30'){
        const frame=observationFrame(hh30);
        return {space:{anchor:hh30.index,band:0,delta:scale(frame[2],560*au)},frame,pitch:0,lift:transfer};
    }
    if(name==='meteor'){
        const space={anchor:earthBody.index,band:0,skimming:true,site:'Meteor',clearance:60};
        const frame=geoFrame(earthBody,space,174,-12);
        space.delta=scale(frame[1],ridingRadius(earthBody,frame[1],space));
        return {space,frame,pitch:.6,lift:transfer};
    }
    if(name==='solstorm'){
        // Look tangentially across the active region on the +X limb.
        return {space:{anchor:1,band:0,solarStorm:true,delta:[1.12*solar.radius,0,.84*solar.radius]},
            frame:[[1,0,0],[0,1,0],[0,0,1]],pitch:0,lift:transfer};
    }
    if(name==='solfläck'){
        return {space:{anchor:1,band:0,delta:[0,0,solar.radius*1.011]},
            frame:[[1,0,0],[0,1,0],[0,0,1]],pitch:0,lift:transfer};
    }
    if(name==='asteroidbältet')return approach('vesta');
    if(name==='stockholm'||name==='jorden stockholm'||name==='tycho'){
        const city=name!=='tycho',o=city?earthBody:moon;
        const space={anchor:o.index,band:0,skimming:true,site:city?'Stockholm':'Tycho'};
        const frame=geoFrame(o,space,city?18.0635:-11.32,city?59.3365:-43.37);
        space.delta=scale(frame[1],ridingRadius(o,frame[1],space)+(city?94:1400));
        space.clearance=city?94:1400;
        return {space,frame,pitch:city?-.87:-.39,lift:transfer};
    }
    if(name.startsWith('yta ')){
        const at=/^yta (.+) ([+-]?[0-9.]+) ([+-]?[0-9.]+)$/.exec(name);
        const o=lookup(at?at[1]:name.slice(4));
        if(!o||o.type<1||o.type>5)return null;
        const space={anchor:o.index,band:0,lowFlight:true,skimming:true};
        if(o.index<0)space.deep=o;
        if(at){
            const lat=+at[2],lon=+at[3];
            if(!(Math.abs(lat)<=90&&Math.abs(lon)<=180))return null;
            const frame=geoFrame(o,space,lon,lat);
            space.clearance=110;
            space.delta=scale(frame[1],ridingRadius(o,frame[1],space));
            return {space,frame,pitch:-.57,lift:transfer};
        }
        const sun=o.type===1?[0,0,1]:unit(o.offset?scale(o.offset,-1):add(starFor(o).p,o.p,-1));
        const right=basis(sun)[0],up=unit(add(sun,cross(right,sun),2.3));
        const back=cross(right,up);
        space.delta=scale(up,ridingRadius(o,up,space));
        return {space,frame:[right,up,back],pitch:-.19,lift:transfer};
    }
    if(name==='vitt hål'){
        // A reversible display experiment at Sgr A*, never an atlas record.
        const view=approach('sgr');
        view.space.whiteHole=true;
        return view;
    }
    if(name==='orionsida'||name==='orionbak'){
        const v=approach('omc-2');
        if(!v)return null;
        const [x,y,z]=v.frame;
        v.frame=name==='orionsida'?[z,y,scale(x,-1)]:[scale(x,-1),y,scale(z,-1)];
        v.space.delta=scale(v.frame[2],length(v.space.delta));
        return v;
    }
    if(name==='orionfilament'||name==='stoftskiva'){
        const disc=name==='stoftskiva';
        const o=lookup(disc?'omc-2 / s1':'omc-2');
        if(!o)return null;
        const [east,north,away]=cloudAxes.map(world);
        const frame=disc?observationFrame(o):[east,away,scale(north,-1)];
        const delta=disc?scale(frame[2],115*au):
            add(add(scale(away,420*pc),scale(frame[2],122*pc)),add(solar.p,o.p,-1));
        return {space:{anchor:o.index,deep:o,delta,band:0},frame,pitch:0,lift:transfer};
    }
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
    if(bearing||['nätet','nätet hela','cosmicweb','kosmiska nätet','cosmic web'].includes(name)){
        if(bearing&&(Number(bearing[1])>=360||Math.abs(Number(bearing[2]))>90))return null;
        const direction=bearing?polar(Number(bearing[1]),Number(bearing[2]),1):[0,0,1];
        const frame=basis(world(direction));
        // A map observer outside the data, with the entire survey inside
        // the frustum from every bearing. All positions remain unchanged.
        const whole=name==='nätet hela';
        return {space:{anchor:1,band:0,cosmicMap:true,whole,delta:scale(frame[2],whole?wholeRange:mapRange)},frame,pitch:0,lift:transfer};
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
export function gasData(space){
    const here=current(space),target=here.address?here:here.root??here;
    const xyz=target.xyz??equator[0].map((_,j)=>equator.reduce((s,row,i)=>s+row[j]*(target.p[i]-solar.p[i])/ly,0));
    if(!length(xyz))return 'Välj ett objekt utanför solen för att jämföra siktlinjer.';
    const b=sightline(xyz),fmt=x=>x==null?'lucka':x.toFixed(3);
    const lines=[target.name+' · från solen · relativa kartvärden per band',
        'IRAS 100 µm '+fmt(b.ir)+' · GALEX UV '+fmt(b.uv)+' · WHAM Hα '+fmt(b.ha),
        'Fermi γ '+fmt(b.gamma)+' · WMAP ΔT ≈ '+Math.round(b.cmb)+' µK · DESI DR1 i samma himmelscell '+b.traces+' (grupperade galaxer och kvasarer)',
        'Siktlinjen omfattar flera avstånd. Gasens djup och färg mellan mätpunkterna är modellerade.'];
    if(forming(target)){
        if(target.name==='OMC-2'){
            const {stars,knots,path}=orionEnvironment();
            lines.push('Orion A · '+(path.length-knots.length)+' Gaia-medelavstånd och '+knots.length+
                ' himmelspositioner i OMC-2/3 · djup mellan dem är modellvärden',
                'Gasens egengravitation, gastryck och '+stars.length+' atlasobjekt med uppskattad massa samt HOPS-370 · lokalt beräkningssteg',
                'Temperaturmodell · 15 K bakgrund och uppvärmning från HOPS-370 (314 solluminositeter)',
                'Cellstorlek 1 / 0,2 / 0,04 pc · @orionsida · @orionbak · @orionfilament');
        }
        const cores=cloudCores(target,profiles),stars=population(target).count;
        lines.push((profiles.has(target.name)?'Bildstödd modell':'Modell från liknande siktlinjer')+' · '+
            cores.filter(c=>c.ratio>1).length+' av '+cores.length+' kärnor över Jeansmassan · '+stars+' unga modellstjärnor');
        if(cores.length){
            const kyr=cores.map(c=>Math.round(c.years/1000));
            lines.push('Beräknad hastighetsspridning i gaskärnorna ≈ '+Math.round(flowSpeed(target,profiles))+' m/s (virialmodell)');
            lines.push('Tid för fritt fall vid antagen täthet ≈ '+Math.min(...kyr)+'–'+Math.max(...kyr)+' tusen år');
        }
        const region=neighbourhood(xyz,target.radius/ly);
        lines.push('Närliggande atlasobjekt · '+region.stars+(region.stars===1?' stjärna':' stjärnor')+' · '+region.holes+' svarta hål');
    }
    return lines.join('\n');
}
export function location(space){
    if(space.timeline||epochOf(space))return epochLabel(space,true);
    if(space.captured)return 'Händelsehorisont · färden avslutad · S återställer vyn utanför';
    if(space.whiteHole&&current(space).name==='sgr')return 'Hypotetiskt vitt hål · omvänt gasflöde vid Sgr A* · @sgr återställer vyn';
    const r=length(relative(bodies[0],space));
    if(space.band)return 'Solens himmel · '+['','WMAP · temperatur i mikrovågor','IRAS · 100 µm · svart visar luckor','GALEX · nära UV · svart visar luckor',
        'WHAM · Hα · joniserat väte','Fermi LAT · gamma · flödesviktade källor',
        'IR orange · UV blå · Hα röd · gamma grön','Planck PR4 · CMB-linsning längs siktlinjen · orange positiv κ, blå negativ κ · svart mask'][space.band];
    if(fields.has(space.field))return 'Från jordens omloppsbana · '+space.field+' · flyg till @'+fields.get(space.field);
    const o=current(space),d=length(space.delta);
    if(space.site==='Meteor')return 'Modellmeteor · 21 kg · 21 km/s · luftmotstånd och massförlust · upprepad bana';
    if(space.solarStorm&&o===solar)return solarLabel();
    if(space.skimming)return '@'+o.name+(space.site?' · '+space.site:'')+' · '+surfaceLabel(o)+
        (o===earthBody?' · GeoNames · Natural Earth · © Overture Maps Foundation · © OpenStreetMap contributors (ODbL) · hushöjder delvis skattade · trafik modellerad'+
            (space.districtSketch?' · skiss utanför täckningen':''):'')+
        ' · höjd ≈ '+(d-groundRadius(o,space.delta,space)).toLocaleString('sv-SE',{maximumFractionDigits:1})+
        ' m · S eller mellanslag för att lyfta';
    const fmt=v=>v>=.01*ly?(v/ly).toLocaleString('sv-SE',{maximumSignificantDigits:5})+' ljusår':
        v>1e10?(v/au).toFixed(4)+' AU':Math.round(v/1000).toLocaleString('sv-SE')+' km';
    const hint=o.name==='nara'?'E landa i Lyshamn · ':o.name==='zeta2'||o.name==='zeta1'?'Zeta Reticuli · @nara för de grås hemvärld · ':'';
    const courseTarget=space.guide??space.course;
    const course=courseTarget?'Mot @'+courseTarget.name+' · '+measure(length(relative(courseTarget,space)))+' · ':'';
    if(r>5e8*ly)return course+'Kosmiska nätet · '+(['beräknad materia','katalogtäckning','osäkerhet','mörk materia · modell','mätstöd'][space.physics?.web??0])+' · '+fmt(r)+' från hemvärlden'+(space.deep?' · '+describe(o):'');
    if(o.name===bulge.name||space.deep||o.info)return course+describe(o)+' · till centrum '+measure(d);
    return course+hint+'Från hemvärlden '+fmt(r)+(space.anchor?' · till centrum av @'+o.name+' '+fmt(d):'')+
        (o.estimated?' · uppskattad stjärnradie':'');
}
// A day is 60 scene ticks at the accelerated playback setting. Keep
// signed ticks as integers so a forward/backward pair restores the orbit.
export function setOrbitTick(space,tick,view){
    if(!Number.isSafeInteger(tick)||tick< -73048*60||tick>18262*60)return false;
    return setTimeSeconds(space,tick*1440,view);
}
// A camera riding a rotating surface keeps its initial axes until the
// operator steers. Never compound tiny rotations into the next day's pose.
const poses=new WeakMap();
export function setTimeSeconds(space,seconds,view){
    if(!Number.isSafeInteger(seconds)||seconds< -73048*86400||seconds>18262*86400)return false;
    const o=current(space),axes=space.skimming&&bodyFrame(o,space);
    const site=axes&&o===earthBody?earthWater(space):null;
    let pose=poses.get(space);
    const same=(a,b)=>a===b||a&&b&&a.length===b.length&&a.every((x,j)=>x===b[j]);
    if(axes&&(!pose||pose.index!==o.index||!same(pose.last,space.delta)||!same(pose.frame,view?.frame.flat()))){
        pose={index:o.index,days:space.days??0,up:space.delta.slice(),axes,initial:view?.frame.map(a=>a.slice())};
        poses.set(space,pose);
    }else if(!axes)poses.delete(space);
    space.days=seconds/86400;
    if(space.physics?.storms){
        if(o===earthBody){
            const cell=site??groundSite(space);
            space.storm=weatherCell(space,seconds,cell);
        }else delete space.storm;
    }
    if(space.physics?.water?.length)evolveAll(space,climateAt(space));
    if(axes){
        const next=bodyFrame(o,space),home=space.days===pose.days;
        const turn=v=>unit(pose.axes.reduce((a,axis,i)=>add(a,next[i],dot(axis,v)),[0,0,0]));
        if(view)view.frame=pose.initial.map(v=>home?v.slice():turn(v));
        const up=home?unit(pose.up):turn(pose.up);
        const radius=ridingRadius(o,up,space);
        space.delta=home&&Math.abs(length(pose.up)-radius)<1e-7?pose.up.slice():scale(up,radius);
        pose.last=space.delta.slice();pose.frame=view?.frame.flat();
    }
    return true;
}
export function timeLabel(space){
    const d=space.days??0;
    const precise=Number.isInteger(d*60)?'':' · '+Math.round(d*86400)+' s';
    const q=space.physics?.projection;
    const mode=q?(d<q.from||d>q.dates.at(-1)?' · utanför prognosen':' · lokal prognos'):'';
    return dateOf(d)+' · J2000 '+(d>=0?'+':'')+d.toFixed(2)+' dygn'+precise+mode;
}
// Circular Kepler flow. Evaluate the signed epoch directly, so rewinding
// also recovers the inner dust rings after a large forward time jump.
export function dustOrbit(star,days,radiusAU=1){
    const mu=sunGM*starProperties(star).mass;
    return days*86400*Math.sqrt(mu/(radiusAU*au)**3);
}

// Prefer measured masses. A binary-calibrated relation estimates the
// remaining stellar fields, with a fallback outside catalogue support.
// The redshift diagnostic is a separate, single-source static approximation.
export function localPhysics(space){
    const gravity=[0,0,0],target=current(space);
    let dominant=null,compactness=0;
    for(const o of [solar,...planets,...moons]){
        if(!gm[o.name])continue;
        const v=relative(o,space),r=length(v);
        if(r<o.radius){
            if(o===solar&&r>0){
                const layer=solarInterior(r/o.radius);
                for(let i=0;i<3;i++)gravity[i]+=layer.g*v[i]/r;
            }
            continue;
        }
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
    const power=stellarPower(star,space);
    // Energy equivalent if all the luminosity were due to H -> He.
    // No claim about the actual fuel, stellar age or neutrino losses.
    const hydrogen=power/(.007*lightSpeed**2);
    let modelGravity=null;
    if(star!==solar&&star.type===1&&range>=star.radius){
        const mu=sunGM*starProperties(star).mass;
        modelGravity=mu/range**2;
        for(let i=0;i<3;i++)gravity[i]+=modelGravity*ray[i]/range;
        const strength=2*mu/(range*lightSpeed**2);
        if(strength>compactness){compactness=strength;dominant=star;}
    }
    return {gravity,dominant,distance,star,range,power,hydrogen,modelGravity,flux:starlight(star,range,space),
        clock:compactness<1?Math.sqrt(1-compactness):null,
        lag:compactness<1?compactness/(1+Math.sqrt(1-compactness)):null};
}
// The tide is the degree-two part of the disturbing potential at
// Earth's centre, divided by surface gravity. No harbour corrections.
export function earthWater(space){
    if(!space?.skimming||current(space)!==earthBody)return null;
    const {lon,lat}=groundSite(space);
    const site=waterSite(lon,lat,elevation('jorden',lon,lat));
    if(site&&space.reachName?.key===site.key){
        site.name=space.reachName.name;
        site.snap=space.reachName.snap;
    }
    if(site?.kind==='ocean'){
        const t=space.days??0;
        const projection=space.physics?.projection;
        site.normal=seaSurface(lon,lat,t,weatherHistory(t,lon,lat,projection).skin,projection);
        if(site.normal?.S!=null)site.salinity=site.normal.S;
        else if(site.regional)site.salinity=lon<13?25:lat>63?3:6;
        site.levelSource=coastReading(lon,lat,t,6,false,projection);
    }else if(site?.hylak)site.thermal=lakeReference(site,space.days??0,space.physics?.projection);
    return site;
}
function earthWeather(space,up,level=0,duration=0){
    const [x,pole,z]=bodyFrame(earthBody,space),lat=dot(up,pole);
    const lon=Math.round(Math.atan2(dot(up,z),-dot(up,x))/rad*1e10)/1e10;
    const earth=positionAt(earthBody,space);
    const sun=add(positionAt(solar,space),earth,-1),dir=unit(sun);
    const base=climate('jorden',lat,dot(dir,pole),starlight(solar,length(sun),space),level,dot(up,dir));
    const air=datedAir(base,space.days??0,lon,Math.asin(Math.max(-1,Math.min(1,lat)))/rad,level,1,space.physics?.projection,duration,space.physics?.observations,space.weather);
    // The reanalysis already includes the seasonal cycle and an observed
    // air temperature. Modulate only the day's shortwave forcing by TSI.
    air.solar=sunlight(space.days??0,space.physics?.projection);
    air.daily*=air.solar.value/sunAtOneAU;
    if(space.storm){
        const c=space.storm;
        air.wind+=.26*c.wind;
        air.rain=c.water>0?Math.min(35,Math.abs(c.wind)*.4):0;
        air.humidity=c.rh*.01;
        air.temperature=c.T;
        air.H=287.05*air.temperature/9.81;
        air.pressure=100*c.low*Math.exp(-Math.max(0,level)/air.H);
        air.density=air.pressure/(287.05*air.temperature);
        air.cloudFraction=c.water>0?1:0;
    }
    // The global shortwave analysis is a mean over day and night. Restore
    // the local solar hour before transferring energy to a water column.
    const decl=dot(dir,pole);
    const start=Math.atan2(-dot(dir,cross(pole,up)),dot(dir,up)-lat*decl);
    const lit=solarMean(lat,decl,start,duration),mean=dailyMean(lat,decl);
    const reference=air.history.referenceCover??air.cloudFraction;
    const change=(1-.63*air.cloudFraction)/(1-.63*reference);
    air.shortwave=mean>1e-10?lit*Math.max(0,Math.min(base.daily,air.daily*change))/mean:0;
    const tideOf=o=>{
        const ray=add(positionAt(o,space),earth,-1);
        return tide(gm[o.name],earthRadius,length(ray),dot(up,unit(ray)));
    };
    const lunar=tideOf(moon),sunTide=tideOf(solar);
    return {air,lat,lunar,sunTide,tide:lunar+sunTide};
}
function weatherCell(space,t,site){
    const events=space.physics?.storms;
    if(!events)return space.storm;
    const event=events.findLast(e=>e.t<=t);
    if(!event?.cell)return null;
    const lon=(site.lon-event.lon+540)%360-180;
    // A prescribed column perturbs only its local footprint or the
    // catchment whose lumped forcing was explicitly edited.
    const km=111.195*Math.hypot(site.lat-event.lat,lon*Math.cos(site.lat*rad));
    return km<=15||event.basin!=null&&site.kind&&event.basin===basinOf(site)?event.cell:null;
}
// The map reads the same analysis, forecast and local intervention as a
// visit. Use native K, m/s and the equivalent daily precipitation rate.
export function weatherPoint(space,lon,lat){
    const w=weatherHistory(space?.days??0,lon,lat,space?.physics?.projection,0,space?.physics?.observations,space?.weather);
    if(!space?.storm&&!space?.physics?.storms?.length)return w;
    const c=weatherCell(space,Math.round((space.days??0)*86400),waterSite(lon,lat)??{lon,lat});
    if(!c)return w;
    return {...w,air:c.T,pressure:c.low*100,east:w.east+.26*c.wind,humidity:c.rh*.01,
        cover:c.water>0?1:0,rain:c.water>0?24*Math.min(35,Math.abs(c.wind)*.4):0,storm:true};
}
export function setObservations(space,window){
    const physics=space.physics??={},old=physics.observations;
    if(window)physics.observations=window;else delete physics.observations;
    if(!physics.water?.length||!old&&!window)return;
    const hour=Math.min(old?.times[0]??Infinity,window?.times[0]??Infinity);
    weatherChanged(space,Math.floor((hour-Date.UTC(2000,0,1,12)/3600000)*3600));
    evolveAll(space,climateAt(space));
}
export function setEarthStorm(space,cell){
    const physics=space.physics??={},site=earthWater(space);
    const t=Math.round((space.days??0)*86400),{lon,lat}=site??groundSite(space);
    const next=(physics.storms??[]).filter(e=>e.t<t);
    next.push({t,lon,lat,basin:site?basinOf(site):null,cell});
    physics.storms=next;
    space.storm=cell;
    weatherChanged(space,t);
    const forcing=climateAt(space);
    if(cell&&site&&!localRun(space,site))setWater(space,site,forcing,{});
    evolveAll(space,forcing);
}
function climateAt(space){
    const forcing=(site,t,projection=space.physics?.projection,duration=0,weather=null)=>{
        const at={days:t/86400,weather,storm:weatherCell(space,t,site),physics:{projection,observations:space.physics?.observations}};
        return earthWeather(at,geoFrame(earthBody,at,site.lon,site.lat)[1],site.level,duration);
    };
    forcing.events=space.physics?.storms;
    return forcing;
}
export function advanceHistory(space,seconds,budget=10){
    return precomputeWater(space,seconds,climateAt(space),performance.now()+budget);
}
export function earthSea(space){
    const site=earthWater(space),up=unit(space.delta);
    const {air,lat,lunar,sunTide,tide:equilibrium}=earthWeather(space,up,site?.level??0);
    const height=site?.kind==='ocean'?seaLevel(site.lon,site.lat,space.days??0,
        space.physics?.projection,equilibrium,site.levelSource):0;
    const run=localRun(space,site),active=run?.time===Math.round((space.days??0)*86400)?run.now:null;
    const box=active?.boxes.sea??(site?.hylak?active?.boxes.lake:null);
    const boundary=box?.skin;
    const vertical=site?.normal?depthColumn(site.lon,site.lat):null;
    const reference=site?.thermal?surfacePrior(site,air)-zeroC:site?.normal?.actual??air.skin??air.temperature-zeroC;
    const T=space.water?.[0]??Math.max(0,Math.min(35,boundary==null?reference:boundary/4181));
    const S=space.water?.[1]??(box?.v?Math.min(40,box.salt/box.v):site?.salinity??35);
    const flow=ocean({T,S,air,wind:air.wind,solar:air.daily,lat,humidity:air.humidity,
        depth:site?.depth,column:vertical?d=>atDepth(vertical,d):null,
        deltaT:.24*air.deltaT,deltaS:Math.min(.2,S*.01),bottomHeat:.09});
    const offshore=site?.kind==='ocean';
    const reach=hydraulicState(space,site,air,{...flow,height});
    const [west,east]=flow.atmosphere;
    const mixed={temperature:(west.temperature+east.temperature)*.5,pressure:air.pressure,H:air.H,
        vapour:(west.vapour+east.vapour)*.5};
    let evaporation=(west.freshwater+east.freshwater)*.5;
    if(reach){
        flow.liquid=reach.liquid;
        flow.velocity[0]=reach.east;flow.cross[0]=reach.north;
        const liquid=reach.material.liquid;
        evaporation*=liquid;
        if(!liquid){mixed.vapour*=.85;evaporation=0;}
        if(reach.rain)mixed.vapour+=Math.min(.007,reach.rain*.00045);
    }
    return {...flow,lunar,sunTide,height:offshore?height:0,air,offshore,reach,
        clouds:cloudColumn(reach?mixed:air,air.humidity),evaporation};
}
export function forecastRequest(space,variable){
    if(!space||current(space)!==earthBody||epochOf(space))return null;
    const site=earthWater(space),{lon,lat}=groundSite(space);
    const basin=site?gaugeFor(site,variable==='vattentemperatur'?'water':variable==='nivå'?'level':null):null;
    return {op:'forecast',basin:typeof basin==='string'?basin:null,lon,lat,from:space.days??0};
}
export function climateLabel(space){
    if(!space||current(space)!==earthBody)return 'Välj en plats på jorden med @jorden eller @vatten.';
    const site=earthWater(space);
    const {air}=earthWeather(space,unit(space.delta),site?.level??0);
    return timeLabel(space)+'\n'+historyLabel(air,site&&localGauge(gaugeFor(site),space.days??0,space.physics?.projection))+
        '\n'+solarSource(air.solar)+(space.physics?.projection?.from<=space.days?' · låst vid prognosstart':'');
}
export function oceanLabel(space,arg){
    if(!space||current(space)!==earthBody)return 'Öppna @yta jorden före @hav.';
    const site=earthWater(space);
    if(arg==='auto'){
        delete space.water;
        if(site)setWater(space,site,climateAt(space),{auto:true});
    }
    else if(arg){
        const values=arg.replaceAll(',','.').trim().split(/\s+/).map(Number);
        const [T,S]=values;
        if(values.length!==2||!(T>=0&&T<=35&&S>=0&&S<=40))
            return '@hav 15 35 · vattentemperatur 0–35 °C och salthalt 0–40 g/kg · @hav auto';
        space.water=values;
        if(site&&localRun(space,site))setWater(space,site,climateAt(space),{T:zeroC+T,S});
    }
    if(site&&site.kind!=='ocean')return waterLabel(space);
    const {liquid,velocity,air,lunar,sunTide,wind,evaporation,clouds,offshore,section}=earthSea(space);
    const base=clouds.findIndex(cell=>cell.liquid>0);
    return [(offshore?'Havsmodell':'Havsmodell · referens över land')+' · '+liquid.T.toFixed(1)+' °C · '+liquid.S.toFixed(1)+' g/kg · '+liquid.density.toFixed(1)+' kg/m³',
        'Luftens temperaturskillnad '+air.deltaT.toFixed(2)+' K · vind längs snittet '+wind.toFixed(2)+' m/s',
        'Nettoavdunstning '+evaporation.toFixed(4)+' kg/m² på 2 h · lokal molnbas '+(base<0?'saknas under 4,8 km':'≈ '+base*200+' m'),
        'Ström i tre skikt (0–'+section[0].map((_,i)=>section[0].slice(0,i+1).reduce((s,l)=>s+l.h,0).toFixed(1)).join('–')+' m) '+velocity.map(u=>u.toFixed(3)).join(' / ')+' m/s',
        'Jämviktstidvatten · månen '+lunar.toFixed(3)+' m · solen '+sunTide.toFixed(3)+' m',
        'Ytspänning '+(liquid.tension*1000).toFixed(2)+' mN/m · viskositet '+(liquid.viscosity*1000).toFixed(3)+' mPa·s',
        ...(offshore?[seaSource(site.normal),'@vattentryck 30 · @djupkurva']:[])].join('\n');
}
const degC=T=>(T-zeroC).toFixed(2)+' °C';
export function phaseLabel(st){
    const d=st.diagram;
    const transition=d.lowPressure?(d.sublimation===null?'Vakuum · ingen stabil vätskefas':
        'Sublimation vid '+degC(d.sublimation)):
        ('Fryspunkt '+degC(d.freeze)+(d.boil!==null?' · kokpunkt '+degC(d.boil):
            ' · ingen kokgräns över kritiskt tryck'));
    return [thermalLabel(st.T)+' · '+st.state+' · '+(d.p/100).toFixed(2)+' hPa · '+d.S.toFixed(2)+' g/kg',
        transition+(d.S>0?' · saltkorrigering uppskattad':''),
        'Massandelar · is '+(st.ice*100).toFixed(2)+' % · vätska '+(st.liquid*100).toFixed(2)+
        ' % · ånga '+(st.vapour*100).toFixed(2)+' %'].join('\n');
}
export function readTemperature(arg,p,S){
    const parts=/^([+-]?(?:\d+\.?\d*|\.\d+))\s*(k|°?c)?(?:\s+(\d+\.?\d*))?(?:\s+(\d+\.?\d*))?$/i.exec(
        arg.trim().replaceAll(',','.'));
    if(!parts)return null;
    const T=Number(parts[1])+(parts[2]?.toLowerCase()==='k'?0:zeroC);
    const pressure=parts[3]===undefined?p:100*Number(parts[3]);
    const salt=parts[4]===undefined?S:Number(parts[4]);
    return T>=0&&T<=1000&&pressure>=0&&pressure<=208566000&&salt>=0&&salt<=40?
        {T,p:pressure,S:salt}:null;
}
// A thermometer in space measures a material sample. The microwave sky
// and direct starlight are boundary conditions, not a local gas temperature.
export function temperatureAt(space){
    const epoch=epochOf(space);
    if(epoch?.edge)return {edge:true};
    if(epoch)return {sky:epoch.T,cosmic:true,incident:0,equilibrium:epoch.T};
    const site=earthWater(space);
    const here=current(space),star=starFor(here),sun=relative(star,space);
    const range=length(sun),flux=starlight(star,range,space),incident=flux*sunAtOneAU;
    const equilibrium=radiantEquilibrium(incident*.25);
    const reading={sky:background,incident,equilibrium};
    if(site)reading.water=earthSea(space).reach.material;
    else if(space.skimming&&here===earthBody){
        const {lon,lat}=groundSite(space);
        reading.air=earthWeather(space,unit(space.delta),elevation(here.name,lon,lat)).air;
    }else if(space.skimming){
        const pole=bodyFrame(here,space)?.[1];
        if(pole)reading.air=climate(here.name,dot(unit(space.delta),pole),dot(unit(sun),pole),
            flux,0,dot(unit(sun),unit(space.delta)));
    }
    if(here.type===1&&range<1000*here.radius)reading.star=stellarLayer(here).T;
    const sample=space.physics?.thermometer;
    const t=Math.round((space.days??0)*86400);
    if(sample&&t>=sample.start)reading.sample={...sample,elapsed:t-sample.start,
        temperature:radiantSample(sample.T,t-sample.start,sample.incident,sample.sky)};
    return reading;
}
export function temperatureLabel(space,arg=''){
    if(!space)return 'Välj en plats med @vatten Vänern, @månen eller @nätet hela.';
    if(epochOf(space))return epochLabel(space);
    if(earthWater(space))return waterLabel(space,'temperatur',arg);
    const reading=temperatureAt(space);
    if(arg==='auto'){
        if(space.physics)delete space.physics.thermometer;
        delete reading.sample;
    }else if(arg){
        const value=readTemperature(arg,0,0);
        if(!value||value.p||value.S)return '@temperatur 0 K · strålningsprov 0–1 000 K · @temperatur auto';
        const start=Math.round((space.days??0)*86400);
        const sample={start,T:value.T,incident:reading.incident,sky:reading.sky,name:space.cosmicMap?'nätet':current(space).name};
        (space.physics??={}).thermometer=sample;
        reading.sample={...sample,temperature:sample.T,elapsed:0};
    }
    const {sky,sample,air,star,incident,equilibrium}=reading;
    const lines=[];
    if(sample){
        const wave=radiation(sample.temperature);
        lines.push('Prov vid @'+sample.name+' · '+thermalLabel(sample.temperature)+' · '+sample.elapsed+' s',
            'Egen strålning '+wave.flux.toPrecision(4)+' W/m²'+(wave.peak?' · topp '+wave.peak.toPrecision(4)+' m':''),
            'Svart kula · 10 kJ/(m² K) · konstant belysning från start · jämvikt '+
                thermalLabel(radiantEquilibrium(sample.incident*.25,1,1,sample.sky)));
    }
    if(star)lines.push('Fotosfär · modell '+thermalLabel(star));
    if(air)lines.push('Lokal luftmodell '+thermalLabel(air.temperature)+' · '+air.pressure.toPrecision(5)+' Pa');
    lines.push('Mikrovågsbakgrund '+sky+' K · lokalt stjärnljus '+incident.toPrecision(4)+' W/m²',
        'Strålningsjämvikt här för en svart kula i vakuum '+thermalLabel(equilibrium),
        '@temperatur 0 K · @tid +1 h · @temperatur · @temperatur auto');
    return lines.join('\n');
}
export function coastTemperature(view,arg=''){
    if(!view)return 'Öppna @strand eller @vatten Vänern.';
    const physics=view.physics??={};
    if(arg==='auto')delete physics.coast;
    else if(arg){
        const value=readTemperature(arg,physics.coast?.p??101325,physics.coast?.S??34);
        if(!value)return '@temperatur 0 K · @temperatur 100 C 1013,25 0 · tryck i hPa och salt i g/kg';
        physics.coast=value;
    }
    const {T,p,S}=physics.coast??{T:zeroC+18,p:101325,S:34};
    return 'Strand · lokalt ytprov med fast temperatur\n'+phaseLabel(waterAt(T,p,S))+'\n@temperatur auto';
}
import {inlandLabel} from './RelationCloudHydroAtlas.js';
export function waterLabel(space,action='',arg='',profile){
    const help='@vatten Vänern · @vatten Göta älv · @å Emån · @bäck · @vatten hav';
    const site=earthWater(space);
    if(!site)return 'Välj vatten på jorden. '+help;
    const now=climateAt(space);
    if(action==='temperatur'&&arg&&arg!=='auto'){
        const {material}=earthSea(space).reach;
        const val=readTemperature(arg,material.diagram.p,material.diagram.S);
        if(!val)return '@temperatur 0 K · @temperatur 100 C 1013,25 0 · 0–1 000 K, tryck i hPa och salt i g/kg';
        setWater(space,site,now,val);
    }else if(arg==='auto')setWater(space,site,now,{auto:true});
    else if(action==='våg'){
        const {reach:r,air}=earthSea(space);
        const amp=arg?Number(arg.replace(',','.')):Math.min(.25,.08*r.depth);
        return startWave(space,r,profile,amp,air);
    }else if(action==='vattentryck'){
        const depth=Number(arg.replace(',','.'));
        const r=earthSea(space).reach;
        if(!arg||!(depth>=0&&depth<=r.depth))return 'Djup i meter · 0–'+r.depth.toFixed(2);
        const st=r.material,d=st.diagram;
        if(r.ocean&&site.normal){
            const q=oceanPressure(depthColumn(site.lon,site.lat),depth,{p:d.p,T:st.T-zeroC,S:d.S});
            const note='Vid '+depth+' m · '+(q.pressure/1000).toFixed(2)+' kPa absolut'+
                (q.limit?' · extrapolerad densitet':'')+'\n';
            if(!q.sample)return note+'WOA23 saknar profil här. Trycket uppskattas med sista giltiga skiktet från '+
                q.covered+' m.';
            return note+(depth?'WOA23 årsprofil med aktuell yta · modell\n':'')+
                phaseLabel(waterAt(q.sample.T+zeroC,q.pressure,q.sample.S));
        }
        const pressure=d.p+r.liquid.density*9.81*depth;
        if(pressure>208566000)return 'Trycket ligger utanför ismodellens område.';
        return 'Vid '+depth+' m med hydrostatiskt tryck och samma temperatur\n'+phaseLabel(waterAt(st.T,pressure,d.S));
    }else if(arg&&['regn','tillrinning','värme'].includes(action)){
        const value=Number(arg.replace(',','.'));
        const [field,min,max,unit]=action==='regn'?['rain',0,150,'mm/h']:
            action==='värme'?['heat',-10000,10000,'W/m²']:['input',0,500000,'m³/s'];
        if(!(value>=min&&value<=max))return '@'+action+' · '+min+' till '+max+' '+unit;
        if(field==='input'&&site.kind==='ocean')return 'Välj en insjö eller ett vattendrag för tillrinning.';
        setWater(space,site,now,{[field]:value});
    }else evolveWater(space,site,now);
    const {reach:r,air}=earthSea(space);
    const kind=r.ocean?'hav':r.lake?'sjö':site.kind==='canal'?'kanal':site.kind==='seasonal'?
        'periodiskt vattendrag':site.width<15?'bäck':site.width<50?'å':'flod / älv';
    const lines=[site.name+' · '+kind+' · '+site.lat.toFixed(4)+'°, '+site.lon.toFixed(4)+'° · modell',
        phaseLabel(r.material),'Nivå '+(site.level+r.stage).toFixed(3)+' m · djup ≈ '+r.depth.toFixed(2)+
        ' m · is ≈ '+(r.ice/0.917).toFixed(3)+' m · bottentryck ≈ '+(r.bottomPressure/1000).toFixed(1)+' kPa',
        'Ytström öst '+r.east.toFixed(3)+' · nord '+r.north.toFixed(3)+' m/s'+
        (r.ocean?'':' · '+(r.lake?'utlopp':'vattenföring')+' '+r.flow.toFixed(2)+' m³/s'),
        'Regn/snö '+r.rain.toFixed(2)+' mm/h · extra värme '+r.heat+' W/m² · '+(r.time/3600).toFixed(2)+' h'];
    if(r.mixed!=null)lines.push('Beräknat omblandat ytskikt '+r.mixed.toFixed(2)+' m');
    if(r.thermal)lines.push(lakeTemperatureLabel(r.thermal,!!localRun(space,site)?.now));
    else if(r.lake&&site.hylak)lines.push('Ingen GLAST-serie används · starttemperatur från luftmodell');
    if(site.countryCode||site.source==='RiverATLAS')lines.push(inlandLabel(site));
    if(site.snap>0)lines.push('Från namnposition till modellerad mittlinje ≈ '+Math.round(site.snap)+' m');
    if(r.share)lines.push('Vid förgreningen ≈ '+r.feed.toFixed(2)+' m³/s · antagen andel '+(r.share*100)+' % · lokal lagring och tidvatten kan ändra utflödet');
    if(r.ocean)lines.push(seaSource(site.normal)+(r.vertical&&r.vertical.covered<r.depth?
        ' · trycket uppskattat under '+r.vertical.covered+' m':''));
    if(site.msl)lines.push('EMODnet 2024 · djupmodell mot medelvattenytan · ej för navigation');
    else if(r.ocean&&site.regional)lines.push('Lokal djupmätning saknas · uppskattad botten från kustlinje och ETOPO · ej för navigation');
    if(site.levelSource)lines.push(sourceText(site.levelSource)+' · RH 2000 '+site.levelSource.value.toFixed(3)+' m');
    if(r.plume)lines.push(mouthText(r.plume));
    if(r.ocean&&site.regional)lines.push('@kurva havsnivå · @kurva salthalt · @kurva havstemperatur');
    lines.push(historyLabel(air,r.observation));
    if(localRun(space,site)?.now)lines.push('Försök · mätningarna är jämförelser efter ingreppet');
    if(r.residual)lines.push('Vattenbalans · mark '+(r.ground+r.soil).toPrecision(4)+' m³ · snö '+
        r.snow.toPrecision(4)+' m³ · avdunstat '+r.evaporated.toPrecision(4)+' m³ · rest '+
        r.residual.volume.toExponential(2)+' m³');
    if(r.eddy.U)lines.push('Lokal cirkulation · '+r.eddy.period.toFixed(2)+' s · upp/ned ±'+
        r.eddy.flux.toPrecision(3)+' kg/s · tryckminimum '+r.eddy.minimum.toPrecision(3)+' Pa');
    const config=space.physics?.wave;
    if(config&&Math.hypot(config.lon-site.lon,config.lat-site.lat)<1e-5){
        const patch=wavePatch(config,Math.round((space.days??0)*86400));
        if(patch)lines.push('Långvåg vid mitten · '+(patch.centre.level-patch.depth).toFixed(4)+' m · '+
            patch.centre.u.toFixed(3)+' m/s');
    }
    lines.push('@temperatur 5 C · @regn 2 · @värme 50 · @tid +6 h · @flöde · @våg · @vatten auto');
    return lines.join('\n');
}
export function stellarTemperature(star){
    return star===solar?5772:star.value||(Number.isFinite(star.bv)?colourTemperature(star.bv):5772);
}
export function starProperties(star){
    const T=stellarTemperature(star);
    return {...stellarMass(star,T),T,r:star.radius/solar.radius,bolometric:star.bolometric};
}
export function stellarLayer(star){
    const {mass,T}=starProperties(star);
    return photosphere(T,sunGM*mass/star.radius**2);
}
export function physicsLabel(space){
    const {gravity,dominant,distance,star,range,power,hydrogen,modelGravity,flux,clock,lag}=localPhysics(space);
    const out=[timeLabel(space)];
    const here=current(space);
    if(here.type===1){
        const {T,flux,fields,electronDensity,optical}=stellarLayer(here);
        out.push('Fotosfärmodell '+Math.round(T)+' K · strålningsflöde '+flux.toPrecision(3)+' W/m²',
            'B '+fields.join(' / ')+' T · Saha, enbart väte vid 0,3 g/m³ gas · elektrontäthet '+electronDensity.toExponential(2)+' m⁻³',
            'plasmafrekvens '+(optical.fp/1e9).toFixed(1)+' GHz · εᵣ vid 550 nm '+optical.epsilon.toFixed(8));
    }
    if(here===solar){
        const a=solarInterior(0);
        out.push('B23 '+a.code+' · kärntemperatur '+(a.T/1e6).toFixed(2)+' MK · @solkärna · @neutriner');
    }
    if(star===solar&&range<pc)out.push(solarSource(sunlight(space.days??0,space.physics?.projection)));
    if(here===hh30)out.push('HH 30 · modell · 0,45 solmassor · jet 150 km/s · CO-vind 9,3 km/s');
    if(here.motion)out.push('HYG · rätlinjig stjärnrörelse och årlig parallax');
    if(here.elements||here===moon||here.name==='pluto')out.push('JPL DE440 · '+(here===earthBody||here===moon?'kroppscentrum':'systemets masscentrum'));
    if(here.comet)out.push(here.info);
    if(solarMember(here))out.push('Vintergatan · solsystemets modellrörelse 250 km/s · '+measure(length(drift(space)))+' från J2000');
    if(here===earthBody){
        const stream=earthWater(space)&&earthSea(space).reach;
        if(stream)out.push(stream.site.name+' · '+thermalLabel(stream.material.T)+' · '+stream.material.state+
            ' · ytström '+Math.hypot(stream.east,stream.north).toFixed(3)+' m/s · @flöde');
        const pole=bodyFrame(here,space)[1],sun=unit(add(positionAt(solar,space),positionAt(here,space),-1));
        const declination=Math.asin(dot(sun,pole))/rad;
        out.push('Jorden · kväve och syre · solens deklination '+declination.toFixed(2)+'°');
    }
    const axis=bodyFrame(here,space)?.[1];
    if(axis&&here.type>=2&&here.type<=5){
        const air=climate(here.name,dot(unit(space.delta),axis),dot(unit(relative(star,space)),axis),
            flux,length(space.delta)-groundRadius(here,space.delta,space),dot(unit(space.delta),unit(relative(star,space))));
        if(air){
            out.push('Atmosfärmodell '+air.gas+' · referenstemperatur '+Math.round(air.temperature)+' K',
                'lokal densitet '+air.density.toPrecision(3)+' kg/m³ · tryck '+air.pressure.toPrecision(3)+' Pa',
                'vindmodell '+air.wind.toFixed(1)+' m/s · dygnsmedel '+Math.round(air.daily)+' W/m² · direkt vid marken '+Math.round(air.direct)+' W/m²');
        }
    }
    if(space.site==='Meteor'){
        const initial=meteorTrack().path[0];
        out.push('Modellmeteor · '+initial.mass+' kg vid '+initial.speed/1000+' km/s · rörelseenergi '+(initial.energy/1e9).toFixed(2)+' GJ');
    }
    if(space.whiteHole&&current(space).name==='sgr')out.push('Hypotetisk bild av omvänt flöde · samma massa som Sgr A*');
    if(range<pc)out.push('@'+star.name+' · '+(range/au).toPrecision(5)+' AU',
        'ljusgång ≈ '+(range/lightSpeed).toPrecision(5)+' s',
        'flöde ≈ '+flux.toPrecision(4)+' × sol vid 1 AU');
    if(range<pc)out.push('uppskattad effekt '+power.toPrecision(4)+' W',
        'motsvarar H → He med '+hydrogen.toPrecision(4)+' kg väte/s');
    if(modelGravity!==null){
        const {estimate,mass,ambiguous,supported}=starProperties(star);
        const source=!estimate?'angiven':supported?'skattad via DEBCat':'extrapolerad via ljusstyrka';
        out.push('g från värdstjärnan ≈ '+modelGravity.toPrecision(4)+' m/s²',
            'massa '+mass.toPrecision(3)+' M☉ · '+source+(ambiguous?' · osäker klass':'')+' · @stjärnliv');
    }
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
export const compactBody=o=>o&&(o.type===8||o.type===9||o.type===24);
// Segment/sphere entry in units of Schwarzschild radii. Project onto
// the unit velocity to avoid subtracting two astronomical squared lengths.
function horizonEntry(space,o,vector){
    const speed=length(vector);
    if(!speed)return false;
    const ray=scale(vector,1/speed),offset=scale(relative(o,space),1/o.radius);
    const along=dot(ray,offset);
    if(along<=0||along>speed/o.radius+1.01)return false;
    const closest=add(offset,ray,-along),b2=dot(closest,closest);
    const white=space.whiteHole&&o.name==='sgr',radius=white?1.005:1;
    if(b2>radius*radius)return false;
    const chord=Math.sqrt(radius*radius-b2);
    if(along-chord>speed/o.radius)return false;
    space.delta=scale(unit(add(closest,ray,chord)),-radius*o.radius);
    space.anchor=o.index;
    if(o.index<0)space.deep=o;else delete space.deep;
    for(const key of ['guide','course','remainder','tracking','preview'])delete space[key];
    // End the external view at the horizon. Reset is a game checkpoint.
    if(!white)space.captured=true;
    return true;
}
export function fly(space,vector){
    if(space.captured)return false;
    if(space.field&&length(vector)>0)delete space.field;
    if(length(vector)){
        const target=space.guide??space.course;
        if(target){
            const aim=relative(target,space),r=length(aim);
            if(r&&dot(aim,vector)>(space.guide?holdCosine(space):.99999999)*r*length(vector)){
                const limit=target.type<6?groundRadius(target,scale(aim,-1),space)+1:
                    space.guide&&[15,16].includes(target.type)?2*target.radius:0;
                vector=scale(aim,Math.min(length(vector),Math.max(0,r-limit))/r);
            }
            else delete space.guide;
        }
    }
    const anchor=current(space);
    const destination=space.guide??space.course;
    if(compactBody(anchor)&&horizonEntry(space,anchor,vector))return false;
    if(compactBody(destination)&&destination!==anchor&&horizonEntry(space,destination,vector))return false;
    // Use the entry side even for a long step through the centre. All
    // arithmetic stays relative to the body, also in remote galaxies.
    if(anchor.type>=1&&anchor.type<=5){
        const r=length(space.delta),limit=groundRadius(anchor,space.delta,space)+1;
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
    const rangeLimit=space.whole?wholeRange:mapRange;
    const clipped=length(position)>rangeLimit;
    if(clipped){
        position=scale(unit(position),rangeLimit);
        delta=add(position,initial,-1);
    }
    let next=anchor,best=.8*length(delta);
    const off=drift(space);
    const worldEye=solarMember(anchor)?add(position,off):position;
    const localEye=solarMember(anchor)?position:add(position,off,-1);
    if(length(localEye)<7*au&&anchor.index>=0){
        for(const o of asteroids){
            const d=length(add(localEye,positionAt(o,space),-1));
            if(d<best){best=d;next=o;}
        }
    }
    for(const o of landmarks){
        const d=length(add(solarMember(o)?localEye:worldEye,positionAt(o,space),-1));
        if(d<best){best=d;next=o;}
    }
    // Search only on movement, never per draw. Use squared metres and
    // flat storage so the catalogue adds no per-star allocations.
    if(length(position)<2000*pc||best>length(position)-2000*pc){
        let best2=best*best;
        const t=space.days??0;
        for(let i=0;i<starXYZ.length;i+=3){
            const x=localEye[0]-starXYZ[i]-t*starRates[i],y=localEye[1]-starXYZ[i+1]-t*starRates[i+1],
                z=localEye[2]-starXYZ[i+2]-t*starRates[i+2];
            const d2=x*x+y*y+z*z;
            if(d2<best2){next=sources[i/3];best2=d2;best=Math.sqrt(d2);}
        }
    }
    if(survey){
        const {hit}=survey.query(surveyEye({...space,delta}),best/ly);
        if(hit>=0&&-hit-1!==anchor.index){next=observed(hit);best=length(add(worldEye,next.p,-1));}
        for(const planet of satellites(next)){
            const d=length(relative(planet,{...space,delta}));
            if(d<best&&planet.index!==anchor.index){next=planet;best=d;}
        }
    }
    const nearby=nearestModel({...space,delta},best);
    if(nearby&&nearby.index!==anchor.index)next=nearby;
    // A small moon may be closer to the eye than its planet's centre
    // while still far above us. Give the closest solid surface priority.
    if(anchor.index>=0&&length(localEye)<80*au){
        let clearance=Infinity;
        for(const o of landmarks){
            if(o.type>=6)continue;
            const off=add(solarMember(o)?localEye:worldEye,positionAt(o,space),-1),r=length(off);
            if(r>4*o.radius)continue;
            const gap=r-surfaceRadius(o,off,space);
            if(gap<clearance){next=o;clearance=gap;}
        }
    }
    // Hand the last part of a guided flight to the exact target frame,
    // including unresolved pairs that share an apparent sky position.
    const locked=space.guide??space.course;
    if(locked&&length(relative(locked,{...space,delta}))<locked.radius*(locked.type===1?5000:8))
        next=locked.index===anchor.index?anchor:locked;
    if(next!==anchor){
        delta=scale(relative(next,{...space,delta}),-1);
        if(next.index<0)space.deep=next;
        else delete space.deep;
        space.anchor=next.index;
    }
    if(next.type<6){
        const normal=unit(length(delta)?delta:[0,0,1]);
        const floor=groundRadius(next,normal,space)+1;
        if(length(delta)<floor)delta=scale(normal,floor);
    }
    if(next===anchor&&!clipped&&remainder.some(x=>x))space.remainder=remainder;
    else delete space.remainder;
    space.delta=delta;
    return !space.band&&next===bodies[0]&&length(delta)<transfer;
}
