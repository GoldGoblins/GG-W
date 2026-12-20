// The cartographic sample names its provenance at every level. Chemical
// examples describe phases compatible with a substrate, not an assay of
// each individual grain. Do not assign matter to a coordinate in vacuum.
import {surfaceSample,turn,PI,cap,ramp,bound,vadd,vmul,norm,unit,global} from './RelationCloudChartSpace.js';
import {vegetated,localCover,coverName} from './RelationCloudLandCover.js';
import {nucleosome,localAtom} from './RelationCloudChromatin.js';
import {nuclide} from './RelationCloudAtoms.js';
import {waterSample} from './RelationCloudBonds.js';
import {localPhase,clusterTime,bohrRadius,stringAt} from './RelationCloudMicro.js';
import {proton,hbarC,supportedQ} from './RelationCloudQuarks.js';
import {planckLength,widthText} from './RelationCloudScale.js';
import {earthWater} from './RelationCloudCosmos.js';
import {microRelief,envelope} from './RelationCloudSurface.js';

const palette={P:'#ffbc4c',S:'#fff46c',Si:'#ffd494',O:'#ff887f',H:'#cafbff',Ca:'#9cc2ff',C:'#94ccde',Na:'#a9a0ff',
    Cl:'#91e996',Fe:'#ffb289',N:'#83c8ff',He:'#f5dfc3',Cu:'#ff977d'};
