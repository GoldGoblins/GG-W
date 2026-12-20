import {mu0,epsilon0,e as charge} from './RelationCloudFields.js';
import {solarPower,radiation,sigma} from './RelationCloudMatter.js';

// Local Boussinesq approximation to the outer convection layer, in SI.
// Resolved variables are the temperature perturbation, face velocities,
// and transverse field-line displacements about a vertical guide field.
// This is a reduced model, not a stellar evolution or full MHD code.
const n=40,depth=8,area=n*n,size=area*depth,frames=24,substeps=3;
const dt=6,dx=1e5,rho=3e-4,cp=18000,Teff=5772,g=274;
import {electronMass,atomicMass,hydrogenIon,hydrogenQ} from './RelationCloudAtoms.js';
export const plasmaPeriod=frames*substeps*dt;
const fields=[.005,.20]; // T, illustrative quiet and active regions

// Steady pp-I equivalent of a specified escaping photon luminosity.
// Neutral atomic masses include the positron annihilation energy. Two
// pp neutrinos escape. Do not add binding energy again to measured GM.
export function ppChain(power=solarPower){
    const c=299792458,MeV=charge*1e6;
    const released=hydrogenQ*MeV,defect=released/(c*c),escape=2*.265*MeV;
    const cycles=power/(released-escape);
    return {cycles,weak:2*cycles,capture:2*cycles,helium:cycles,
        heat:(released-escape)*cycles,neutrinos:escape*cycles,
        defect:cycles*defect,MeV:released/MeV};
}

// Transverse electromagnetic waves. Cold collisionless electron response,
// high frequency relative to gyrofrequency. No propagation below cutoff.
// https://farside.ph.utexas.edu/teaching/315/Waves/node75.html
export function dielectric(ne,hz){
    if(!(ne>=0&&hz>0&&Number.isFinite(ne+hz)))throw new RangeError('plasma input');
    const fp=Math.sqrt(ne*charge**2/(epsilon0*electronMass))/(2*Math.PI);
    const epsilon=1-(fp/hz)**2;
    return {fp,epsilon,groupSpeed:299792458*Math.sqrt(Math.max(0,epsilon))};
}
// One transverse standing Fourier mode of the Maxwell–Drude equations.
// k is set by the specified *vacuum* frequency. Initial rms E = 1 V/m.
// In energy-normalized variables x=√ε E, b=B/√μ, j=J/(√ε ωp):
// x' = -ck b - ωp j, b' = ck x, j' = ωp x - ν j.
// Rotate the lossless pair exactly. Each half collision step transfers
// lost electron motion into heat. All terms below are spatial means.
export function fieldMode(ne,hz,collision=1e9){
    if(!(collision>=0&&Number.isFinite(collision)))throw RangeError('collision rate');
    const {fp}=dielectric(ne,hz);
    const freq=Math.hypot(fp,hz),a=hz/freq,d=fp/freq;
    const steps=256,dt=1/(32*freq),damp=Math.exp(-.5*collision*dt);
    const cos=Math.cos(Math.PI/16),sin=Math.sin(Math.PI/16);
    let x=Math.sqrt(epsilon0),b=0,j=0,heat=0;
    function relax(){
        const before=j;
        j*=damp;heat+=.5*(before*before-j*j);
    }
    for(let i=0;i<steps;i++){
        relax();
        const q=a*b+d*j,dq=(cos-1)*q+sin*x;
        x=cos*x-sin*q;
        b+=a*dq;j+=d*dq;
        relax();
    }
    const electric=.5*x*x,magnetic=.5*b*b,kinetic=.5*j*j;
    return {duration:steps*dt,initial:.5*epsilon0,electric,magnetic,kinetic,heat,
        error:electric+magnetic+kinetic+heat-.5*epsilon0};
}

