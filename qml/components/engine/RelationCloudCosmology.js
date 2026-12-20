// The orbit clock uses terrestrial calendar dates. Cosmological snapshots
// instead select a scale factor on this single FLRW solution. A snapshot
// never relocates a real object or pretends to reverse entropy.
import {degrees,eos} from './RelationCloudDegrees.js';
import {means,covariance} from './RelationCloudRulers.js';

export const year=31557600, Gyr=1e9*year, Mpc=3.085677581491367e22;
import {background} from './RelationCloudThermodynamics.js';
export const light=299792458, grav=6.67430e-11, T0=background, H0=67.4, omegaM=.315, omegaB=.0493;
const H=H0*1000/Mpc,critical=3*H*H/(8*Math.PI*grav);
import {eV as electronVolt,kB as k,hydrogenIon} from './RelationCloudAtoms.js';
const kGeV=k/electronVolt*1e-9, proton=1.67262192369e-27;
const omegaPhoton=4*5.670374419e-8*T0**4/(light**3*critical);
const omegaRad=omegaPhoton*3.3830836/2;
const omegaDark=1-omegaM-omegaRad;
const clip=(x,l,h)=>Math.max(l,Math.min(x,h));
const unpack=data=>new Float32Array(Uint8Array.from(atob(data),c=>c.charCodeAt(0)).buffer);
const g=unpack(degrees),pressure=unpack(eos);
const entropy0=g[3];
const K=1/kGeV;
const fmt=(x,n=4)=>x==null?'—':(Math.abs(x)<.0001&&x!==0||Math.abs(x)>1e8)?
    x.toExponential(n-1).replace('.',','):x.toLocaleString('sv-SE',{maximumSignificantDigits:n});
function segment(array,target,stride=1){
    let low=0,high=array.length/stride-1;
    while(high-low>1){
        const mid=(low+high)>>>1;
        if(array[mid*stride]<=target)low=mid;else high=mid;
    }
    return low*stride;
}
function thermal(array,stride,t){
    const j=segment(array,t,stride);
    const f=clip(Math.log(t/array[j])/Math.log(array[j+stride]/array[j]),0,1);
    return i=>array[j+i]*(1-f)+array[j+i+stride]*f;
}
export function thermalSpecies(T){
    if(!(Number.isFinite(T)&&T>=0&&T*kGeV<=g[g.length-5]))throw RangeError('thermalSpecies');
    const t=T*kGeV,v=thermal(g,5,t),q=t>=pressure[0]?thermal(pressure,3,t):null;
    return {T,gRho:v(1),errRho:v(2),gS:v(3),errS:v(4),w:q?q(1):t<g[0]?1/3:null,
        errW:q?q(2):null,table:t>=g[0]};
}
// For T below the e+ e- annihilation table the effective g includes
// decoupled neutrinos at their own temperature. Total p/rho in that limit
// is 1/3, not the single-temperature equilibrium formula.
function scaleFromT(T){
    return T0/T*Math.cbrt(entropy0/thermal(g,5,T*kGeV)(3));
}
const entropyGrid=Float64Array.from({length:g.length/5},(_,i)=>
    Math.log(g[5*i]*K/T0)+Math.log(g[5*i+3]/entropy0)/3);
function temperatureAt(a){
    const target=-Math.log(a);
    if(target<=entropyGrid[0])return T0/a;
    const j=segment(entropyGrid,target);
    const f=clip((target-entropyGrid[j])/(entropyGrid[j+1]-entropyGrid[j]),0,1);
    let T=K*g[j*5]*(g[j*5+5]/g[j*5])**f;
    // Refine on the entropy interpolant over this interval.
    const slope=(g[j*5+8]-g[j*5+3])/Math.log(g[j*5+5]/g[j*5]);
    const v=thermal(g,5,T*kGeV)(3);
    return T*Math.exp((target-Math.log(T/T0)-Math.log(v/entropy0)/3)/(1+slope/(3*v)));
}

