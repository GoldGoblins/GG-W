import {readAtlasModel,readSky} from './RelationCloudAtlasModel.js';
// Virtual catalogue for the game, wholly separate from survey measurements.
// Mixed radix, one-based public numbers. Only a single level's slot ever
// reaches a GPU integer. Decimal strings survive JSON, QML and worker hops.
const widths=[9,12,16,20,24];
const labels=['modellgrupp','modellgalax','modellfält','modellhop','modellstjärna'];
const counts=[1e9,1000,10000,10000,10000];
const tau=2*Math.PI;
const cache=new Map();

export function modelAddress(name){
    const match=/^(modellgrupp|modellgalax|modellfält|modellhop|modellstjärna) ([1-9]\d{0,24})$/.exec(name);
    if(!match)return null;
    const width=widths[labels.indexOf(match[1])];
    const value=(BigInt(match[2])-1n).toString();
    return value.length<=width?value.padStart(width,'0'):null;
}

// Seed with the full parent path (up to 20 decimal digits). No Number
// conversion of the address and no dependence on viewing or load order.
function stream(seed){
    let a=Number(seed&0xffffffffn),b=Number((seed>>32n)&0xffffffffn),
        c=Number(seed>>64n)^0xa511e9b3,d=0x9e3779b9;
    function next(){
        const t=(a+b+d)|0;
        d=d+1|0;a=b^(b>>>9);b=c+(c<<3)|0;c=((c<<21)|(c>>>11))+t|0;
        return (t>>>0)/4294967296;
    }
    for(let i=0;i<16;i++)next();
    return next;
}
// A procedural population, never inserted into survey.read(), survey.find()
// or the observation counts. Only the selected branch needs to exist.
const groupSize=32;
let procedural;
function virtualSky(){
    if(!procedural)procedural=createPopulation(readSky(readAtlasModel().field));
    return procedural;
}
export function createPopulation(sky){
    const fit={local:{...sky.local,bandwidth:[.35,.03]},
        luminous:{...sky.luminous,bandwidth:[.14,.05]}};
    const spread=sky.cluster*.4;
    function centre(group){
        const index=Math.min(15,Math.floor(16*group*groupSize/sky.count));
        const cell=sky.cells[index],rng=stream(0x56b573d100000000n+BigInt(group));
        // Sum of twelve centred uniforms has unit variance. Reject a draw
        // outside the simulated volume instead of pinning it to a shell.
        for(let attempt=0;attempt<12;attempt++){
            const c=cell.centre.map(v=>{
                let z=-6;
                for(let j=0;j<12;j++)z+=rng();
                return v+cell.sigma*z;
            });
            if(Math.hypot(...c)<2.8e10)return c;
        }
        return cell.centre;
    }
    function xyz(i,c=centre(Math.floor(i/groupSize))){
        const rng=stream(0x5e88f9a100000000n+BigInt(i));
        return c.map(v=>v+spread*(rng()+rng()+rng()-1.5));
    }
    function root(i,ly,world){
        const coord=xyz(i);
        return {index:-4000000000-i,modelOrdinal:i,xyz:coord,p:world(coord.map(v=>v*ly)),
            type:14,angle:tau*((i*.618033988749895)%1),name:'modellområde '+(i+1)};
    }
    function neighbours(o){
        const offsets=[],base=o.modelOrdinal-o.modelOrdinal%groupSize,c=centre(base/groupSize);
        let weight=0;
        for(let i=base;i<Math.min(base+groupSize,sky.count);i++){
            if(i===o.modelOrdinal)continue;
            const v=xyz(i,c).map((x,j)=>(x-o.xyz[j])/3.2e8);
            const d2=v.reduce((s,x)=>s+x*x,0);
            if(d2>=1)continue;
            weight+=1/(.01+d2);
            offsets.push([...v,weight]);
        }
        return {offsets,weight};
    }
    // A small spatial index is needed only for free flight, not direct jumps.
    // Cull each group by its exact bounding box before materializing any member.
    let centres;
    function nearest(eye,range){
        if(!centres){
            centres=new Float64Array(Math.ceil(sky.count/groupSize)*3);
            for(let j=0;j<centres.length;j+=3)centres.set(centre(j/3),j);
        }
        let best=range,hit=-1;
        for(let j=0;j<centres.length;j+=3){
            const r=best+1.5*spread;
            if(Math.abs(centres[j]-eye[0])>r||Math.abs(centres[j+1]-eye[1])>r||
                Math.abs(centres[j+2]-eye[2])>r)continue;
            const c=[centres[j],centres[j+1],centres[j+2]],base=j/3*groupSize;
            for(let i=base;i<Math.min(sky.count,base+groupSize);i++){
                const v=xyz(i,c),d=Math.hypot(v[0]-eye[0],v[1]-eye[1],v[2]-eye[2]);
                if(d<best){best=d;hit=i;}
            }
        }
        return hit;
    }
    return {count:sky.count,root,nearest,neighbours,fit};
}