export function photosphere(temperature,gravity){
    const T=temperature||Teff;
    // Scale a solar patch by the estimated pressure scale height and
    // acoustic crossing time. Limit extrapolation for giants and remnants.
    const lengthScale=Math.max(.2,Math.min(8,(T/Teff)*g/gravity));
    // Same H equilibrium as the cosmological clock. Solar hydrogen fraction
    // and nominal patch density, omitting electron donors from other elements.
    const nH=.74*rho/atomicMass,ionized=hydrogenIon(T,nH);
    const electronDensity=nH*ionized;
    return {T,lengthScale,period:plasmaPeriod*lengthScale/Math.sqrt(T/Teff),
        ...radiation(T),fields,nH,ionized,electronDensity,optical:dielectric(electronDensity,299792458/550e-9)};
}
export function convection(){
    const field=()=>new Float32Array(size);
    const data=new Uint8Array(size*frames*4),samples=[];
    const neighbours=Array.from({length:6},()=>new Uint16Array(size));
    const [left,right,back,front,down,up]=neighbours,seed=field();
    for(let k=0;k<size;k++){
        const i=k%n,j=Math.floor(k/n)%n,z=Math.floor(k/area);
        left[k]=i?k-1:k+n-1;right[k]=i===n-1?k-n+1:k+1;
        back[k]=j?k-n:k+area-n;front[k]=j===n-1?k-area+n:k+n;
        down[k]=z?k-area:k;up[k]=z===depth-1?k:k+area;
        if(!z)for(let l=0;l<19;l++){
            const a=l*2.399963;
            seed[k]+=Math.cos(2*Math.PI*(Math.round(4*Math.cos(a))*i+Math.round(4*Math.sin(a))*j)/n+l*l)*46;
        }
    }
    for(const [region,B] of fields.entries()){
        const tension=B*B/(mu0*rho*dx*dx);
        if(dt*Math.sqrt(tension)>=1)throw Error('Alfvén CFL');
        const x=field(),y=field(),u=field(),v=field(),w=field(),div=field();
        let temp=field(),next=field(),p=field(),relax=field();
        for(let k=0;k<size;k++)temp[k]=seed[k%area];
        let energy=0,electric2=0,net=0,heat=0,courant=0;
        for(let t=-26;t<frames*substeps;t++){
            // Momentum with linear magnetic tension vA² ∂²ξ/∂z².
            // The background pressure balances the mean weight.
            for(let k=0;k<size;k++){
                const a=down[k],b=up[k];
                u[k]+=dt*(tension*(x[a]+x[b]-2*x[k])-u[k]/220);
                v[k]+=dt*(tension*(y[a]+y[b]-2*y[k])-v[k]/220);
                if(k!==b)w[k]+=dt*(g*(temp[k]+temp[b])/(2*Teff)-w[k]/190);
            }
            // Projection on a staggered mesh. Periodic sides, closed top
            // and bottom. Pressure is scaled by dt/(rho*dx).
            for(let k=0;k<size;k++)div[k]=u[k]-u[left[k]]+v[k]-v[back[k]]+w[k]-(k<area?0:w[k-area]);
            for(let j=0;j<9;j++){
                for(let k=0;k<size;k++)relax[k]=(p[left[k]]+p[right[k]]+p[back[k]]+
                    p[front[k]]+p[down[k]]+p[up[k]]+3*p[k]-div[k])/9;
                [p,relax]=[relax,p];
            }
            for(let k=0;k<size;k++){
                u[k]-=p[right[k]]-p[k];v[k]-=p[front[k]]-p[k];w[k]-=p[up[k]]-p[k];
                x[k]+=dt*u[k];y[k]+=dt*v[k];
            }
            // Upwind heat flux across shared faces, with a prescribed
            // superadiabatic gradient and thermal exchange at the boundaries.
            const flux=(speed,a,b)=>speed*(speed>0?temp[a]:temp[b]);
            for(let k=0;k<size;k++){
                const l=left[k],r=right[k],b=back[k],f=front[k],a=down[k],h=up[k];
                const advection=(flux(u[l],l,k)-flux(u[k],k,r)+flux(v[b],b,k)-flux(v[k],k,f)+
                    (a===k?0:flux(w[a],a,k))-flux(w[k],k,h))/dx;
                const outflow=Math.max(0,u[k])+Math.max(0,-u[l])+Math.max(0,v[k])+Math.max(0,-v[b])+
                    Math.max(0,w[k])+(k===a?0:Math.max(0,-w[a]));
                courant=Math.max(courant,outflow*dt/dx);
                const rise=.5*(w[k]+(a===k?0:w[a])),dT=temp[k];
                const heatIn=k<area?(seed[k]-dT)*rho*cp*dx/55:0;
                const cooling=k>=size-3*area?.065*sigma*((Teff+dT)**4-Teff**4):0;
                const source=(heatIn-cooling)/(rho*cp*dx)+.0026*rise-dT/210;
                next[k]=Math.max(-780,Math.min(780,dT+dt*(advection+source)));
                if(t<0||t%substeps)continue;
                const i=4*(t/substeps*size+k)+region*2;
                data[i]=Math.round(128+next[k]*.16);
                data[i+1]=Math.round(128+Math.max(-127,Math.min(127,rise*.05)));
                const horizontal=u[k]**2+v[k]**2;
                // Local ideal electric field E = -v × B. The dielectric
                // response to a propagating wave is evaluated separately.
                electric2+=horizontal*B*B;
                energy+=.5*rho*(horizontal+rise*rise);
                heat+=rho*cp*rise*dT;net+=rise;
            }
            [temp,next]=[next,temp];
        }
        const count=size*frames;
        if(!(courant<1))throw Error('thermal CFL');
        // Local energy densities in the patch frame, in J/m³. The
        // conserved rest mass is already included in rho. The subset
        // below excludes internal energy and gravitational binding.
        const magnetic=B*B/(2*mu0),electricEnergy=.5*epsilon0*electric2/count;
        const excess=energy/count+magnetic+electricEnergy;
        samples.push({B,magnetic,electricEnergy,excess,massEquivalent:excess/299792458**2,courant,alfven:B/Math.sqrt(mu0*rho),electric:Math.sqrt(electric2/count),
            kinetic:energy/count,heat:heat/count,vertical:net/count});
    }
    return {data,n,depth,frames,samples};
}