export const aMin=scaleFromT(1e15*K),aMax=512;
function terms(a){
    const T=temperatureAt(a);
    const radiation=a>=T0*kGeV/g[0]?omegaRad/a**4:
        omegaPhoton*.5*thermal(g,5,T*kGeV)(1)*(T/T0)**4;
    const matter=omegaM/a**3;
    return {T,radiation,matter,E2:matter+radiation+omegaDark};
}
export function hubble(a){
    if(!Number.isFinite(a)||a<aMin||a>aMax)throw RangeError('hubble');
    return H*Math.sqrt(terms(a).E2);
}
const past=20480,steps=past+2048;
let track;
function solution(){
    if(track)return track;
    const logs=new Float64Array(steps+1),ages=logs.slice(),dist=logs.slice(),D=logs.slice(),speed=logs.slice();
    const eq=omegaRad/omegaM;
    const floor=Math.log(aMin);
    const expansion=(a,x)=>H*Math.sqrt(x.E2);
    let a=aMin,x=terms(a),ha=expansion(a,x);
    ages[0]=.5/ha;dist[0]=light/(a*ha*Mpc);
    logs[0]=floor;D[0]=1+1.5*a/eq;speed[0]=1.5*a/eq;
    for(let i=1;i<=steps;i++){
        const logA=logs[i]=i<=past?floor*(1-i/past):(i-past)*Math.log(aMax)/2048;
        const b=Math.exp(logA),m=Math.sqrt(a*b),step=logA-logs[i-1];
        const mid=terms(m),hm=expansion(m,mid),z=terms(b),hb=expansion(b,z);
        ages[i]=ages[i-1]+step*(1/ha+4/hm+1/hb)/6;
        dist[i]=dist[i-1]+light*step*(1/(a*ha)+4/(m*hm)+1/(b*hb))/(6*Mpc);
        // Linear subhorizon matter growth in ln(a). Mészáros growing
        // solution across radiation equality, then midpoint integration.
        if(b<eq*.02){
            D[i]=1+1.5*b/eq;speed[i]=1.5*b/eq;
        }else{
            const drag=2+Math.log(hb/ha)/step,force=1.5*mid.matter/mid.E2;
            const y=D[i-1],v=speed[i-1],u=v+step*.5*(force*y-drag*v);
            D[i]=y+step*u;
            speed[i]=v+step*(force*(y+step*.5*v)-drag*u);
        }
        a=b;ha=hb;
    }
    return track={logs,ages,dist,D,speed};
}
export function today(){return solution().ages[past];}
export function scaleAt(t){
    const {logs,ages}=solution();
    if(!(Number.isFinite(t)&&t>=0&&t<=ages[steps]))return null;
    if(t<ages[0])return Math.sqrt(t*dU);
    if(t===ages[past])return 1;
    const j=segment(ages,t),p=Math.log(t/ages[j])/Math.log(ages[j+1]/ages[j]);
    return clip(Math.exp(logs[j]+p*(logs[j+1]-logs[j])),aMin,aMax);
}
function coordinate(a){
    if(!(a>=aMin&&a<=aMax))throw RangeError('scale factor');
    const {logs,ages,dist,D,speed}=solution();
    const log=Math.log(a),j=segment(logs,log),p=clip((log-logs[j])/(logs[j+1]-logs[j]),0,1);
    const interp=x=>x[j]+p*(x[j+1]-x[j]);
    return {age:ages[j]*(ages[j+1]/ages[j])**p,conformal:interp(dist),
        growth:interp(D)/D[past],rate:interp(speed)/interp(D)};
}

