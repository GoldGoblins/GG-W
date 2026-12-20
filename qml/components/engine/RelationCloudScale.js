// Field width in metres. Resolve the appropriate regime at the actual
// location, using the same sample and fine time in the render worker.
import {current,earthWater} from './RelationCloudCosmos.js';
import {envelope,grainScale} from './RelationCloudSurface.js';

import {hbarC,supportedQ} from './RelationCloudQuarks.js';
import {nuclide} from './RelationCloudAtoms.js';
import {chargeReference,hydrogenLine} from './RelationCloudMicro.js';
export {bohrRadius} from './RelationCloudMicro.js';
export const planckLength=1.616255e-35;
const units={km:1e3,m:1,cm:.01,mm:.001,'µm':1e-6,nm:1e-9,pm:1e-12,fm:1e-15};
export function widthText(m){
    for(const [suffix,unit] of Object.entries(units)){
        if(m>=unit*.9999999&&m<unit*1e5)
            return Number((m/unit).toPrecision(4)).toString().replace('.',',')+' '+suffix;
    }
    return m.toExponential(3).replace('.',',')+' m';
}
export function scaleMode(space){
    const w=space?.span;
    if(!w)return '';
    const o=current(space);
    const ground=space.skimming&&!space.band&&o.type>=2&&o.type<=5&&!envelope(o);
    const sea=ground&&!!earthWater(space);
    if(ground&&w<=o.radius*.2&&w>=(sea?1e-8:4*grainScale))return sea?'sea':'land';
    if(!space.stateH&&sea&&w<=5e-9&&w>=.25e-9)return 'pair';
    if(w<=2e-9&&w>=1e-12)return space.stateH??'orbital';
    if(space.loopStudy&&w<=1e-13&&w>=2e-15)return 'string';
    if(w>=2e-16&&w<=8e-14&&chargeReference(space))return 'nuclear';
    if(supportedQ(hbarC/w))return 'quarks';
    return 'ruler';
}
const labels={
    land:'Terrängmodell',sea:'Vågmodell',pair:'Vattenprov · modell · 30 fs tur och retur',
    nuclear:'Kärna · modell för laddningstäthet',quarks:'Proton · CT18LO · rörelsemängd',
    string:'Hypotes · klassisk sluten sträng',excited:'Väte 2p_z · sannolikhetstäthet',
    coherent:'Väte 1s + 2p_z · koherent superposition',
    orbital:'Referens · väte 1s · relativ sannolikhetstäthet',ruler:'Längdjämförelse · logaritmisk skala'
};
export function scaleText(space){
    const mode=scaleMode(space);
    const note=mode==='nuclear'?' · '+chargeReference(space).id:mode==='quarks'?
        ' · Q ≈ '+Number((hbarC/space.span).toPrecision(4))+' GeV':'';
    return widthText(space.span)+' · '+labels[mode]+note;
}
export function zoomScale(space,steps){
    const width=space.span*2**(-steps);
    if(Number.isFinite(width)&&width>0)space.span=width;
}
export function scaleLabel(space,arg){
    const help='@yta månen → @skala 1 mm · @yta jorden → @skala 1 nm · @skala av\n'+
        '@skala atom · @skala 2p · @skala superposition · @skala kärna O16 · @skala kvarkar · @skala sträng';
    if(!space||space.band)return help;
    if(arg==='av'){
        delete space.span;delete space.loopStudy;delete space.stateH;
        return 'Tillbaka till flygvyn.';
    }
    if(arg){
        const spec=arg.trim().replace(',','.').replace(/(\d\s*)[uμ]m$/,'$1µm');
        const match=/^((?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)\s*(km|m|cm|mm|µm|nm|pm|fm)?$/.exec(spec);
        const nucleus=/^kärna(?:\s+(.+))?$/.exec(spec);
        const atom=nucleus&&nuclide(nucleus[1]??space.physics?.isotope??'H1');
        if(nucleus&&!atom?.r)return 'Laddningsradie saknas för det provet. Prova @skala kärna O16.';
        const presets={planck:planckLength,väte:4.8e-10,atom:4.8e-10,'1s':4.8e-10,
            '2p':1.32e-9,superposition:1.32e-9,kvarkar:hbarC/10,sträng:2.4e-14};
        const w=nucleus?atom.r*5e-15:Object.hasOwn(presets,spec)?presets[spec]:match&&Number(match[1])*units[match[2]||'m'];
        if(!Number.isFinite(w)||w<=0)return help;
        space.span=w;
        delete space.stateH;delete space.loopStudy;
        if(['1s','väte','atom'].includes(spec))space.stateH='orbital';
        if(spec==='2p')space.stateH='excited';
        if(spec==='superposition')space.stateH='coherent';
        if(spec==='sträng')space.loopStudy=true;
        if(atom)(space.physics??={}).isotope=atom.id;
    }
    if(!space.span)return help;
    const mode=scaleMode(space);
    const detail={
        land:'Bredd på marken rakt under dig. Småskalig relief är modellerad. Sidoljus för inspektion. Bebyggelse visas i flygvyn.',
        sea:'Bredd över vatten. Färgen förstärker lutningar. Små vågor visas i slow motion. @temperatur och @flöde följer platsen.',
        pair:'Två H₂O med lokal starttemperatur. Saltvatten inkluderar ett jonpar som exempel.',
        nuclear:'Gaussisk profil med angiven rms-laddningsradie. @atom visar källvärden. @skala kvarkar visar protonens inre.',
        quarks:'Upplösning ℏc/Q. Fördelningar över rörelsemängd i en fri proton. @kvarkar 0,1 10 visar detaljer.',
        string:'Matematisk Nambu–Goto-lösning i platt rumtid. Vald period 120 ys. Ingen observerad partikel. @tid +5 ys.',
        excited:'Tvärsnitt av väte 2p_z med ett nodplan genom kärnan. Isolerad atom, utan spontant sönderfall.',
        coherent:'Lika amplitud för 1s och 2p_z · NIST-frekvens ≈ '+(hydrogenLine/1e15).toFixed(4)+' PHz · @tid +100 as · @tid -100 as.',
        orbital:'Tvärsnitt av en isolerad väteatom i grundtillståndet. Fristående jämförelse.',
        ruler:'Ingen upplöst lokal struktur här. Linjalen visar storleksförhållanden. Plancklängden är en teoretisk referens.'
    };
    return scaleText(space)+' · Hjul zoomar · @skala av\n'+detail[mode];
}
