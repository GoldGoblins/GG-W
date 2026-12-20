// Fine time within the same laboratory clock. Store a signed offset in
// yoctoseconds separately from the whole calendar seconds. Adding 1 as to
// a multi-billion second epoch in a JS Number would lose the entire step.
import {nuclide} from './RelationCloudAtoms.js';
const c=299792458,turn=2*Math.PI;
export const bohrRadius=5.29177210544e-11;
// NIST H I 1s–2p₁/₂ splitting, used as the phase frequency for a
// spinless nonrelativistic 1s/2p_z reference, not a local spectrum.
export const hydrogenLine=82258.9191*100*c;
export const stringPeriod=120; // illustrative choice of length, units ys
export const stringRadius=c*stringPeriod*1e-24/turn;
export function clockStep(space,arg){
    const m=/^([+-]?)(\d+(?:[.,]\d+)?)\s*(ys|zs|as|fs|ps|ns)$/.exec(arg??'');
    if(!m)return null;
    if(!space?.span||space.span>5e-9||space.timeline)return 'Välj ett mikroskopiskt prov med @skala superposition, @skala sträng eller @skala 1 nm.';
    const mul={ys:1,zs:1e3,as:1e6,fs:1e9,ps:1e12,ns:1e15}[m[3]];
    const [digits,fraction='']=m[2].replace(',','.').split('.');
    const places=Math.log10(mul);
    const change=Number(digits+fraction.slice(0,places).padEnd(places,'0'));
    const tick=m[1]?(space.physics?.fine??0)+(m[1]==='-'?-change:change):change;
    if(/[1-9]/.test(fraction.slice(places))||!Number.isSafeInteger(change)||!Number.isSafeInteger(tick))
        return 'Ange hela yoctosekunder inom cirka ±9 ns.';
    (space.physics??={}).fine=tick;
    return 'Mikrotid '+tick+' ys från vald helsekund · '+Number((tick/1e9).toPrecision(8))+' fs · @tid 0 fs återställer provet';
}
function ticks(space){
    return BigInt(Math.round((space.days??0)*86400))*10n**24n+BigInt(space.physics?.fine??0);
}
export function localPhase(space,t,string=false){
    // A live inspection plays in slow motion. With a fixed time, preserve
    // phase even if the second part is many years away from J2000.
    if(space.physics?.fine==null&&space.days==null)return t*turn/(string?10:4);
    if(string)return turn*Number(ticks(space)%BigInt(stringPeriod))/stringPeriod;
    const numerator=822589191n*299792458n,denominator=10n**26n;
    return turn*Number(ticks(space)*numerator%denominator)/Number(denominator);
}
export function clusterTime(space,t,duration){
    if(space.physics?.fine==null&&space.days==null)return t*10;
    return Number(ticks(space)%BigInt(Math.round(duration*2e9)))/1e9;
}
export function chargeReference(space){
    const atom=nuclide(space.physics?.isotope??'H1');
    return atom?.r&&atom.z>0?atom:null;
}
// Gaussian charge distribution fitted to one scalar (rms). r and R are
// in fm. ρ integrates to Z, and ⟨r²⟩=R² by construction.
export function chargeDensity(atom,r){
    if(!atom?.r||!(r>=0))return null;
    const v=3/(2*atom.r**2);
    return atom.z*(v/Math.PI)**1.5*Math.exp(-v*r*r);
}
// Optional classical closed Nambu–Goto loop in flat spacetime. The two
// generating curves are unit speed, with distinct winding numbers. Return
// X/R, dX/dσ and (dX/dt)/c in the same dimensionless parametrization.
export function stringAt(sigma,tau){
    const u=sigma-tau,v=2*(sigma+tau);
    const x=Math.cos(u),y=Math.sin(u),a=Math.cos(v),b=Math.sin(v);
    return {p:[.5*x+.25*a,.5*y+.15*b,.2*b],
        tangent:[(-y-b)/2,(x+.6*a)/2,.4*a],
        velocity:[(y-b)/2,(-x+.6*a)/2,.4*a]};
}