// Fit a joint luminosity / colour distribution, preserving covariance.
// One distribution describes a nearby sample. The other only represents
// the luminous end seen in the spectroscopically confirmed LGGS members.
// Neither the survey selection function nor the bolometric correction is
// known here. The mixture fraction is a game prior, not a census.
const fits=new WeakMap();
export function fitLight(atlas,sources){
    if(fits.has(atlas))return fits.get(atlas);
    const nearby=[],bright=[];
    function add(rows,L,T){
        if(!Number.isFinite(L+T)||L<=0||T<1500||T>60000)return;
        rows.push([Math.log10(L),Math.log10(T)]);
    }
    const limit=25*3.2615638;
    for(const o of sources){
        if(o.row===undefined||Math.hypot(...o.p)>limit*9460730472580800)continue;
        const b=.92*Math.max(-.4,Math.min(2,o.bv));
        add(nearby,10**(.4*(4.83-o.magnitude)),4600*(1/(b+1.7)+1/(b+.62)));
    }
    const {words,f}=atlas;
    for(let i=0,k=0;i<atlas.n;i++,k+=7){
        if((words[k+5]&65535)!==513||f[k]**2+f[k+1]**2+f[k+2]**2>limit**2)continue;
        const temp=words[k+5]>>>16;
        add(nearby,(f[k+3]/695700000)**2*(temp/5772)**4,temp);
    }
    for(const [name,t] of atlas.lggs){
        const modulus=5*Math.log10((name==='andromeda'?2540000:2730000)/32.615638);
        for(let i=0;i<t.n;i++){
            if((t.flags[i]&3)!==1||t.bv[i]<-400||t.bv[i]>2000)continue;
            const b=.00092*t.bv[i];
            add(bright,10**(.4*(4.83-t.v[i]/1000+modulus)),4600*(1/(b+1.7)+1/(b+.62)));
        }
    }
    // Diagonal Gaussian KDE bandwidth in log space (Scott, d=2).
    function fit(rows){
        const n=rows.length;
        const bandwidth=[0,1].map(j=>{
            const mean=rows.reduce((s,r)=>s+r[j],0)/n;
            return Math.sqrt(rows.reduce((s,r)=>s+(r[j]-mean)**2,0)/(n-1))*n**(-1/6);
        });
        return {n,bandwidth,rows};
    }
    const fitData={local:fit(nearby),luminous:fit(bright)};
    fits.set(atlas,fitData);
    return fitData;
}

