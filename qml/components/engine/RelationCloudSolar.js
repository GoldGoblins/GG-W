// Irradiance at 1 au (W/m²), heliocentric inverse square law and the
// *separate* B23 standard solar models. The fusion luminosity in the
// core is not an instantaneous observation of the photosphere.
import {irradiance,solarModels,seismic} from './RelationCloudSolarData.js';
import {solarPower,sunAtOneAU} from './RelationCloudMatter.js';
import {dateOf,dayOf,solarState} from './RelationCloudEphemeris.js';

const au=149597870700,R=695700000,mu=1.3271244004127942e20;
const gridCache=new WeakMap();
function grid(q){
    let a=gridCache.get(q);
    if(!a){
        const bytes=Uint8Array.fromBase64?Uint8Array.fromBase64(q.grid):
            Uint8Array.from(atob(q.grid),x=>x.charCodeAt(0));
        a=new Float32Array(bytes.buffer);
        gridCache.set(q,a);
    }
    return a;
}
const fmt=x=>x.toLocaleString('sv-SE',{maximumSignificantDigits:5});
const lerp=(a,b,t)=>a+(b-a)*t;
const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
const sourceNames={TSIS:'TSIS-1/TIM',SORCE:'SORCE/TIM',NRL:'NRLTSI2 dygnsmodell',
    annual:'NRLTSI2 årsmodell',nominal:'nominellt värde'};
const nominal={value:sunAtOneAU,source:'nominal',uncertainty:null,measured:false};

export function timDay(d,source){
    const q=irradiance[source];
    if(!q||!Number.isInteger(d)||source==='annual')return null;
    const i=d-q.first;
    if(i<0||i>=q.n)return null;
    const a=grid(q),measured=source!=='NRL',k=(measured?5:2)*i;
    if(!a[k])return null;
    const obs={value:a[k],uncertainty:a[k+1],source,measured};
    if(measured)Object.assign(obs,{earth:a[k+2],earthError:a[k+3],centroid:d+a[k+4]});
    return obs;
}
function sampleDay(d){
    const direct=timDay(d,'TSIS')??timDay(d,'SORCE')??timDay(d,'NRL');
    if(direct)return direct;
    const q=irradiance.annual;
    const i=new Date(Date.UTC(2000,0,1,12)+d*86400000).getUTCFullYear()-1610;
    if(i<0||i>=q.n||!grid(q)[2*i])return nominal;
    return {value:grid(q)[2*i],uncertainty:grid(q)[2*i+1],source:'annual',measured:false};
}
// A forecast must not consume later satellite fixes. Hold the most recent
// completed day during projection. Else interpolate consecutive noon bins,
// carrying mixed provenance and no spurious precision across gaps.
export function sunlight(days,projection=null){
    if(!Number.isFinite(days))return nominal;
    const stop=projection?.from;
    const d=Number.isFinite(stop)&&days>=stop?Math.floor(stop-.5):days;
    const i=Math.floor(d),t=d-i,a=sampleDay(i);
    if(!t)return a;
    const b=sampleDay(i+1);
    const same=a.source===b.source;
    return {value:lerp(a.value,b.value,t),measured:a.measured&&b.measured,
        source:same?a.source:a.source+'+'+b.source,
        uncertainty:same&&a.uncertainty!=null?lerp(a.uncertainty,b.uncertainty,t):null};
}
export function solarSource(obs){
    return obs.source.split('+').map(x=>sourceNames[x]).join(' + ')+
        (obs.uncertainty==null?'':' ± '+fmt(obs.uncertainty))+' · '+fmt(obs.value)+' W/m² vid 1 AU';
}
function earthFactor(d){
    const v=solarState('jorden',d);
    return v?(au/Math.hypot(v[0],v[1],v[2]))**2:null;
}
export function incidentSolar(days,projection=null){
    const a=sunlight(days,projection),factor=earthFactor(days);
    return {...a,incident:factor==null?null:a.value*factor};
}

