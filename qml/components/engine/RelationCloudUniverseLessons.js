// Pair addresses, not materialized questions. No distances or observation
// times are invented for aggregate data. A pair within a source compares
// commensurable quantities only. Measurements remain in their native tables.
import {nuclides,ionSteps} from './RelationCloudAtomicData.js';
import {gaiaCounts} from './RelationCloudGaiaCounts.js';
import {periods} from './RelationCloudOrbitPeriods.js';
import {stations,nationalRow,quality} from './RelationCloudWeatherArchive.js';
import {asteroids,comets,bodies,positionAt} from './RelationCloudCosmos.js';
import {localSurvey} from './RelationCloudCosmicWeb.js';
import {spatialOrder} from './RelationCloudLabNumerics.js';
import {desiTileHeld} from './RelationCloudSurveyLessons.js';
import {water,wave,parcel,radiation,gasSpeed2,thermalWind} from './RelationCloudMatter.js';
import {hydrostatic} from './RelationCloudThermodynamics.js';
import {bjorken,scales,packed} from './RelationCloudQuarkData.js';
import {meteorTrack} from './RelationCloudClimate.js';

const fmt=n=>n.toLocaleString('sv-SE');
const axes=['X','Y','Z'];
export function universeLessons(atlas){
    let bytes=0,answered=0,right=0,source=0,pending=null,turn=0;
    const decks=[];
    function add(id,name,fields,n,get,group='geometry'){
        if(n<2)return;
        // An unordered pair has a unique triangular index. Hold out every
        // 17th pair, including all its fields and both directions.
        const pairs=n*(n-1)/2,test=Math.ceil(pairs/17),count=fields.length*(pairs-test);
        if(!Number.isSafeInteger(count))throw RangeError('LAB_PAIR_COUNT');
        let cursor=0,stride=Math.floor(count*.61803398875);
        const gcd=(a,b)=>b?gcd(b,a%b):a;
        while(gcd(count,stride)!==1)stride++;
        function at(index,held=false){
            if(!Number.isSafeInteger(index)||index<0||index>=(held?fields.length*test:count))throw RangeError('LAB_PAIR_INDEX');
            const r=Math.floor(index/fields.length),axis=index%fields.length;
            const pair=held?r*17:r+1+Math.floor(r/16);
            const j=Math.floor((1+Math.sqrt(1+8*pair))/2),i=pair-j*(j-1)/2;
            const a=get(i,axis),b=get(j,axis);
            if(!Number.isFinite(a)||!Number.isFinite(b))throw Error('LAB_PAIR_VALUE');
            // Same scale on both sides. Rebase around a local origin when
            // the compact representation would merge two distinct points.
            const scale=9999/(Math.max(Math.abs(a),Math.abs(b))||1);
            let x=Math.round(a*scale),y=Math.round(b*scale);
            if(x===y&&a!==b){
                const mid=(a+b)/2,zoom=9999/Math.abs(a-b);
                x=Math.round((a-mid)*zoom);y=Math.round((b-mid)*zoom);
            }
            return {i,j,axis,a,b,x,y,field:fields[axis],answer:Math.sign(a-b)};
        }
        decks.push({id,name,count,tests:fields.length*test,at,group,
            // Reproducible position, independently of camera movement.
            trainAt(k){return at(Number(BigInt(k)*BigInt(stride)%BigInt(count)));},
            next(){
            const row=at(cursor);cursor=(cursor+stride)%count;return row;
        }});
    }
    if(atlas?.n){
        add('atlas','Avståndsatlas · inkl. DESI',axes.map(a=>a+' (ljusår)'),atlas.n,(i,k)=>atlas.f[7*i+k]);
        const dr=atlas.dr1;
        if(dr?.direct?.length)add('desi','DESI · länkade objekt',['atlasavstånd (ljusår)'],dr.direct.length,i=>{
            const j=7*(atlas.baseCount+dr.direct[i]);
            return Math.hypot(atlas.f[j],atlas.f[j+1],atlas.f[j+2]);
        });
        if(dr?.prefix){
            // Index nonempty training cells in place. Each prefix points
            // to a block of at most 32 tiles in the existing census.
            const tiles=dr.prefix.length-1,blocks=new Uint32Array(1+Math.ceil(tiles/32));
            const skip=t=>dr.prefix[t]===dr.prefix[t+1]||desiTileHeld(dr,t);
            for(let t=0;t<tiles;t++){
                if(skip(t))continue;
                for(let j=16*t;j<16*t+16;j++)if(dr.count(j))blocks[1+(t>>5)]++;
            }
            for(let i=1;i<blocks.length;i++)blocks[i]+=blocks[i-1];
            bytes+=blocks.byteLength;
            add('dr1','DESI DR1 · fördelning på himlen',['källor per befolkad cell'],blocks.at(-1),i=>{
                let lo=0,hi=blocks.length-1;
                while(hi-lo>1){
                    const mid=(lo+hi)>>1;
                    if(blocks[mid]<=i)lo=mid;else hi=mid;
                }
                let offset=i-blocks[lo];
                for(let t=lo*32;t<Math.min(tiles,hi*32);t++){
                    if(skip(t))continue;
                    for(let j=16*t;j<16*t+16;j++){
                        const count=dr.count(j);
                        if(count&&offset--===0)return count;
                    }
                }
                throw RangeError('LAB_DESI_CELL');
            });
        }
        const {points,n,known}=localSurvey(),ids=new Uint32Array(known);
        for(let i=0,k=0;i<n;i++)if(points[3*i]||points[3*i+1]||points[3*i+2])ids[k++]=3*i;
        bytes+=ids.byteLength;
        add('nät','Kosmiska nätet · lokala galaxer',axes.map(a=>a+' (ljusår)'),known,(i,k)=>points[ids[i]+k]);
    }
    add('gaia','Gaia DR3',['källor per cell'],gaiaCounts.length*15/16,i=>gaiaCounts[i+4*(Math.floor(i/60)+1)]);
    add('norad','CelesTrak GP',['varv/dygn'],periods.length-Math.ceil(periods.length/11),i=>periods[i+1+Math.floor(i/10)][0]);
    if(atlas?.systems){
        const au=Float64Array.from(Object.values(atlas.systems).flatMap(rows=>rows.map(r=>r[1])));
        bytes+=au.byteLength;add('nasa','NASA · exoplaneter',['halv storaxel (AU)'],au.length,i=>au[i]);
    }
    const orbits=[...bodies.filter(o=>o.elements||o.satellite),...asteroids,...comets];
    bytes+=orbits.length*8;
    const epoch={days:0};
    add('sol','Solsystemet · banlägen vid J2000',axes.map(a=>a+' (m)'),orbits.length,(i,k)=>positionAt(orbits[i],epoch)[k]);
    const path=meteorTrack().path,fields=['x','y','speed','mass','energy','power'];
    const entry=Float64Array.from(path.flatMap(p=>fields.map(k=>p[k])));
    bytes+=entry.byteLength;
    add('meteor','Modellmeteor · banpunkter',['läge (m)','höjd (m)','fart (m/s)','massa (kg)','energi (J)','effekt (W)'],
        entry.length/6,(i,k)=>entry[6*i+k],'science');
    add('atom','IAEA · nuklider',['protoner','neutroner'],nuclides.length,(i,k)=>nuclides[i][k],'science');
    const ions=Float64Array.from(ionSteps.filter(r=>r[0]%11&&Number.isFinite(r[5])&&r[5]>0),r=>r[5]);
    bytes+=ions.byteLength;
    add('nist','NIST · joner',['tröskel (eV)'],ions.length,i=>ions[i],'science');
    const keys=['air','pressure','east','north'],mask=keys.reduce((m,k)=>m|quality(k),0);
    // Keep forecasts and observations separate. November is for testing.
    for(const [j,id] of ['smhi','ifs','icon'].entries()){
        const samples=[];
        for(const station of stations)for(let i=0;i<station.runs[0].length;i++){
            const w=nationalRow(station,0,i,j);
            if(w&&(w.mask&mask)===mask&&keys.every(k=>Number.isFinite(w[k])))samples.push(...keys.map(k=>w[k]));
        }
        const air=Float64Array.from(samples);bytes+=air.byteLength;
        add(id,id==='smhi'?'SMHI · stationstimmar':id.toUpperCase()+' · modellväder',
            ['luft (K)','tryck (Pa)','östvind (m/s)','nordvind (m/s)'],air.length/4,(i,k)=>air[4*i+k],'state');
    }
    // On-demand scalar comparisons. The target is the ordering of two
    // values from the same model and quantity, not a new physical law.
    const model=(id,name,fields,get)=>add(id,name,fields,256,get,'science');
    model('stjarna','Stjärnmodell · svartkropp',['ytflöde (W/m²)','toppvåglängd (m)'],(i,k)=>{
        const s=radiation(2200+110*i);
        return k?s.peak:s.flux;
    });
    model('moln','Molnmodell · luftpaket',['kondensat (kg/kg)','temperatur (K)','densitet (kg/m³)'],(i,k)=>{
        const s=parcel(255+40*(i%16)/15,60000+2500*(i>>4),.012);
        return [s.condensed,s.T,s.density][k];
    });
    model('hav','Havsvatten · modell',['densitet (kg/m³)','viskositet (Pa·s)','ytspänning (N/m)'],(i,k)=>{
        const s=water(35*(i%16)/15,40*(i>>4)/15);
        return [s.density,s.viscosity,s.tension][k];
    });
    model('vag','Vågmodell · ytvågor',['vinkelfrekvens (rad/s)','dämpning (1/s)'],(i,k)=>{
        const s=wave(2*Math.PI/(.1+i*.25),12,water(15,35));
        return k?s.decay:s.omega;
    });
    model('tryck','Tryckmodell · vattendjup',['tryck (Pa)'],i=>hydrostatic(101325,1025,i*.5));
    model('gas','Gasmodell · molekyler',['RT/M (m²/s²)'],i=>gasSpeed2(200+3*(i%64),[.002016,.028014,.031998,.04401][i>>6]));
    model('drag','Vindmodell · friktion och rotation',['längs (m/s)','tvärs (m/s)'],(i,k)=>{
        const s=thermalWind(280,1+i%16/4,(i>>4)/15);
        return k?s.across:s.along;
    });
    // CT18LO stores eleven little-endian float32s per (x,Q). Decode
    // just the requested entry without allocating another full PDF grid.
    model('parton','CT18LO · kvarkar och gluoner',['x·u','x·d','x·g'],(i,k)=>{
        const x=Math.floor((1+i%16)*bjorken.length/17),q=Math.floor((i>>4)*scales.length/16);
        const offset=((x*scales.length+q)*11+[6,5,10][k])*4;
        const start=Math.floor(offset/3)*4;
        const data=Uint8Array.from(atob(packed.slice(start,start+8)),c=>c.charCodeAt(0));
        return new DataView(data.buffer).getFloat32(offset%3,true);
    });
    function advance(order){
        if(!Number.isFinite(order))return;
        const start=performance.now();
        const selected=decks[turn++%decks.length];
        for(let i=0;i<128&&performance.now()-start<2;i++){
            const deck=decks[source++%decks.length],row=deck.next();
            const match=spatialOrder(order,row.x,row.y)===row.answer;
            answered++;if(match)right++;
            // Never teach different labels for identical rounded values.
            if(deck===selected&&row.x!==row.y)pending={group:deck.group,
                input:'@u:'+row.x+','+row.y+'=',target:String(row.answer)};
        }
    }
    function probe(order){
        if(!Number.isFinite(order))return 'Ingen inlärd 3D-ordning ännu.';
        let n=0,correct=0;
        for(const deck of decks)for(let k=0;k<Math.min(256,deck.tests);k++){
            const row=deck.at(Math.floor(k*deck.tests/Math.min(256,deck.tests)),true);
            n++;if(spatialOrder(order,row.x,row.y)===row.answer)correct++;
        }
        return 'Parprov · '+correct+'/'+n+' rätt på undanhållna par';
    }
    function report(){
        return 'Par i universum · '+fmt(decks.reduce((n,d)=>n+d.count,0))+' möjliga träningsfrågor\n'+
            fmt(answered)+' svar under visning · '+fmt(right)+' rätt\n'+decks.map(d=>d.id+' · '+d.name+' · '+fmt(d.count)).join('\n');
    }
    function show(action,order){
        const [,id,index]=action.split(' '),deck=decks.find(d=>d.id===id);
        if(!deck)return report()+'\n@hyperspace par '+decks.map(d=>d.id).join(' / ')+' · valfritt frågenummer';
        const k=Number(index??1)-1;
        if(!Number.isSafeInteger(k)||k<0||k>=deck.count)return 'Välj 1–'+fmt(deck.count)+'.';
        const row=deck.at(k),answer=Number.isFinite(order)?spatialOrder(order,row.x,row.y):null;
        const label=x=>x===null?'saknas':x===0?'lika':x<0?'första lägre':'första högre';
        return deck.name+' · '+row.field+'\n'+row.a+' jämfört med '+row.b+
            '\n3D-modellen · '+label(answer)+' · ursprungsvärden · '+label(row.answer);
    }
    return {decks,bytes,advance,probe,report,show,take(){const x=pending;pending=null;return x;}};
}