// Expected luminosity of each unresolved region. Integrate the fitted
// log-normal kernels analytically, then weight by the same mixture and
// exact integer partition used to materialise a stellar population.
// No loop over 10^24 stars. Survey completeness is not corrected here.
const sectors=new WeakMap();
export function integratedLight(atlas,sources){
    if(sectors.has(atlas))return sectors.get(atlas);
    const fit=fitLight(atlas,sources);
    const expected=({rows,n,bandwidth})=>n?
        rows.reduce((sum,row)=>sum+10**row[0],0)/n*Math.exp(.5*(Math.LN10*bandwidth[0])**2):0;
    const faint=expected(fit.local),bright=expected(fit.luminous);
    const n=atlas.nuclei.length,groups=new Uint16Array(n),richness=new Float32Array(n);
    const power=new Float64Array(n),cells=new Map(),keys=new Int32Array(n);
    // Count 320 Mly cells and smooth across their neighbours. A sparse
    // integer grid avoids a large allocation for unsurveyed regions.
    for(let i=0;i<n;i++){
        const f=atlas.f,k=7*atlas.nuclei[i];
        const key=Math.floor(f[k]/3.2e8)+256*Math.floor(f[k+1]/3.2e8)+65536*Math.floor(f[k+2]/3.2e8);
        keys[i]=key;
        cells.set(key,(cells.get(key)??0)+1);
    }
    let mean=0;
    for(let i=0;i<n;i++){
        let neighbours=0;
        for(let x=-1;x<=1;x++)for(let y=-1;y<=1;y++)for(let z=-1;z<=1;z++)
            neighbours+=(cells.get(keys[i]+x+256*y+65536*z)??0)/(1+Math.abs(x)+Math.abs(y)+Math.abs(z));
        richness[i]=Math.min(1,Math.log(neighbours)/Math.log(40));
        groups[i]=Math.ceil((counts[0]-i)/n);
        const ratio=bright?(1+richness[i])/10000:0;
        power[i]=groups[i]*1e15*(faint+(bright-faint)*ratio);
        mean+=power[i]/n;
    }
    const value={power,groups,mean,richness};
    sectors.set(atlas,value);
    return value;
}

// Estimate a local tracer gradient from observed neighbouring nuclei.
// This is an equal-weight, softened inverse-square direction, not a
// measured mass field. No missing cone is filled with catalogue rows.
function neighbourhood(atlas,root){
    const row=-root.index-1,f=atlas.f,k=row*7;
    const offsets=[];
    let weight=0;
    for(const i of atlas.nuclei){
        if(i===row)continue;
        const j=i*7,x=(f[j]-f[k])/3.2e8,y=(f[j+1]-f[k+1])/3.2e8,z=(f[j+2]-f[k+2])/3.2e8;
        const d2=x*x+y*y+z*z;
        if(d2>=1)continue;
        weight+=1/(.01+d2);
        offsets.push([x,y,z,weight]);
    }
    return {offsets,weight};
}

