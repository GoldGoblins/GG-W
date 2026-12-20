// All-sky maps are display intensities in the observer's original ICRS
// directions. They measure columns, never the distance of an emitter.
import {data as microwave} from './RelationCloudMicrowave.js';
import {data as infrared} from './RelationCloudInfrared.js';
import {data as ultraviolet} from './RelationCloudUltraviolet.js';
import {gasSpeed2,irradiance,solarPower,sigma} from './RelationCloudMatter.js';
import {settleGas} from './RelationCloudGravity.js';
import {survey} from './RelationCloudSurvey.js';

const bytes=data=>Uint8Array.from(atob(data),x=>x.charCodeAt(0));
let maps;
export function skyMaps(){
    return maps??=[bytes(microwave),bytes(infrared),bytes(ultraviolet)];
}
const galactic=[[-.05487556,-.87343709,-.48383502],[.49410943,-.44482963,.74698224],
    [-.86766615,-.19807637,.45598378]];
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const clamp=x=>Math.min(1,Math.max(0,x));
const tau=2*Math.PI;
function skyUV(xyz){
    return [(Math.atan2(xyz[1],xyz[0])/tau+1)%1,.5+Math.atan2(xyz[2],Math.hypot(xyz[0],xyz[1]))/Math.PI];
}
function sample(image,[u,v],masked=false){
    const w=Math.sqrt(2*image.length),h=w/2;
    const x=u*w-.5,y=v*h-.5,i=Math.floor(x),j=Math.floor(y);
    let sum=0,weight=0;
    for(let b=0;b<2;b++)for(let a=0;a<2;a++){
        const n=image[Math.min(h-1,Math.max(0,j+b))*w+(i+a+w)%w];
        if(masked&&!n)continue;
        const f=(a?x-i:1-x+i)*(b?y-j:1-y+j);
        sum+=n*f;weight+=f;
    }
    return weight>0?sum/(255*weight):null;
}
export function sightline(xyz){
    const [cmb,ir,uv]=skyMaps(),eq=skyUV(xyz),g=skyUV(galactic.map(axis=>dot(axis,xyz)));
    // Same 4x4 sky tile order as readCensus. Only the 112 extragalactic
    // radial bins, excluding direct links. This is coverage, not gas mass.
    let traces=0;
    if(survey?.dr1){
        const {lat,count,stride}=survey.dr1;
        const x=Math.floor(eq[0]*lat*2),y=Math.min(lat-1,Math.floor(eq[1]*lat));
        const k=16*((y>>2)*(lat/2)+(x>>2))+4*(y%4)+x%4;
        for(let z=0;z<112;z++)traces+=count(k+z*16*stride);
    }
    return {ir:sample(ir,g,true),uv:sample(uv,eq,true),ha:survey?sample(survey.alpha,g):null,
        gamma:survey?sample(survey.gamma,g):null,cmb:(255*sample(cmb,g)-128)*2,traces};
}

// Analyse the full footprints once, including separate filters on the
// same field. Integrate in the same approximate linear space as the GPU.
function colourStats(data,tile){
    const offset=4*((tile%8)*384+Math.floor(tile/8)*320*3072);
    let power=0,mx=0,my=0,sum=0;
    const warm=[0,0,0],cool=[0,0,0];
    for(let j=0;j<320;j++)for(let i=0,k=offset+12288*j;i<384;i++,k+=4){
        const r=(data[k]/255)**2,g=(data[k+1]/255)**2,b=(data[k+2]/255)**2;
        const l=r*r+g*g+b*b;
        power+=l;mx+=(i+.5)*l;my+=(j+.5)*l;sum+=(r+g+b)/3;
        const a=Math.max(0,r-b),c=Math.max(0,b-r);
        warm[0]+=r*a;warm[1]+=g*a;warm[2]+=b*a;
        cool[0]+=r*c;cool[1]+=g*c;cool[2]+=b*c;
    }
    const norm=v=>v.map(x=>x/Math.max(1.e-10,Math.hypot(...v)));
    return {warm:norm(warm),cool:norm(cool),u:power?mx/(power*384):.5,v:power?my/(power*320):.5,
        mean:sum/(384*320),contrast:Math.sqrt(power/(3*384*320))/Math.max(.001,sum/(384*320))};
}
const filters=new Map([[8,[49,50,15]],[11,[10]],[18,[19]],[28,[36,51]],[34,[35]],
    [46,[47]],[54,[43]],[60,[59]],[61,[63,62]]]);
