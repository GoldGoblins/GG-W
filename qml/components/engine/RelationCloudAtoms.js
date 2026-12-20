// IAEA LiveChart masses of *neutral* atoms, NIST threshold energies and
// CODATA 2022 constants. Binding per nucleon is in MeV, time in SI seconds.
import {nuclides,ionSteps} from './RelationCloudAtomicData.js';
export const eV=1.602176634e-19,hPlanck=6.62607015e-34,kB=1.380649e-23;
export const atomicMass=1.66053906892e-27,electronMass=9.1093837139e-31;
const c=299792458;
export const massMeV=atomicMass*c*c/eV/1e6;
const names=('neutron väte helium litium beryllium bor kol kväve syre fluor neon natrium magnesium aluminium kisel fosfor svavel klor argon kalium kalcium '+
    'skandium titan vanadin krom mangan järn kobolt nickel koppar zink gallium germanium arsenik selen brom krypton rubidium strontium yttrium zirkonium '+
    'niob molybden teknetium rutenium rodium palladium silver kadmium indium tenn antimon tellur jod xenon cesium barium lantan cerium praseodym neodym '+
    'prometium samarium europium gadolinium terbium dysprosium holmium erbium tulium ytterbium lutetium hafnium tantal volfram rhenium osmium iridium platina '+
    'guld kvicksilver tallium bly vismut polonium astat radon francium radium aktinium torium protaktinium uran neptunium plutonium americium curium berkelium '+
    'californium einsteinium fermium mendelevium nobelium lawrencium rutherfordium dubnium seaborgium bohrium hassium meitnerium darmstadtium röntgenium '+
    'copernicium nihonium flerovium moskovium livermorium tenness oganesson').split(' ');
const byZ=Array.from(names,()=>new Map()),ions=Array.from(names,()=>[]);
const elements=new Map(names.map((s,i)=>[s,i]));
for(const row of nuclides){
    const [z,n,symbol]=row;
    if(z)elements.set(symbol.toLowerCase(),z);
    byZ[z].set(z+n,row);
}
for(const row of ionSteps)ions[row[0]][row[1]]=row;
function decode(spec){
    let s=String(spec).toLowerCase().trim().replace(/\s+/g,'');
    if(['deuterium','d'].includes(s))s='h2';
    if(['tritium','t'].includes(s))s='h3';
    if(/^n-?1$/.test(s))s='neutron1';
    const match=/^(\d{1,3})?([a-zåäö]+)(?:-?(\d{1,3}))?$/.exec(s);
    if(!match||match[1]&&match[3])return null;
    const z=elements.get(match[2]);
    return z!=null?{z,a:Number(match[1]??match[3]??0)}:null;
}
export function nuclide(spec='H'){
    const id=decode(spec);
    if(!id)return null;
    const list=byZ[id.z];
    let row=list.get(id.a);
    // Without a mass number use the most abundant natural isotope.
    // Where no abundances are known the mass number is required.
    if(!id.a){
        if(!id.z)row=list.get(1);
        else for(const r of list.values())if(r[9]>(row?.[9]??0))row=r;
    }
    if(!row)return null;
    const [z,n,symbol,m,dm,estimated,b,r,dr,abundance,spin,stable,t,qualifier,channel]=row;
    return {z,n,a:z+n,symbol,name:names[z],id:symbol+'-'+(z+n),
        mass:m==null?null:m/1e6,massError:dm==null?null:dm/1e6,estimated,
        binding:b==null?null:b/1e3,r,dr,abundance,spin,stable,
        halfLife:stable?Infinity:t,qualifier,channel};
}
export function decayFraction(atom,seconds){
    if(!atom||!Number.isFinite(seconds)||seconds<0)return null;
    if(!seconds||atom.stable)return 1;
    if(!(atom.halfLife>0)||atom.qualifier&&atom.qualifier!=='AP')return null;
    return 2**(-seconds/atom.halfLife);
}
// Neutral atomic masses supply net Q including electron/positron accounting
// after thermalisation. These two net reactions conserve baryon number.
// Neutrino losses enter the plasma/solar models downstream, once.
const H=nuclide('H1'),He=nuclide('He4'),C=nuclide('C12');
export const hydrogenQ=(4*H.mass-He.mass)*massMeV;
export const tripleAlphaQ=(3*He.mass-C.mass)*massMeV;

function degeneracy(level){
    const m=/<(\d+)(\/2)?>$/.exec(level);
    // g = 2J + 1. NIST encodes J as either <integer> or <numerator/2>.
    return m?1+Number(m[1])*(m[2]?1:2):level.endsWith('0')?1:null;
}
export function ionStep(spec,charge=0){
    const id=decode(spec);
    if(!id||!Number.isInteger(charge)||charge<0||charge>id.z||!id.z)return null;
    const z=id.z,symbol=byZ[z].values().next().value[2];
    if(charge===z)return {z,symbol,charge,bare:true,weight:1};
    const r=ions[z][charge];
    if(!r)return null;
    return {z,symbol,charge,shell:r[2],level:r[3],source:r[4],energy:r[5],error:r[6],weight:degeneracy(r[3])};
}
const thermal=2*Math.PI*electronMass*kB/(hPlanck*hPlanck),hThreshold=ions[1][0][5]*eV/kB;
// Ground-state Saha approximation. Pure hydrogen balances its own electrons.
// x²/(1−x) = S(T)/n_H. Evaluate on either side of unity to avoid
// overflow far from recombination, including T = 0 as a limit.
export function hydrogenIon(T,nH){
    if(!Number.isFinite(T)||T<0||!Number.isFinite(nH)||nH<=0)return null;
    if(!T)return 0;
    const logS=1.5*(Math.log(thermal)+Math.log(T))-hThreshold/T-Math.log(nH);
    if(logS>=0)return 2/(1+Math.sqrt(1+4*Math.exp(-logS)));
    const root=Math.exp(.5*logS);
    return 2*root/(Math.sqrt(4+root*root)+root);
}
// Fixed electron density, dilute ideal gas, LTE. Never bridge a missing
// stage by silently using unit statistical weight or an estimated energy.
export function ionBalance(spec,T,ne){
    const id=decode(spec);
    if(!id?.z||!Number.isFinite(T)||T<0||T>1e9||!Number.isFinite(ne)||ne<=0)return null;
    const z=id.z,logs=[0],pair=Math.log(2)+1.5*(Math.log(thermal)+Math.log(T))-Math.log(ne);
    let ion=ionStep(spec,0);
    for(let i=0;i<z;i++){
        const next=ionStep(spec,i+1);
        if(!ion?.weight||!next?.weight||!ion.energy)return null;
        logs.push(T?logs[i]+pair+Math.log(next.weight/ion.weight)-ion.energy*eV/(kB*T):-Infinity);
        ion=next;
    }
    const peak=Math.max(...logs),terms=logs.map(x=>Math.exp(x-peak)),sum=terms.reduce((x,y)=>x+y);
    const fractions=terms.map(x=>x/sum);
    const charge=fractions.reduce((s,f,i)=>s+i*f,0);
    return {symbol:ion.symbol,z,T,ne,charge,fractions,peak:logs.indexOf(peak),degenerate:pair<=0&&T>0};
}
