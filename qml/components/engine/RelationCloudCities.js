import {shipLog,harbour} from './RelationCloudFleet.js';
import {archive,relic} from './RelationCloudLegends.js';
import {guilds} from './RelationCloudGuilds.js';
// The setting is fictional. These are cultural inspirations, not claims of
// contact between historical societies or reconstructions of specific towns.
export const cities=[
    ['kelter','Dún Eira','round','Väduren','När hornet ljuder i dimman tänds den första stenen i solringen.'],
    ['goter','Ravnhamn','hall','Oxen','Leta efter två horn i takåsen. Mellan dem gömde smeden en stjärnkarta.'],
    ['egypten','Solkajen','step','Tvillingarna','Två obelisker kastade samma skugga först när den lilla solen vaknade.'],
    ['turkar','Osmanska kopparporten','dome','Kräftan','Mässingskrabban under kupolen pekar mot en passage i isen.'],
    ['fenicier','Purpurhamn','terrace','Lejonet','Lejonet på den violetta segelduken vaktar en rutt över polen.'],
    ['atlantis','Tidvattenringen','dome','Jungfrun','Stjärnläsaren sänkte sina arkiv när vågorna nådde det innersta torget.'],
    ['fariseer','Skrifttorget','terrace','Vågen','I studiegården vägs två förklaringar. Är den glödande stenen en sol eller en lampa?'],
    ['nordbor','Askvik','hall','Skorpionen','På skrovets akter ristades en stjärt av stjärnor. Följ den norrut.'],
    ['barbarer','Gränsmark','round','Skytten','Främlingar gav oss ett namn. Själva kallar vi oss bågmakarna.'],
    ['tatarer','Vindstaden i sagans Tartaria','dome','Stenbocken','Över det skarpa passet hörs ett vinande ljud från en motor utan hjul.'],
    ['mongoler','Ordu','camp','Vattumannen','En ryttare såg en kanna hälla ljus uppåt. Vi kallar platsen den omvända källan.'],
    ['azteker','Jadetrappan','step','Fiskarna','De två fiskarna simmar i en ring. I deras mitt öppnar sig porten.'],
    ['pueblo','Mesagården','terrace','Soltrappan','I gårdens solur är den trettonde skuggan en vägvisare till @porten.'],
    ['indien','Lotusgården','spire','Lotusen','I bronsblommans mitt speglas två solar. Den andra kan bara ses från insidan.'],
    ['inuiter','Isviken','round','Isljuset','Norr om elden sjunger isen. Vid @porten kan du trycka E för att gå in.'],
    ['sändebud','Zeta Reticulis sändebud','spire','De grå','Vi lämnade två lyftkärnor här. Tryck P för att väcka dem och sök @passet.'],
    ['nürnberg','Nürnberg, 14 april 1561','hall','Tryckarens lärling','I gryningen såg vi röda klot vid solen. I min upplaga föll ett genom papperet. Slå upp @1561.'],
    ['nördlingen','Nördlingen i Ries','hall','Klockaren','Daniel har tolv slag. Det trettonde kommer underifrån. Gå fram till altaret med @kyrkan.'],
    ['sumer','Vasskajen i Sumer','step','Enkis skrivare','Kilen för en stjärna är också en spik. På undersidan av min tavla står vad den håller fast. En stad i himlen.'],
    ['babylon','Babylons blå port','step','Stjärnräknaren','Sextio bågminuter. Två solar. Bara en kastar skugga på vår tavla. Studera @grottan.'],
    ['lyshamn','Lyshamn på Nara','spire','Siv av de grå','Min mormor hörde en klocka i tomma rymden. Vi följde ljudet till er.'],
    ['agartha','Agartha','spire','Den inre solen','Vi är ljusvävarna. Vi byggde sätet, de grå gav oss lyftkärnorna. E vid porten leder tillbaka.']
].map(([key,title,style,sign,tale],i)=>({key,title,style,sign,tale,i}));
export const cityList=cities.map(c=>'@'+c.key).join(' · ');
export const zodiac='Stjärnhimmel från jorden och tillhörande stad\n'+
    cities.slice(0,12).map(c=>'@'+c.sign.toLowerCase()+' · @'+c.key).join(' / ');