const associations=new WeakMap();
// Avoid building the full command-side text index in the graphics worker.
const plateRows=new WeakMap();
function registered(profiles){
    if(plateRows.has(survey))return plateRows.get(survey);
    const rows=new Map();
    for(let i=0;i<survey.baseCount;i++){
        const type=survey.words[7*i+5]&255;
        if(type<6||type===9||type>14&&type!==22&&type!==23)continue;
        const o=survey.read(i);
        if(profiles.has(o.name))rows.set(o.name,o);
    }
    // The two fixed landmarks live outside the packed atlas.
    rows.set('andromeda',{type:6,xyz:icrs(121.174,-21.573)});
    rows.set('romanfältet',{type:7,xyz:icrs(0,0)});
    plateRows.set(survey,rows);
    return rows;
}
export function associateFields(profiles){
    if(associations.has(survey))return associations.get(survey);
    const tiles=Array.from({length:64},(_,i)=>colourStats(survey.profile,i)),references=[];
    for(const [name,[tile]] of profiles){
        const o=registered(profiles).get(name);
        const xyz=o?.xyz;
        if(!xyz)continue;
        const bands=sightline(xyz);
        const ids=[tile,...filters.get(tile)??[]];
        for(const i of ids)tiles[i].bands=bands;
        if(![7,10,11,23].includes(o.type)||[14,46,56].includes(tile))continue;
        references.push({kind:o.type,bands,ids,local:Math.hypot(...xyz)<1e5});
    }
    function estimate(o,xyz,field){
        const bands=sightline(xyz),local=Math.hypot(...xyz)<1e5;
        const warm=[0,0,0],cool=[0,0,0];
        let weight=0,roughness=0;
        // Nearby maps and photos use different stretches. Match relative
        // intensities only; never infer chemical abundance from RGB.
        for(const ref of references){
            let difference=0,n=0;
            if(local&&ref.local)for(const key of ['ir','uv','ha']){
                if(bands[key]===null||ref.bands[key]===null)continue;
                difference+=(bands[key]-ref.bands[key])**2;n++;
            }
            const score=(ref.kind===o.type?1:.14)*(ref.ids[0]===field?12:1)*
                (n?1/(.12+5*difference/n):1)/ref.ids.length;
            for(const i of ref.ids){
                const tile=tiles[i];
                for(let j=0;j<3;j++){
                    warm[j]+=score*tile.warm[j];cool[j]+=score*tile.cool[j];
                }
                weight+=score;roughness+=score*tile.contrast;
            }
        }
        const relative=v=>v.map(x=>x/weight);
        return {warm:relative(warm),cool:relative(cool),bands,
            // The Galactic foreground is not an ionising source in another galaxy.
            response:[local?bands.ir??.3:.3,local?bands.uv??.25:.25,local?bands.ha??.3:.3,
                clamp((roughness/weight-1)*.52)]};
    }
    const result={tiles,references,estimate};
    associations.set(survey,result);
    return result;
}