// Regular limiting chart u = a². Freeze high-temperature species above
// 10^15 GeV and take the leading radiation asymptote. It reaches u=0 in
// finite model time without ever evaluating T/a, 1/H or rho there.
// The limit describes a boundary of FLRW, not a theory of quantum gravity.
const boundaryTerms=terms(aMin);
const dU=2*H*Math.sqrt(boundaryTerms.E2)*aMin*aMin;
const tempScale=boundaryTerms.T*aMin;
const rhoScale=critical*boundaryTerms.E2*aMin**4;
export function radiationLimit(t){
    if(!(Number.isFinite(t)&&t>=0&&t<=solution().ages[0]))return null;
    return {u:dU*t,du:dU,aT:tempScale,a4rho:rhoScale};
}
function limitingExpansion(a){
    const u=a*a,age=u/dU,conformal=2*a*light/(Mpc*dU);
    const finite=v=>Number.isFinite(v)?v:null;
    return {a,age,conformal,comoving:solution().dist[past]-conformal,
        edge:!a,extrapolated:true,regular:radiationLimit(age),growth:null,rate:null,
        z:a?finite(1/a-1):null,T:a?finite(tempScale/a):null,H:age?finite(.5/age):null,hubble:age?finite(.5*Mpc/(age*1000)):null,
        density:u*u?finite(rhoScale/(u*u)):null,rad:1,omegaMatter:0,lambda:0,baryons:null,dm:null,
        gRho:null,gS:null,w:1/3,ion:null};
}
export function epochAt(t){
    const a=scaleAt(t);
    return a===null?null:expansion(a);
}
export function redshiftAt(t){
    const a=scaleAt(t);
    return !a?null:1/a-1;
}
export function expansion(a=1){
    if(a>=0&&a<aMin)return limitingExpansion(a);
    const q=coordinate(a);
    const {T,matter,radiation,E2}=terms(a);
    const {gRho,gS,w}=thermalSpecies(T);
    const Hs=H*Math.sqrt(E2),rho=critical*E2,rhoB=critical*omegaB/a**3;
    // Equilibrium hydrogen only. Its breakdown at freeze-out is a limit;
    // this is not a prediction of the reionisation history.
    const nH=.755*rhoB/proton;
    const ion=hydrogenIon(T,nH);
    return {...q,a,z:1/a-1,T,H:Hs,hubble:Hs*Mpc/1000,density:rho,baryons:rhoB,dm:critical*(omegaM-omegaB)/a**3,
        omegaMatter:matter/E2,lambda:omegaDark/E2,rad:radiation/E2,
        gRho,gS,w,ion,comoving:solution().dist[past]-q.conformal};
}
export function distanceAt(z){
    const x=expansion(1/(1+z)),DM=x.comoving,DH=light/(x.H*Mpc);
    return {DM,DH,DV:Math.cbrt(z*DH*DM*DM),DA:DM/(1+z),DL:DM*(1+z),lookback:today()-x.age};
}
export function emission(rMpc){
    const {dist,logs}=solution(),target=dist[past]-rMpc;
    if(!(target>=0&&target<=dist[past]))return null;
    if(target<dist[0])return limitingExpansion(target/dist[0]*aMin);
    const j=segment(dist,target),t=(target-dist[j])/(dist[j+1]-dist[j]);
    return expansion(clip(Math.exp(logs[j]+t*(logs[j+1]-logs[j])),aMin,1));
}

export const endTime=()=>solution().ages[steps];
export const ageLabel=t=>t===0?'0 s':t<100000?fmt(t,5)+' s':
    t<300*86400?fmt(t/86400)+' dygn':t<1e6*year?fmt(t/year,6)+' år':
    t<Gyr?fmt(t/year/1e6,5)+' miljoner år':fmt(t/Gyr,6)+' miljarder år';

