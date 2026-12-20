// A single nested comoving field. The camera only queries this history.
// The survey, learned conditional expectation, realization and spread are
// separate quantities. None of the generated coordinates is a catalogue fix.
import {webLevels} from './RelationCloudWebData.js';
import {kappa,mask,skyFraction} from './RelationCloudLensing.js';
import {census,measured} from './RelationCloudLocalGalaxies.js';
import {expansion,emission,ageLabel,epochOf,omegaM,omegaB,Mpc,light} from './RelationCloudCosmology.js';
import {side,size,meshSystem,evolveMesh,gridStates,meshMass,stepOf,meshTime} from './RelationCloudParticleMesh.js';

const ly=Mpc/3.261563777e6;
const clip=(x,l=0,h=1)=>Math.max(l,Math.min(x,h));
const decode=x=>{
    if(Uint8Array.fromBase64)return Uint8Array.fromBase64(x);
    const s=atob(x),a=new Uint8Array(s.length);
    for(let i=0;i<a.length;i++)a[i]=s.charCodeAt(i);
    return a;
};
const fmt=(x,n=4)=>x==null?'—':(Math.abs(x)<.001&&x!==0||Math.abs(x)>1e8)?
    x.toExponential(n-1).replace('.',','):x.toLocaleString('sv-SE',{maximumSignificantDigits:n});
const galactic=[[-.05487556,-.87343709,-.48383502],[.49410943,-.44482963,.74698224],
    [-.86766615,-.19807637,.45598378]];
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const ray=(ra,d)=>[Math.cos(ra)*Math.cos(d),Math.sin(ra)*Math.cos(d),Math.sin(d)];
const rad=Math.PI/180;
const width=webLevels[0].width,plane=width**3;
export const fieldRadius=webLevels[0].extent;
let sky,lensMask,catalogue;
export function lensChart(){
    if(!sky){sky=new Int16Array(decode(kappa).buffer);lensMask=decode(mask);}
    const v=new Uint8Array(sky.length);
    for(let i=0;i<v.length;i++)v[i]=lensMask[i]>=184?clip(Math.round(128+sky[i]/13),1,255):0;
    return v;
}
export function lineOfSight(dir){
    if(!sky)lensChart();
    const [x,y,z]=galactic.map(row=>dot(row,dir));
    const i=Math.floor((Math.atan2(y,x)/(2*Math.PI)+1)*512)%512;
    const j=clip(Math.floor((Math.atan2(z,Math.hypot(x,y))/Math.PI+.5)*256),0,255);
    const k=j*512+i;
    return {kappa:lensMask[k]>=184?sky[k]*1e-5:null,support:lensMask[k]/255};
}
const dipole=ray(264.021*rad,48.253*rad);
const vSun=[0,1,2].map(k=>369.82*dot(dipole,galactic.map(row=>row[k])));
export function localSurvey(){
    if(catalogue)return catalogue;
    const book=new DataView(decode(census).buffer),n=book.byteLength/30;
    const points=new Float32Array(3*n);
    const vel=new Float64Array(n);
    let known=0;
    for(let i=0;i<n;i++){
        const j=30*i,r=ray(book.getInt32(j,true)*1e-5*rad,book.getInt32(j+4,true)*1e-5*rad);
        const cz=book.getInt32(j+8,true),c=light/1e3;
        const z=vel[i]=(1+cz/c)*(1+dot(vSun,r)/c)/Math.sqrt(1-(369.82/c)**2)-1;
        if(cz< -2000||!(z>0&&z<.12))continue;
        const d=expansion(1/(1+z)).comoving*Mpc/ly;
        for(let l=0;l<3;l++)points[i*3+l]=d*r[l];
        known++;
    }
    function read(i){
        if(!Number.isInteger(i)||i<0||i>=n)return null;
        const j=30*i,cz=book.getInt32(j+8,true),err=book.getInt16(j+12,true);
        const name=new TextDecoder().decode(new Uint8Array(book.buffer,j+14,16)).replaceAll('\0','');
        const xyz=points.slice(3*i,3*i+3);
        return {ra:book.getInt32(j,true)*1e-5,dec:book.getInt32(j+4,true)*1e-5,
            name,cz:cz< -2000?null:cz,err:err<0?null:err,z:cz< -2000?null:vel[i],
            xyz:xyz.some(x=>x!==0)?Array.from(xyz):null};
    }
    return catalogue={n,known,measured,points,read};
}