// Table 2 of Großschedl et al. (2018), https://arxiv.org/abs/1808.05952
// Galactic l, b, mean YSO distance (pc). The ridge between bins, its
// transverse width and its depth dispersion are model assumptions.
const stations=[
    [207,-19.20956,371.03],[207.5,-19.15597,394.01],[208,-19.14714,396.69],
    [208.5,-19.24683,391.01],[209,-19.41924,392.69],[209.5,-19.59683,393.22],
    [210,-19.67799,390.21],[210.5,-19.59386,395.07],[211,-19.46612,401.18],
    [211.5,-19.36718,409.36],[212,-19.15993,417.43],[212.5,-19.09259,423.31],
    [213,-19.22319,435.13],[213.5,-19.53701,448.16],[214,-19.73136,461.17],
    [214.5,-19.74885,467.31]
];
function icrs(longitude,latitude){
    const a=longitude*tau/360,b=latitude*tau/360;
    const g=[Math.cos(a)*Math.cos(b),Math.sin(a)*Math.cos(b),Math.sin(b)];
    return [0,1,2].map(j=>dot(g,galactic.map(row=>row[j])));
}
export const cloudAxes=[icrs(301,0),icrs(211,70.5),icrs(211,-19.5)];
export const cloudSize=[84,40,144];
export function orionRidge(){
    return stations.map(([l,b,d])=>{
        const xyz=icrs(l,b);
        const p=cloudAxes.map((axis,j)=>dot(axis,xyz)*d-(j===2?420:0));
        return {p,bands:sightline(xyz)};
    });
}
// OMC-2/3, J2000 offsets within 05h35m and −05°. Bouvier et al. 2020,
// table 2 (aa37164-19), envelope masses in solar masses, midpoint for
// ranges. HOPS pointing centres from Tobin et al. 2019, table 1 (ab498f).
// A pointing constrains the track on the sky. It is not a measured depth.
const tracers=[
    ['MMS2',18.50,0,30,2.8],['MMS5',22.50,1,15,4.5],['MMS9',26.20,5,44,4.7],
    ['FIR1a',24.40,7,53,12],['FIR2',24.40,8,34,7],
    ['HOPS-66',26.843,9,24.58],['HOPS-370',27.629,9,33.47],
    ['HOPS-108',27.073,10,.37],['HOPS-369',26.972,10,17.14],
    ['HOPS-368',24.725,10,30.21],['FIR6c',21.60,13,14,7],['CSO33',19.50,15,35,6]
];
const pcInLy=3.085677581491367e16/9460730472580800;
const inCloud=xyz=>cloudAxes.map((axis,j)=>dot(axis,xyz)/pcInLy-(j===2?420:0));
const volumes=new WeakMap();
export function orionEnvironment(){
    if(volumes.has(survey))return volumes.get(survey);
    const stars=[],path=orionRidge();
    let cloud;
    const origin=cloudAxes[2].map(x=>420*x*pcInLy);
    survey.query(origin,0,0,i=>{
        const k=7*i,bits=survey.words[k+5],kind=bits&255;
        if(kind!==1&&kind!==7&&kind!==8)return;
        const xyz=[survey.f[k],survey.f[k+1],survey.f[k+2]],p=inCloud(xyz);
        if(p.some((v,j)=>Math.abs(v)>=cloudSize[j]*.5-1.5))return;
        if(kind===7){
            const row=survey.read(i);
            if(row.name==='OMC-2')cloud=row;
            return;
        }
        const source=stellarEstimate(k);
        if(source)stars.push({p,...source});
    },false,false,87*pcInLy);
    if(!cloud)throw Error('Missing OMC-2 distance anchor');
    const centre=inCloud(cloud.xyz),distance=Math.hypot(...cloud.xyz);
    // Fit a local gradient to the four surrounding Gaia bins. Anchor it
    // at OMC-2, not at the average depth of a multi-parsec sky bin.
    const bins=path.slice(2,6).map(({p})=>[p[0],Math.hypot(p[0],p[1],420+p[2])]);
    const mean=bins.reduce((s,[x])=>s+x,0)/bins.length;
    const gradient=bins.reduce((s,[x,d])=>s+(x-mean)*d,0)/bins.reduce((s,[x])=>s+(x-mean)**2,0);
    const knots=tracers.map(([name,sec,m,s,mass])=>{
        const a=(83.75+sec/240)*tau/360,b=-(5+m/60+s/3600)*tau/360;
        const xyz=[Math.cos(a)*Math.cos(b),Math.sin(a)*Math.cos(b),Math.sin(b)].map(x=>x*distance);
        const depth=distance+pcInLy*gradient*(inCloud(xyz)[0]-centre[0]);
        const icrs=xyz.map(x=>x*depth/distance);
        return {name,xyz:icrs,p:inCloud(icrs),bands:sightline(icrs),mass};
    });
    path.splice(4,0,...knots);
    // Pick incident lights by estimated irradiance at the observed centre.
    // The gravity calculation below includes even the faint catalogue stars.
    const score=s=>s.L/(.004+s.p.reduce((r,x,j)=>r+(x-centre[j])**2,0));
    stars.sort((a,b)=>score(b)-score(a));
    // VANDAM IV (Tobin et al., arXiv:2011.01160). Bolometric luminosity
    // includes accretion. Do not infer this mass from a main-sequence law.
    const emitter={p:knots.find(k=>k.name==='HOPS-370').p,L:314,mass:2.5};
    const result={cloud,centre,stars,path,knots,emitter};
    volumes.set(survey,result);
    return result;
}