function makeField(parent,level,atlas,ly,world,frameFor){
    const root=parent.root??parent;
    const simulated=root.modelOrdinal!==undefined;
    const ordinal=simulated?root.modelOrdinal:atlas.ordinal[-root.index-1];
    const step=simulated?atlas.count:atlas.nuclei.length;
    const prefix=parent.address??'';
    const key=level?parent.index:'sector'+ordinal;
    let field=cache.get(key);
    if(field&&field.atlas===atlas){
        cache.delete(key);cache.set(key,field);
        return field;
    }
    const sector=sectors.get(atlas);
    const count=level?counts[level]:simulated?Math.ceil((counts[0]-ordinal)/step):sector.groups[ordinal];
    const random=stream(BigInt('1'+(prefix||String(ordinal))));
    // Neighbourhood, galaxy group, galactic disc, stellar associations,
    // individual stars. These scales are priors, not measured host sizes.
    const size=level?parent.radius:Math.min(3.2e8*ly,.18*Math.hypot(...root.p));
    const body=level?parent:{...parent,index:key,radius:size,sector:true};
    const pos=new Float32Array(count*3),light=new Float32Array(count*3);
    const tilt=parent.angle,cs=Math.cos(tilt),sn=Math.sin(tilt);
    const scatter=()=>random()+random()+random()-1.5;
    const web=level===0?(simulated?atlas.neighbours(root):neighbourhood(atlas,root)):null;
    const richness=simulated?(level?parent.richness:Math.log1p(web.offsets.length)/Math.log(groupSize)):sector.richness[ordinal];
    const fit=simulated?atlas.fit:fits.get(atlas);
    const frame=level===2?frameFor(parent):null;
    for(let i=0,k=0;i<count;i++,k+=3){
        const r=.94*random()**(level===1?.7:level===2?.76:.4);
        const h=2*random()-1,w=Math.sqrt(1-h*h);
        let theta=tau*random(),x=r*w*Math.cos(theta),y=r*h,z=r*w*Math.sin(theta);
        if(web?.weight&&random()<.78){
            const pick=random()*web.weight;
            const end=web.offsets.find(p=>p[3]>=pick);
            const along=random()*.88;
            [x,y,z]=world([end[0]*along+.075*scatter(),end[1]*along+.075*scatter(),end[2]*along+.075*scatter()]);
        }
        if(level===2&&parent.type===6&&random()<.86){
            theta=i%2*Math.PI-4.8*Math.log(.15+r)+.74*scatter();
            x=r*Math.cos(theta);y=.055*scatter();z=r*Math.sin(theta);
        }
        if(frame){
            // Invert the disc shader's two rotations in the same frame.
            const s=parent.value/1000,c=Math.sqrt(1-s*s),p=c*y+s*z;
            for(let j=0;j<3;j++)pos[k+j]=(x*cs+p*sn)*frame[0][j]+
                (-x*sn+p*cs)*frame[1][j]+(c*z-s*y)*frame[2][j];
        }else{pos[k]=level?x*cs-y*sn:x;pos[k+1]=level?y*cs+x*sn:y;pos[k+2]=z;}
        if(level<4){
            const fraction=[.016,.009,.048,.045][level]*(.55+random()*.72);
            light[k]=random()<.32?.78:1.55;
            light[k+1]=(.12+.68*random()**3)*(.9+.35*richness);
            light[k+2]=fraction;
        }else{
            const dist=fit.luminous.n&&random()<(1+richness)/10000?fit.luminous:fit.local;
            const [l,t]=dist.rows[Math.floor(random()*dist.n)];
            const theta=tau*random(),amp=Math.sqrt(-2*Math.log(random()||1e-12));
            const logL=Math.max(-6,Math.min(6,l+dist.bandwidth[0]*amp*Math.cos(theta)));
            const temp=Math.min(50000,Math.max(1800,10**(t+dist.bandwidth[1]*amp*Math.sin(theta))));
            light[k]=temp/5772;
            light[k+1]=10**(.5*logL);
            light[k+2]=light[k+1]/light[k]**2;
        }
    }
    // Tie the gas to the very same visible objects used for navigation.
    // One illuminating association per angular sector. The next level
    // uses sqrt(L) from the stellar fit instead of the association size.
    const knots=[];
    if(level===3||level===4&&parent.birthCloud){
        const strongest=new Float64Array(6);
        for(let i=0,k=0;i<count;i++,k+=3){
            const cell=Math.floor(6*(Math.atan2(pos[k+1],pos[k])/tau+1))%6;
            const score=light[k+1]*(level===3?light[k+2]:1);
            if(score>strongest[cell]){
                strongest[cell]=score;
                knots[cell]=i;
            }
        }
    }
    function point(slot){
        if(!Number.isInteger(slot)||slot<0||slot>=count)return null;
        const k=3*slot,num=level?slot:slot*step+ordinal;
        const address=prefix+String(num).padStart(widths[level]-prefix.length,'0');
        const index='-9'+level+address.padStart(24,'0');
        const local=[pos[k]*size,pos[k+1]*size,pos[k+2]*size];
        const path=(parent.path??[]).concat([local]);
        const p=parent.p.map((x,j)=>x+local[j]);
        const star=level===4;
        const radius=star?light[k+2]*695700000:light[k+2]*size;
        const value=star?Math.round(light[k]*5772):520;
        const type=[14,light[k]<1?22:6,12,13,1][level];
        const colour=value>9000?0xadcfff:value>6600?0xd9eaff:value>5100?0xffeed3:value>3850?0xffc692:0xff8552;
        // A small, deterministic young fraction for the simulated fields.
        // Preserve the address, stellar fit and every existing position.
        const birthCloud=level===3&&(knots.includes(slot)||slot%97<1+Math.floor(3*richness));
        const young=star&&!!parent.birthCloud&&value<12000&&slot%17<2+Math.floor(4*richness);
        return {address,index,path,p,root,richness,fieldIndex:key,slot,method:3,radius,type,value,young,birthCloud,
            name:labels[level]+' '+(BigInt(address)+1n),angle:(slot*2.39996+tilt)%tau,
            colour:star?colour:light[k]<1?0xffcd94:0xb6ceff,
            info:(star?(young?'ung modellstjärna':'modellstjärna')+' · cirka '+value+' K':'simulerad struktur')+
                (simulated?' · genererad ur 512-byteprofilen':' · kring @'+root.name)};
    }
    field={body,atlas,count,pos,light,point,group:level<4,galaxies:[],model:true,knots};
    if(cache.size>=14)cache.delete(cache.keys().next().value);
    cache.set(key,field);
    return field;
}
function slotFor(address,level,n){
    const num=Number(address.slice(level?widths[level-1]:0,widths[level]));
    return level?num:Math.floor(num/n);
}
export function resolveModel(address,atlas,read,ly,world,sources,frameFor){
    if(!widths.includes(address.length)||!/^\d+$/.test(address))return null;
    const simulated=!atlas?.nuclei.length;
    if(simulated)atlas=virtualSky();else integratedLight(atlas,sources);
    const n=simulated?atlas.count:atlas.nuclei.length;
    const ordinal=Number(address.slice(0,9))%n;
    let parent=simulated?atlas.root(ordinal,ly,world):read(atlas.nuclei[ordinal]);
    for(let level=0;level<5;level++){
        parent=makeField(parent,level,atlas,ly,world,frameFor).point(slotFor(address,level,n));
        if(widths[level]===address.length)return parent;
    }
}