const substances={
    water:['H₂O','O','Vattenpar'],quartz:['SiO₂','Si','α-kvarts'],lime:['CaCO₃','Ca','Kalciumkarbonat'],
    leaf:['DNA','P','Bladvävnad'],
    timber:['(C₆H₁₀O₅)ₙ','C','Cellulosa i växtfiber'],gas:['H₂ + He','H','Vätgas och helium'],
    star:['H + He','H','Plasma'],iron:['Fe','Fe','Järn'],co2:['CO₂','C','Koldioxid'],
    air:['N₂ + O₂','N','Luft'],copper:['Cu','Cu','Koppar'],unknown:['','H','Referensprov · väte']
};
export function exampleName(type){return substances[type]?.[2]??'Materialprov';}
export function materialAt(sc,extract=null){
    const o=sc.body,q={},h=sc.surface?surfaceSample(sc)(sc.up,.0002,q):0;
    let type='unknown',source='Okänd sammansättning',grain=q.material?.grain??.00052;
    const label=q.material?.name??'';
    if(extract){
        type=extract.kind;source=extract.source;
    }else if(sc.focus?.building){
        type=sc.body.index===0?'timber':'unknown';source='Byggnad · materialexempel';
    }else if(sc.surface){
        const meta={},k=sc.cover?localCover(sc.cover,sc.up,meta):0;
        if(q.water||label==='Is'){type='water';source=label==='Is'?label:q.water<0?'Havsvatten':'Inlandsvatten';}
        else if(meta.valid&&!meta.coarse&&vegetated(k)){
            type='leaf';source=coverName(k)+' · CGLS 2019 · bladexempel';
        }
        else if(/Karbonat/.test(label)){type='lime';source=label;}
        else if(label==='Torv'){type='timber';source=label;}
        else if(q.lagoon){type='quartz';source='Strand · sand';}
        else if(q.home){type='quartz';source='Mark · mineralexempel';}
        else if(label&&label!=='Ospecificerat underlag'&&o.name==='jorden'){
            type='quartz';source=label+' · mineralexempel';
        }else source=label||'Mark · okänd sammansättning';
    }else if(!sc.dist||sc.dist<=o.radius*1.001){
        if(o.type===1){source=cap(o.name);type='star';}
        else if(envelope(o)){source=cap(o.name);type='gas';}
        else source=cap(o.name)+' · okänt inre';
    }else source='Ingen lokal materialmätning';
    if(!Object.hasOwn(substances,type))type='unknown';
    const [formula,element,example]=substances[type];
    return {type,source,formula,example,grain,element,saline:type==='water'&&q.water<0,
        height:h,description:example+' '+formula+(type==='unknown'?'':' · modell')};
}
// P3₂21. Expand the two asymmetric sites with the threefold screw, then
// repeat in the hexagonal basis. A bridging O has two Si neighbours.
let lattice;
export function quartzSample(){
    if(lattice)return lattice;
    const sites=[],atoms=[],edges=[];
    const x=.4133,y=.2672,z=.1188;
    for(let [a,b,c,s] of [[.4697,0,0,'Si'],[x,y,z,'O'],[x-y,-y,-z,'O']]){
        for(let i=0;i<3;i++){
            sites.push([a,b,c-Math.round(c),s]);
            [a,b,c]=[-b,a-b,c+2/3];
        }
    }
    for(let i=-4;i<=4;i++)for(let j=-4;j<=4;j++)for(let k=-3;k<=3;k++)
        for(const [a,b,c,s] of sites){
            const dx=i+a-.4697,dy=j+b;
            const p=[4.9137*(dx-.5*dy),5.4047*(k+c),4.9137*Math.sqrt(.75)*dy];
            if(norm(p)<13.7)atoms.push({p,s});
        }
    atoms.sort((a,b)=>norm(a.p)-norm(b.p));
    for(let i=0;i<atoms.length;i++)if(atoms[i].s==='Si')
        for(let j=0;j<atoms.length;j++)if(atoms[j].s==='O'&&norm(vadd(atoms[i].p,atoms[j].p,-1))<1.68)
            edges.push([i,j]);
    return lattice={atoms,edges};
}
let sample;
export function motif(mat,space,time=0){
    const t=mat.type;
    if(t==='leaf')return nucleosome();
    if(t==='quartz')return quartzSample();
    const atoms=[],edges=[];
    const add=(s,p,link=-1)=>{if(link>=0)edges.push([link,atoms.length]);atoms.push({s,p});};
    if(t==='star'){
        add('H',[0,0,0]);add('He',[2.89,0,0]);
    }else if(t==='water'){
        const site=earthWater(space);
        const temp=bound(site?.normal?.actual!=null?273.15+site.normal.actual:mat.source==='Is'?266:293,1,999);
        const salt=site?.salinity>0||mat.saline;
        if(!sample||sample.kelvin!==temp||sample.salt!==salt)sample=waterSample(temp,salt);
        const {duration,positions,stride}=sample;
        const u=Math.abs(clusterTime(space,time,duration))%(duration*2);
        const frame=(duration-Math.abs(duration-u))*(positions.length/stride-1)/duration;
        const a=Math.floor(frame),b=Math.ceil(frame),k=frame-a;
        for(let j=0;j<stride;j+=3){
            const v=[0,1,2].map(n=>(1-k)*positions[a*stride+j+n]+k*positions[b*stride+j+n]);
            const i=j/3;
            add(['O','H','H','O','H','H','Na','Cl'][i],v,i<6&&i%3?i-i%3:-1);
        }
    }else if(t==='lime'){
        add('Ca',[0,0,0]);add('C',[2.9,0,0]);
        for(let j=0;j<3;j++)add('O',[2.9+1.28*Math.cos(turn*j/3),1.28*Math.sin(turn*j/3),0],1);
    }else if(t==='timber'){
        // One anhydroglucose repeat unit, schematic connectivity. The
        // bridging oxygen continues to the adjacent repeat, omitted here.
        for(let j=0;j<6;j++)add(j===5?'O':'C',[1.38*(Math.cos(j*turn/6)-1),.29*((j%2)*2),1.38*Math.sin(j*turn/6)],j-1);
        edges.push([5,0]);
        add('C',vadd(atoms[4].p,[.02,.04,-1.51]),4);
        for(const j of [0,1,2,6]){
            const p=vadd(atoms[j].p,[0,j%2?1.41:-1.41,0]);
            add('O',p,j);
            if(j!==0)add('H',vadd(p,[.89,.34,0]),atoms.length-1);
        }
        for(const j of [0,1,2,3,4,6,6])
            add('H',vadd(atoms[j].p,[Math.cos(j)*.73,j===6&&atoms.length===20?-.76:j%2?-.76:.76,Math.sin(j)*.29]),j);
    }else if(t==='co2'){
        add('C',[0,0,0]);add('O',[1.16,0,0],0);add('O',[-1.16,0,0],0);
    }else if(t==='gas'||t==='air'){
        add(mat.element,[0,0,0]);add(mat.element,[t==='gas'?.74:1.10,0,0],0);
        if(t==='air'){add('O',[1,1,3.8]);add('O',[1,2.21,3.8],2);}
        else add('He',[1,1,3.8]);
    }else if(t==='iron'||t==='copper'){
        const a=t==='iron'?2.866:3.615;
        for(let i=-3;i<=3;i++)for(let j=-3;j<=3;j++)for(let k=-3;k<=3;k++){
            if(t==='iron'?((i^j)|(j^k))&1:(i+j+k)&1)continue;
            add(mat.element,vmul([i,j,k],a/2));
        }
    }else add(mat.element,[0,0,0]);
    return {atoms,edges};
}