// Squared distance to a connected polyline, in pc. Derive every level
// from exactly the same line segments, rather than recentering on a tile.
function filament(box,path){
    const {size,centre,step}=box,[w,h,d]=size;
    const density=new Float32Array(w*h*d).fill(Infinity);
    const grid=new Uint8Array(4*density.length);
    const edge=centre.map((v,j)=>v-step*(size[j]-1)/2);
    for(let k=1;k<path.length;k++){
        const a=path[k-1],b=path[k],delta=b.p.map((x,j)=>x-a.p[j]),len2=dot(delta,delta);
        const low=a.p.map((x,j)=>Math.max(0,Math.floor((Math.min(x,b.p[j])-edge[j]-12)/step)));
        const high=a.p.map((x,j)=>Math.min(size[j],Math.ceil((Math.max(x,b.p[j])-edge[j]+12)/step)));
        const ir=a.bands.ir??.3,ha=a.bands.ha??.3;
        const di=(b.bands.ir??.3)-ir,dh=(b.bands.ha??.3)-ha;
        for(let z=low[2];z<high[2];z++)for(let y=low[1];y<high[1];y++)for(let x=low[0];x<high[0];x++){
            let i=edge[0]+x*step-a.p[0],j=edge[1]+y*step-a.p[1],l=edge[2]+z*step-a.p[2];
            const s=clamp((i*delta[0]+j*delta[1]+l*delta[2])/len2);
            i-=delta[0]*s;j-=delta[1]*s;l-=delta[2]*s;
            const r2=i*i+j*j+l*l,at=(z*h+y)*w+x;
            if(r2>=144||r2>=density[at])continue;
            density[at]=r2;
            grid[4*at+2]=Math.round(255*(ha+s*dh));
            grid[4*at+3]=Math.round(255*(ir+s*di));
        }
    }
    // Approximate deprojection of the ISF line-mass law λ ~ w^(3/8)
    // (Stutz & Gould 2016). Soften the axis over a core or a grid cell.
    // Extending this slope into the tail and the taper are model choices.
    const eps2=.05**2+step**2/6;
    for(let i=0;i<density.length;i++){
        const r2=density[i],ir=grid[4*i+3]/255;
        density[i]=r2<144?17*(.58+.6*ir)*(r2+eps2)**(-13/16)*(1-r2/144)**2:0;
    }
    // Envelope masses constrain concentrations of the existing gas.
    // Redistribute within 0.18 pc, never add those masses a second time.
    if(step<=.05)for(const {p,mass} of path){
        if(!mass)continue;
        const c=p.map((v,j)=>(v-edge[j])/step),r=Math.ceil(.18/step);
        let sum=0,normal=0;
        const cells=[];
        for(let z=Math.floor(c[2])-r;z<=c[2]+r;z++)
        for(let y=Math.floor(c[1])-r;y<=c[1]+r;y++)
        for(let x=Math.floor(c[0])-r;x<=c[0]+r;x++){
            const r2=step**2*((x-c[0])**2+(y-c[1])**2+(z-c[2])**2);
            if(r2>.18**2||x<0||y<0||z<0||x>=w||y>=h||z>=d)continue;
            const i=x+w*(y+h*z),weight=Math.exp(-.5*r2/.042**2);
            cells.push([i,weight]);sum+=density[i];normal+=weight;
        }
        const transfer=Math.min(sum*.5,mass/step**3);
        if(transfer>0)for(const [i,weight] of cells)density[i]+=transfer*(weight/normal-density[i]/sum);
    }
    return {density,grid};
}

