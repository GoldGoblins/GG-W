// Readouts use the same nuclide, phase and time as the rendered sample.
import {nuclide,ionStep,ionBalance,decayFraction,hydrogenQ,tripleAlphaQ} from './RelationCloudAtoms.js';
import {proton,protonBudget,momentumSeries,hbarC} from './RelationCloudQuarks.js';
import {current,stellarLayer} from './RelationCloudCosmos.js';
import {solarInterior} from './RelationCloudSolar.js';
import {epochOf,year,today,expansion} from './RelationCloudCosmology.js';

const fmt=(x,n=5)=>x==null?'—':Number(x.toPrecision(n)).toString().replace('.',',');
const error=(v,u,n=8)=>fmt(v,n)+(u>0?' ± '+fmt(u,3):'');
const prefix={GT:'> ',LT:'< ',GE:'≥ ',AP:'≈ '};
const time=t=>t>=year?fmt(t/year,6)+' år':t>=86400?fmt(t/86400,6)+' dygn':fmt(t,6)+' s';
const usage='@atom syre-16 · @jon Fe 12 · @jonisering H 10000 1e17 · @sönderfall C14 5730 år · @kvarkar 0,1 10';
function ionText(spec,charge){
    const ion=ionStep(spec,charge);
    if(!ion)return 'Jonsteg saknas i NIST ASD. Prova @jon Fe 12.';
    const label=ion.symbol+(charge?' +'+charge:'')+' · '+(ion.z-charge)+' elektroner';
    if(ion.bare)return label+' · helt avklädd kärna';
    const source=ion.source==='('?'teoretisk':ion.source==='['?'interpolerad eller uppskattad':'experimentell';
    return label+' · '+ion.shell+' '+ion.level+'\nNIST ASD · '+(ion.energy?
        'nästa jonisering '+error(ion.energy,ion.error,14)+' eV · '+source:'energi saknas');
}
function atomText(spec,space){
    const a=nuclide(spec);
    if(!a)return 'Ange isotopens masstal om naturlig förekomst saknas.\n'+usage;
    if(space)(space.physics??={}).isotope=a.id;
    const out=[a.name+' · '+a.id+' · '+a.z+' protoner · '+a.n+' neutroner'+(a.spin?' · Jπ '+a.spin:'')];
    if(a.mass!=null)out.push('Atommassa '+error(a.mass,a.massError,14)+' u'+(a.estimated?' · extrapolerad':''));
    else out.push('Atommassa saknas i tabellen.');
    if(a.binding!=null)out.push('Bindningsenergi '+fmt(a.binding,8)+' MeV/nukleon');
    if(a.r)out.push('Laddningsradie (rms) '+error(a.r,a.dr)+' fm · '+(a.id==='H-1'?'CODATA 2022':'IAEA'));
    if(a.abundance!=null)out.push('Naturlig förekomst '+fmt(a.abundance,7)+' %');
    if(a.stable)out.push('IAEA · stabil');
    else if(a.halfLife)out.push('IAEA · halveringstid '+(prefix[a.qualifier]??'')+time(a.halfLife)+
        (a.channel?' · '+a.channel:'')+' · @sönderfall '+a.id);
    else out.push('IAEA · halveringstid saknas');
    if(a.z)out.push(ionText(a.symbol,0));
    if(['H-1','He-4','C-12'].includes(a.id))out.push('4 H → He '+fmt(hydrogenQ,9)+' MeV · 3 He → C '+fmt(tripleAlphaQ,8)+' MeV · före energiförluster');
    if(a.r)out.push('@skala kärna '+a.id);
    return out.join('\n');
}
function balanceText([spec='h',temp,ne],space){
    let T=Number(temp),density=Number(ne),source='Angivet gasprov',ion;
    if(temp==='sol'){
        const r=Number(ne??1);
        if(!Number.isFinite(r)||r<0||r>1)return '@jonisering H sol 0,99 · ange radie 0–1';
        const s=solarInterior(r);
        T=s.T;density=s.electron;source='B23 '+s.code+' · r = '+fmt(r)+' R☉';
    }else if(!temp){
        const epoch=epochOf(space);
        if(epoch){
            if(!epoch.T||epoch.T>1e9)return 'Atommodellen gäller inte vid denna epok.';
            if(ionStep(spec)?.z===1)return 'Väte · '+fmt(epoch.T)+' K · joniserat '+fmt(epoch.ion*100)+' % · kosmisk Saha-jämvikt\n@kurva jonisering';
            return 'För andra arter krävs elektrontäthet. Prova @jonisering He 30000 1e18.';
        }
        if(space&&current(space)?.type===1){
            const layer=stellarLayer(current(space));
            T=layer.T;density=layer.electronDensity;source='Fotosfärprov · H som elektrongivare';
        }
    }
    ion=ionBalance(spec,T,density);
    if(!ion)return 'Ange T i kelvin och elektrontäthet i m⁻³. Alla jonsteg måste ha känd energi och statistisk vikt.\n@jonisering H 10000 1e17 · @jonisering Fe sol 0,99';
    const top=ion.fractions.map((f,i)=>({f,i})).sort((a,b)=>b.f-a.f).slice(0,4).filter(x=>x.f>0);
    return [source+' · '+fmt(T)+' K · '+fmt(density)+' elektroner/m³',
        'Medelladdning +'+fmt(ion.charge)+' e · '+top.map(x=>ion.symbol+'⁺'+x.i+'  '+fmt(100*x.f)+' %').join(' · '),
        'Saha-jämvikt med NIST:s grundnivåer. Gäller en tunn idealgas i lokal termisk jämvikt.'+
        (ion.degenerate?' Elektrondegeneration gör uppskattningen osäker.':'')].join('\n');
}
function elapsed(space,origin){
    const epoch=epochOf(space);
    if(epoch&&origin.age!=null)return epoch.age-origin.age;
    if(epoch)return epoch.age-today()-origin.seconds;
    if(origin.age!=null)return today()-origin.age+Math.round((space?.days??0)*86400);
    return Math.round((space?.days??0)*86400)-origin.seconds+((space?.physics?.fine??0)-origin.fine)*1e-24;
}
export function activityLabel(space){
    const q=space?.physics?.decay;
    if(!q)return '';
    const s=elapsed(space,q);
    if(s<0)return q.id+' · före provets start';
    const left=decayFraction(nuclide(q.id),s);
    return q.id+' · '+time(s)+' · '+(left==null?'ingen säker livstid':fmt(100*left,7)+' % kvar i medeltal');
}
function decayText([spec,value,unit='år'],space){
    if(spec==='av'){if(space?.physics)delete space.physics.decay;return 'Sönderfallsprov av.';}
    if(!spec&&space?.physics?.decay)return activityLabel(space);
    const a=nuclide(spec??space?.physics?.isotope??'C14');
    if(!a)return usage;
    const dt=Number(value)*({s:1,min:60,h:3600,dygn:86400,år:year,kyr:1e3*year,myr:1e6*year,gyr:1e9*year}[unit]);
    if(value!=null&&(!Number.isFinite(dt)||dt<0))return '@sönderfall C14 5730 år · ange förfluten tid ≥ 0';
    if(a.stable)return a.id+' är stabil enligt IAEA.';
    if(decayFraction(a,1)==null)return 'Halveringstiden saknas eller är endast en gräns. @atom '+a.id;
    let sample;
    if(value==null&&space){
        (space.physics??={}).decay={id:a.id,seconds:Math.round((space.days??0)*86400),
            age:epochOf(space)?.age??null,fine:space.physics.fine??0};
        sample=activityLabel(space)+' · följ med @tid eller @epok';
    }else{
        const t=value!=null?dt:a.halfLife;
        sample=a.id+' · '+time(t)+' · '+fmt(100*decayFraction(a,t),7)+' % kvar i medeltal';
    }
    return sample+'\nHalveringstid '+(prefix[a.qualifier]??'')+time(a.halfLife)+
        ' · IAEA · slutet prov utan nytillförsel · @sönderfall av';
}
function structure([xx='0.1',q='10']){
    const x=Number(xx),Q=Number(q),s=proton(x,Q);
    if(!s)return 'CT18LO · x från 9,26136e−10 till 1 · Q från 1,295 till 100 000 GeV · @kvarkar 0,1 10';
    const budget=protonBudget(Q);
    return ['Fri proton · CT18LO · x = '+fmt(x)+' · Q = '+fmt(Q)+' GeV · ℏc/Q ≈ '+fmt(hbarC/Q*1e15)+' fm',
        'x·f för u '+fmt(s.u)+' · d '+fmt(s.d)+' · ū '+fmt(s.barU)+' · d̄ '+fmt(s.barD)+' · gluon '+fmt(s.g),
        'x·f för s '+fmt(s.s)+' · c '+fmt(s.c)+' · b '+fmt(s.b),
        'αₛ i anpassningen '+fmt(s.alpha)+' · F₂ ≈ '+fmt(s.F2)+' i ledande masslös approximation',
        'Integrerat över x ≥ '+fmt(budget.minX,6)+' · valens u '+fmt(budget.up,7)+' av 2 · d '+fmt(budget.down,7)+' av 1',
        'Rörelsemängd '+fmt(budget.momentum*100,7)+' % · gluoner '+fmt(budget.gluon*100)+' % · utan efterjustering',
        '@kurva kvarkar '+Q+' · @skala kvarkar'].join('\n');
}
export function microReadout(name,space){
    const m=/^(atom|jon|jonisering|sönderfall|kvarkar|kurva kvarkar|kurva jonisering)(?:\s+(.+))?$/.exec(name);
    if(!m)return null;
    const args=m[2]?.trim().replaceAll(',','.').split(/\s+/)??[];
    switch(m[1]){
    case 'atom':return {message:atomText(m[2]??space?.physics?.isotope??'H1',space)};
    case 'jon':return {message:ionText(args[0]??'h',Number(args[1]??0))};
    case 'jonisering':return {message:balanceText(args,space)};
    case 'sönderfall':return {message:decayText(args,space)};
    case 'kvarkar':return {message:structure(args)};
    case 'kurva kvarkar':{
        const Q=Number(args[0]??10),samples=momentumSeries(Q)?.filter(s=>s.x>=1e-4);
        if(!samples)return {message:structure(['.1',Q])};
        const times=samples.map(s=>s.x),lo=Math.log(times[0]);
        return {title:'Proton · CT18LO · Q = '+fmt(Q)+' GeV',primary:'x(u−ū)',compareName:'x(d−d̄)',unit:'',
            times,labels:times.map(x=>'x '+fmt(x)),values:samples.map(s=>s.uv),compare:samples.map(s=>s.dv),
            position:times.map(t=>1-Math.log(t)/lo),jumpLabel:'Läs fördelning',selected:times.findIndex(t=>t>=.1),
            message:structure(['.1',Q]),at:x=>structure([x,Q])};
    }
    case 'kurva jonisering':{
        const rows=Array.from({length:251},(_,i)=>expansion(1/(2501-8*i)));
        return {title:'Joniserat väte · kosmisk Saha-jämvikt',primary:'Protonandel',unit:'%',
            labels:rows.map(r=>'z '+Math.round(r.z)+' · '+Math.round(r.T)+' K'),values:rows.map(r=>100*r.ion),
            times:rows.map(r=>r.age),jumpLabel:'Visa epok',epoch:true,selected:175,
            message:'Väte i termisk jämvikt vid z = 2 500 till 500. Den långsamma rekombinationen gör att det verkliga förloppet avviker.'};
    }
    }
}