export const urban=site=>site?.city??(site?.kind==='roman'?{style:'terrace',i:255}:null);

// A single irregular road graph per settlement. Buildings, the road
// surface, neighbourhood walkers and the instruments all read this plan.
// A 1024² byte field represents 3200 metres with one filtered sample.
export const planSize=1024,metresPerPixel=3.125;
const pixel=x=>Math.round(x/metresPerPixel+planSize/2-.5);
export const planAt=(plan,x,z)=>Math.max(Math.abs(x),Math.abs(z))>=1600?0:plan.field[pixel(z)*planSize+pixel(x)];
let cached;
export function townPlan(city){
    if(cached?.id===city.i)return cached;
    const field=new Uint8Array(planSize**2),links=[],nodes=[[0,0]],lots=[],gardens=[];
    let seed=Math.imul(city.i+173,3982211);
    const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)>>>8)/16777216;
    const phase=rand()*6.28,fort=city.key==='nördlingen',gates=5+city.i%4;
    const boundary=a=>fort?1080:925+87*Math.sin(3*a+phase)+72*Math.cos(5*a-phase)+55*Math.sin(a+phase);
    const norm=([x,z])=>Math.hypot(x,z);
    const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
    function brush(a,b,width,value){
        const x=pixel(a[0]),z=pixel(a[1]),dx=pixel(b[0])-x,dz=pixel(b[1])-z,r=width/metresPerPixel;
        const L=dx*dx+dz*dz||1;
        for(let j=Math.max(0,Math.floor(z+Math.min(0,dz)-r));j<=Math.min(1023,z+Math.max(0,dz)+r);j++){
            for(let i=Math.max(0,Math.floor(x+Math.min(0,dx)-r));i<=Math.min(1023,x+Math.max(0,dx)+r);i++){
                const k=j*planSize+i;
                const f=Math.max(0,Math.min(1,((i-x)*dx+(j-z)*dz)/L));
                if((i-x-f*dx)**2+(j-z-f*dz)**2<=r*r)field[k]=Math.max(field[k],value);
            }
        }
    }
    function link(a,b,main=false){
        links.push({a,b,main});
        brush(a,b,main?6.6:3.85,main?255:207);
    }
    brush(nodes[0],nodes[0],47,255);
    // The trade roads converge on the market. Each forks at a different
    // distance. Gatehouses and outlying squares break up the skyline.
    for(let i=0;i<gates;i++){
        const a=phase+6.283*(i+rand()*.41)/gates,reach=boundary(a);
        let last=nodes[0];
        for(let j=1;j<=7;j++){
            const t=j/7,r=t*reach,turn=a+.103*Math.sin(t*5+i)+.084*rand();
            const p=[r*Math.cos(turn),r*Math.sin(turn)];
            link(last,p,true);nodes.push(p);last=p;
            if(j===3||j===7)brush(p,p,j===3?25:17,251);
        }
    }
    // Connect each additional junction to its closest inward neighbour
    // and close a second street when it does not double back.
    for(let i=0;i<1580;i++){
        const x=rand()*2150-1075,z=rand()*2150-1075,p=[x,z],r=norm(p);
        if(r<114||r>boundary(Math.atan2(z,x)))continue;
        if(nodes.every(n=>dist(n,p)>84+24*r/1100))nodes.push(p);
    }
    nodes.sort((a,b)=>norm(a)-norm(b));
    for(let i=1;i<nodes.length;i++){
        const p=nodes[i],near=nodes.slice(0,i).sort((a,b)=>dist(a,p)-dist(b,p));
        const first=near[0],d=dist(p,first);
        const distinct=b=>!links.some(l=>l.a===p&&l.b===b||l.b===p&&l.a===b);
        if(distinct(first))link(p,first);
        const other=near.find(n=>dist(p,n)<188&&dist(n,first)>1.05*d&&distinct(n));
        if(other)link(p,other);
    }
    // Continue the main roads to outlying hamlets. The crater traffic
    // stays inside the rim. Couriers and pedestrians use these edges too.
    const stops=[];
    if(!fort)for(let i=0;i<gates;i+=2){
        const edge=links[i*7+6].b,a=Math.atan2(edge[1],edge[0]);
        const d=1300+rand()*74,turn=(rand()-.5)*.24;
        const bend=[1170*Math.cos(a+turn),1170*Math.sin(a+turn)];
        const p=[d*Math.cos(a),d*Math.sin(a)];
        link(edge,bend,true);link(bend,p,true);
        brush(p,p,29,253);stops.push(p);
        for(let j=-1;j<=1;j++){
            const t=a+j*1.6+.24*rand();
            link(p,[p[0]+102*Math.cos(t),p[1]+102*Math.sin(t)]);
        }
    }
    // Lots front the street, leaving larger open spaces for gardens at
    // the edge. Reserve the actual footprint before accepting a neighbour.
    const spacing=38,occupied=new Map();
    function free(x,z,r){
        const u=Math.floor(x/spacing),v=Math.floor(z/spacing);
        for(let i=u-1;i<=u+1;i++)for(let j=v-1;j<=v+1;j++)
            for(const b of occupied.get(i*128+j)??[])
                if((x-b.x)**2+(z-b.z)**2<(r+b.r)**2)return false;
        const k=u*128+v;
        if(!occupied.has(k))occupied.set(k,[]);
        occupied.get(k).push({x,z,r});
        return true;
    }
    for(const {a,b,main} of links){
        const len=dist(a,b),u=(b[0]-a[0])/len,v=(b[1]-a[1])/len;
        for(const sign of [-1,1])for(let t=10+rand()*12;t<len-4;t+=26+rand()*9){
            const size=.75+.21*rand(),r=size*17.6,d=sign*(r+(main?9:6)+5*rand());
            const x=a[0]+u*t-v*d,z=a[1]+v*t+u*d,far=Math.hypot(x,z);
            if(far<(city.i===255?140:70)||far>(fort?1105:1475))continue;
            let clear=true;
            for(let j=0;j<12;j++){
                const turn=j*Math.PI/6;
                if(field[pixel(z+r*Math.sin(turn))*planSize+pixel(x+r*Math.cos(turn))]>150){clear=false;break;}
            }
            if(!clear||field[pixel(z)*planSize+pixel(x)]>150||!free(x,z,r))continue;
            const district=Math.sin(x*.009+phase)+Math.cos(z*.012-phase);
            const centre=far<331||main&&district>.88;
            if(far>375&&rand()<.11+.17*(district<-.75)+.15*(far>855)){
                gardens.push([x,z]);brush([x,z],[x,z],r,48);continue;
            }
            const height=city.style==='camp'?1:1+Math.floor(rand()*(centre?4:far<700?2.45:1.55));
            const angle=-Math.atan2(v,u)+(sign<0?Math.PI:0)+.16*(rand()-.5);
            lots.push({x,z,size,angle,height});
            brush([x,z],[x,z],r*.72,104);
        }
    }
    return cached={id:city.i,field,links,lots,gardens,stops};
}
export function cityBlocks(site,x,z,place){
    const city=urban(site);
    if(!city)return;
    const {lots,gardens,stops}=townPlan(city);
    for(const l of lots){
        const near=(l.x-x)**2+(l.z-z)**2<154**2;
        place((near?'block-':'distant-')+city.style+'-'+l.height,l.x,l.z,l.size,l.angle,1/l.size);
    }
    for(const [u,v] of stops){
        place('obelisk',u+12,v+12,.73,0,1);
        if(Math.hypot(u-x,v-z)<148)place('smithy',u-11,v-11,1,.48,1);
    }
    for(const [u,v] of gardens){
        if((u-x)**2+(v-z)**2>700**2)continue;
        for(let j=0;j<3;j++)
            place('crown-'+(city.style==='dome'?'palm':'broad'),u+6*Math.cos(j*2.1),v+6*Math.sin(j*2.1),.85+.22*j,j*2.1,1);
    }
    if(!site.city)return;
    if(site.name==='nördlingen')place('cathedral',0,-23,1,0,1);
    else place('hall-'+city.style,0,-23,1,0,1.35);
    place('smithy',9.76,10,1,0,1);
    place('clothier',-9.76,10,1,Math.PI,1);
    if(site.name==='nürnberg')place('woodcut',0,12,1,0,1);
    for(let i=0;i<12;i++){
        const a=i*Math.PI/6;
        if(i===6||i===0)continue;
        place('obelisk',29*Math.sin(a),12+29*Math.cos(a),.58,.5*a,1);
    }
    for(const s of [-1,1])for(let i=2;i<7;i++)
        place('urns',s*10,8+i*4,.97,i,1);
}

