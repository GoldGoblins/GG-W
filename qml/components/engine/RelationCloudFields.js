// SI diagnostics shared by a separated-charge cloud and a quasi-neutral
// plasma. Field energy is not a second source of electric charge.
import {parcel,saturation} from './RelationCloudMatter.js';

export const epsilon0=8.8541878128e-12,mu0=4*Math.PI*1e-7,e=1.602176634e-19;
export const fieldEnergy=(E,B)=>.5*(epsilon0*E*E+B*B/mu0);

export function stormColumn(high=1020,low=995,rh=85,T=293){
    if(!(high>=low&&low>=850&&high<=1100&&rh>=0&&rh<=100&&T>=220&&T<=330))
        throw RangeError('weather boundary');
    const p0=low*100,scale=287.05*T/9.81,initial=rh*.01*saturation(T,p0);
    // Scenario: converging flow between the pressure boundaries. A fraction
    // of the horizontal pressure work sustains lift. No direct p -> charge.
    const wind=Math.sqrt(2*(high-low)*100*287.05*T/p0)*.32;
    const updraft=.45*wind;
    let mixed=0,altitude=0,water=0;
    const extinction=[0];
    for(let z=200;z<=10000;z+=200){
        const air=parcel(T-9.81*z/1005,p0*Math.exp(-z/scale),initial);
        water+=air.liquid*200;
        if(z<=4800)extinction.push(air.extinction);
        // Mixed-phase proxy for supercooled water and ice collisions.
        const ice=Math.max(0,Math.min(1,(273.15-air.T)/35));
        const active=air.liquid*4*ice*(1-ice)*200;
        mixed+=active;altitude+=active*z;
    }
    const height=mixed?altitude/mixed:0;
    // Leaky parallel sheets. Charge yield, leakage, effective discharge
    // field and retention are adjustable model assumptions.
    const source=1.5e-6*(mixed/4000)*Math.max(0,updraft-2);
    const tau=68,threshold=epsilon0*1.6e5*Math.exp(-height/scale),residual=.16*threshold;
    const limit=source*tau;
    const period=limit>threshold?tau*Math.log((limit-residual)/(limit-threshold)):0;
    return {high,low,rh,T,wind,updraft,mixed,height,water,source,tau,threshold,residual,limit,period,extinction};
}
export function discharge(c,t){
    t=Math.max(0,t-(c.start??0));
    const cycle=c.period?Math.floor(t/c.period):0;
    const age=t-cycle*c.period;
    const q=c.period?c.residual+(c.limit-c.residual)*(-Math.expm1(-age/c.tau)):
        c.limit*(-Math.expm1(-Math.max(0,t)/c.tau));
    const energy=c.period?fieldEnergy(c.threshold/epsilon0,0)-fieldEnergy(c.residual/epsilon0,0):0;
    const pulse=cycle>0?Math.min(1,energy/.018)*Math.exp(-age/.19):0;
    return {upper:q,lower:-q,field:q/epsilon0,cycle,pulse,energy};
}
// Optical channel geometry is illustrative. Position and brightness are
// fixed for one discharge, including on replay and in the water reflection.
export function strike(bolt,c,time){
    if(!c)return bolt.set(0,0,0,0);
    const {cycle,pulse}=discharge(c,time);
    return bolt.set(1650*Math.sin(cycle*3.79+.1),-2700-600*Math.cos(4.37*cycle),pulse,cycle%401);
}
export const channelShader=`
    vec3 channelLight(vec3 eyePos,vec3 direction,vec4 stroke){
        if(stroke.z<.001||abs(direction.z)<.01)return vec3(0.);
        float range=(stroke.y-eyePos.z)/direction.z;
        if(range<=0.||range>16000.)return vec3(0.);
        vec3 path=eyePos+range*direction;
        float h=path.y*.001;
        if(h<=0.||h>=1.55)return vec3(0.);
        float bend=82.*sin(13.*h+stroke.w)+32.*sin(49.*h)+13.*sin(127.*h+stroke.w)+6.*sin(385.*h);
        float off=path.x-stroke.x-bend;
        float fork=abs(off+max(.0,.68-h)*380.+12.*sin(160.*h));
        float r=abs(off);
        float line=exp(-r*.125)+.09*exp(-r*.012)+.23*exp(-fork*.21)*smoothstep(.26,.64,h)*step(h,.68);
        return vec3(.54,.73,1.)*stroke.z*line*16.*(1.-smoothstep(.89,1.55,h))*exp(-range*.00012);
    }
`;
export function stormLabel(c){
    return 'Åskmodell · '+c.high+' / '+c.low+' hPa · '+c.rh+' % RH · '+c.T+' K · uppvind '+c.updraft.toFixed(1)+' m/s · '+
        (c.period?'urladdning var '+c.period.toFixed(1)+' s':'ingen urladdning')+
        '\nBlandfas '+c.mixed.toFixed(2)+' kg/m² · laddningsström '+(1e9*c.source).toFixed(2)+
        ' nA/m² · antaget tröskelfält '+Math.round(c.threshold/epsilon0/1000)+' kV/m';
}

// Active-region scaling. Electron and proton currents need not cancel
// even when the bulk charge density is zero. n in m^-3, B in teslas.
// Linear force-free arcade: curl B = (shear / length) B.
export function coronaState(radius=695700000,B=.002,ne=1e15,shear=.42){
    if(!(B>0&&ne>0&&radius>0&&Math.abs(shear)<1&&Number.isFinite(B+ne+radius)))throw RangeError('corona input');
    const rho=ne*1.67262192369e-27;
    const length=.085*radius,current=shear*B/(mu0*length),drift=current/(e*ne);
    const energy=fieldEnergy(0,B),alfven=B/Math.sqrt(mu0*rho);
    // A prescribed release fraction bounds the radial kinetic energy.
    const release=.18*energy,outflow=Math.sqrt(2*release/rho);
    return {B,ne,rho,length,current,drift,energy,alfven,release,outflow,crossing:length/alfven,shear};
}
export function solarLabel(){
    const c=coronaState();
    return 'Solstorm · modell · 60× tid · '+c.B*1e3+' mT · Alfvénfart '+Math.round(c.alfven/1000)+
        ' km/s · utkast '+Math.round(c.outflow/1000)+' km/s · magnetisk energi '+c.energy.toFixed(2)+' J/m³'+
        '\nNästan laddningsneutralt plasma · elektrontäthet '+c.ne.toExponential(1)+' m⁻³ · strömtäthet '+
        (1e6*c.current).toFixed(2)+' µA/m² · relativ drifthastighet '+(1000*c.drift).toFixed(2)+' mm/s';
}