let context;
export function cosmicField(){
    if(context)return context;
    const seeds=[],texture=new Uint8Array(4*plane*webLevels.length);
    for(const [j,l] of webLevels.entries()){
        if(l.width!==width||l.extent!==fieldRadius/8**j||width!==5*side)throw Error('nested web geometry');
        const b=decode(l.data),v=new Float64Array(size);
        let source=0,cell=j*plane;
        for(let z=0;z<width;z++)for(let y=0;y<width;y++)for(let x=0;x<width;x++,cell++){
            const k=4*cell;
            if((x+.5-width/2)**2+(y+.5-width/2)**2+(z+.5-width/2)**2>=(width/2)**2){
                texture[k]=texture[k+1]=128;texture[k+3]=127;
                continue;
            }
            texture[k]=b[source++];texture[k+1]=b[source++];
            texture[k+2]=b[source++];texture[k+3]=b[source++];
            const u=Math.floor(x/5)+side*(Math.floor(y/5)+side*Math.floor(z/5));
            v[u]+=l.sigma*(texture[k]-128)/(23*125);
        }
        if(source!==b.length)throw Error('web length');
        seeds.push(v);
    }
    const mesh=meshSystem(seeds);
    if(meshMass(mesh)!==size)throw Error('mass partition');
    // Keep density samples for continuous interpolation. When a user
    // rewinds the integer particle state is advanced by inverse shears.
    const knots=[];
    const save=()=>{
        knots[mesh.step]=gridStates(mesh).map(a=>Float32Array.from(a));
    };
    save();
    const motion=new Uint8Array(size*webLevels.length);
    function at(a){
        if(at.last===a)return motion;
        const t=clip(meshTime(a),0,stepOf(512)),lo=Math.floor(t),hi=Math.ceil(t);
        if(hi>mesh.step){
            while(mesh.step<hi){evolveMesh(mesh,mesh.step+1);save();}
        }else if(lo<mesh.step){
            evolveMesh(mesh,lo);
            if(!knots[lo])save();
        }
        const q=expansion(a),D=q.growth??0;
        for(let i=0;i<webLevels.length;i++){
            const u=knots[lo][i],v=knots[hi][i];
            const rms=webLevels[i].sigma;
            for(let k=0;k<size;k++){
                // Coarse nonlinear residual to the linearly grown
                // fine-scale structure, in units of local contrast.
                const rho=u[k]+(v[k]-u[k])*(t-lo);
                const change=clip(t)*(Math.log(Math.max(.04,1+rho))-seeds[i][k]*D)/rms;
                motion[i*size+k]=clip(Math.round(128+change*48),0,255);
            }
        }
        at.last=a;return motion;
    }
    return context={texture,motion,width,depth:width*webLevels.length,mesh,at};
}

function trilinear(a,d,p,n,channels,c){
    const l=p.map(x=>clip((x+.5*n)-.5,0,n-1));
    const [x,y,z]=l.map(Math.floor),fx=l[0]-x,fy=l[1]-y,fz=l[2]-z;
    let v=0;
    for(let i=0;i<8;i++){
        const k=Math.min(n-1,x+(i&1))+n*(Math.min(n-1,y+((i>>1)&1))+
            n*(Math.min(n-1,z+(i>>2))+d*n));
        const w=(i&1?fx:1-fx)*(i&2?fy:1-fy)*(i&4?fz:1-fz);
        v+=a[k*channels+c]*w;
    }
    return v;
}
// Sampling is a function of position and cosmological time alone. Fade
// the residual detail to zero around a refinement boundary, never the
// total density, so the two sides meet even while a camera is moving.
export function cosmosAt(xyz,q=expansion()){
    const r=Math.hypot(...xyz);
    if(!(r<=fieldRadius&&r>0&&xyz.length===3))return null;
    const lens=lineOfSight(xyz),origin=emission(r*ly/Mpc);
    if(q.edge||q.growth==null||q.z>1090)return {q,lens,origin,density:null};
    const m=cosmicField(),motion=m.at(q.a);
    let confidence=0,scatter=0,log=0,estimate=0,cell=null;
    for(const [j,l] of webLevels.entries()){
        const radius=r/l.extent;
        if(radius>=1)break;
        const t=clip((.985-radius)/.30);
        const f=j?t*t*(3-2*t):1;
        const p=xyz.map(x=>x*width/(2*l.extent));
        const v=c=>trilinear(m.texture,j,p,width,4,c);
        const flow=(trilinear(motion,j,p.map(x=>x*side/width),side,1,0)-128)/48;
        const predicted=q.growth*(v(0)-128)/23+.45*flow;
        const s=l.sigma*q.growth;
        log+=f*(l.sigma*predicted-.5*s*s-log);
        estimate+=f*(s*(v(1)-128)/23-estimate);
        confidence+=f*(v(2)/255-confidence);
        scatter+=f*(s*v(3)/127-scatter);
        if(f>.5)cell=l.cell;
    }
    const ratio=Math.exp(clip(log,-14,12));
    return {q,lens,origin,ratio,estimate,density:(q.dm+q.baryons)*ratio,dark:q.dm*ratio,confidence,scatter,cell};
}

