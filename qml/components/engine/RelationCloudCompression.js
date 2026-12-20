// A controlled test on a reference cylinder. SI internally. Positive shortening.
// The atlas and the lab read the same path. A seek never reverses dissipation.
import {marineDensity} from './RelationCloudOceanAtlas.js';

const h0=.001,r0=.0005,A0=Math.PI*r0*r0,V0=A0*h0;
const T0=293.15;
const phases=['Obelastad','Belastning','Maxlast','Avlastning','Efter avlastning'];
export const materials=[
    {type:'copper',name:'OFHC-koppar',peak:15,max:35},
    {type:'quartz',name:'Kvarts · c-axel',peak:.05,max:.1},
    {type:'water',name:'Sötvatten',peak:2,max:3.5,SP:0},
    {type:'sea',name:'Havsvatten · SP 35',peak:2,max:3.5,SP:35}
];
// Room-temperature reference hardening of annealed OFHC. No rate or
// thermal softening. E, nu rounded. Contact and tool sizes are scenarios.
const E=117e9,Y=90e6,B=292e6,n=.31,nu=.34,heatFraction=.9;
const capacity=8940*V0*385,tools=4*capacity,conductance=2*A0*400;
const decay=conductance*(1/capacity+1/tools);
const quartzE=(106.4-2*12.4**2/(86.6+6.74))*1e9,quartzNu=12.4/(86.6+6.74);
function solve(target,hi,value){
    if(target===0)return 0;
    let lo=0;
    for(let i=0;i<54;i++){
        const mid=(lo+hi)*.5;
        if(value(mid)<target)lo=mid;
        else hi=mid;
    }
    return (lo+hi)*.5;
}
function plastic(e){
    return e<=Y/E?0:solve(e,e,p=>p+(Y+B*p**n)/E);
}
function stored(p){return V0*(Y*p+B*p**(n+1)/(n+1));}
function specimen(e,p,m){
    const cu=m.type==='copper',k=cu?E:quartzE,v=cu?nu:quartzNu;
    // Log strain conjugate to axial Kirchhoff stress per initial volume.
    // The plastic part has determinant one. Lateral traction is zero.
    const elastic=Math.max(0,e-p),stress=k*elastic;
    const h=h0*Math.exp(-e),r=r0*Math.exp(.5*p+v*elastic),area=Math.PI*r*r;
    const force=stress*V0/h,energy=stress*elastic*V0*.5;
    const mass=(cu?8940:2648)*V0;
    return {h,r,mass,rho:mass/(area*h),force,pressure:force/area,elastic:energy,plastic:p};
}

function liquid(m,compression){
    // Isothermal compression in a closed bore of fixed cross-section.
    // Reversible boundary work (relative to the atmosphere) = -integral P dV.
    const rho0=marineDensity(20,m.SP),s=p=>1-rho0/marineDensity(20,m.SP,p);
    const pressure=solve(compression,1e8,s);
    let sum=0;
    for(let i=1;i<32;i++)sum+=(i%2?4:2)*s(i*pressure/32);
    const work=pressure*V0*(compression-(sum+compression)/96);
    return {h:h0*(1-compression),r:r0,mass:rho0*V0,rho:rho0/(1-compression),force:pressure*A0,pressure,
        work,plastic:0,elastic:work,temperature:T0,toolTemperature:T0,defects:0,heat:0,toolHeat:0};
}

