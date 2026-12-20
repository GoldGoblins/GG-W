// Initial mass, present mass and a photometric estimate are different
// quantities. The models are a solar-metallicity single-star sequence.
import {sunlight} from './RelationCloudSolar.js';
import {binaryModel} from './RelationCloudBinaryMass.js';
import {today,year,endTime,ageLabel,epochOf} from './RelationCloudCosmology.js';
import {radiantEquilibrium} from './RelationCloudThermodynamics.js';
import {solarPower,sunAtOneAU} from './RelationCloudMatter.js';

const fmt=(x,n=4)=>x!==0&&(Math.abs(x)<.0001||Math.abs(x)>=1e7)?
    x.toExponential(n-1).replace('.',','):x.toLocaleString('sv-SE',{maximumSignificantDigits:n});
const pct=x=>fmt(100*x,3)+' %';
const starR=695700000;
const clamp=(x,l,h)=>Math.max(l,Math.min(h,x));
const phaseNames={'-1':'före huvudserien',0:'huvudserien',2:'röd jättegren',3:'heliumfusion i kärnan',
    4:'tidig asymptotisk jättegren',5:'sen asymptotisk jättegren',6:'efter AGB',9:'Wolf–Rayet'};
const estimates=new WeakMap();
export function inferMass(T,r){
    if(!(T>0&&r>0&&Number.isFinite(T+r)))return null;
    const x=Math.log10(r),y=4*Math.log10(T/5772);
    const {points,bw,logBand}=binaryModel;
    let dist=Infinity,delta=0;
    for(const [a,b,w] of points){
        const d=(x-a)**2+(y-b)**2;
        dist=Math.min(dist,d);
        delta+=w*Math.exp(-d/(2*bw*bw));
    }
    const logMass=(2*x+y)/3.5+delta;
    const mass=10**logMass;
    // Distance in (log R, 4 log T) is a support diagnostic, not a
    // confidence probability. Do not assign a calibrated band far outside.
    const supported=dist<.36**2;
    return {mass,distance:Math.sqrt(dist),supported,estimate:true,ambiguous:T<3500||r>5,
        lo:supported?10**(logMass-logBand):null,hi:supported?10**(logMass+logBand):null};
}
export function stellarMass(o,T){
    if(o.mass>0)return {mass:o.mass,estimate:false};
    if(o.name==='sol')return {mass:1,estimate:false};
    let q=estimates.get(o);
    if(!q||q.T!==T||q.radius!==o.radius){
        const r=o.radius/starR;
        const guess=inferMass(T,r);
        q={...guess,radius:o.radius,T};
        // Outside catalogue support preserve the older main-sequence
        // scaling as an explicitly marked extrapolation.
        if(!q.supported)q.mass=(r*r*(T/5772)**4)**(1/3.5);
        estimates.set(o,q);
    }
    return q;
}
export function stellarValidation(){
    const a=binaryModel.audit;
    return ['DEBCat · massa ur effektiv temperatur och radie · '+a.train+' system för anpassning, '+a.calibration+' för felband och '+a.test+' för kontroll',
        'På '+2*a.test+' undanhållna stjärnor · medelabsolut relativt fel '+pct(a.mape)+
        ' · enkel potenslag '+pct(a.baseline)+' · median '+pct(a.median)+' · största fel '+pct(a.worst),
        'Båda komponenter inom bandet i '+a.coverage+' av '+a.test+' system. Kalla dvärgar, unga stjärnor och jättar är särskilt osäkra.',
        'Provet gäller uppmätta radier och temperaturer. Färg- och ljusstyrkebaserade avstånd i diagrammet har ytterligare osäkerhet.'].join('\n');
}
let tracks,pending;
export async function openTracks(){
    const module=await(pending??=import('./RelationCloudStellarTracks.js'));
    tracks=module.evolutionaryTracks;
    return tracks.length;
}
const tables=new WeakMap();
function decode(text,ArrayType){
    const b=Uint8Array.fromBase64?Uint8Array.fromBase64(text):Uint8Array.from(atob(text),x=>x.charCodeAt(0));
    return new ArrayType(b.buffer);
}
function table(t){
    if(!tables.has(t))tables.set(t,{ages:decode(t.ages,Float64Array),grid:decode(t.grid,Float32Array)});
    return tables.get(t);
}
const mix=(x,y,t)=>x+(y-x)*t;
const cached=new Map();
// For two adjacent tracks, match *equivalent evolutionary points* (EEP).
// Do not morph a dead star into an active one at the same age or extend
// either endpoint beyond the overlapping supplied evolutionary phases.
export function stellarTrack(m){
    if(!tracks)throw Error('Läs MIST före utvärdering');
    if(!Number.isFinite(m)||m<tracks[0].mass||m>tracks.at(-1).mass)return null;
    if(cached.has(m))return cached.get(m);
    const j=tracks.findIndex(t=>t.mass>=m),hi=tracks[j],lo=m===hi.mass?hi:tracks[j-1];
    const f=lo===hi?0:Math.log(m/lo.mass)/Math.log(hi.mass/lo.mass);
    const n=Math.min(lo.n,hi.n),a=table(lo),b=table(hi);
    const ages=f?Float64Array.from({length:n},(_,i)=>Math.exp(mix(Math.log(a.ages[i]),Math.log(b.ages[i]),f))):a.ages;
    const read=(i,k)=>{
        const x=a.grid[i*17+k],y=b.grid[i*17+k];
        // Interpolate mass *fractions remaining*, not solar masses at
        // logarithmic weights. No isolated star gains mass in this grid.
        if(k===0)return m*clamp(mix(x/lo.mass,y/hi.mass,f),0,1);
        return mix(x,y,k===16?Math.round(f):f);
    };
    const q={ages,n,mass:m,first:ages[0],last:ages[n-1],read,bracket:[lo.mass,hi.mass]};
    if(cached.size>=24)cached.delete(cached.keys().next().value);
    cached.set(m,q);
    return q;
}
export function evolveStar(m,years){
    const t=stellarTrack(m);
    if(!t||!Number.isFinite(years)||years<t.first||years>t.last)return null;
    const {read,ages}=t;
    let i=0,j=t.n-1;
    while(j-i>1){
        const mid=(i+j)>>1;
        if(ages[mid]<=years)i=mid;else j=mid;
    }
    const u=(years-ages[i])/(ages[j]-ages[i]);
    const v=k=>mix(read(i,k),read(j,k),u);
    const power=k=>v(k)<=-98?0:10**v(k)*solarPower;
    const mass=v(0),phase=read(u<1?i:j,16);
    return {years,initial:m,mass,lost:m-mass,index:i+u,phase,stage:phaseNames[phase],power:power(1),
        T:10**v(2),radius:starR*10**v(3),coreT:10**v(4),rho:1e3*10**v(5),
        h:clamp(v(6),0,1),he:clamp(v(7),0,1),carbon:clamp(v(8),0,1),oxygen:clamp(v(9),0,1),
        hydrogen:power(10),helium:power(11),heavy:power(12),pp:power(13),cno:power(14),triple:power(15)};
}

