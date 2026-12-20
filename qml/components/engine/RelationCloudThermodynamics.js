// Thermodynamic state shared by weather, surface water, material samples and
// the radiation field. SI throughout. Salinity is g/kg, H is specific
// enthalpy relative to fresh liquid at 273.15 K. See SURVEY-CREDITS.md.
export const zeroC=273.15,standardPressure=101325,background=2.72548,boltzmann=1.380649e-23;
export const sigma=5.670374419e-8,iceHeat=333550,liquidCp=4181,iceDensity=917;
const triple=273.16,pTriple=611.657,critical=647.096,pCritical=22064000;
export function kelvin(T){
    if(!(Number.isFinite(T)&&T>=0))throw RangeError('Temperatur under 0 K eller ogiltigt värde.');
    return T;
}
export function thermalLabel(T){
    return (kelvin(T)>0&&T<.001?T.toExponential(3).replace('.',','):T.toLocaleString('sv-SE',{maximumFractionDigits:3}))+' K ('+
        (T-zeroC).toLocaleString('sv-SE',{maximumFractionDigits:3})+' °C)';
}
export function radiantEquilibrium(incident,absorptivity=1,emissivity=1,sky=background){
    if(!(Number.isFinite(incident)&&incident>=0&&absorptivity>=0&&absorptivity<=1&&
        emissivity>0&&emissivity<=1))throw RangeError('radiant boundary');
    return (kelvin(sky)**4+incident*absorptivity/(emissivity*sigma))**.25;
}
// Implicit Stefan–Boltzmann step, J/(m² K), J/m². The residual is
// monotone; the new temperature is bracketed even for a very long step.
export function thermalStep(T,seconds,capacity,absorbed=0,emissivity=1,sky=background){
    kelvin(T);
    if(!(Number.isFinite(seconds+capacity)&&seconds>=0&&capacity>0))throw RangeError('thermal step');
    const end=radiantEquilibrium(absorbed,1,emissivity,sky);
    if(!seconds||T===end)return T;
    let lo=Math.min(T,end),hi=Math.max(T,end);
    for(let i=0;i<60;i++){
        const mid=.5*(lo+hi);
        if((mid-T)*capacity+seconds*emissivity*sigma*(mid**4-end**4)>0)hi=mid;
        else lo=mid;
    }
    return .5*(lo+hi);
}
// Closed-form integral for an isolated, uniformly conducting black sphere.
// Divide collected parallel irradiance by four for the radiating surface.
// Re-evaluate from launch time so a seek cannot accumulate numerical heat.
export function radiantSample(T,seconds,incident,sky=background,capacity=10000){
    kelvin(T);
    if(!(Number.isFinite(seconds+capacity)&&seconds>=0&&capacity>0))throw RangeError('thermal sample');
    const end=radiantEquilibrium(incident*.25,1,1,sky);
    if(!seconds||T===end)return T;
    if(!end)return T/Math.cbrt(1+3*sigma*seconds*T**3/capacity);
    const heating=T<end;
    const start=heating?T/end:end/T;
    const primitive=u=>{
        if(!heating&&u<.001)return u**3*(1/3+u**4/7);
        return .5*(Math.atanh(u)+(heating?1:-1)*Math.atan(u));
    };
    const target=primitive(start)+sigma*seconds*end**3/capacity;
    let lo=start,hi=1;
    for(let i=0;i<78;i++){
        const mid=(lo+hi)*.5;
        if(primitive(mid)<target)lo=mid;else hi=mid;
    }
    const root=(lo+hi)*.5;
    return heating?end*root:end/root;
}
export function hydrostatic(p,rho,depth,gravity=9.81){
    if(!(p>=0&&rho>0&&depth>=0&&gravity>=0&&Number.isFinite(p+rho*depth*gravity)))throw RangeError('hydrostatic');
    return p+rho*gravity*depth;
}
// IAPWS-IF97, region 4, inverse saturation line (Eq 31), P in Pa.
export function boilingPoint(p){
    if(!(p>=pTriple&&p<pCritical))return null;
    const b=(p*1e-6)**.25;
    const e=b*b-17.073846940092*b+14.915108613530;
    const f=1167.0521452767*b*b+12020.824702470*b-4823.2657361591;
    const g=-724213.16703206*b*b-3232555.0322333*b+405113.40542057;
    const d=2*g/(-f-Math.sqrt(f*f-4*e*g)),n=650.17534844798;
    return Math.max(triple,.5*(n+d-Math.sqrt((n-d)**2+4*.23855557567849)));
}
// IAPWS R14-08(2011), ice Ih. Double roots are avoided by bisection.
export function icePressure(T){
    if(!(T>=50&&T<=triple))return null;
    const t=T/triple;
    return pTriple*Math.exp((-21.2144006*t**.00333333333+
        27.3203819*t**1.20666667-6.10598130*t**1.70333333)/t);
}
function transition(p,sublime){
    let lo=sublime?50:251.165,hi=triple;
    if(sublime&&p<icePressure(lo))return null;
    for(let i=0;i<38;i++){
        const m=.5*(lo+hi),a=m/triple;
        if(sublime?icePressure(m)<p:pTriple*(1+1195393.37*(1-a**3)+
            80818.3159*(1-a**25.75)+3338.26860*(1-a**103.75))>p)lo=m;
        else hi=m;
    }
    return (lo+hi)/2;
}
const recent=new Map();
export function phaseDiagram(p=standardPressure,S=0){
    if(!(p>=0&&p<=208566000&&S>=0&&S<=40))throw RangeError('water pressure or salinity');
    const key=p+':'+S;
    if(recent.has(key))return recent.get(key);
    // UNESCO surface freezing depression, with the pressure shift of pure
    // ice Ih. A dilute-solute water activity raises the boiling threshold.
    const subs=p<pTriple;
    const freeze=subs?null:transition(p,false)+S*(-.0575+.001710523*Math.sqrt(S)-.0002154996*S);
    const pure=boilingPoint(p);
    const adjusted=boilingPoint(p*Math.exp(.00045818*S+.0000020443*S*S));
    const boil=pure===null?null:Math.min(critical,adjusted??critical);
    const sublimation=subs?transition(p,true):null;
    const state=Object.freeze({p,S,freeze,boil,sublimation,critical,supercritical:p>=pCritical,
        lowPressure:subs,diluteEstimate:S>0});
    if(recent.size>=256)recent.clear();
    recent.set(key,state);return state;
}
// Reduced caloric model. Heat capacity of the solid falls to zero as T³.
// Its interpolation is not a low-temperature laboratory heat-capacity fit.
const solidHeat=T=>3.85*T**4/(T*T+32**2);
export const iceZero=-iceHeat-solidHeat(zeroC);
const iceH=T=>iceZero+solidHeat(T);
const liquidH=T=>liquidCp*(T-zeroC);
const cpV=1990;
function solidTemperature(H){
    const u=Math.max(0,(H-iceZero)/3.85);
    return Math.sqrt(.5*(u+Math.sqrt(u*u+4*u*32**2)));
}
function vapourH(d){
    if(d.lowPressure)return 2500900+cpV*((d.sublimation??0)-zeroC);
    if(d.boil==null)return Infinity;
    const C=d.boil-zeroC;
    return liquidH(d.boil)+(2500900-2440*Math.min(100,C))*
        Math.min(1,((critical-d.boil)/(critical-373.15))**.38);
}
const result=(T,H,d,ice,fluid,steam,state)=>({T,H,ice,liquid:fluid,vapour:steam,state,diagram:d});
// Use enthalpy for changes of state. At a coexistence temperature alone
// the fraction is not determined. The explicit temperature setter below
// chooses the solid endpoint at freezing and the vapour endpoint at boiling.
export function waterEnergy(H,d=phaseDiagram()){
    if(!Number.isFinite(H)||H<iceZero-1e-7)throw RangeError('water enthalpy below 0 K');
    H=Math.max(iceZero,H);
    const t=d.lowPressure?(d.sublimation??0):d.freeze;
    const solid=iceH(t);
    if(H<=solid)return result(solidTemperature(H),H,d,1,0,0,'is');
    const left=d.lowPressure?vapourH(d):liquidH(t);
    if(H<left){
        const x=(H-solid)/(left-solid);
        return d.lowPressure?result(t,H,d,1-x,0,x,'sublimering'):result(t,H,d,1-x,x,0,'is och vatten');
    }
    if(!d.lowPressure){
        if(!d.boil||H<=liquidH(d.boil)){
            const T=zeroC+H/liquidCp;
            return result(T,H,d,0,1,0,d.supercritical&&T>=critical?'superkritisk fluid':'vatten');
        }
        const gas=vapourH(d);
        if(H<gas){
            const x=(H-liquidH(d.boil))/(gas-liquidH(d.boil));
            return result(d.boil,H,d,0,1-x,x,'vatten och ånga');
        }
    }
    return result((d.lowPressure?d.sublimation??0:d.boil)+(H-vapourH(d))/cpV,H,d,0,0,1,'vattenånga');
}
export function waterAt(T,p=standardPressure,S=0){
    kelvin(T);
    const d=phaseDiagram(p,S),cold=d.lowPressure?d.sublimation??0:d.freeze;
    const hot=d.lowPressure?cold:d.boil;
    const H=T<=cold?iceH(T):hot!=null&&T>=hot?vapourH(d)+cpV*(T-hot):liquidH(T);
    const st=waterEnergy(H,d);
    st.T=T;
    return st;
}