export const webMode=s=>s?.physics?.web??0;
export const modes=['Samlad massfördelning','Katalogtäckning','Osäkerhet','Mörk materia','Mätstöd'];
export function webStatus(space){
    return modes[webMode(space)]+' · '+(webMode(space)===1?'katalogposter och avståndsfack':
        'beräknat fält · välj @nätet mätning eller @nätet osäkerhet');
}
export function webStats(){
    const a=localSurvey();
    const lines=['Inlärning · ett sammanhängande gravitationsfält',
        'DESI DR1, Cosmicflows-4 och 2MRS · '+a.known.toLocaleString('sv-SE')+' användbara 2MRS-djup',
        'Planck PR4 · linsningsstöd på '+fmt(100*skyFraction)+' % av himlen · WMAP9 visar temperatur.',
        'Dolda himmelsstråk · RMSE i normerad logaritmisk täthet · modell / grannar / medelvärde'];
    for(const l of webLevels){
        const {test:t,fit:f}=l;
        lines.push(fmt(l.cell,3)+' Mpc per cell · '+[t.model,t.local,t.mean].map(a=>fmt(a[1],3)).join(' / ')+
            ' · '+t.n+' prov · '+f.samples+' träningsceller');
    }
    lines.push('Kontrollen gäller katalogtäthet. Mörk materia beräknas indirekt. Spridning från 12 körningar är ett modellmått.',
        '@nätdata 185 12 16 · rektascension, deklination i grader och avstånd i Mpc');
    return lines.join('\n');
}
export function probeLabel(space,arg,defaultRay){
    if(!arg&&!defaultRay)return webStats();
    let xyz=defaultRay;
    if(arg){
        const parts=arg.replaceAll(',','.').trim().split(/\s+/).map(Number);
        const [ra,dec,d]=parts;
        if(parts.length!==3||!(ra>=0&&ra<360&&Math.abs(dec)<=90&&d>0&&d<=fieldRadius*ly/Mpc))
            return '@nätdata 185 12 16 · grader, grader, Mpc';
        xyz=ray(ra*rad,dec*rad).map(x=>x*d*Mpc/ly);
    }
    const data=cosmosAt(xyz,epochOf(space)??expansion());
    if(!data)return 'Punkten ligger utanför den beräknade volymen. '+modes[webMode(space)];
    const {q,origin,lens,dark,confidence,scatter,ratio,cell}=data;
    const lines=[fmt(Math.hypot(...xyz)*ly/Mpc)+' Mpc · '+ageLabel(q.age)];
    if(data.density!=null){
        lines.push('Utjämnad materia'+' ≈ '+fmt(data.density)+' kg/m³ · '+fmt(ratio)+' × medel',
            'Mörk del ≈ '+fmt(dark)+' kg/m³ · antagen andel '+fmt(100*(1-omegaB/omegaM))+' %',
            'Lokalt katalogstöd '+fmt(confidence)+' av 1 · log-spridning '+fmt(scatter)+' · cell '+fmt(cell)+' Mpc');
    }else lines.push('Inga modellerade galaxer vid denna epok.');
    lines.push('Planck κ längs hela riktningen '+(lens.kappa==null?'· maskerad':fmt(lens.kappa)),
        origin?'Ljus som når oss i dag · sändning vid '+ageLabel(origin.age)+' · z ≈ '+fmt(origin.z):
        'Utanför modellens nutida partikelhorisont.');
    return lines.join('\n');
}
