// SI apart from the salinity (g/kg) and water temperature (°C) inputs.
// See tools/world/SURVEY-CREDITS.md for fits, ranges and model assumptions.
// Bolometric flux, diluted by geometry and then by optical depth.
// SI throughout. T(peak) is for radiance per unit wavelength.
import {kelvin,sigma,zeroC} from './RelationCloudThermodynamics.js';
export {sigma};
export const solarPower=3.828e26;
export const irradiance=(watts,metres,tau=0)=>watts/(4*Math.PI*metres**2)*Math.exp(-tau);
export const sunAtOneAU=irradiance(solarPower,149597870700);
export function radiation(T,wavelength=550e-9){
    kelvin(T);
    if(!(wavelength>0&&Number.isFinite(wavelength)))throw RangeError('wavelength');
    if(!T)return {flux:0,peak:null,radiance:0};
    const c=299792458,h=6.62607015e-34,k=1.380649e-23;
    const radiance=2*h*c*c/wavelength**5/Math.expm1(h*c/(wavelength*k*T));
    return {flux:sigma*T**4,peak:2.897771955e-3/T,radiance};
}
// Local burning bed. Inputs are wet kilograms, water mass percent and
// oxygen volume percent. Reference airflow is supplied by the open hearth.
// Dry lower heating value (J/kg), exposed fuel (kg/s), reference soot yield.
const fuels=new Map([['ved',[18e6,.0048,.011]],['kol',[30e6,.0019,.002]],['halm',[15e6,.013,.024]]]);
export function combustion({fuel='ved',mass=2,moisture=16,oxygen=20.95,start=0}={},time=0,area=1){
    if(!fuels.has(fuel)||!(area>0&&Number.isFinite(area)&&mass>=.01&&mass<=30&&moisture>=0&&moisture<=100&&oxygen>=0&&oxygen<=21))
        throw RangeError('fuel boundary');
    const [heat,feedPerArea,yieldSoot]=fuels.get(fuel);
    const feed=area*feedPerArea;
    const dry=mass*(1-moisture/100);
    const drying=(mass-dry)*(4184*80+2.257e6);
    const net=Math.max(0,dry*heat-drying);
    const oxygenRate=area*.036*32*oxygen/(28*(100-oxygen)+32*oxygen);
    const available=Math.min(feed,oxygenRate*13.1e6/heat);
    // For geometrically similar pieces the exposed area falls as m^(2/3).
    // Integrate analytically, including the last partial second and rewind.
    const duration=available&&net?3*dry/available:0;
    const age=time-start;
    const size=duration?Math.max(0,1-Math.max(0,age)/duration):1;
    const fraction=duration&&age>=0?size*size:0;
    const rate=available*fraction,watts=dry?rate*net/dry:0;
    const oxygenUsed=rate*heat/13.1e6;
    const smoke=rate*yieldSoot*(1+2*(1-available/feed));
    return {duration,remaining:dry*size**3,energy:net*(1-size**3),net,watts,oxygenUsed,smoke,
        radiation:.26*watts,convection:.74*watts};
}

const g=9.81,clamp=(x,l,h)=>Math.max(l,Math.min(x,h));
export const gasSpeed2=(T,molarMass)=>8.314462618*T/molarMass;

// Balance drag and Coriolis against the hydrostatic pressure contrast
// between two columns with the same pressure at the top. Positive dT
// means a warmer column in the positive direction. Linearized in dT/T.
export function thermalWind(T,dT,latSin,depth=450,span=95000,gravity=g,rotation=7.292115e-5){
    const force=gravity*depth*dT/(T*span),f=2*rotation*latSin,drag=1/3800;
    const gain=force/(drag*drag+f*f);
    return {along:drag*gain,across:-f*gain,force};
}