// The same clock and street coordinates drive interaction and rendering.
// Each stop has a dwell time and a facing. Neighbours meet at the bell,
// porters relieve one another and the patrol changes shift.
export const costumes=['sumer','babylon','egypten','fenicier','grekland','rom','fariseer','turkar',
    'kelter','goter','nordbor','barbarer','tatarer','mongoler','nürnberg','nördlingen',
    'azteker','pueblo','indien','inuiter','atlantis','agartha','sändebud','lyshamn'];
const leaders=['tempelskrivaren','astronomen','solprästen','drottningen','oraklet','översteprästen','rabbinen','imamen',
    'den äldste','biskopen','lagmannen','hövdingen','khanen','munken','predikanten','prästen',
    'solväktaren','rådsäldsten','tempelläraren','berättaren','havsdrottningen','soldrottningen','sändebudet','arkivarien'];
const jobs=[
    ['vägvisaren','scroll','Du hittar vägen på kartan.'],
    ['vakten','guard','Vi byter av varandra vid urnorna. Håll mittgången fri.'],
    ['fanbäraren','sentinel','Den blå lågan betyder att porten är öppen.'],
    ['rådet','staff','När klockan ljuder samlas vi vid trappan. Titta på tecknen som är ristade i stenen.'],
    ['smeden','hammer','Hör du hur klangen dör? Den här legeringen kom med de grå.'],
    ['kuriren','satchel','Smeden väntar på mitt paket. Det skramlar, alldeles som en liten klocka.'],
    ['lärlingen','book','Min lärare säger att samma stjärna syns genom båda valven.'],
    ['lykttändaren','lamp','En gång blåste vinden från marken. Jag såg alla lågorna peka ner.'],
    ['handlaren','satchel','Min köpman i @fenicier skickade purpur. Tyget bleknar bara i månljus.'],
    ['stenhuggaren','pick','Den gröna stenen finns i @nördlingen också. Under altaret.'],
    ['skrivaren','scroll','Jag har skrivit av alla tolv. Fråga efter @stjärntecken.'],
    ['väktaren','guard','Följ gatan förbi trappan. Jag går andra varvet.'],
    ['rådsbudet','book','Mötet börjar när den långa skuggan når trappan.'],
    ['vandraren','staff','Stenvalvet i @passet kastar två skuggor.'],
    ['strandvakten','lamp','Håll utkik efter en segelbåt vid bryggan. Kom nära och tryck E.']
];
const north=Math.PI/2,south=-north;
const patrol=[[8,4,5,south],[8,34,4,Math.PI],[5,34,3,north],[5,4,5,0]];
const council=[[6,28,13,north],[6,2,9,Math.PI],[2,2,19,north],[2,28,12,0]];
const stalls=[[8.7,10,16,0],[8.7,24,7,0],[4,24,6,Math.PI],[4,10,15,0]];
const dispatch=[[3,29,9,north],[3,12,4,0],[7.6,12,10,0],[7.6,29,7,Math.PI]];
const paths=[null,patrol,patrol,[[3,0,9,south],[3,-5,8,Math.PI],[.1,-5,12,south],[.1,0,23,south]],
    stalls,dispatch,council,patrol,stalls,stalls,dispatch,patrol,council,council,patrol];