// Descend from the nearest active nucleus, or follow an explicit route.
// This exact same set feeds the renderer, picker and floating origins.
export function modelFields(space,atlas,read,ly,eye,relative,focus,world,sources,frameFor){
    if(space.model===false)return [];
    const bound=3.2e8;
    const lock=space.guide??space.course;
    const aimed=lock?.root??lock;
    const target=lock?.address?lock:focus.address?focus:null;
    // Keep an explicitly selected nucleus throughout its approach, even
    // while other mapped regions pass closer to the camera.
    const simulated=!atlas?.nuclei.length||target?.root?.modelOrdinal!==undefined;
    if(simulated)atlas=virtualSky();
    const n=simulated?atlas.count:atlas.nuclei.length;
    let parent=simulated?target?.root:aimed&&atlas.ordinal[-aimed.index-1]>=0?aimed:target?.root;
    if(simulated&&parent?.modelOrdinal===undefined)parent=null;
    if(!parent||Math.hypot(...relative(parent,space))>bound*ly*2){
        if(Math.hypot(...eye)<5e7)return [];
        const hit=simulated?atlas.nearest(eye,bound*2):atlas.query(eye,bound*2,0,null,false,true).hit;
        if(hit<0)return [];
        parent=simulated?atlas.root(hit,ly,world):read(hit);
    }
    if(!simulated)integratedLight(atlas,sources);
    let path=target?.root.index===parent.index?target.address:'';
    const items=[];
    for(let level=0;level<5;level++){
        const radius=level?parent.radius:Math.min(bound*ly,.18*Math.hypot(...parent.p));
        const centre=relative(parent,space).map(x=>x/radius),d=Math.hypot(...centre);
        const threshold=level>1?3.5:2;
        if(d>threshold)break;
        const field=makeField(parent,level,atlas,ly,world,frameFor);
        const t=Math.min(1,threshold-d);
        items.push({o:field.body,field,centre,d,weight:t*t*(3-2*t)});
        if(level===4)break;
        const pos=field.pos;
        const reach=level>=1?3.5:2;
        let slot=-1,best=Infinity;
        if(path.length>=widths[level])slot=slotFor(path,level,n);
        if(slot<0||Math.hypot(centre[0]+pos[3*slot],centre[1]+pos[3*slot+1],
            centre[2]+pos[3*slot+2])>reach*field.light[3*slot+2]){
            path='';
            for(let i=0;i<pos.length;i+=3){
                const x=centre[0]+pos[i],y=centre[1]+pos[i+1],z=centre[2]+pos[i+2];
                const score=(x*x+y*y+z*z)/(field.light[i+2]**2);
                if(score<best){best=score;slot=i/3;}
            }
            if(best>=reach*reach)break;
        }
        parent=field.point(slot);
    }
    return items;
}