// EOS-80 density at the surface. Sharqawy viscosity, IAPWS surface
// tension with the seawater correction. Liquid range used here 0–35 °C.
export function water(T,S){
    if(!(T>=0&&T<=35&&S>=0&&S<=40))throw RangeError('water state');
    const fresh=999.842594+T*(.06793952+T*(-.00909529+T*(.0001001685+T*(-1.120083e-6+T*6.536332e-9))));
    const a=.824493+T*(-.0040899+T*(.000076438+T*(-8.2467e-7+T*5.3875e-9)));
    const b=-.00572466+T*(.00010227-T*1.6546e-6);
    const density=fresh+S*(a+b*Math.sqrt(S)+.00048314*S);
    const t=1-(273.15+T)/647.096,s=S*.001;
    const tension=.2358*t**1.256*(1-.625*t)*(1+(.000226*T+.00946)*Math.log1p(.0331*S));
    const mu=4.2844e-5+1/(.157*(T+64.993)**2-91.296);
    const viscosity=mu*(1+(1.541+T*(.01998-.0000952*T))*s+(7.974+T*(-.07561+.0004724*T))*s*s);
    // Quan–Fry at 550 nm. Limit the optical fit to its calibrated range.
    const C=Math.min(30,T),w=550;
    const index=1.31405+(.0001779-.00000105*C+1.6e-8*C*C)*Math.min(35,S)-2.02e-6*C*C+
        (15.868+.01155*Math.min(35,S)-.00423*C)/w-4382/w**2+1.1455e6/w**3;
    return {T,S,density,tension,viscosity,nu:viscosity/density,index};
}

// Transport coefficients for a condensed surface. Keep vapour and ice
// outside the empirical liquid range, with their own phase fractions.
// Between 35 and 100 °C extend fresh density with the Kell approximation.
// Outside this envelope use a boundary estimate, never extrapolate the fits.
export function transport(medium){
    const T=medium.T-zeroC,S=medium.diagram.S,c=clamp(T,0,100);
    const ref=water(Math.min(c,35),S);
    if(c<=35)return {...ref,T,limited:T<0||!medium.liquid};
    const fresh=t=>1000*(1-(t+288.9414)*(t-3.9863)**2/(508929.2*(t+68.12963)));
    const density=ref.density+fresh(c)-fresh(35);
    const ratio=t=>4.2844e-5+1/(.157*(t+64.993)**2-91.296);
    const viscosity=ref.viscosity*ratio(c)/ratio(35),x=1-(c+zeroC)/647.096;
    return {...ref,T,density,viscosity,nu:viscosity/density,tension:.2358*x**1.256*(1-.625*x),
        limited:T>100||!medium.liquid||!!S};
}
// Aquarius A1–A4, y vertical. Closed recirculation within a moving
// parcel, with no flux through the ellipsoidal boundary.
export const coastWater=water(18,34);
export function circulation(liquid,R,H,U,a=.3){
    if(!(R>0&&H>0&&a>0&&a<.5&&Number.isFinite(R+H+U)))throw RangeError('circulation');
    let hi=Math.sqrt(.5+a),lo=Math.sqrt(.5-a);
    for(let i=0;i<12&&hi-lo>2e-16;i++)[hi,lo]=[(hi+lo)/2,Math.sqrt(hi*lo)];
    const period=U?Math.PI*H/(Math.abs(U)*hi):Infinity;
    const {density:rho,viscosity:mu}=liquid,flux=Math.PI*R*R*rho*U/4;
    function at(x,y,z){
        const u=(x*x+z*z)/(R*R),w=y/H;
        const pressure=rho*U*U*(w*w-.5*w**4-.5*(R/H)**2*u*(1-u))-2*mu*U*(4/(R*R)+1/(H*H))*y;
        return {psi:u*(1-u-w*w),velocity:[U*x*y/(H*H),U*(1-2*u-w*w),U*z*y/(H*H)],pressure};
    }
    return {period,split:R/Math.SQRT2,flux,returnFlux:-flux,minimum:-rho*(U*R/H)**2/8,at};
}