const delays=[0,5,33,48,1,18,3,68,31,9,43,51,3,18,78];
const mirror=[2,6,7,8,9,10,13].reduce((m,i)=>m|1<<i,0);
function along(route,t,pace){
    let period=0;
    for(let i=0;i<route.length;i++){
        const a=route[i],b=route[(i+1)%route.length];
        period+=a[2]+Math.hypot(b[0]-a[0],b[1]-a[1])/pace;
    }
    let phase=t%period,steps=0;
    for(let i=0;i<route.length;i++){
        const [x,z,wait,face]=route[i],b=route[(i+1)%route.length];
        const dx=b[0]-x,dz=b[1]-z,len=Math.hypot(dx,dz),yaw=Math.atan2(-dz,dx),duration=len/pace;
        if(phase<wait){
            const f=Math.max(0,1-2*(wait-phase));
            return {x,z,yaw:face+f*Math.atan2(Math.sin(yaw-face),Math.cos(yaw-face)),gait:0,speed:0,station:i};
        }
        phase-=wait;
        if(phase<duration||i===route.length-1){
            const u=phase/duration;
            return {x:x+u*dx,z:z+u*dz,yaw,gait:(steps+u*len)*5.4,speed:Math.min(1,pace*.73),station:-1};
        }
        phase-=duration;steps+=len;
    }
}
export function townsfolk(id,t,site,event){
    const c=site.city,outer=id>=100,cell=id-100;
    const job=outer?1+(cell*7+c.i)%14:id;
    const age=event?.kind==='town'&&event.city===site.name&&event.id===id?t-event.start:-1;
    const chat=age>=0&&age<6;
    // Catch up at walking pace after talking, with no jump on release.
    const clock=Math.max(0,t-(age>=0?Math.max(0,Math.min(age,6,(18-age)*.5)):0));
    const pace=job===5?1.87:job===3?.89:1.28;
    const p=job===0?{x:1.26,z:13,yaw:south,gait:0,speed:0,station:0}:
        along(paths[job],clock+delays[job]+(outer?cell*.61:0),pace);
    if(mirror&(1<<job)){p.x=-p.x;p.yaw=Math.PI-p.yaw;}
    if(outer){
        const roads=townPlan(c).links;
        const {a,b}=roads[cell%roads.length];
        Object.assign(p,along([[...a,3,0],[...b,4,Math.PI]],clock+cell*3.49,pace));
    }
    if(!outer&&job===4){
        // Hammer at the anvil, turn to the counter and meet the courier.
        Object.assign(p,along([[8.64,10,18,0],[8.64,11.12,8,Math.PI],[8.64,10.64,6,0]],clock,1));
    }
    const [role,kit]=jobs[job],guard=kit==='guard'||kit==='sentinel';
    const rank=guard?1:job===3?2:0,home=Math.max(0,costumes.indexOf(site.name));
    const meeting=job===3&&p.station===3||[6,12,13].includes(job)&&p.station===2;
    const working=job===4||job===9;
    const activity=chat?'samtalar':p.speed?(guard?'patrullerar':job===5?'levererar':'på väg'):
        meeting?'vid rådsmötet':working?'arbetar':guard?'håller vakt':job===8?'handlar':'väntar';
    p.wave=meeting&&job===3?.61:!p.speed&&working?.38+.31*Math.sin(clock*5):0;
    if(chat){
        p.yaw=Math.atan2(p.z-event.z,event.x-p.x);p.speed=0;p.wave=age<1.6?.81:.14;
    }
    // The paint stays stable when distance culling changes draw order.
    const dye=(Math.imul(id+17,2654435761)^Math.imul(c.i+1,489133))>>>29;
    return Object.assign(p,{id,job,dye,role:job===3?leaders[home]:role,kit,activity,outfit:home+rank*24});
}
export function neighbourhood(site,x,z,t,event,emit){
    if(!site?.city)return;
    const include=id=>{
        const p=townsfolk(id,t,site,event);
        if(Math.hypot(x-p.x,z-p.z)<96)emit(p);
    };
    if(Math.hypot(x,z)<134)for(let i=0;i<jobs.length;i++)include(i);
    const roads=townPlan(site.city).links;
    for(let i=0;i<roads.length;i++){
        const {a,b}=roads[i];
        if(x<Math.min(a[0],b[0])-96||x>Math.max(a[0],b[0])+96||
           z<Math.min(a[1],b[1])-96||z>Math.max(a[1],b[1])+96)continue;
        include(100+i);
    }
}

