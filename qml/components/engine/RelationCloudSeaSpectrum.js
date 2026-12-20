// Sparse directional quadrature of a JONSWAP spectrum. The reference
// sea state is modelled. Frequencies are radians/sec, amplitudes metres.
// Use the exact same coefficients on the CPU and in both WebGL passes.
const gravity=9.81,peak=1.37,count=12,ratio=1.153;
// Deterministic phase realisation. Jitter inside frequency bins, with
// a wider directional spread for the short, locally generated waves.
export function phaseSeed(i){
    let h=Math.imul(i+517,0x45d9f3b);
    h=Math.imul(h^(h>>>16),0x45d9f3b);
    return ((h^(h>>>16))>>>0)/4294967296;
}
export const modes=Array.from({length:count},(_,i)=>{
    const omega=peak*ratio**(i-2+.61*(phaseSeed(i+892)-.5)),k=omega*omega/gravity;
    const sigma=omega<peak?.07:.09;
    const shape=Math.exp(-.5*((omega/peak-1)/sigma)**2);
    const density=gravity**2/omega**5*Math.exp(-1.25*(peak/omega)**4)*3.3**shape;
    const angle=-.49+(.52+.04*i)*(phaseSeed(i+40)+phaseSeed(i+75)-1);
    return {kx:k*Math.cos(angle),kz:k*Math.sin(angle),omega,
        a:Math.sqrt(2*density*omega*Math.log(ratio)),phase:2*Math.PI*phaseSeed(i)};
});
const rms=Math.sqrt(modes.reduce((s,m)=>s+.5*m.a*m.a,0));
for(const m of modes)m.a*=.19/rms;
export function swellHeight(x,z,t){
    let h=0;
    for(const m of modes){
        const s=Math.sin(m.kx*x+m.kz*z+m.phase-m.omega*t);
        h+=m.a*(s+.23*(s*s-.5));
    }
    return h;
}
const groups=Array.from({length:3},(_,i)=>modes.slice(i*4,i*4+4));
const vec=(group,key)=>'vec4('+group.map(m=>m[key].toFixed(10)).join(',')+')';
export function spectrumShader(global){
    return (global?'uniform vec4 seaPhase[3];':'')+`
    vec4 swellSpectrum(vec2 x,float t,float footprint){
        vec4 result=vec4(0.);
        `+groups.map((g,i)=>`{
            vec4 u=${vec(g,'kx')},v=${vec(g,'kz')},a=${vec(g,'a')};
            vec4 phase=u*x.x+v*x.y+${global?'seaPhase['+i+']':vec(g,'phase')+'-'+vec(g,'omega')+'*t'};
            vec4 k=sqrt(u*u+v*v);
            a*=1.-smoothstep(vec4(.7),vec4(3.),k*footprint);
            vec4 s=sin(phase),gradient=a*cos(phase)*(1.+.46*s);
            result+=vec4(dot(a,s+.23*(s*s-.5)),dot(u,gradient),dot(v,gradient),dot(k*a,s));
        }`).join('\n')+`
        return result;
    }`;
}