// Grey grains in radiative equilibrium with one luminous protostar and
// a 15 K bath. Approximate thermal coupling of dense gas to dust. The
// source is softened over half a cell to avoid a point singularity.
const molecularMass=2.33*1.6735575e-27*6.02214076e23;
function gasTemperature({size,centre,step},{p,L},density){
    const axes=size.map((n,j)=>Array.from({length:n},(_,i)=>
        (centre[j]-p[j]+(i+.5-.5*n)*step)**2));
    const rate=irradiance(L*solarPower,3.08567758149e16)/(4*sigma);
    const cs2=new Float32Array(density.length);
    let warmest=15,i=0;
    for(const z of axes[2])for(const y of axes[1])for(const x of axes[0]){
        const temp=Math.sqrt(Math.sqrt(15**4+rate/(x+y+z+.25*step*step)));
        if(density[i]>0)warmest=Math.max(warmest,temp);
        cs2[i++]=gasSpeed2(temp,molecularMass)*1e-6;
    }
    return {cs2,warmest};
}

// Three nested solutions, no observer or target ID in the cache key.
// Encode two adjacent states logarithmically so the diffuse material and
// the dense cores both fit. Bands B,A remain the sightline Hα and IR.
export function orionVolume(){
    const env=orionEnvironment();
    env.levels??=solveOrion(env);
    return env;
}
// Solve away from the render loop. Transfer only the three finished
// grids back, never clone the survey, potential or velocity workspaces.
export function warmOrion(){
    const env=orionEnvironment();
    if(env.levels)return Promise.resolve(env);
    if(env.pending)return env.pending;
    const {centre,path,emitter,stars}=env;
    env.pending=new Promise(resolve=>{
        let job,timer;
        function done(levels){
            clearTimeout(timer);
            job?.terminate();
            env.levels??=levels??solveOrion(env);
            resolve(env);
        }
        try{
            job=new Worker(import.meta.url,{type:'module'});
            job.onmessage=e=>done(e.data);
            job.onerror=e=>{e.preventDefault();done();};
            job.onmessageerror=()=>done();
            timer=setTimeout(()=>done(),30000);
            job.postMessage({centre,path,emitter,stars:stars.map(({p,mass})=>({p,mass}))});
        }catch{done();}
    });
    return env.pending;
}
if(globalThis.location?.href===import.meta.url&&typeof document==='undefined'){
    globalThis.onmessage=({data})=>{
        const levels=solveOrion(data);
        postMessage(levels,levels.map(l=>l.grid.buffer));
    };
}
function solveOrion(env){
    const levels=[],sources=[...env.stars,env.emitter];
    let parent;
    const encode=x=>Math.round(255*clamp(Math.log2(1+16*x)/18));
    for(const box of [{centre:[0,0,0],step:1,size:cloudSize},
        {centre:env.centre,step:.2,size:[48,48,48]},
        {centre:env.centre,step:.04,size:[80,80,80]}]){
        const {density,grid}=filament(box,env.path);
        const {cs2,warmest}=gasTemperature(box,env.emitter,density);
        const {field,moved,stats}=settleGas(box,density,sources,parent,48000,cs2);
        stats.warmest=warmest;
        parent=field;
        for(let i=0;i<density.length;i++){
            grid[4*i]=encode(moved[i]);
            // Signed residual retains sub-percent changes in the envelope.
            grid[4*i+1]=Math.round(128+127*(density[i]-moved[i])/(density[i]+moved[i]+1.e-10));
        }
        levels.push({...box,grid,stats});
    }
    return levels;
}
export function orionGrid(){return orionVolume().levels[0].grid;}