export function era(q){
    if(q.edge)return 'FLRW-modellens startgräns';
    if(q.extrapolated)return 'Extrapolerad strålningsdominerad gräns';
    if(q.T*kGeV>160)return 'Het standardmodell · elektrosvag symmetri';
    if(q.T*kGeV>.155)return 'Kvark–gluonplasma';
    if(q.T>1e10)return 'Hadroner, leptoner och strålning';
    if(q.age<1200)return 'Lätta atomkärnor bildas';
    if(q.rad>q.omegaMatter)return 'Strålningsdominerad plasma';
    if(q.z>1090)return 'Plasma före sista spridningen';
    if(q.z>900)return 'Rekombination och frikoppling';
    if(q.age<1e8*year)return 'Mörka tidsåldern';
    if(q.age<1e9*year)return 'De första ljuskällornas tid';
    return q.lambda>q.omegaMatter?'Mörk energi dominerar':'Materia dominerar';
}
export const epochOf=space=>space?.physics?.epoch??null;
export function parseAge(arg,now=today()){
    const s=arg.trim().toLowerCase().replace(',','.');
    if(['början','big bang','bigbang','start','0'].includes(s))return 0;
    if(['idag','nu','nutid'].includes(s))return today();
    if(s==='sista spridningen')return expansion(1/1090).age;
    const red=/^z\s*=?\s*(-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)$/.exec(s);
    if(red){
        const z=Number(red[1]);
        if(!Number.isFinite(z)||z<1/aMax-1||z>1e40)return null;
        return expansion(1/(1+z)).age;
    }
    const match=/^([+-]?)(\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s*(s|sek|sekunder|us|µs|ms|min|h|dygn|år|kyr|myr|gyr|miljoner år|miljarder år)?$/.exec(s);
    if(!match)return null;
    const amount=Number(match[2])*({
        s:1,sek:1,sekunder:1,us:1e-6,'µs':1e-6,ms:.001,min:60,h:3600,dygn:86400,år:year,
        kyr:1e3*year,myr:1e6*year,gyr:Gyr,'miljoner år':1e6*year,'miljarder år':Gyr
    }[match[3]??'år']);
    const t=match[1]?now+(match[1]==='-'?-1:1)*amount:amount;
    return Number.isFinite(t)&&(t===0||t>=1e-60)&&t<=endTime()?t:null;
}
// One deterministic, nonuniform playback lattice through 0, the
// radiation limit, recombination, the present and the future. Both
// directions visit the same knots. No negative diffusion step.
let markers;
export function historyTicks(){
    if(markers)return markers;
    const t=[0,5.391247e-44,solution().ages[0],1e-5,1,180,1200,5e4*year,expansion(1/1090).age,
        380000*year,1e8*year,1e9*year,4.6*Gyr,today(),endTime()];
    for(let i=0;i<244;i++)t.push(10**(-44+i/4));
    for(let i=1;i<=360;i++)t.push(i*today()/360);
    for(let i=1;i<=120;i++)t.push(today()+(endTime()-today())*i/120);
    markers=[...new Set(t.filter(x=>x<=endTime()&&x!==0&&Math.abs(x-today())>30))].concat(0,today()).sort((a,b)=>a-b);
    return markers;
}
export function epochIndex(t,sign=0){
    const tt=historyTicks();
    if(t>=tt.at(-1))return tt.length-1;
    const j=segment(tt,t);
    return sign<0&&tt[j]!==t?j+1:j;
}
export function setEpoch(space,age){
    if(!space||!Number.isFinite(age)||age<0||age>endTime()||(age>0&&age<1e-60))return false;
    const q=epochAt(age);
    if(!q)return false;
    q.age=age;
    const physics=space.physics??={};
    if(age===today())delete physics.epoch;
    else physics.epoch=q;
    return true;
}
export const timingHelp='@början · @epok 1 s · @epok z 1089 · @epok +500 Myr · @epok spela / bakåt / stopp / nu';
export function epochLabel(space,short=false){
    const q=epochOf(space)??expansion();
    const lines=[ageLabel(q.age)+' · '+era(q)];
    if(q.edge){
        lines.push('a² = 0 · d(a²)/dt ≈ '+fmt(q.regular.du)+' s⁻¹ · aT ≈ '+fmt(q.regular.aT)+' K',
            'Temperatur och täthet saknar ändliga värden här. Kvantgravitation och en eventuell tidigare fas är okända.');
    }else{
        lines.push('a ≈ '+fmt(q.a,5)+' · z ≈ '+fmt(q.z)+' · strålning '+fmt(q.T,6)+' K',
            'H ≈ '+fmt(q.hubble)+' km/s/Mpc · ρ ≈ '+fmt(q.density)+' kg/m³');
        if(q.gRho!=null)lines.push('Strålning '+fmt(100*q.rad)+' % · materia '+fmt(100*q.omegaMatter)+
            ' % · Λ '+fmt(100*q.lambda)+' %');
        if(q.extrapolated)lines.push('Extrapolerad varm gräns. Ingen beskrivning av kvantgravitation eller inflation.');
        else if(q.T>1e8)lines.push('Frihetsgrader g*ρ ≈ '+fmt(q.gRho)+' · g*s ≈ '+fmt(q.gS)+' · termisk jämvikt antas');
        else if(q.z>750)lines.push('Joniserat väte i Saha-jämvikt ≈ '+fmt(100*q.ion)+' % · frikopplingen modelleras ungefärligt');
        else lines.push('Mörk materia ≈ '+fmt(q.dm)+' kg/m³ · baryoner ≈ '+fmt(q.baryons)+' kg/m³ · linjär tillväxt '+fmt(q.growth));
    }
    if(!short)lines.push('Platt ΛCDM · medföljande koordinater · beräknad epok',timingHelp);
    return short?lines.slice(0,2).join(' · '):lines.join('\n');
}

// Cholesky whitening, including correlations between radial and transverse
// measurements. Fit only a single common distance multiplier on z < 1.48.
// Absolute r_d or H0 cannot be determined separately by this comparison.
function whiten(v){
    const L=v.map(()=>new Float64Array(v.length)),r=[];
    for(let i=0;i<v.length;i++){
        for(let j=0;j<=i;j++){
            let c=covariance[i][j];
            for(let k=0;k<j;k++)c-=L[i][k]*L[j][k];
            L[i][j]=i===j?Math.sqrt(c):c/L[j][j];
        }
        let x=v[i];
        for(let j=0;j<i;j++)x-=L[i][j]*r[j];
        r.push(x/L[i][i]);
    }
    return r;
}
export function rulers(){
    const rd=147.09;
    const observed=means.map(x=>x[1]),reference=means.map(([z,,key])=>distanceAt(z)[key]/rd);
    const n=means.findIndex(([z])=>z>=1.48);
    const y=whiten(observed),x=whiten(reference);
    const dot=(u,v)=>u.slice(0,n).reduce((s,z,i)=>s+z*v[i],0);
    const gain=dot(x,y)/dot(x,x),error=1/Math.sqrt(dot(x,x));
    const chi=(s,a,b)=>y.slice(a,b).reduce((t,z,i)=>t+(z-s*x[i+a])**2,0);
    const model=reference.map(v=>gain*v);
    return {observed,reference,model,rd,n,gain,error,full:chi(1,0,y.length),train:chi(gain,0,n),test:chi(gain,n,y.length),
        rows:means.map(([z,value,key],i)=>({z,value,key,error:Math.sqrt(covariance[i][i]),model:model[i],
            u:(value-model[i])/Math.sqrt(covariance[i][i]),hold:i>=n}))};
}
export function cosmicCurve(name){
    if(['bao','universum','galaxer','avstånd'].includes(name)){
        const q=rulers();
        const title='DESI DR2 · avstånd i enheter av ljudhorisonten';
        const message=[title,'Platt ΛCDM · fast r_d '+fmt(q.rd,5)+' Mpc · χ² '+fmt(q.full)+' (13 värden)',
            'Avståndsfaktor från de första '+q.n+' mätningarna '+fmt(q.gain,5)+' ± '+fmt(q.error)+
            ' · χ² '+fmt(q.train)+' · kontroll vid z ≥ 1,48 · χ² '+fmt(q.test)+' (4 värden)',
            'D_M tvärs · D_H radiellt · D_V kombinerat. Punkten visar motsvarande emissionstid.'].join('\n');
        return {unit:'r_d',primary:'DESI',compareName:'Modell',values:q.observed,compare:q.model,
            labels:q.rows.map(r=>'z '+fmt(r.z)+' '+(r.hold?'kontroll ':'')+'D'+r.key[1]),
            times:q.rows.map(r=>expansion(1/(1+r.z)).age),epoch:true,jumpLabel:'Visa epok',
            title,message,cut:q.n,test:{n:means.length-q.n}};
    }
    const byName={
        expansion:['a','Skalfaktor',''],bakgrund:['T','Strålningstemperatur','log₁₀ K'],
        'mörk materia':['dm','Mörk materia','log₁₀ kg/m³'],tillväxt:['growth','Tillväxtfaktor D',''],
        'kosmisk temperatur':['T','Strålningstemperatur','log₁₀ K'],hubble:['hubble','Expansionstakt','log₁₀ km/s/Mpc'],
        'täthet':['density','Total densitet','log₁₀ kg/m³']
    };
    if(!Object.hasOwn(byName,name))return null;
    const [key,title,unit]=byName[name],times=historyTicks();
    const values=times.map(t=>{
        const v=epochAt(t)[key];
        return v==null?null:unit?Math.log10(v):v;
    });
    const message=title+' · '+(unit?unit+' · ':'')+'ΛCDM · tätare prov i tidiga epoker · varje punkt är en tidsmarkör';
    return {title,message,unit,times,labels:times.map(ageLabel),values,epoch:true,jumpLabel:'Visa epok',primary:'Modell'};
}