// DR1 shares this model's local fields, light buffers and picking. Public
// ordinals are release-local ranks, never made-up DESI TARGETIDs. The first
// ranks point back to direct observations. Others reconstruct positions
// inside occupied bins, preserving the observed multiplicity in each bin.
const tiles=new Map();
const shellWidth=s=>s<64?2.5e8:s<112?32e9/48:1040;
function shellRange(s){
    if(s===128)return [5e6,75e6]; // insufficient redshift for a depth
    if(s===129)return [3000,17000]; // no usable stellar parallax
    const width=shellWidth(s),lo=(s<64?s:s<112?s-64:s-112)*width;
    const min=s<112?1.4e7:100;
    return [Math.max(lo,min),lo+width-Math.max(lo,min)];
}
function skyRay(a,b,r){
    const c=r*Math.cos(b);
    return [c*Math.cos(a),c*Math.sin(a),r*Math.sin(b)];
}
function tileGeometry(dr,tile){
    const s=Math.floor(tile/dr.stride),square=tile%dr.stride;
    const [near,span]=shellRange(s);
    const step=Math.PI/dr.lat,a=step*4*(square%(dr.lat/2));
    const b=step*4*Math.floor(square/(dr.lat/2))-tau/4;
    const r=near+span*.5;
    return {s,near,span,step,a,b,r,centre:skyRay(a+2*step,b+2*step,r),
        radius:Math.hypot(.5*span,3*step*(near+span))};
}
function tileField(atlas,tile,ly,world,sources){
    const dr=atlas.dr1;
    let field=tiles.get(tile);
    if(field?.atlas===atlas){
        tiles.delete(tile);tiles.set(tile,field);
        return field;
    }
    const {s,near,span,step,a,b,centre,radius}=tileGeometry(dr,tile);
    const first=dr.prefix[tile],count=dr.prefix[tile+1]-first;
    const star=s>=112&&s!==128,qso=s>=64&&s<112;
    const key='dr1-'+tile,size=ly*radius;
    const body={p:world(centre).map(x=>x*ly),radius:size,index:key,drTile:true};
    const pos=new Float32Array(count*3),light=new Float32Array(count*3);
    const random=stream(BigInt(tile)+0x44523100000000n);
    const fit=star?fitLight(atlas,sources).local:null;
    let k=0;
    for(let i=0;i<16;i++){
        const n=dr.count(tile*16+i);
        const lon=a+(i%4)*step,lat=b+Math.floor(i/4)*step;
        const low=Math.sin(lat),width=Math.sin(lat+step)-low;
        for(let j=0;j<n;j++,k+=3){
            const xyz=skyRay(lon+random()*step,Math.asin(low+width*random()),near+span*random());
            const local=world(xyz.map((v,l)=>(v-centre[l])/radius));
            pos.set(local,k);
            if(star){
                const [l,t]=fit.rows[Math.floor(random()*fit.n)];
                light[k]=10**t/5772;
                light[k+1]=10**(.5*l);
                light[k+2]=light[k+1]/light[k]**2;
            }else{
                light[k]=qso?1.6:.74+random()*.46;
                light[k+1]=.12+.46*random()**3;
                light[k+2]=(qso?45000:14000+52000*random())/radius;
            }
        }
    }
    function point(slot){
        if(!Number.isInteger(slot)||slot<0||slot>=count)return null;
        const i=slot*3,number=first+slot+1;
        const value=star?Math.round(light[i]*5772):520;
        const p=body.p.map((x,j)=>x+pos[i+j]*size);
        const colour=star?(value>7000?0xc0ddff:value>4800?0xffeed3:0xffae72):qso?0xb6e5ff:0xffdba8;
        const depth=s>=128?'djup saknas · antaget avstånd':star?'avståndsintervall från parallax':'avståndsintervall från rödförskjutning';
        return {name:'DR1 '+number+' (trolig)',index:-(2**48+number),dr1:number,tile,fieldIndex:key,slot,p,
            type:star?1:qso?9:6,value,method:3,colour,angle:number*2.39996%tau,
            drHost:qso?light[i+2]*radius:0,radius:star?light[i+2]*695700000:qso?2953.34e8:light[i+2]*size,
            info:'DESI DR1 · modellerad position inom mätcell · '+(180/dr.lat).toFixed(2)+'° per led · '+depth+
                (s>=128?'':' '+Math.round(near).toLocaleString('sv-SE')+'–'+Math.round(near+span).toLocaleString('sv-SE')+' ljusår')};
    }
    field={body,atlas,count,pos,light,point,group:!star,galaxies:[],dr1:true};
    if(tiles.size>=10)tiles.delete(tiles.keys().next().value);
    tiles.set(tile,field);
    return field;
}