// Story progress belongs to a single workbench, separate from the reversible
// scene clock. Readers may discover the inscriptions in any order.
const records={
    nürnberg:['Bladets hål','Nürnberg, 14 april 1561. Lärlingen Else håller arket mot solen. Genom ett hål i trycket ser du tornet Daniel i en helt annan stad. På baksidan står @nördlingen.'],
    kyrkan:['Slaget under golvet','I altaret sitter en svart sten full av grönt glas. Tornuret slår tolv. I din hand slår stenen tretton. I dammet framträder ett par solar. Sök @barnen i passet eller gå till @grottan.'],
    grottan:['Den felvända Väduren','Pilen går genom Väduren, förbi de två solarna och rakt mot norr. Mellan bergen finns ett hål. Vid nordpolen, vid @porten, tryck E. I hörnet har någon ristat ”Else var här. 1562.”'],
    agartha:['Gjutaren','I Agartha hänger klockor med mynningen uppåt. Gjutaren känner igen stenen. ”Det där är vår försvunna kläpp. De grå lånade den för att komma hem. Följ @zeta till @nara och tryck E i omloppsbanan.”'],
    lyshamn:['Sivs grammofon','Siv vevar igång en tratt av snäckskal. Ur den kommer ett skratt, sedan din egen röst. ”Else, släpp inte arket!” Etiketten är daterad i morgon. Ta med tonen tillbaka till @kyrkan.']
};
const prologue='Den trettonde klangen · Alternativt år 1561. På samma kaj lossar feniciska skepp purpur, romerska tullare räknar lasten och en osmansk urmakare lagar svävaren med en lyftkärna från de grå. Ingen minns när århundradena började dela gata. Börja i @nürnberg och tryck E.';
const ending='Den trettonde klangen · Du lägger handen mot sueviten. För en sekund ser du genom hålet i Elses blad. Hon tar tag i din ärm och kliver ut. ”De grå gav oss motorerna”, säger hon. ”Men det var jag som stämde klockan så att våra städer kunde mötas.” På pappret står nu ditt namn i tryckarens ställe.';
export function chronicle(){
    const read=new Set(),fleet=shipLog(),tales=archive(),society=guilds();
    // This small errand persists across visits in the current play session.
    // Rewinding an animation must never duplicate a delivery or its reward.
    const known=new Set(),orders=new Map();
    function meet(who){
        if(who?.kind!=='town')return who?.text;
        const {id,city,job}=who,key=city+'/'+id;
        const again=known.has(key);known.add(key);
        const stage=orders.get(city)??0;
        const reply=s=>who.text.split('\n')[0]+'\n'+s;
        if(!stage&&id===5){
            orders.set(city,1);
            return reply('Du har starkare stövlar än jag. Bär den spruckna klockan till smeden vid det blå taket här på torget. Du får min mässingsbricka.');
        }
        if(stage===1&&id===4){
            orders.set(city,2);
            return reply('Se här! Under sprickan sitter en liten karta. Ta klockan till en vakt med sköld här i staden. Säg att det gäller nattpasset.');
        }
        const guard=[1,2,11].includes(job);
        if(stage===2&&guard){
            orders.set(city,3);
            return reply('Jag känner igen stigen. Den slutar i @grottan. Behåll brickan. Hädanefter är du en av oss.');
        }
        if(stage===1&&(guard||id===5))return reply('Smeden står vid städet under det blå taket. Leta till höger när du ser mot trappan.');
        if(stage===2)return reply('Nattpasset? Visa den lagade klockan för en sköldvakt.');
        if(stage===3&&guard)return reply('Fri passage, klockbärare! På andra sidan @passet står stjärnorna skrivna i sten.');
        if(again)return reply('Välkommen tillbaka! '+cities.find(c=>c.key===city).tale);
        return who.text;
    }
    const deliveries=()=>Array.from(orders,([city,step])=>'@'+city+' · '+[
        '','Sök smeden under det blå taket.','Ge klockan till en sköldvakt.','Nattpasset är avslutat.'][step]);
    let closed=false,lights=false;
    const hint=()=>closed?'':Object.keys(records).find(k=>!read.has(k))??'kyrkan';
    return {
        meet,next:hint,fleet,tales,society,
        followLights(){
            lights=true;
            return '”Följ oss”, säger flickan. ”Vi gick efter en klocka i mörkret. Bakom stjärnorna lyser samma gröna sol.” Följ de två ljusen och tryck E vid stenen.';
        },
        items:()=>Array.from(read,k=>({nürnberg:'Genomstucket tryckblad',kyrkan:'Glas ur sueviten',grottan:'Stjärnkompass',
            agartha:'Klockgjutarens stämgaffel',lyshamn:'Sivs snäckskiva'})[k]).concat(Array.from(orders,([city,n])=>['','Sprucken klocka','Lagade klockan','Vaktbricka'][n]+' · @'+city),fleet.items(),tales.items(),society.items()),
        inspect(key){
            if(!Object.hasOwn(records,key))return '';
            if(key==='kyrkan'&&read.size===5){closed=true;return ending;}
            read.add(key);
            return records[key][1]+(read.size===5?' Alla fem tonerna svarar. Återvänd till @kyrkan.':'');
        },
        journal(){
            const entries=Array.from(read,k=>records[k].join(' · '));
            if(lights)entries.push(read.has('grottan')?'Bönlyktan · Två gröna handavtryck möts vid polcirkeln. På stenen står ordet Agartha.':
                'Barnen från Woolpit · Följ de två gröna ljusen genom passet till @grottan.');
            return [prologue,...society.journal(),...fleet.journal(),...tales.journal(),...entries,...deliveries(),closed?ending:read.size+'/5 · Sök @'+hint()+' · E undersök · @städer · @stjärntecken'].join('\n\n');
        }
    };
}
export function introduction(name){
    const poi=harbour(name)??relic(name);
    if(poi)return '@'+name+' · '+poi.title+' · E undersök · H sällskap';
    if(name==='barnen')return 'Två gröna ljus · E för att följa barnen';
    if(name==='porten')return 'Nordpolen · E ner i Agartha';
    if(name==='nördlingen'||name==='kraterstad')return 'Ries · Gå in genom mittporten eller välj @kyrkan · E vid stenen';
    if(name==='agartha')return 'Agartha · E tala med gjutaren · E vid ringen bakom dig för återresan';
    if(Object.hasOwn(records,name))return records[name][0]+' · E undersök · @1561 läs dagboken';
    return '';
}

export function tale(site,x,z,t,event){
    let best=null,range=3.5;
    neighbourhood(site,x,z,t,event,p=>{
        const r=Math.hypot(x-p.x,z-p.z);
        if(r<range){best=p;range=r;}
    });
    if(!best)return null;
    const {role,id,job,activity}=best,c=site.city;
    const line=job===0?c.tale:jobs[job][2];
    return {kind:'town',city:site.name,id,job,start:t,x,z,
        text:c.title+' · '+role+' · '+activity+'\n'+line};
}