export function irradianceCurve(days,name,years){
    const near=name==='jordsol';
    const y=+(dateOf(days).slice(0,4)),a=years?.[0]??Math.max(1800,y-1),b=years?.[1]??y;
    const first=Math.max(-73048,dayOf(a+'-01-01')),last=Math.min(18262,dayOf(b+'-12-31')??18262);
    const times=[],labels=[],values=[],compare=[];
    // Keep every measurement for the error statistics. For wide plots average
    // complete bins of the two sources separately, retaining the sample counts.
    const width=Math.max(1,Math.ceil((last-first+1)/2800));
    let err=0,n=0,actual=0;
    for(let i=first;i<=last;i+=width){
        const observed=[],predicted=[];
        for(let d=i;d<=Math.min(last,i+width-1);d++){
            const tim=timDay(d,'TSIS')??timDay(d,'SORCE'),model=timDay(d,'NRL');
            if(tim){
                observed.push(near?tim.earth:tim.value);
                actual++;
            }
            const f=near&&tim?earthFactor(tim.centroid):null;
            const estimate=near?(f==null?null:f*tim.value):model?.value;
            if(estimate!=null){
                predicted.push(estimate);
                if(tim){err+=Math.abs(estimate-(near?tim.earth:tim.value));n++;}
            }
        }
        times.push(i);
        labels.push(dateOf(i).slice(0,10)+(width>1?' · '+observed.length+' dygn mätta':''));
        values.push(observed.length?mean(observed):null);
        compare.push(predicted.length?mean(predicted):null);
    }
    if(!actual&&!compare.some(Number.isFinite))return {message:'Inga dygnsvärden under perioden. Prova @kurva solinstrålning 2003 2023.'};
    const where=near?'vid jorden':'vid 1 AU';
    return {values,compare,times,labels,primary:'TIM',compareName:near?'1 AU × DE440':'NRLTSI2',
        unit:'W/m²',title:'Solinstrålning '+where,message:'Solinstrålning '+where+' · '+actual+' dygn från TSIS-1/TIM eller SORCE/TIM'+
        (n?'\n'+(near?'Avståndskontroll · samma mätare':'Jämförelse med dygnsmodell')+' · medelabsolut avvikelse '+fmt(err/n)+' W/m² över '+n+' dygn':'')+
        (width>1?'\nDiagrammet visar medelvärden i intervall om högst '+width+' dygn.':'')};
}

const channels=['pp','pep','hep','⁷Be','⁸B','¹³N','¹⁵O','¹⁷F'];
// Heat in MeV per emitted neutrino in the equilibrium approximation,
// Vescovi et al. (2021), table 2 after restoring flux units. Corrections
// for nonequilibrium intermediates and gravitational work are omitted.
const heat=[13.099,11.920,3.7355,12.552,6.6305,12.658,12.368,12.365];
import {hydrogenQ,eV} from './RelationCloudAtoms.js';
const gross=hydrogenQ/2,mev=eV*1e6;
const solutions=new Map();
const width=18,steps=2000;
function solarSolution(code){
    if(solutions.has(code))return solutions.get(code);
    if(!Object.hasOwn(solarModels,code))throw new RangeError('Okänd solmodell');
    const q=solarModels[code],a=grid(q),sum=new Float64Array((steps+1)*8);
    for(let i=1;i<=steps;i++)for(let j=0;j<8;j++){
        const k=i*width+10+j;
        sum[i*8+j]=sum[(i-1)*8+j]+(a[k-width]+a[k])/(2*steps);
    }
    const result={a,sum,q};
    solutions.set(code,result);
    return result;
}
const at=(a,k,step,t)=>lerp(a[k],a[k+step],t);
function interpolate(a,r,col){
    const i=Math.min(Math.floor(steps*r),steps-1);
    return at(a,i*width+col,width,steps*r-i);
}
let metrics=null;
export function solarScores(){
    if(metrics)return metrics;
    metrics=Object.keys(solarModels).map(code=>{
        const a=grid(solarModels[code]),fit=[],check=[],density=[];
        seismic.forEach(([r,c,,z,rho],i)=>{
            (i%2?check:fit).push(Math.abs(interpolate(a,r,5)/c-1));
            density.push(Math.abs(1000*10**interpolate(a,z,4)/rho-1));
        });
        return {code,fit:mean(fit),check:mean(check),density:mean(density)};
    }).sort((a,b)=>a.fit-b.fit);
    return metrics;
}
// Radius as a fraction of the present solar radius. g and enclosed
// neutrino production follow shell integrals, not a point Sun inside R.
export function solarInterior(r,code=solarScores()[0].code){
    if(!Number.isFinite(r)||r<0||r>1)throw new RangeError('Solradien ligger i intervallet 0–1');
    const {q,a,sum}=solarSolution(code);
    const x=r*steps,i=Math.min(steps-1,Math.floor(x)),f=x-i;
    const v=col=>at(a,i*width+col,width,f);
    const mass=i===0?a[width]*f**3:v(0);
    const g=i===0?mu*a[width]*steps**2*f/R**2:mu*mass/(r*R)**2;
    let count=0,power=0,neutrinos=0,pp=0;
    const sources=channels.map((name,j)=>{
        const local=v(10+j);
        const radial=(sum[i*8+j]+f*(a[i*width+10+j]+local)/(2*steps))/sum[steps*8+j];
        const rate=q.flux[j]*4*Math.PI*(au*100)**2*radial;
        count+=rate;power+=rate*mev*heat[j];neutrinos+=rate*mev*(gross-heat[j]);
        if(j<5)pp+=rate*mev*heat[j];
        return {name,rate,radial,flux:q.flux[j]*radial,error:q.error[j]};
    });
    return {code,r,mass,g,T:10**v(2),P:.1*10**v(3),rho:1000*10**v(4),c:v(5),electron:6.02214076e29*10**v(6),
        h:v(7),he:v(8)+v(9),starLight:v(1)*solarPower,pp,cno:power-pp,power,neutrinos,count,sources};
}