// Moist enthalpy per kg of dry air, constant heat capacities. Temperature
// is kelvin in gas cells. Saturation is over liquid, including supercooled
// droplets. No ice, precipitation, dissolved gas or salt in the vapour.
const cpAir=1005,L=2.45e6;
export function saturation(T,p){
    const t=T-273.15,es=611.2*Math.exp(17.67*t/(t+243.5));
    return es>=p?Infinity:.622*es/(p-es);
}
export function parcel(temperature,pressure,total){
    // Solve cp T + L qv = cp Tdry + L qtotal at constant pressure.
    // The dry parcel may have cooled below its dew point on ascent.
    let condensed=0;
    if(total>saturation(temperature,pressure)){
        let lo=0,hi=total;
        for(let i=0;i<20;i++){
            const mid=(lo+hi)*.5;
            if(total-mid>saturation(temperature+mid*L/cpAir,pressure))lo=mid;
            else hi=mid;
        }
        condensed=(lo+hi)*.5;
    }
    const T=temperature+condensed*L/cpAir,vapour=total-condensed;
    // Partial pressures add. Condensate adds inertia but no gas pressure.
    const dry=pressure/(287.05*T*(1+vapour/.622));
    const liquid=dry*condensed,density=dry*(1+total);
    const extinction=3*liquid/(2*1000*10e-6);
    return {T,pressure,density,liquid,vapour,condensed,extinction};
}

// Lift a mixed parcel in local hydrostatic pressure. Each layer samples
// the same underlying parcel, not an additional source of water.
export function cloudColumn(air,humidity=.76){
    const {temperature,pressure,H}=air;
    const q=air.vapour??humidity*saturation(temperature,pressure);
    return Array.from({length:25},(_,i)=>{
        const z=200*i,p=pressure*Math.exp(-z/H);
        return parcel(temperature-g*z/cpAir,p,q);
    });
}