// Only known star-forming fields get model protostars. In particular
// a bright planetary nebula, supernova remnant or galaxy is not a nursery.
const active=new Set(['OMC-2','NGC2024','NGC7129','NGC6357','NGC2237','NGC2070','N44','IC348',
    'Pillars of Creation','Mystic Mountain','Treasure Chest','Cosmic Cliffs','Fish Head','Carinas hjärta']);
export const forming=o=>o.type===7&&!!survey&&!!o.xyz&&
    (active.has(o.name)||o.info?.startsWith('WISE H II')===true);
// Isothermal Jeans mass and free-fall time in SI, for a model molecular
// core. No thermometer or volume density can be recovered from display RGB.
export function collapse(temperature,particlesPerCm3,radiusPc){
    const rho=2.33*1.6735575e-27*particlesPerCm3*1e6,G=6.67430e-11;
    const cs=Math.sqrt(gasSpeed2(temperature,molecularMass));
    const mass=4*Math.PI/3*(radiusPc*3.08567758e16)**3*rho;
    const jeans=Math.PI**2.5/6*cs**3/(G**1.5*Math.sqrt(rho));
    // Virial estimate for a uniform sphere, 5 R sigma² = G M.
    const dispersion=Math.sqrt(G*mass/(5*radiusPc*3.08567758e16));
    return {ratio:mass/jeans,years:Math.sqrt(3*Math.PI/(32*G*rho))/31557600,
        dispersion,radiusPc,temperature,particlesPerCm3};
}
export function flowSpeed(o,profiles){
    const cores=cloudCores(o,profiles);
    if(cores.length)return Math.sqrt(cores.reduce((s,c)=>s+c.dispersion**2,0)/cores.length);
    // Class scales in m/s where we have no molecular core model.
    return o.type===11?1500000:o.type===10?20000:2300;
}
function imageFronts(plate){
    const [tile,cx=.5,cy=.5,sx=.49,sy=-.49]=plate;
    // Locate high-contrast fronts next to luminous material on the plate.
    // Reproducible stratification in depth, including both sides of the cloud.
    const map=survey.profile;
    function luma(x,y){
        const offset=4*((Math.floor(tile/8)*320+y)*3072+(tile%8)*384+x);
        return (map[offset]+2*map[offset+1]+map[offset+2])/1020;
    }
    const candidates=[];
    for(let j=12;j<309;j+=6)for(let i=12;i<373;i+=6){
        const x=((i+.5)/384-cx)/sx,y=((j+.5)/320-cy)/sy;
        if(x*x+y*y>.87)continue;
        const rim=.25*(luma(i+10,j)+luma(i-10,j)+luma(i,j+10)+luma(i,j-10));
        const front=Math.max(0,rim-luma(i,j));
        candidates.push({x,y,rim,score:front+.24*rim});
    }
    candidates.sort((a,b)=>b.score-a.score);
    const fronts=[];
    for(const item of candidates){
        if(fronts.some(c=>(item.x-c.x)**2+(item.y-c.y)**2<.085))continue;
        fronts.push(item);
        if(fronts.length===6)break;
    }
    return fronts;
}