const pct=x=>fmt(100*x)+' %';
const codeFor=s=>Object.keys(solarModels).find(k=>k.toLowerCase()===s?.toLowerCase());
export function solarLabel(text='',mode='solkärna'){
    const p=text?.trim().replace(',','.').split(/\s+/).filter(Boolean)??[];
    const code=codeFor(p.at(-1))??solarScores()[0].code;
    if(codeFor(p.at(-1)))p.pop();
    const r=p.length?(p[0].endsWith('%')?Number(p[0].slice(0,-1))/100:Number(p[0])):mode==='neutriner'?1:0;
    if(!Number.isFinite(r)||r<0||r>1||p.length>1)return 'Ange radie från 0 till 1, exempelvis @solkärna 0,1 GS98.';
    const a=solarInterior(r,code),t=solarInterior(1,code);
    const out=['Dagens sol · B23 / SF-III '+a.code+' · r = '+pct(r)+' av solradien'];
    if(mode==='neutriner'){
        out.push('Modellflöde vid 1 AU från produktionen innanför radien · cm⁻² s⁻¹ · alla neutrinotyper');
        for(const s of a.sources)out.push(s.name+'  '+fmt(s.flux)+' · '+pct(s.radial)+' av källan · modellfel '+pct(s.error));
    }else{
        out.push(fmt(a.T)+' K · '+fmt(a.rho)+' kg/m³ · '+a.P.toExponential(3)+' Pa',
            'Väte '+pct(a.h)+' · helium '+pct(a.he)+' · innesluten massa '+pct(a.mass),
            'Ljud '+fmt(a.c/1000)+' km/s · gravitation '+fmt(a.g)+' m/s²',
            'Neutrinokällor innanför radien '+a.count.toExponential(4)+' st/s');
    }
    out.push('Hela solen i jämviktsmodellen · värme från pp-kedjan '+pct(t.pp/t.power)+' · CNO '+pct(t.cno/t.power),
        'Värme '+t.power.toExponential(4)+' W · neutriner '+t.neutrinos.toExponential(3)+' W',
        '@kurva solprofil · @kurva solljud · @kurva soldensitet · @kurva solfusion · @neutriner');
    return out.join('\n');
}
export function solarCurve(name){
    const rank=solarScores()[0];
    const {code}=rank;
    const series={solar:true,code,jumpLabel:'Visa djup',times:[],labels:[],values:[],position:[],
        band:{lower:[],upper:[]},primary:code};
    const radius=r=>{series.position.push(r);series.times.push(r);series.labels.push('r '+pct(r));};
    const range=values=>{
        series.values.push(values[0]);
        series.band.lower.push(Math.min(...values));
        series.band.upper.push(Math.max(...values));
    };
    if(name==='solljud'||name==='soldensitet'){
        const speed=name==='solljud';
        for(const [x,c,,z,rho] of seismic){
            const r=speed?x:z;
            radius(r);
            range(solarScores().map(({code})=>{
                const q=solarInterior(r,code);
                return 100*((speed?q.c/c:q.rho/rho)-1);
            }));
        }
        const title=(speed?'Ljudhastighet':'Densitet')+' · avvikelse mot BiSON-13';
        return {...series,title,unit:'%',compare:seismic.map(()=>0),compareName:'BiSON-13',
            message:title+' · '+code+' · bandet spänner över sex solmodeller.'+
            '\nModellval på varannan ljudpunkt (19). Medelabsolut relativ avvikelse för övriga 18 är '+pct(rank.check)+
            ' och för alla 37 densiteter '+pct(rank.density)+'. Närliggande djup är korrelerade.'};
    }
    if(name==='solfusion'){
        series.compare=[];
        const t=solarInterior(1,code);
        for(let i=0;i<=400;i++){
            const r=i/400,a=solarInterior(r,code);
            radius(r);series.values.push(a.pp*100/t.pp);series.compare.push(a.cno*100/t.cno);
        }
        return {...series,unit:'%',primary:'pp',compareName:'CNO',band:null,title:'Innesluten fusionseffekt',
            message:'Kumulativ andel av varje process innanför radien · '+code+
                ' · uppskattad från neutrinokällor i jämvikt. Total pp '+t.pp.toExponential(3)+' W · CNO '+t.cno.toExponential(3)+' W.'};
    }
    if(name!=='solprofil')return null;
    for(let i=0;i<=400;i++){
        const r=i/400;
        radius(r);range(solarScores().map(({code})=>solarInterior(r,code).T));
    }
    return {...series,unit:'K',title:'Temperatur i solen',
        message:'Temperatur från centrum till yttre modellgränsen · '+code+' · bandet spänner över sex B23-modeller. Välj djup för tryck, täthet och sammansättning.'};
}