// For a catalogue target without a published age this is one possible
// track. No unique age or progenitor mass follows from a point in the
// HR diagram. Use independent mass data where available. The penalties
// are numerical fitting scales in dex, not measured error distributions.
export function matchTrack(T,r,mass,known=false){
    if(!(T>0&&r>0&&mass>0&&Number.isFinite(T+r+mass)))return null;
    const logR=Math.log10(r),logT=Math.log10(T),logM=Math.log10(mass);
    let loss=Infinity,best=null;
    const upper=today()/year-1e8;
    for(const entry of tracks){
        const {grid,ages}=table(entry);
        for(let i=0;i<ages.length&&ages[i]<=upper;i++){
            const k=i*17;
            const score=((logT-grid[k+2])/.04)**2+((logR-grid[k+3])/.09)**2;
            if(score>loss)continue;
            const total=score+((Math.log10(grid[k])-logM)/(known?.03:.24))**2;
            if(total>=loss)continue;
            loss=total;
            best={mass:entry.mass,age:ages[i],deviation:Math.sqrt(total)};
        }
    }
    return best;
}
// Predict changes relative to the measured reference. Ratios preserve
// the track's logarithmic derivatives. Never interpret a shift of the
// photosphere as instant scaling of the nuclear burning rates.
function anchor(ref,watts,r){
    const q=evolveStar(ref.mass,ref.age);
    if(!q||!watts||!r)return ref;
    return {...ref,lightGain:watts/q.power,radiusGain:r*starR/q.radius};
}
export function identifyTrack(name,properties=null,ageYears=null){
    if(!tracks)return null;
    if(name==='sol'||name==='solen')return anchor({name:'solen',mass:1,age:4.57e9,source:'standardålder 4,57 miljarder år'},solarPower,1);
    if(!properties){
        const mass=Number(name.replace(',','.'));
        const track=stellarTrack(mass);
        return track?{name:'provstjärna',mass,age:track.ages[201],source:'valfri massa · start på huvudserien vid J2000'}:null;
    }
    const {mass,estimate,r,T,ambiguous,supported}=properties;
    if(ageYears&&stellarTrack(mass)){
        return anchor({name,mass,age:ageYears,source:'litteraturålder · dagens massa som startvärde'},
            properties.bolometric*solarPower,r);
    }
    const fit=matchTrack(T,r,mass,!estimate);
    return fit?{name,...fit,source:'möjlig bana från radie, temperatur och '+(estimate?'skattad':'angiven')+' massa'+
        (fit.deviation>3||ambiguous||estimate&&!supported?' · svagt underlag':' · ålder ej observerad')}:null;
}
export function starYears(space,ref){
    const t=epochOf(space)?.age;
    return t==null?ref.age+(space.days??0)/365.25:ref.age+(t-today())/year;
}
export const starEpoch=(ref,age)=>today()+(age-ref.age)*year;
export function starNow(space,ref=space?.physics?.stellar){
    if(!ref||!tracks)return null;
    const t=stellarTrack(ref.mass);
    const y=starYears(space,ref);
    // Rounding at 1e17 seconds affects only the last few microyears.
    if(!t||y<t.first-.0001||y>t.last+.0001)return null;
    const state=evolveStar(ref.mass,clamp(y,t.first,t.last));
    if(ref.lightGain){
        state.gridPower=state.power;
        state.power*=ref.lightGain;
        state.radius*=ref.radiusGain;
        if(!epochOf(space)&&ref.name==='solen'){
            state.power*=sunlight(space.days??0,space.physics?.projection).value/sunAtOneAU;
        }
        state.T=5772*((state.power/solarPower)/(state.radius/starR)**2)**.25;
    }
    const sky=epochOf(space)?.T;
    const s=state.power/solarPower*sunAtOneAU;
    state.oneAU=state.radius<149597870700?{flux:s,T:radiantEquilibrium(s/4,1,1,sky)}:null;
    return state;
}
export function stellarLabel(space,ref=space?.physics?.stellar,short=false){
    if(!ref||!tracks)return '';
    const q=starNow(space,ref),y=starYears(space,ref);
    const title=ref.name+' · MIST '+fmt(ref.mass)+' M☉';
    if(!q){
        const t=stellarTrack(ref.mass);
        return title+' · '+(y<0?'före modellstjärnans födelse':y<t.first?
            'före första modellpunkten vid '+ageLabel(t.first*year):'sista modellpunkten passerad vid '+ageLabel(t.last*year));
    }
    const present=title+' · '+ageLabel(q.years*year)+' · '+q.stage;
    if(short)return present+' · '+fmt(q.T)+' K';
    const fusion=['väte '+fmt(q.hydrogen/solarPower),'helium '+fmt(q.helium/solarPower),'tyngre kärnor '+fmt(q.heavy/solarPower)];
    return [present,ref.source+' · solmetallicitet · enkelstjärna',
        ...(ref.lightGain?['Ljusstyrka och radie följer relativa ändringar. Rå MIST-effekt vid referensåldern avviker med '+pct(1/ref.lightGain-1)+'.']:[]),
        'Massa '+fmt(q.mass)+' M☉ · radie '+fmt(q.radius/starR)+' R☉ · ljusstyrka '+fmt(q.power/solarPower)+' L☉',
        'Effektiv temperatur '+fmt(q.T)+' K · kärna '+fmt(q.coreT/1e6)+' MK · '+q.rho.toExponential(3)+' kg/m³',
        'Massandelar i centrum · H '+pct(q.h)+' · He '+pct(q.he)+' · C '+pct(q.carbon)+' · O '+pct(q.oxygen),
        'Fusion i MIST före ytkalibrering, L☉ · '+fusion.join(' · '),
        'Därav pp '+fmt(q.pp/solarPower)+' · CNO '+fmt(q.cno/solarPower)+' · trippel-alfa '+fmt(q.triple/solarPower),
        q.oneAU?'Svart testkropp vid 1 AU · '+fmt(q.oneAU.flux)+' W/m² · '+fmt(q.oneAU.T)+' K':'1 AU ligger inuti modellstjärnan.',
        '@stjärntid +1 Myr · @kurva stjärnliv · @kurva fusion · @kurva bränsle · @epok nu'].join('\n');
}
export function stellarCurve(ref,kind){
    const t=stellarTrack(ref.mass);
    const times=[],labels=[],values=[],compare=[];
    // Use EEP as the horizontal coordinate to retain fast post-MS changes.
    // The tooltip and the time jump always use physical years.
    const fuel=kind==='bränsle',fusion=kind==='fusion';
    let selected=0;
    for(let i=0;i<t.n;i++){
        const years=t.ages[i],epoch=starEpoch(ref,years);
        if(epoch<0)continue;
        if(epoch>endTime())break;
        const state=evolveStar(t.mass,years);
        if(years<=ref.age)selected=times.length;
        labels.push(ageLabel(years*year)+' · '+state.stage);
        times.push(epoch);
        if(fuel){values.push(100*state.h);compare.push(100*state.he);}
        else if(fusion){values.push(t.read(i,10));compare.push(t.read(i,11));}
        else {values.push(t.read(i,1)+Math.log10(ref.lightGain??1));compare.push(t.read(i,3)+Math.log10(ref.radiusGain??1));}
    }
    const title=fuel?'Massandelar i stjärnans mitt':fusion?'Effekt från fusion':'Ljusstyrka och radie';
    // At very low energy generation the tracks use -99 as a sentinel.
    if(fusion)for(const a of [values,compare])for(let i=0;i<a.length;i++)if(a[i]<-15)a[i]=null;
    return {title,epoch:true,star:ref,selected,times,labels,values,compare,unit:fuel?'%':'',
        primary:fuel?'Väte':fusion?'log₁₀ H/L☉':'log₁₀ L/L☉',compareName:fuel?'Helium':fusion?'log₁₀ He/L☉':'log₁₀ R/R☉',
        jumpLabel:'Visa epok',message:title+' · '+ref.name+' · MIST '+fmt(t.mass)+' M☉'+
        '\nX-axeln följer utvecklingspunkter med olika tidslängd.'+
        (fusion?' Effekter under 10⁻¹⁵ L☉ är dolda.':'')+' Välj en punkt för att följa samma tid i universum.'};
}