// Reduced shelf cross-section. Two lateral columns, three layers,
// equal and opposite transport under a rigid lid. Hydrostatic pressure
// from density differences drives shear even with zero surface stress.
const step=120;
export function ocean({T=15,S=35,deltaT=0,deltaS=0,wind=0,solar=0,bottomHeat=0,lat=0,air,humidity=.76,
    depth=200,column}={}){
    // Retain three wet control volumes, clipped to the local bathymetry.
    // The model resolves the upper 200 m. Do not mix through the sea bed.
    const bottom=clamp(depth,.25,200);
    const h1=Math.min(12,bottom*.3),h2=Math.min(48,(bottom-h1)*.45);
    const thickness=[h1,h2,bottom-h1-h2];
    let floor=0;
    const profile=thickness.map((h,i)=>{
        const local=i&&column?column(floor+h*.5):null;
        floor+=h;
        return {T:local?.T??[T,(T+4)*.5,4][i],S:local?.S??S};
    });
    const section=[-1,1].map(side=>thickness.map((h,z)=>({
        h,T:clamp(profile[z].T+side*deltaT*[.5,.23,.04][z],0,35),
        S:clamp(profile[z].S+side*deltaS*[.5,.35,.1][z],0,40)
    })));
    const velocity=[0,0,0],cross=[0,0,0],f=2*7.292115e-5*lat;
    const acc=[0,0,0],span=12000,ref=1025,cp=3990;
    // Two 600 m marine boundary layers coupled to the same water cells.
    // A rigid lid keeps layer volumes fixed. Freshwater mass exchange
    // is tracked separately, without changing the bulk salinity tracer.
    const atmosphere=air&&section.map(()=>({temperature:air.temperature,pressure:air.pressure,H:air.H,
        vapour:humidity*saturation(air.temperature,air.pressure),mass:600*air.density,freshwater:0}));
    const moistEnergy=()=>atmosphere?.reduce((s,a)=>s+a.mass*(cpAir*a.temperature+L*a.vapour),0)??0;
    const startAir=moistEnergy(),baseWind=wind;
    let lateral=air?.cross??0;
    const inventory=()=>section.reduce((s,col)=>col.reduce((a,l)=>({
        heat:a.heat+ref*cp*l.h*l.T,salt:a.salt+l.h*l.S}),s),{heat:0,salt:0});
    const initial=inventory();
    let absorbed=0;
    // Explicit, finite response to the selected forcing (two hours).
    // Exchange heat conservatively between layers. Turn over unstable pairs.
    for(let i=0;i<60;i++){
        if(atmosphere){
            const dT=atmosphere[1].temperature-atmosphere[0].temperature;
            const response=thermalWind(air.temperature,dT,lat,600,span);
            wind=baseWind+response.along;lateral=(air.cross??0)+response.across;
        }
        for(const [j,layers] of section.entries()){
            const [a,b,c]=layers;
            // The two columns receive different non-negative fractions
            // of insolation. Count only heat admitted within the fit.
            const top=a.T,bottom=c.T;
            a.T=clamp(a.T+step*solar*(j?.95:.85)/(ref*cp*a.h),0,35);
            c.T=clamp(c.T+step*bottomHeat*(j?1:.5)/(ref*cp*c.h),0,35);
            absorbed+=ref*cp*(a.h*(a.T-top)+c.h*(c.T-bottom));
            if(atmosphere){
                const cap=ref*cp*a.h,sky=atmosphere[j];
                const contact=.0012*step*air.density*Math.hypot(wind-velocity[0],lateral-cross[0],.35);
                const sensible=contact*cpAir*(a.T+273.15-sky.temperature);
                const vapour=contact*((1-.00054*a.S)*saturation(a.T+273.15,sky.pressure)-sky.vapour);
                const transfer=sensible+L*vapour;
                // Limit the whole exchange together at the liquid fit bounds.
                const factor=transfer>0?Math.min(1,cap*a.T/transfer):
                    transfer<0?Math.min(1,cap*(35-a.T)/-transfer):1;
                a.T=clamp(a.T-factor*transfer/cap,0,35);
                sky.temperature+=factor*sensible/(cpAir*sky.mass);
                sky.vapour+=factor*vapour/sky.mass;
                sky.freshwater+=factor*vapour;
            }
            for(let k=0;k<2;k++){
                const lo=layers[k+1],hi=layers[k];
                const unstable=water(hi.T,hi.S).density>water(lo.T,lo.S).density;
                const m=unstable?hi.h*lo.h/(hi.h+lo.h):.00001*step;
                const heat=m*(hi.T-lo.T),salt=m*(hi.S-lo.S);
                hi.T-=heat/hi.h;lo.T+=heat/lo.h;
                hi.S-=salt/hi.h;lo.S+=salt/lo.h;
            }
        }
        let p=0,mean=0;
        const drag=(air?.density??1.225)*.0013*Math.hypot(wind-velocity[0],lateral-cross[0])/ref;
        // Treat the wind stress implicitly in a very shallow cell.
        const stress=drag/(1+step*drag*(1/h1-1/bottom));
        const sideStress=stress*(lateral-cross[0]);
        for(let k=0;k<3;k++){
            const l=section[0][k],r=section[1][k];
            const dp=g*l.h*(water(l.T,l.S).density-water(r.T,r.S).density);
            acc[k]=(p+.5*dp)/(ref*span);
            if(!k)acc[k]+=stress*(wind-velocity[0])/l.h;
            p+=dp;
            mean+=acc[k]*l.h/bottom;
        }
        for(let k=0;k<3;k++){
            const u=velocity[k],v=cross[k];
            velocity[k]+=step*(acc[k]-mean+f*v-u/14400);
            cross[k]+=step*(-f*u-v/14400+sideStress*((k?0:1/thickness[0])-1/bottom));
        }
    }
    const l=section[0][0],r=section[1][0];
    const liquid=water(.5*(l.T+r.T),.5*(l.S+r.S));
    const end=inventory();
    return {liquid,velocity,cross,section,wind,lateral,absorbed,atmosphere,
        heatError:end.heat-initial.heat-absorbed+(moistEnergy()-startAir),saltError:end.salt-initial.salt};
}

// Linear capillary–gravity dispersion and viscous amplitude decay.
export function wave(k,depth,medium,speed=0){
    const omega=Math.sqrt((g*k+medium.tension*k**3/medium.density)*Math.tanh(k*depth));
    return {omega:omega+speed*k,decay:2*medium.nu*k*k};
}
export function tide(mu,radius,distance,cosine){
    return mu*radius**2/(2*g*distance**3)*(3*cosine*cosine-1);
}
