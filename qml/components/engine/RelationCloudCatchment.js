// Catchment-scale routing and local hydraulic boundaries use the same
// metres, seconds, salt inventory and heat reference. Model inflows/settings
// are not telemetry. All mutable accounting belongs to the visiting world.
import {basinOf,lakeKind,waterSection} from './RelationCloudWaterways.js';
import {water} from './RelationCloudMatter.js';
import {precipitationPhase} from './RelationCloudInterception.js';
import {phaseDiagram,waterAt,waterEnergy,iceZero,zeroC,liquidCp} from './RelationCloudThermodynamics.js';
const day=86400,rho=1000,clamp=(x,l,h)=>Math.max(l,Math.min(x,h));
// Area km², upstream catchment km², reference depth, reference outlet m³/s,
// stages, outlet reach length km and width. Ratings are model assumptions.
const known=new Map([
    ['Vänern',[5450,46830,27,540,44.33,63,200]],
    ['Vättern',[1886,6376,40,40,88.51,77,65]],
    ['Mälaren',[1073,22600,12.8,165,.86,6,115]]
]);
// Drainage area at the SMHI station (km²), not at the sea. HydroObs
// metadata, discharge parameter 1 or lake level parameter 3.
const drainage=new Map(Object.entries({
    Siljan:11973,Hjälmaren:4053,Båven:774.7,Ringsjön:395.5,Storsjön:12088,
    Emån:4440.9,Ångermanälven:30638,Kalixälven:13000,Torneälven:33929.6,
    'Pite älv':6930.9,'Lule älv':24923.5,'Ume älv':26567.8,'Skellefte älv':11308.7,
    Indalsälven:25760.7,Ljusnan:14716,Ljungan:4295.2,Dalälven:28920.5
}));
export const sectionOf=waterSection;
// SGI GÄU 3 gives a reference partition of the mean, not a valve
// setting. Channel widths, depths and travel times are lumped estimates.
const lower={north:{share:.75,width:210,depth:4.8,length:15000},south:{share:.25,width:130,depth:5.2,length:22310}};
export function geometry(site){
    const key=basinOf(site),selected=known.get(key);
    const lake=selected||lakeKind(site);
    const area=lake?(selected?.[0]??site.size):0;
    const depth=selected?.[2]??site.meanDepth??site.depth;
    const width=selected?.[6]??(lake?clamp(Math.sqrt(area)*4,6,600):site.width);
    const length=selected?.[5]??(lake?40:Math.max(.5,site.size));
    const riverDepth=key==='Vänern'?4.81:lake?clamp(.24*Math.sqrt(width),.6,6):depth;
    const slope=lake?(selected?.[4]??Math.max(1,site.level))/(length*1000):Math.max(1e-6,site.slope);
    const rough=site.kind==='canal'?.02:width<40?.049:.035;
    const radius=width*riverDepth/(width+2*riverDepth);
    const speed=Math.min(3.5,Math.sqrt(Math.max(0,slope))*radius**(2/3)/rough);
    const coast=site.kind==='ocean',closed=site.kind==='salt'||!!site.endorheic;
    // A terminal lake still receives rain, groundwater and upstream flow.
    // Only the outlet disappears from the storage balance.
    const Q=coast?0:closed?site.throughput??0:selected?.[3]??site.throughput??(lake?.45*Math.sqrt(area):width*riverDepth*speed);
    const catchment=Math.max(0,(selected?.[1]??drainage.get(key)??site.watershed??(coast?0:Math.max(area*3,.04,Math.min(6e6,Q*48))))-area);
    const share=key==='Vänern'?.3:key==='Mälaren'?.1:1;
    return {key,share,lakeArea:area*1e6,land:catchment*1e6,Q,width,length:length*1000,
        level:selected?.[4]??site.level,depth,riverDepth,slope,rough,closed,coast};
}
function reservoir(area,depth,T,p,S){
    const v=area*depth,skin=Math.min(v,.2*area);
    const state=waterAt(T,p,S);
    const deep=waterAt(Math.max(T,zeroC+4),p,S).H;
    return {area,depth,v,mixed:.2,energy:rho*((v-skin)*deep+skin*state.H),skin:state.H,
        salt:S*v,flow:0,velocity:0,evaporated:0};
}
function topVolume(box){return Math.min(box.v,box.mixed*box.area);}
function contents(box){
    const skin=topVolume(box);
    const deep=box.v-skin;
    return {skin,deep,H:deep>1e-8?(box.energy/rho-skin*box.skin)/deep:box.skin};
}
function phase(box,p){
    return waterEnergy(Math.max(iceZero,box.skin),phaseDiagram(p,box.v?clamp(box.salt/box.v,0,40):0));
}
function resize(box,v,energy,salt,skin){
    box.v=Math.max(0,v);box.salt=Math.max(0,salt);
    box.energy=box.v>0?energy:0;
    box.skin=box.v>0&&box.v<=box.area*box.mixed?Math.max(iceZero,energy/(box.v*rho)):skin;
}
function supply(box,v,H,S){
    if(!(v>0))return;
    const top=topVolume(box),add=Math.min(v,Math.max(0,box.mixed*box.area-top));
    const skin=top+add>0?(box.skin*top+H*add)/(top+add):H;
    resize(box,box.v+v,box.energy+rho*v*H,box.salt+v*S,skin);
}
function transfer(box,next,demand,p){
    const c=contents(box),free=phase(box,p).liquid;
    // Floating ice is retained. The downstream box receives the same
    // volume, heat and dissolved salt as leave the upstream boundary.
    const v=Math.min(demand,c.deep+c.skin*free);
    if(!(v>0))return {v:0,salt:0,energy:0};
    const surface=Math.max(0,v-c.deep);
    const H=(c.H*(v-surface)+(box.skin<0&&free<1?
        liquidCp*(phase(box,p).T-zeroC):box.skin)*surface)/v;
    const salt=box.salt*Math.min(1,v/Math.max(v,c.deep+c.skin*free));
    const energy=rho*v*H;
    resize(box,box.v-v,box.energy-energy,box.salt-salt,box.skin);
    if(next)supply(next,v,H,salt/v);
    return {v,energy,salt};
}
function totals(st){
    let volume=st.snow+st.ground+st.soil,salt=0,heat=0;
    for(const group of [st.boxes,st.mouths??{}])for(const box of Object.values(group)){
        volume+=box.v;salt+=box.salt;heat+=box.energy;
    }
    return {volume,salt,heat};
}
export function catchmentError(st){
    const a=totals(st),b=st.start,m=st.budget;
    return {volume:a.volume-b.volume-(m.rain+m.springs+m.tide-m.evaporated-m.outlet),
        salt:a.salt-b.salt-(m.saltIn-m.saltOut),
        heat:a.heat-b.heat-(m.heatIn-m.heatOut)};
}
// Seasonal prior for an unobserved surface, mixed with heat retained
// by the bulk. It only initializes a run. Subsequent heat is integrated.
export function surfacePrior(site,air){
    const c=air.temperature-zeroC;
    if(site.kind==='ocean'&&site.normal?.actual!=null)return zeroC+clamp(site.normal.actual,-55,40);
    if(site.kind==='ocean'&&air.skin!=null)return zeroC+clamp(air.skin,-55,40);
    const base=clamp(.45*c+.55*7+(site.width?1.4:0),-26,32);
    const q=site.thermal;
    return zeroC+(lakeKind(site)&&q?.usable?q.weight*q.value+(1-q.weight)*base:base);
}
export function startCatchment(site,air,observation=null,antecedent=null){
    const g=geometry(site),boxes={};
    const T=surfacePrior(site,air),p=air.pressure;
    if(!g.lakeArea&&antecedent?.mean>0)g.Q=antecedent.mean;
    if(g.coast)boxes.sea=reservoir(1e6,clamp(site.depth,.5,200),T,p,site.salinity);
    else{
        const channel=g.width*g.length;
        if(g.lakeArea){
            boxes.inlet=reservoir(Math.max(5000,channel*.65),Math.min(3,g.riverDepth),Math.max(zeroC+.2,T),p,0);
            boxes.lake=reservoir(g.lakeArea,g.depth,T,p,site.salinity);
        }
        if(!g.closed)boxes.river=reservoir(channel,g.riverDepth,g.lakeArea?Math.max(zeroC+.2,T):T,p,0);
    }
    if(g.key==='Vänern'){
        for(const [zone,q] of Object.entries(lower)){
            boxes[zone]=reservoir(q.width*q.length,q.depth,Math.max(zeroC+.2,T),p,0);
        }
    }
    // Constrain the launch, then integrate interventions independently.
    // Station flow includes reverse discharge. The reference depth remains
    // fixed so the reconstructed stage still uses the gauge datum.
    if(observation?.level!=null&&boxes.lake){
        const depth=Math.max(.2,g.depth+observation.level-g.level);
        boxes.lake=reservoir(g.lakeArea,depth,T,p,site.salinity);
        boxes.lake.depth=g.depth;
    }
    for(const zone of ['inlet','river','south']){
        const box=boxes[zone];
        const reading=observation?.[zone]?.water??(zone==='river'?observation?.water:null);
        if(box&&reading!=null)boxes[zone]=reservoir(box.area,box.depth,zeroC+reading,p,0);
    }
    const st={g,boxes,soil:0,ground:0,snow:0,rain:null,heat:{},p:null,input:null,spent:0,
        budget:{rain:0,springs:0,tide:0,evaporated:0,outlet:0,saltIn:0,saltOut:0,heatIn:0,heatOut:0}};
    if(antecedent&&g.lakeArea&&!g.closed){
        // Estimate net supply from storage change plus measured outflow.
        // Initialise the two linear stores, rather than adding that same
        // supply every day on top of the runoff subsequently routed here.
        const gross=antecedent.flow+g.lakeArea*antecedent.rate;
        const net=Math.max(0,gross),base=Math.max(0,g.Q-g.land*.001/day);
        const recharge=Math.max(0,net-base);
        st.soil=Math.min(.06*g.land,recharge*3*day);
        st.ground=Math.max(0,recharge-.2*st.soil/(3*day))*24*day;
        st.antecedent={...antecedent,gross};
    }
    st.start=totals(st);
    for(const [zone,box] of Object.entries(boxes))
        box.flow=zone==='inlet'?g.Q*g.share:(observation?.flow??g.Q)*(lower[zone]?.share??1);
    if(boxes.inlet)boxes.inlet.flow=observation?.inlet?.flow??
        (st.antecedent?g.share*Math.max(0,st.antecedent.gross):boxes.inlet.flow);
    // Effective boundaries for an initially reversing tidal reach. Where
    // available the caller replaces these priors with a local WOA normal.
    if((g.level<3||boxes.north)&&boxes.river)g.estuary={T:9,S:g.key==='Mälaren'?6:25};
    return st;
}
export function adjustCatchment(st,zone,change,air){
    const box=st.boxes[zone];
    if(!box)throw RangeError('reach');
    if(change.p!=null)st.p=change.p;
    if(change.T!=null){
        const S=change.S??(box.v?Math.min(40,box.salt/box.v):0);
        const H=waterAt(change.T,st.p??air.pressure,S).H;
        const heat=(H-box.skin)*rho*topVolume(box);
        st.budget.heatIn+=heat;box.energy+=heat;box.skin=H;
        st.budget.saltIn+=S*box.v-box.salt;box.salt=S*box.v;
    }
    if(change.rain!=null)st.rain=change.rain;
    if(change.heat!=null)st.heat[zone]=change.heat;
    if(change.input!=null)st.input=change.input;
}
function input(st,box,volume,H,S=0){
    supply(box,volume,H,S);
    st.budget.heatIn+=volume*rho*H;st.budget.saltIn+=volume*S;
}
// Bulk mixed-layer energy balance in a two-reservoir column. Wind stress
// and unstable surface cooling supply work. Entrainment against a density
// jump costs g' h dh/2 per unit mass and area. Stable heating can instead
// leave a shallow layer. No water, salt or heat crosses the column boundary.
function windMix(box,part,top,air,wind,power,dt){
    if(top.liquid<1)return;
    const h=part.skin/box.area,depth=box.v/box.area;
    if(depth<=.2)return;
    const S=top.diagram.S,Ts=clamp(top.T-zeroC,0,35);
    const density=t=>water(clamp(t,0,35),S).density;
    const jump=9.81*(density(part.H/liquidCp)-density(Ts))/rho;
    // The sign of alpha reverses near 4 °C in fresh water.
    const delta=Ts<.05||Ts>34.95?.05:.1;
    const alpha=(density(Ts-.05)-density(Ts+.05))/(rho*delta);
    const B=9.81*alpha*power/(rho*liquidCp);
    const shear=wind*Math.sqrt(.0013*clamp(air.density??1.22,.25,1.6)/rho);
    const work=.75*shear**3-.5*h*(B>0?B:.2*B);
    const limit=.08*dt*(shear+Math.cbrt(Math.max(0,-h*B)));
    let dh=0;
    if(jump< -1e-8)dh=Math.max(limit,.1*dt*Math.sqrt(-jump*h));
    else if(work>0)dh=Math.min(limit,2*work*dt/(Math.max(1.e-7,jump)*h));
    else if(B>0)dh=(1.5*shear**3/B-h)*(-Math.expm1(-dt/1800));
    const next=clamp(h+dh,.2,depth);
    if(next>h)box.skin+=(part.H-box.skin)*(next-h)/next;
    box.mixed=next;
}
// Two-band attenuation. The turbid inland e-folding depths are reference
// values. Light that reaches the bottom leaves the water-column budget.
function transmission(h,sea){
    return sea?.78*Math.exp(-h/1.4)+.22*Math.exp(-h/7.9):
        .68*Math.exp(-h/.35)+.32*Math.exp(-h/1.9);
}
function surface(st,zone,box,air,rate,dt,p,deposit){
    const m=st.budget,rain=rate*dt*box.area;
    if(rain>0){
        m.rain+=rain;
        input(st,box,rain,deposit);
    }
    if(!box.v)return;
    const before=box.energy;
    const wind=Math.hypot(air.wind,air.cross??0);
    const relative=air.humidity??.76,sky=air.cloudFraction??0;
    const airPower=5.670374419e-8*(.8+.16*sky)*air.temperature**4;
    const sw=air.shortwave??air.daily??0;
    const exchangeFlux=T=>(st.heat[zone]??0)+airPower-.97*5.670374419e-8*T**4+(4+2*wind)*(air.temperature-T);
    let top=phase(box,p),part=contents(box);
    const surfaceFlux=()=>exchangeFlux(top.T)+sw*(.9-.53*top.ice)*(1-transmission(part.skin/box.area,st.g.coast));
    windMix(box,part,top,air,wind,surfaceFlux(),dt);
    part=contents(box);top=phase(box,p);
    const cover=top.ice;
    const q=surfaceFlux();
    const deepPower=sw*(.9-.53*cover)*(transmission(part.skin/box.area,st.g.coast)-transmission(box.v/box.area,st.g.coast));
    const gain=Math.max(iceZero-box.skin,q*dt*box.area/(rho*part.skin));
    const deepGain=part.deep>0?deepPower*dt*box.area/(rho*part.deep):0;
    // Residual diffusion acts on the two post-heating temperatures. Opposite
    // transfers between layers cancel out of the total energy inventory.
    const turnover=-Math.expm1(-(1-cover*.96)*dt/(5*day));
    const exchange=turnover*part.deep/box.v*(part.H+deepGain-box.skin-gain);
    box.skin+=gain+exchange;
    box.energy+=rho*(gain*part.skin+deepGain*part.deep);
    part.H+=deepGain-(part.deep>0?exchange*part.skin/part.deep:0);
    m.heatIn+=box.energy-before;
    const state=phase(box,p);
    const loss=state.vapour*part.skin;
    // Ordinary evaporation also occurs below boiling. Positive deficit
    // in absolute humidity. S is never transferred to the atmosphere.
    const humidity=k=>k<180?0:611.2*Math.exp(17.67*(k-zeroC)/(k-29.65))/(461.5*k);
    const deficit=Math.max(0,humidity(state.T)-relative*humidity(air.temperature));
    const latent=2.501e6;
    const evap=Math.min(.0013*(wind+.35)*deficit*dt*box.area/rho,
        state.liquid*part.skin*.5,Math.max(0,part.skin*(box.skin-iceZero)/(latent-iceZero)));
    const dv=loss+evap;
    if(dv>0){
        const left=part.skin-dv;
        const retained=state.liquid?liquidCp*(state.T-zeroC):waterAt(state.T,p,state.diagram.S).H;
        const H=loss?(part.skin-loss)*retained:part.skin*box.skin;
        const rest=H-evap*latent;
        const lost=rho*(box.skin*part.skin-rest);
        let fresh=part.H;
        const fill=Math.min(part.deep,dv);
        if(fill+left>0)fresh=(rest+fill*part.H)/(fill+left);
        resize(box,box.v-dv,box.energy-lost,box.salt,Math.max(iceZero,fresh));
        m.heatOut+=lost;m.evaporated+=dv;box.evaporated+=dv;
    }
}
// A mouth is a separate, fixed-volume surface mixing cell. Its upstream
// channel and its ocean boundary exchange actual tracer inventories.
// Dimensions are effective mixing lengths, not surveyed bathymetry.
export function addMouth(st,name,point,prior,T,S){
    if(st.spent||!st.boxes[name]||st.mouths?.[name])throw RangeError('mouth initialisation');
    const arm=lower[name],share=arm?.share??1,ref=st.g.Q*share;
    const width=arm?.width??st.g.width,depth=clamp(arm?.depth??st.g.riverDepth,1,6);
    const length=clamp(width*22,500,6800),v=length*width*4*depth;
    const ratio=clamp(prior?.ratio??.68,.04,.975);
    const exchange=prior?.fit?.exchange??ref*ratio/(1-ratio);
    const energy=rho*v*waterAt(zeroC+T,101325,S).H;
    const box={...point,key:st.g.key,name,v,energy,salt:S*v,width,depth,length,exchange,
        flow:st.boxes[name].flow,prior,T,S,ref,share,level:0};
    (st.mouths??={})[name]=box;
    st.start=totals(st);
    return box;
}
function mixMouth(st,zone,out,back,dt,p){
    const cell=st.mouths[zone],m=st.budget;
    const ocean=cell.sea;
    const q=cell.exchange*dt,rin=out?.v??0;
    // Implicit, fully mixed outflow. A reverse tide takes water out of
    // this same cell and replaces it at the seaward end. The exchange
    // across the interface has zero net volume, but carries heat and salt.
    const incoming=q+back,egress=q+rin;
    const saltIn=incoming*ocean.S;
    const heatIn=incoming*rho*waterAt(zeroC+ocean.T,p,ocean.S).H;
    const denom=cell.v+egress+back;
    const S=(cell.salt+saltIn+(out?.salt??0))/denom;
    const e=(cell.energy+heatIn+(out?.energy??0))/denom;
    cell.salt=S*cell.v;cell.energy=e*cell.v;cell.flow=(rin-back)/dt;
    cell.level=ocean.level;
    if(back)supply(st.boxes[zone],back,e/rho,S);
    m.outlet+=rin;m.tide+=back;
    m.saltIn+=saltIn;m.saltOut+=S*egress;m.heatIn+=heatIn;m.heatOut+=e*egress;
}
export function routeCatchment(st,seconds,air,tide=0){
    if(!(Number.isFinite(seconds)&&seconds>=0))throw RangeError('time interval');
    const g=st.g,m=st.budget,b=st.boxes;
    const p=st.p??air.pressure;
    const rate=(st.rain??air.rain??0)/3.6e6;
    if(!(rate>=0&&Number.isFinite(rate)))throw RangeError('rain');
    const phaseOfRain=rate>0?precipitationPhase(air.temperature,air.humidity??.76,air.pressure):null;
    const snow=phaseOfRain?.snow??0;
    const wet=Math.min(air.temperature,zeroC+(phaseOfRain?.wetBulb??0));
    const deposit=rate>0?snow*waterAt(Math.min(zeroC-.02,wet),p).H+
        (1-snow)*liquidCp*Math.max(0,wet-zeroC):0;
    // Split at fixed intervals. A rating curve represents a whole reach;
    // individual fronts and bank overtopping use the local grid instead.
    while(seconds>0){
        const dt=Math.min(3600,seconds);
        const added=g.land*rate*dt;
        m.rain+=added;
        st.snow+=added*snow;
        st.soil+=added*(1-snow);
        const melt=Math.min(st.snow,g.land*.003*Math.max(0,air.temperature-zeroC)*dt/day);
        st.soil+=melt;st.snow-=melt;
        // A 60 mm soil store, a slow aquifer and a quick saturation excess.
        const excess=Math.max(0,st.soil-g.land*.06);
        st.soil-=excess;
        const drained=st.soil*(-Math.expm1(-dt/(3*day)));
        st.soil-=drained;st.ground+=.8*drained;
        const seep=st.ground*(-Math.expm1(-dt/(24*day)));
        st.ground-=seep;
        const runoff=excess+.2*drained+seep;
        // Q is the long-term total discharge, including meteoric
        // supply. Avoid counting mean runoff a second time.
        const meanGround=Math.max(0,g.Q-g.land*.001/day);
        const springs=(st.input??(air.history?meanGround:g.Q))*dt;
        if(!g.coast){
            m.springs+=springs;
            const volume=runoff+springs,H=liquidCp*clamp(air.temperature-zeroC,1,29);
            input(st,b.inlet??b.river,volume*g.share,H);
            if(g.share<1)input(st,b.lake,volume*(1-g.share),H);
        }
        for(const [name,box] of Object.entries(b))surface(st,name,box,air,rate,dt,p,deposit);
        for(const [name,next] of [['inlet',b.lake],['lake',b.river],['river',null],['north',null],['south',null]]){
            const box=b[name];
            if(!box||g.closed&&name==='lake')continue;
            const depth=box.v/box.area,delta=depth-box.depth;
            const arm=lower[name],datum=arm ? .20 : g.level;
            const width=arm?.width??(name==='inlet'?.6:1)*g.width;
            const head=datum+delta,tail=next?next.v/next.area-next.depth:(st.mouths?.[name]?.sea?.level??tide);
            // Relative discharge of a broad-crested outlet, or Manning's
            // wide-channel rating. Limit drawdown to the available water.
            const obstruction=Math.min(1,topVolume(box)/Math.max(1e-10,box.v)*phase(box,p).ice);
            const base=g.Q*(name==='inlet'?g.share:arm?.share??1)*(1-obstruction)**(5/3);
            const gradient=arm||name==='river'&&g.level<3?
                clamp((head-tail)/Math.max(.15,datum),-1,2):1;
            // Implicit outflow. Solve Vnew + dt*Q(Vnew) = V once, even
            // when the entire small channel turns over within a time step.
            const rating=v=>name==='lake'?base*Math.max(0,1+(v/box.area-box.depth-.08*tail)/1.2)**1.5:
                base*(v/(box.area*box.depth))**(5/3)*Math.sign(gradient)*Math.sqrt(Math.abs(gradient));
            // Retain measured discharge as momentum at the start of
            // an intervention. Relax toward the rating over a finite
            // travel time. Lake gates have a one-day operating time in
            // this approximation. Channels use a gravity wave crossing.
            const tau=name==='lake'?day:clamp(box.area/width/
                Math.sqrt(9.81*Math.max(.2,depth)),60,day);
            const memory=1/(1+dt/tau);
            const effective=v=>memory*box.flow+(1-memory)*rating(v);
            let flow=effective(box.v);
            if(flow!==0){
                let lo=flow<0?Math.max(-((next?.v??Infinity)/dt),flow):0;
                let hi=flow>0?Math.min(box.v/dt,flow):0;
                for(let j=0;j<36;j++){
                    const q=(lo+hi)*.5;
                    if(q>effective(Math.max(0,box.v-dt*q)))hi=q;else lo=q;
                }
                flow=.5*(lo+hi);
            }
            if(flow<0&&next){
                // If the downstream reach supplies a reversing outlet,
                // debit the *same* water, heat and salt from that reach.
                box.flow=-transfer(next,box,-flow*dt,p).v/dt;
            }else if(flow<0){
                const back=-flow*dt,sea=g.estuary;
                if(st.mouths?.[name])mixMouth(st,name,null,back,dt,p);
                else{
                    input(st,box,back,liquidCp*(sea?.T??9),sea?.S??25);
                    m.tide+=back;
                }
                box.flow=-back/dt;
            }else{
                const out=transfer(box,next,flow*dt,p);
                box.flow=out.v/dt;
                if(name==='river'&&b.north){
                    // One debit at the bifurcation. Transfer its tracers
                    // in the same proportions. Only the mouths are exits.
                    if(out.v>0){
                        const H=out.energy/(out.v*rho),S=out.salt/out.v;
                        const north=out.v*lower.north.share;
                        supply(b.north,north,H,S);supply(b.south,out.v-north,H,S);
                    }
                }else if(st.mouths?.[name])mixMouth(st,name,out,0,dt,p);
                else if(!next){m.outlet+=out.v;m.heatOut+=out.energy;m.saltOut+=out.salt;}
            }
            box.velocity=box.flow/(Math.max(.02,depth)*width);
        }
        st.spent+=dt;seconds-=dt;
    }
    return st;
}
export function reachState(st,site,air){
    const zone=sectionOf(site),box=st.boxes[zone];
    const depth=box.v/box.area;
    const stage=depth-box.depth;
    const material=phase(box,st.p??air.pressure);
    const flow=box.flow;
    const branch=lower[zone];
    return {zone,stage,depth,flow,mixed:topVolume(box)/box.area,share:branch?.share,feed:branch&&st.boxes.river.flow*branch.share,
        speed:site.width?flow/(site.width*Math.max(.02,depth)):0,
        rain:st.rain??air.rain??0,heat:st.heat[zone]??0,ice:topVolume(box)*material.ice/box.area,
        material,time:st.spent,ground:st.ground,soil:st.soil,snow:st.snow,evaporated:st.budget.evaporated,
        outlet:st.budget.outlet,residual:catchmentError(st),liquidFraction:material.liquid};
}