// For WISE we know the sky position, distance estimate and angular extent,
// but not the fronts. Interpolate the contrast distribution of Galactic
// reference fields, never their coordinates. No text index on the GPU worker.
function referenceFronts(profiles){
    const refs=[];
    for(const o of registered(profiles).values()){
        if(!active.has(o.name)||Math.hypot(...o.xyz)>=1e5)continue;
        const fronts=imageFronts(profiles.get(o.name));
        if(fronts.length)refs.push({bands:sightline(o.xyz),fronts});
    }
    return refs;
}
function inferredFronts(o,bands,refs){
    let state=2166136261;
    for(const char of o.name)state=Math.imul(state^char.charCodeAt(0),16777619);
    const random=()=>((state=(Math.imul(state,1664525)+1013904223)>>>0)+.5)/4294967296;
    const matches=refs.map(ref=>{
        let distance=0,n=0;
        for(const key of ['ir','uv','ha']){
            if(bands[key]==null||ref.bands[key]==null)continue;
            distance+=(bands[key]-ref.bands[key])**2;n++;
        }
        return {fronts:ref.fronts,weight:n?1/(.016+distance/n):.1};
    });
    const phase=tau*random(),tilt=.53+.47*random();
    return Array.from({length:6},(_,i)=>{
        let rim=0,score=0,total=0;
        for(const ref of matches){
            const f=ref.fronts[i%ref.fronts.length];
            rim+=ref.weight*f.rim;score+=ref.weight*f.score;total+=ref.weight;
        }
        const angle=phase+tau*(i+.58*random())/6,r=.38+.52*random();
        return {x:r*Math.cos(angle),y:r*Math.sin(angle)*tilt,
            rim:total?rim/total:0,score:total?score/total*(.75+.5*random()):0};
    });
}
// Same image orientation as observationFrame, in ICRS. The projection
// sets model birth sites only. No HOPS object is relabelled as a Gaia star.
export const omcAngle=77.4;
function orionSites(o){
    const norm=Math.hypot(...o.xyz),[x,y,z]=o.xyz.map(v=>v/norm);
    const h=Math.hypot(x,y),west=[y/h,-x/h,0],north=[-x*z/h,-y*z/h,h];
    const c=Math.cos(omcAngle*tau/360),s=Math.sin(omcAngle*tau/360);
    const {knots}=orionEnvironment();
    return knots.map(k=>{
        const offset=k.xyz.map((v,j)=>(v-o.xyz[j])*9460730472580800/o.radius);
        const a=dot(offset,west),b=dot(offset,north);
        return {x:a*c+b*s,y:b*c-a*s,z:-dot(offset,[x,y,z]),tracer:k.name};
    }).sort((a,b)=>Math.hypot(a.x,a.y)-Math.hypot(b.x,b.y));
}
const siteCaches=new WeakMap();
export function cloudCores(o,profiles){
    if(!forming(o))return [];
    let cache=siteCaches.get(survey);
    if(!cache)siteCaches.set(survey,cache={sites:new Map()});
    const {sites}=cache;
    if(sites.has(o.index))return sites.get(o.index);
    const bands=sightline(o.xyz),{ir,uv,ha}=bands;
    const local=Math.hypot(...o.xyz)<1e5;
    const dust=local?ir??.3:.3,heat=local?(uv??.25)+.25*(ha??.3):.32;
    const plate=profiles.get(o.name);
    const fronts=plate?imageFronts(plate):inferredFronts(o,bands,cache.refs??=referenceFronts(profiles));
    const sites3D=o.name==='OMC-2'?orionSites(o):null;
    const cores=fronts.map(({x,y,rim,score},i)=>{
        const z=[-.54,.32,.61,-.23,.1,-.69][i]+.08*Math.sin(7*x-4*y);
        const radiusPc=.054+.049*score;
        const state=collapse(10+5*rim+6*heat,1e4+1.6e5*score*dust,radiusPc);
        // Retain the prior six Jeans estimates and member IDs, but place
        // their associations at the six closest projected tracers.
        if(sites3D)return {...sites3D[i],score,...state};
        // Keep a plate-derived centre on its original ray at the model depth.
        const scale=plate?1-.39*z:1;
        return {x:x*scale,y:y*scale,z,score,...state};
    });
    if(sites.size>=64)sites.delete(sites.keys().next().value);
    sites.set(o.index,cores);
    return cores;
}

function stellarEstimate(k){
    const radius=survey.f[k+3],bits=survey.words[k+5],temp=bits>>>16,kind=bits&255;
    if(!radius||kind===1&&!temp)return null;
    const L=kind===1?(radius/695700000)**2*(temp/5772)**4:0;
    const mass=kind===8?radius/2953.25:Math.min(120,L**(1/3.5));
    return {mass,L,temp};
}

