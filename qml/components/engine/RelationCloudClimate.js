import {gasSpeed2,thermalWind,sunAtOneAU} from './RelationCloudMatter.js';

// Representative near-surface or one-bar conditions, SI. The optical
// depth and scattering tint are display priors, not retrieved spectra.
// molar mass (kg/mol), temperature (K), pressure (Pa), gravity, tau, tint, wind
const media=new Map([
    ['jorden',['N₂, O₂',.02897,288,101325,9.81,.21,0x68b4ff,9]],
    ['mars',['CO₂',.0433,210,610,3.71,.18,0xe29d78,12]],
    ['venus',['CO₂, N₂',.0435,737,9200000,8.87,5,0xffbb60,1]],
    ['titan',['N₂, CH₄',.028,94,147000,1.35,2.1,0xe4a454,2]],
    ['jupiter',['H₂, He',.00222,165,1e5,24.79,1,0xe6bf91,110]],
    ['saturnus',['H₂, He',.00214,134,1e5,10.44,1,0xe8c38b,270]],
    ['uranus',['H₂, He, CH₄',.00264,76,1e5,8.69,1,0x9fe5eb,150]],
    ['neptunus',['H₂, He, CH₄',.00264,72,1e5,11.15,1,0x768ceb,260]]
]);
// Fraction of normal irradiance averaged over a full rotation.
export function dailyMean(latSin,declSin){
    const a=latSin*declSin,b=Math.sqrt(Math.max(0,(1-latSin*latSin)*(1-declSin*declSin)));
    const half=Math.acos(Math.max(-1,Math.min(1,-a/Math.max(1e-10,b))));
    return Math.max(0,(half*a+b*Math.sin(half))/Math.PI);
}
// Average positive cosine over an arbitrary interval of rotation in days.
// The angle is zero at local solar noon and increases to the west of it.
// Integrate the daylight arc, including partial days and the polar cases.
export function solarMean(latSin,declSin,start,days){
    const a=latSin*declSin,b=Math.sqrt(Math.max(0,(1-latSin*latSin)*(1-declSin*declSin)));
    if(b<1e-12)return Math.max(0,a);
    const tau=2*Math.PI;
    const half=Math.acos(Math.max(-1,Math.min(1,-a/b)));
    if(!half)return 0;
    const area=half*a+b*Math.sin(half);
    const primitive=r=>{
        const cycles=Math.floor((r+Math.PI)/tau);
        const angle=Math.max(-half,Math.min(half,r-tau*cycles));
        return 2*cycles*area+a*angle+b*Math.sin(angle);
    };
    const delta=days*tau;
    return Math.abs(delta)<1e-7?Math.max(0,a+b*Math.cos(start+.5*delta)):
        Math.max(0,(primitive(start+delta)-primitive(start))/delta);
}

export function climate(name,latSin,declSin,flux,altitude,sunElevation=dailyMean(latSin,declSin)){
    const row=media.get(name);
    if(!row)return;
    const [gas,M,T0,P,g,depth,tint,speed]=row;
    const daily=dailyMean(latSin,declSin);
    const season=(name==='jorden'||name==='mars')?Math.pow(Math.max(.12,.67+1.32*daily),.25):1;
    const temperature=T0*season,H=gasSpeed2(temperature,M)/g;
    const pressure=P*Math.exp(-Math.max(0,altitude)/H);
    const density=pressure*M/(8.314462618*temperature);
    // Land has less thermal inertia than water. The cross-column
    // contrast reverses after dark. Elsewhere retain a circulation
    // background and a pressure response to differential insolation.
    const power=sunAtOneAU*flux;
    // Reference atmospheres already include the typical orbital distance.
    // Scale the daily contrast by available light and direct transmission.
    const noon=Math.max(0,sunElevation);
    const direct=noon*power*Math.exp(-depth/Math.max(.05,noon));
    const deltaT=temperature*(.039*direct-.012*power*daily-.006*power)/sunAtOneAU;
    const breeze=thermalWind(temperature,deltaT,latSin,Math.min(450,.08*H),95000,g);
    const earth=name==='jorden';
    const wind=(earth?0:speed*Math.cos(5*latSin)*(1+.3*declSin))+breeze.along;
    return {gas,temperature,H,pressure,density,wind,cross:breeze.across,deltaT,tint,depth,daily:power*daily,direct};
}

// One explicitly modelled stony meteoroid. Fixed time step, drag and
// ablation proportional to intercepted mechanical power. Local flat
// atmosphere for this short path. No fragmentation or predicted event.
export function meteorTrack(){
    const path=[],step=.02;
    let mass=21,speed=21000,x=-78000,y=120000;
    const pitch=.54;
    for(let i=0;i<600&&mass>.01&&y>0;i++){
        const rho=1.225*Math.exp(-y/7200);
        const area=Math.PI*Math.cbrt(3*mass/(4*Math.PI*3200))**2;
        const drag=.5*rho*area*speed**2;
        path.push({x,y,speed,mass,energy:.5*mass*speed**2,power:drag*speed});
        x+=step*Math.cos(pitch)*speed;
        y-=step*Math.sin(pitch)*speed;
        mass-=step*.08*drag*speed/6e6;
        speed+=step*(9.81*Math.sin(pitch)-drag/Math.max(.01,mass));
    }
    return {path,step};
}
