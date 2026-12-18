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
    const ordinal=atlas.ordinal[-root.index-1],step=atlas.nuclei.length;
    const prefix=parent.address??'';
    const key=level?parent.index:'sector'+ordinal;
    let field=cache.get(key);
    if(field&&field.atlas===atlas){
        cache.delete(key);cache.set(key,field);
        return field;
    }
    const sector=sectors.get(atlas);
    const count=level?counts[level]:sector.groups[ordinal];
    const random=stream(BigInt('1'+(prefix||String(ordinal))));
    // Neighbourhood, galaxy group, galactic disc, stellar associations,
    // individual stars. These scales are priors, not measured host sizes.
    const size=level?parent.radius:Math.min(3.2e8*ly,.18*Math.hypot(...root.p));
    const body=level?parent:{...parent,index:key,radius:size,sector:true};
    const pos=new Float32Array(count*3),light=new Float32Array(count*3);
    const tilt=parent.angle,cs=Math.cos(tilt),sn=Math.sin(tilt);
    const scatter=()=>random()+random()+random()-1.5;
    const web=level===0?neighbourhood(atlas,root):null;
    const richness=sector.richness[ordinal];
    const fit=fits.get(atlas);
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
        return {address,index,path,p,root,richness,fieldIndex:key,slot,method:3,radius,type,value,
            name:labels[level]+' '+(BigInt(address)+1n),angle:(slot*2.39996+tilt)%tau,
            colour:star?colour:light[k]<1?0xffcd94:0xb6ceff,
            info:(star?'modellstjärna · cirka '+value+' K':'simulerad struktur')+' · kring @'+root.name};
    }
    field={body,atlas,count,pos,light,point,group:level<4,galaxies:[],model:true};
    if(cache.size>=14)cache.delete(cache.keys().next().value);
    cache.set(key,field);
    return field;
}
function slotFor(address,level,n){
    const num=Number(address.slice(level?widths[level-1]:0,widths[level]));
    return level?num:Math.floor(num/n);
}
export function resolveModel(address,atlas,read,ly,world,sources,frameFor){
    if(!atlas?.nuclei.length||!widths.includes(address.length))return null;
    integratedLight(atlas,sources);
    const n=atlas.nuclei.length;
    let parent=read(atlas.nuclei[Number(address.slice(0,9))%n]);
    for(let level=0;level<5;level++){
        parent=makeField(parent,level,atlas,ly,world,frameFor).point(slotFor(address,level,n));
        if(widths[level]===address.length)return parent;
    }
}

// Descend from the nearest active nucleus, or follow an explicit route.
// This exact same set feeds the renderer, picker and floating origins.
export function modelFields(space,atlas,read,ly,eye,relative,focus,world,sources,frameFor){
    if(!atlas?.nuclei.length||space.model===false)return [];
    const bound=3.2e8;
    const lock=space.guide??space.course;
    const aimed=lock?.root??lock;
    const target=lock?.address?lock:focus.address?focus:null;
    // Keep an explicitly selected nucleus throughout its approach, even
    // while other mapped regions pass closer to the camera.
    let parent=aimed&&atlas.ordinal[-aimed.index-1]>=0?aimed:target?.root;
    if(!parent||Math.hypot(...relative(parent,space))>bound*ly*2){
        if(Math.hypot(...eye)<5e7)return [];
        const {hit}=atlas.query(eye,bound*2,0,null,false,true);
        if(hit<0)return [];
        parent=read(hit);
    }
    integratedLight(atlas,sources);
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
        if(path.length>=widths[level])slot=slotFor(path,level,atlas.nuclei.length);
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