// Sum the local gravity gradient of all eligible sources, in ICRS.
// A common acceleration translates the whole region. Only differences
// across it contribute to the first-order deformation.
// The softened M/r³ term is a model input. A redshift marker, an apparent
// angular size or an active nucleus is never interpreted as a known mass.
export function neighbourhood(xyz,radiusLy){
    const gradient=new Float64Array(9),light=[0,0,0];
    let strength=0,flux=0,stars=0,holes=0;
    const range=Math.min(300,3.6*radiusLy);
    if(survey&&radiusLy>0&&Math.hypot(...xyz)<1e5)survey.query(xyz,0,0,(i,d2)=>{
        const k=i*7,kind=survey.words[k+5]&255;
        if(kind!==1&&kind!==8)return;
        const source=stellarEstimate(k);
        if(!source)return;
        const {mass,L}=source;
        if(kind===1)stars++;else holes++;
        const r2=d2+(.14*radiusLy)**2;
        const f=L/r2,g=mass/(r2*Math.sqrt(r2));
        for(let j=0;j<3;j++){
            const x=survey.f[k+j]-xyz[j];
            if(f>flux)light[j]=x/radiusLy;
            for(let a=0;a<3;a++){
                const y=survey.f[k+a]-xyz[a];
                gradient[3*j+a]+=g*(3*x*y/r2-(a===j?1:0));
            }
        }
        flux=Math.max(f,flux);strength=Math.max(g,strength);
    },false,false,range);
    return {gradient,light,strength,flux,stars,holes};
}

// Cloud Lab's distance -> erosion -> visibility construction, adapted to
// a celestial reference frame. All grid coordinates are in object radii.
export const construction=[112,80,112],carving=[160,112,160],visibility=[96,72,96];
export function scaffold(seed,knots){
    const [w,h,d]=construction,grid=new Uint8Array(w*h*d);
    let state=seed>>>0;
    const random=()=>((state=(Math.imul(state,1664525)+1013904223)>>>0)+.5)/4294967296;
    // Narrow band smooth union. Only visit a lobe's bounding box.
    function lobe(x,y,z,rx,ry,rz){
        const a=w/2+20*x-.5,b=h/2+20*y-.5,c=d/2+20*z-.5;
        const sx=20*rx,sy=20*ry,sz=20*rz;
        const scale=Math.min(rx,ry,rz);
        const reach=1+.22/scale;
        const left=Math.max(0,Math.floor(a-sx*reach)),right=Math.min(w,Math.ceil(a+sx*reach));
        for(let k=Math.max(0,Math.floor(c-sz*reach));k<Math.min(d,c+sz*reach);k++){
            for(let j=Math.max(0,Math.floor(b-sy*reach));j<Math.min(h,b+sy*reach);j++){
                const r2=((k-c)/sz)**2+((j-b)/sy)**2;
                let at=(k*h+j)*w+left;
                for(let i=left;i<right;i++,at++){
                    const v=128+580*scale*(1-Math.sqrt(r2+((i-a)/sx)**2));
                    if(v<0)continue;
                    const edge=Math.max(0,1-Math.abs(grid[at]-v)/68);
                    grid[at]=Math.min(255,Math.round(Math.max(grid[at],v)+17*edge*edge));
                }
            }
        }
    }
    lobe(0,0,0,.81,.56,.71);
    for(const knot of knots)if(knot.w>0)lobe(knot.x,knot.y,knot.z,.35,.28,.41);
    for(let i=0;i<9;i++){
        const theta=tau*(i+random())/9;
        const dx=Math.cos(theta),dz=Math.sin(theta),dy=.92*(random()-.5);
        const reach=1.28+.89*random();
        for(let j=0;j<6;j++){
            const t=(j+.6)*reach/6,r=.57-.051*j;
            const x=t*dx+.31*(random()-.5);
            const y=t*dy+.41*(random()-.5);
            const z=t*dz+.49*(random()-.5);
            lobe(x,y,z,r*(.75+.48*random()),r*(.58+.51*random()),r*(.77+.53*random()));
        }
    }
    return grid;
}