export function dr1Object(number,atlas,read,ly,world,sources){
    const dr=atlas?.dr1;
    if(!dr||!Number.isInteger(number)||number<1||number>dr.total)return null;
    if(number<=dr.direct.length)return read(atlas.baseCount+dr.direct[number-1]);
    const tile=dr.tileOf(number);
    return tileField(atlas,tile,ly,world,sources).point(number-dr.prefix[tile]-1);
}

export function dr1Fields(atlas,eye,lock,focus,ly,world,sources){
    const dr=atlas?.dr1;
    if(!dr)return [];
    const r=Math.hypot(...eye);
    const aimed=lock?.root??lock,here=focus.root??focus;
    const active=aimed?.tile??here.tile;
    if((r<100||r>34e9)&&active===undefined)return [];
    const result=[];
    function include(tile,forced=false,inside=false){
        if(dr.prefix[tile+1]===dr.prefix[tile]||result.some(x=>x.tile===tile))return;
        const {centre,radius}=tileGeometry(dr,tile);
        const offset=centre.map((v,i)=>(v-eye[i])/radius);
        const d=Math.hypot(...offset);
        if(d>=2.2&&!forced)return;
        const t=forced?1:Math.min(1,2.2-d);
        result.push({tile,d,centre:world(offset),weight:t*t*(3-2*t),rank:forced?-2:inside?-1:d});
    }
    if(aimed?.tile!==undefined)include(aimed.tile,true);
    const cols=dr.lat/2,rows=dr.lat/4;
    const longitude=Math.floor((Math.atan2(eye[1],eye[0])/tau+1)%1*cols);
    const latitude=Math.min(rows-1,Math.floor((Math.atan2(eye[2],Math.hypot(eye[0],eye[1]))/Math.PI+.5)*rows));
    function around(s){
        const [start,width]=shellRange(s);
        const inside=r>=start&&r<start+width;
        for(let y=Math.max(0,latitude-1);y<=Math.min(rows-1,latitude+1);y++)
            for(let x=-1;x<=1;x++)include(s*dr.stride+y*cols+(cols+longitude+x)%cols,false,inside&&x===0&&y===latitude);
    }
    const shells=(base,n)=>{
        const i=Math.floor(r/shellWidth(base));
        for(let j=Math.max(0,i-1);j<=Math.min(n-1,i+1);j++)around(base+j);
    };
    if(r>1e7&&r<34e9){shells(0,64);shells(64,48);if(r<9e7)around(128);}
    if(r>100&&r<22000){shells(112,16);if(r>2000)around(129);}
    return result.sort((a,b)=>a.rank-b.rank).slice(0,3).map(item=>{
        const field=tileField(atlas,item.tile,ly,world,sources);
        return {...item,o:field.body,field};
    });
}