// Fifteen seconds to peak, then fifteen back to the original tool gap.
// Integrate the exact two-capacity exchange with interval-average heat
// input. Store knots so fractional and out-of-order queries are reproducible.
export function pressCycle(type='copper',percent){
    const m=materials.find(x=>x.type===type);
    if(!m)throw RangeError('Okänt prov');
    percent??=m.peak;
    if(!Number.isFinite(percent)||percent<=0||percent>m.max)throw RangeError('Utanför provets intervall');
    const peak=percent/100,eMax=-Math.log1p(-peak),cu=type==='copper';
    const pMax=cu?plastic(eMax):0;
    const intervals=300,tick=15/intervals;
    const knots=new Float64Array(intervals+1);
    function exchange(x,dt,q){
        const a=decay*dt;
        return x*Math.exp(-a)+(q/capacity)*(a?-Math.expm1(-a)/a:1);
    }
    function heatAt(i){return heatFraction*stored(plastic(-Math.log1p(-peak*i/intervals)));}
    if(pMax){
        let q0=0;
        for(let i=1;i<=intervals;i++){
            const q=heatAt(i);
            knots[i]=exchange(knots[i-1],tick,q-q0);q0=q;
        }
    }
    const contactEnd=15+15*(1+Math.expm1(-pMax)/peak);
    function at(t){
        if(!Number.isFinite(t))throw RangeError('Ogiltig provtid');
        const time=Math.max(0,Math.min(30,t));
        const phase=phases[time===0?0:time<15?1:time===15?2:time<30?3:4];
        const c=peak*(time<=15?time:30-time)/15,gap=h0*(1-c);
        if(m.SP!=null)return {time,phase,gap,...liquid(m,c)};
        const wanted=-Math.log1p(-c);
        const p=cu?(time>=15?pMax:plastic(wanted)):0;
        const body=specimen(Math.max(wanted,p),p,m),work=stored(p);
        const q=heatFraction*work;
        let delta=0;
        if(q&&time>=15)delta=exchange(knots[intervals],Math.min(time,contactEnd)-15,0);
        else if(q){
            const i=Math.floor(time/tick);
            delta=exchange(knots[i],time-i*tick,q-heatAt(i));
        }
        const toolHeat=tools*(q-capacity*delta)/(capacity+tools);
        return {time,phase,gap,...body,work:body.elastic+work,heat:q-toolHeat,toolHeat,
            temperature:T0+(q-toolHeat)/capacity,toolTemperature:T0+toolHeat/tools,defects:work-q};
    }
    return {m,percent,at,contactEnd};
}

const names=new Map([['koppar','copper'],['cu','copper'],['kvarts','quartz'],
    ['vatten','water'],['sötvatten','water'],['havsvatten','sea']]);
export function pressureText(a){
    const fmt=(x,n)=>x.toFixed(n).replace('.',',');
    return a.phase+' · '+fmt(a.time,2)+' s · '+fmt(a.pressure*1e-6,3)+' MPa · '+fmt(a.force,3)+' N\n'+
        'Höjd '+fmt(a.h*1000,6)+' mm · diameter '+fmt(2000*a.r,6)+' mm · '+fmt(a.rho,2)+' kg/m³\n'+
        'Prov '+fmt(a.temperature,3)+' K · verktyg '+fmt(a.toolTemperature,3)+' K\n'+
        'Nettoarbete '+fmt(a.work*1000,5)+' mJ · värme i prov och verktyg '+fmt(1000*(a.heat+a.toolHeat),5)+' mJ';
}
export function pressureCurve(name){
    if(!/^(?:kurva )?tryckprov(?: |$)/.test(name))return;
    const match=/^(?:kurva )?tryckprov(?: ([a-zö]+))?(?: (\d+(?:[.,]\d+)?)\s*%?)?$/.exec(name);
    const type=names.get(match?.[1]??'koppar'),m=materials.find(x=>x.type===type);
    const pct=match?.[2]?Number(match[2].replace(',','.')):m?.peak;
    if(!match||!m||!(pct>0&&pct<=m.max))return {message:
        'Prova @tryckprov koppar 15 · kvarts 0,05 · vatten 2 · havsvatten 2\n'+
        'Ange förkortningen i procent över noll, högst 35 för koppar, 0,1 för kvarts eller 3,5 för vatten.'};
    const cycle=pressCycle(type,pct);
    const samples=Array.from({length:301},(_,i)=>cycle.at(i/10));
    const title='Tryckprov · '+m.name+' · '+String(pct).replace('.',',')+' %';
    const note=m.SP!=null?'Sluten cylinder · isoterm EOS-80 vid 20 °C · arbete relativt lufttrycket':
        type==='copper'?'Fri sidoyta · elastoplastisk modell med värmeutbyte · uppskattad verktygskontakt':
        'Fri sidoyta · elastisk modell längs c-axeln · brott ingår ej';
    const heading=title+'\nReferensprov Ø 1 mm × 1 mm · '+note;
    const at=i=>heading+'\n'+pressureText(samples[i])+'\nKvarvarande höjd efter avlastning '+(samples[300].h*1000).toFixed(6).replace('.',',')+' mm';
    return {title,message:at(150),at,unit:'MPa',primary:'Tryck',selected:150,jumpLabel:'Visa prov',
        values:samples.map(a=>a.pressure*1e-6),times:samples.map((_,i)=>i),labels:samples.map(a=>a.time.toFixed(1).replace('.',',')+' s')};
}