function balls(f,mat,opacity){
    const {front:ctx,line,dot,full,w,px}=f;
    const {atoms,edges}=motif(mat,f.sc.space,f.instant.scene);
    const scale=1e-10/w,size=px*scale;
    // Keep an actual coordination shell in focus as the horizon shrinks.
    // Fade distant atoms and their bonds together, including along Z.
    const active=f.chosen?.index;
    const id=mat.type==='leaf'?localAtom(f.chosen,f.element):atoms[active]?.s===f.element?active:atoms.findIndex(a=>a.s===f.element);
    f.site=id>=0?id:undefined;
    const origin=atoms[id]?.p??[0,0,0];
    const directions=[],weights=[];
    for(const a of atoms){
        if(mat.type==='leaf'&&(Math.abs(a.p[0]-origin[0])*scale>.48||
            Math.abs(a.p[1]-origin[1])*scale>.48||Math.abs(a.p[2]-origin[2])*scale>.48)){
            directions.push(null);weights.push(0);continue;
        }
        const p=vmul(vadd(a.p,origin,-1),scale);
        directions.push(f.project(p));
        weights.push(1-ramp(.275,.48,norm(p)));
    }
    const draw=[];
    for(const [a,b] of edges){
        const p=directions[a],q=directions[b],wt=Math.min(weights[a],weights[b]);
        if(wt<.005)continue;
        const z=(p[2]+q[2])*.5;
        draw.push([z,()=>line(ctx,[p,q],'#b3d5d9',opacity*wt*bound(.7+z,.26,.88),bound(size*.072,.6,5))]);
    }
    for(const [i,atom] of atoms.entries()){
        if(weights[i]<.005)continue;
        const p=directions[i],{s}=atom,clr=palette[s]??palette.H;
        const r=bound(size*(s==='H'?.18:s==='O'?.29:.41),.8,px*.32);
        if(p[0]<-r||p[0]>f.W+r||p[1]<-r||p[1]>f.H+r)continue;
        const a=opacity*weights[i]*bound(.84+p[2]*1.3,.24,1);
        if(f.sphere&&opacity>.01){
            f.sphere(vmul(vadd(atom.p,origin,-1),scale),r/px,clr);
            f.hits.unshift({p,r,item:{atom:s,index:i,material:mat.type}});
            continue;
        }
        draw.push([p[2]+.045,()=>{
            if(i===id)f.glow(ctx,p,r*1.52,clr,a*.56);
            const g=ctx.createRadialGradient(p[0]-.29*r,p[1]-.34*r,.01*r,p[0],p[1],r);
            g.addColorStop(0,'#ffffff');g.addColorStop(.42,clr);g.addColorStop(1,'#0c2739');
            dot(ctx,p,r,g,a);
            if(a>.33)f.hits.unshift({p,r,item:{atom:s,index:i,material:mat.type}});
            if(full&&r>10&&a>.55){
                ctx.globalAlpha=a;ctx.fillStyle='#061728';ctx.font='bold 12px Consolas, monospace';
                ctx.fillText(s,p[0]-ctx.measureText(s).width/2,p[1]+4);ctx.globalAlpha=1;
            }
        }]);
    }
    draw.sort((x,y)=>x[0]-y[0]);
    for(const [,render] of draw)render();
}
function density(f,atom,rms,alpha,colour,atomic){
    const {front:ctx,project,px,dot,full,line,w}=f;
    const size=rms/w;
    const particles=full?2150:520;
    for(let i=1;i<=particles;i++){
        // Deterministic equal-solid-angle sampling. The nuclear scale is a
        // Gaussian fitted to the tabulated rms charge radius; the atomic
        // reference for H uses the hydrogenic 1s distribution.
        const theta=i*2.39996323,y=1-2*(i*.7373687564%1),d=Math.sqrt(1-y*y);
        const n=[d*Math.cos(theta),y,d*Math.sin(theta)];
        const a=(i*.41421356)%1,b=(i*.569840296)%1,c=(i*.324717957)%1;
        const q=atomic&&atom.z===1?-.5*Math.log(a*b*c):
            Math.sqrt((-2*Math.log(a)-2*Math.log(b)*Math.cos(c*turn)**2)/3);
        const k=atomic&&atom.z>1?1+(i%Math.min(4,Math.ceil(Math.sqrt(atom.z/2))))*.86:1;
        const xyz=vmul(n,q*size*k);
        if(f.particle){f.particle(xyz,colour,alpha);continue;}
        const p=project(xyz);
        if(Math.abs(p[2])<1.6)dot(ctx,p,full?1.12:.94,colour,alpha*bound(.45+p[2],.2,.89));
    }
    const p=f.project([0,0,0]);
    f.glow(ctx,p,Math.min(f.px*.43,Math.max(4,size*px*1.2)),colour,.41*alpha);
    if(atomic)dot(ctx,p,3.8,'#ffb866',alpha);
    if(!atomic&&size<.82)for(const y of [-.7,-.36,0,.36,.7]){
        const v=[];
        for(let i=0;i<=72;i++){
            const t=turn*i/72,r=Math.sqrt(1-y*y)*size;
            v.push(project([r*Math.cos(t),y*size,r*Math.sin(t)]));
        }
        line(ctx,v,colour,alpha*.44);
    }
}
function partons(f,opacity,Q){
    const {front:ctx,project,full,line}=f;
    const a=bound(Q,1.295,100000);
    const rows=[['g','#ffcb80','g'],['u','#64edeb','u'],['d','#abb0ff','d']];
    for(const [j,[code,clr,label]] of rows.entries()){
        const chart=[];
        for(let i=0;i<=92;i++){
            const p=proton(10**(i/23-4),a);
            const x=i/92-.48,y=.085*Math.log1p(Math.max(0,p[code]));
            const z=.2*(j-1);
            const point=project([x,y-.122,z]);chart.push(point);
            if(i%4===0)line(ctx,[point,project([x,-.122,z])],clr,opacity*.31);
        }
        line(ctx,chart,clr,opacity,1.7);
        if(full){
            ctx.globalAlpha=opacity;ctx.font='14px Consolas,monospace';ctx.fillStyle=clr;
            ctx.fillText(label,chart[0][0]-10,chart[0][1]-5);ctx.globalAlpha=1;
        }
    }
}
function stringDiagram(f,opacity){
    const t=localPhase(f.sc.space,f.instant.scene,true);
    if(f.loop){f.loop(t,opacity);return;}
    const {front:ctx,line,project}=f;
    for(let j=12;j>=0;j--){
        const v=[];
        for(let i=0;i<=128;i++)v.push(project(vmul(stringAt(turn*i/128,t-.038*j).p,.61)));
        line(ctx,v,j?'#5394d7':'#6ef4ef',opacity*(j?(1-j/13)*.38:1),j?.9:2.1);
        if(!j)f.glow(ctx,v[0],14,'#ffd57e',opacity*.8);
    }
}
export function specimen(f,state){
    const {front:ctx,w,sc}=f;
    const mat=f.sampleMaterial??materialAt(sc,sc.focus?.extract);
    f.leaf=mat.type==='leaf'&&(w<.089||sc.focus?.extract?.kind==='leaf');
    f.material=mat.source+(mat.formula?' · '+mat.formula:'');
    if(!f.leaf&&mat.type==='leaf'&&!sc.focus?.extract&&f.coverLabel)f.material=f.coverLabel;
    if(w>.0018&&(!f.leaf||w>=.089))return;
    const samples={leaf:['P','O','C','N','S'],water:mat.saline?['O','H','Na','Cl']:['O','H'],quartz:['Si','O'],
        lime:['Ca','C','O'],timber:['C','H','O'],star:['H','He'],air:['N','O'],
        co2:['C','O'],gas:['H','He']};
    f.samples=samples[mat.type]??[mat.element];
    f.medium=mat.type;
    f.element=f.chosen?.material===mat.type&&f.samples.includes(f.chosen.atom)?f.chosen.atom:mat.element;
    const atom=nuclide(f.element);
    const log=Math.log10(w);
    const fade=(a,b)=>ramp(a,b,log);
    const molecular=(f.leaf?fade(-8.39,-8.84):fade(-6.48,-9.04))*fade(-9.85,-9.47);
    const atomic=fade(-9.46,-9.86)*fade(-12.15,-10.95);
    const nuclear=fade(-12,-13.7)*fade(-16.55,-15.08);
    const qcd=fade(-15.27,-16.31)*fade(-21.86,-20.3);
    const strings=fade(-20.45,-22);
    const Q=hbarC/w;
    f.info=mat.source;
    f.description=mat.description;
    if(f.leaf){
        if(log< -7.25)f.site=localAtom(f.chosen,f.element);
        const [title,note]=log> -3.58?
            ['Bladyta','Bladnerver och klyvöppningar · formexempel']:
            log> -4.72?['Bladcell','Cellväggar, vakuol, kloroplaster och cellkärna · modell']:
            log> -5.88?['Cellkärna','Kärnhölje, nukleol och kromatin · modell']:
            log> -7.20?['Kromatin','Schematisk packning av DNA runt histoner']:
            ['Nukleosom · 1KX5','Röntgendiffraktion · referensstruktur, 1,9 Å'];
        f.info=title;
        f.description=note;
    }
    if(log> -8.57&&!f.grain&&!f.leaf){
        const alpha=fade(-2.78,-3.3)*fade(-9.3,-8.25);
        if(mat.type==='unknown')f.description='Inga belagda lokala beståndsdelar. Atomjämförelsen använder väte.';
        if(!['unknown','star','gas','air'].includes(mat.type)){
            // Re-sample the same size-dependent roughness field. Below
            // atlas resolution this is a schematic surface, not a scan.
            const seed=sc.body.index*17+2,h=Math.min(1,mat.grain/w);
            const u=vmul(sc.up,sc.body.radius),water=mat.type==='water';
            for(let i=0;i<=35;i++){
                const v=[];
                for(let j=0;j<=60;j++){
                    const x=j/60-.5,z=i/35-.5;
                    const d=w/Math.max(1e-7,mat.grain);
                    const y=water?.013*Math.sin(13*x+4*z)*Math.cos(z*11):
                        (microRelief(u[0]+x*w,u[1],u[2]+z*w,seed,w/55,mat.grain)-
                        microRelief(u[0],u[1],u[2],seed,w/55,mat.grain))/w;
                    v.push(f.project([x,bound(y,-.16,.16),z]));
                }
                f.line(ctx,v,water?'#4eddec':'#f9c779',alpha*(i%4?.47:.91));
            }
        }
        f.description+=' · längdjämförelse, lokal mikrostruktur okänd';
    }
    if(f.grain&&!f.leaf)f.description+=' · modellerad yta, lokal mikrostruktur okänd';
    if(molecular>.01){
        balls(f,mat,molecular);
        if(log<=-8.57)f.description+=f.primary?' · klicka för att välja en atom':' · välj en atom eller dubbelklicka för att förstora';
    }
    if(atomic>.01)density(f,atom,bohrRadius,atomic,'#73defc',true);
    if(nuclear>.01&&atom.r)density(f,atom,atom.r*1e-15,nuclear,'#ffbd73',false);
    if(qcd>.01)partons(f,qcd,Q);
    if(strings>.01)stringDiagram(f,strings);
    if(log< -21.15){
        f.info='Nambu–Goto · hypotes';
        f.description='Klassisk slinga i vald skala · ingen uppmätt sträng. '+Number((w/planckLength).toPrecision(3))+' Plancklängder';
    }else if(log< -15.75){
        f.info='Proton · CT18LO';
        f.description='x från 10⁻⁴ till 1 · log(1 + xf) för g, u, d · '+
            (supportedQ(Q)?'Q ≈ '+Number(Q.toPrecision(3))+' GeV':'referens vid närmaste tabellgräns');
    }else if(log< -11.71){
        f.info=atom.id+' · kärna';
        f.description=atom.z+' protoner · '+atom.n+' neutroner · '+(atom.r?'rms '+atom.r+' fm · modell':'radie okänd');
    }else if(log< -9.69){
        f.info=atom.id+' · '+atom.name;
        f.description=atom.z+' elektroner i neutral atom · '+(atom.z===1?'vätets 1s':'schematisk elektronsky');
    }
}