// One bounded run per display context. The solver must not stall flight.
let loading;
export function plasmaData(){
    if(!loading)loading=new Promise(resolve=>{
        const fallback=()=>resolve(convection());
        if(typeof Worker==='undefined')return fallback();
        try{
            const job=new Worker(import.meta.url,{type:'module'});
            job.onmessage=e=>{job.terminate();resolve(e.data);};
            job.onerror=()=>{job.terminate();fallback();};
        }catch{fallback();}
    });
    return loading;
}
if(globalThis.location?.href===import.meta.url&&typeof document==='undefined'){
    const result=convection();
    postMessage(result,[result.data.buffer]);
}
// Expose the actual reduced-run diagnostics on demand. They refer to
// the Sun template, not to an observation of the selected object.
let report;
export async function plasmaReport(ghz=299792458/550){
    if(!(ghz>0&&ghz<=1e12))return '@plasma · ange frekvens i GHz, t.ex. @plasma 100';
    const layer=photosphere(Teff,g);
    const {fp,epsilon,groupSpeed}=dielectric(layer.electronDensity,ghz*1e9);
    report??=plasmaData().then(result=>result.samples);
    const rows=await report,fusion=ppChain(),mode=fieldMode(layer.electronDensity,ghz*1e9);
    return ['Solmodell · '+n+' × '+n+' × '+depth+' celler · medel över '+plasmaPeriod+' s',
        'ppI-ekvivalent i kärnan · '+fusion.MeV.toFixed(2)+' MeV per cykel · '+fusion.cycles.toExponential(3)+' cykler/s',
        'Fotoner '+fusion.heat.toPrecision(4)+' W · neutriner '+fusion.neutrinos.toPrecision(3)+' W · massdefekt '+fusion.defect.toPrecision(4)+' kg/s',
        'Svartkropp · topp '+(layer.peak*1e9).toFixed(1)+' nm · vid 550 nm '+(layer.radiance*1e-9).toPrecision(4)+' W/(m² sr nm)',
        ...rows.map(m=>m.B+' T · E (rms) '+m.electric.toFixed(2)+' V/m · rörelseenergi '+
            m.kinetic.toPrecision(3)+' J/m³ · värmeflöde uppåt '+m.heat.toPrecision(3)+' W/m² · E- och B-fält '+(m.magnetic+m.electricEnergy).toPrecision(3)+
            ' J/m³ · fält och rörelse motsvarar '+m.massEquivalent.toPrecision(3)+' kg/m³'),
        'Testfält 1 V/m · antagen kollisionsfrekvens 10⁹ s⁻¹ · värme '+mode.heat.toPrecision(3)+
            ' J/m³ på '+mode.duration.toPrecision(3)+' s · balansfel '+mode.error.toExponential(2)+' J/m³',
        'Väte i Saha-jämvikt vid 0,3 g/m³ gas · elektrontäthet '+layer.electronDensity.toExponential(2)+' m⁻³ · gräns '+(fp/1e9).toFixed(2)+' GHz',
        ghz.toFixed(2)+' GHz · εᵣ '+epsilon.toFixed(8)+' · '+(groupSpeed>0?
            'grupphastighet '+(groupSpeed/1000).toFixed(3)+' km/s':'ingen fortplantning i modellen')].join('\n');
}
export const plasmaShader=`
    uniform sampler2D planckMap;
    uniform float thermalRef;
    uniform highp sampler3D thermal;
    uniform float cycle,patchScale;
    // Each slab is one 3D snapshot. Clamp the vertical sample to the
    // slab's texel centres and interpolate the two times explicitly.
    vec4 snapshot(vec2 st,float h,float phase){
        float frame=fract(phase)*${frames}.;
        float z=clamp(.65+h*.21,.5/${depth}.,1.-.5/${depth}.);
        float a=(floor(frame)+z)/${frames}.;
        return mix(textureLod(thermal,vec3(st,a),0.),
            textureLod(thermal,vec3(st,a+1./${frames}.),0.),fract(frame));
    }
    vec4 convectionCell(vec2 st,float h){
        vec4 a=snapshot(st,h,cycle);
        vec4 b=snapshot(st+.37,h,cycle+.5);
        return mix(a,b,smoothstep(.22,.47,abs(fract(cycle)-.5)))-128./255.;
    }
    vec4 plasmaTransfer(vec3 p,float height,float ds){
        vec3 n=normalize(p);
        vec2 coord=vec2(n.x+.53*n.z,n.y-.37*n.z)*patchScale;
        float fine=noise3(p*.84)-.5;
        vec4 cells=convectionCell(coord+fine*.041,height);
        // Representative spot and penumbra, rotating with the body.
        vec2 spot=n.xy*87.;
        vec2 drift=.17*vec2(cos(6.283185*cycle),sin(6.283185*cycle));
        vec2 warp=vec2(noise3(vec3(spot*.83+drift,0.))-.5,
            noise3(vec3(spot.yx*.72-drift,.5))-.5);
        spot=mat2(1.09,.21,.08,.91)*spot+.29*warp;
        float radius=min(length(spot),1.53*length(spot-vec2(.31,-.24)))+.19*fine;
        float field=(1.-smoothstep(.24,1.02,radius))*step(.9,n.z);
        vec2 radial=spot/max(.01,length(spot));
        radial=mat2(.995,-.09,.09,.995)*radial+warp*.13;
        float strands=noise3(vec3(radial*4.8,radius*1.6-cycle))-.5;
        strands+=.52*(noise3(vec3(radial*11.,radius*2.7-cycle*2.))-.5);
        float penumbra=4.*field*(1.-field);
        vec2 cell=mix(cells.rg,cells.ba,field);
        float speed=cell.g;
        // Solar reference temperature. The absolute stellar brightness
        // and tint enter separately. Spot cooling is a model boundary.
        float thermalK=5772.+1594.*cell.r-2260.*field*field+
            2700.*strands*penumbra+360.*fine-230.*height;
        float power=pow(clamp(thermalK/5772.,.38,1.42),4.);
        float roof=.27*speed-.35*field*field+.129*fine+.18*strands*penumbra;
        float tau=ds*4.8*exp(clamp((roof-height)*6.,-15.,3.));
        float rank=clamp((log2(max(1.,thermalK*thermalRef/5772.))-9.)*32.,0.,256.);
        vec3 hue=texture2D(planckMap,vec2((rank+.5)/257.,.5)).rgb;
        return vec4(hue*power,tau);
    }`;
