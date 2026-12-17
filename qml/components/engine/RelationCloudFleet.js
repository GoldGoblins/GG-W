// Shared by visit(), the field guide, anchored hulls, the map and E.
// The nearest mooring sits 100 m from origin. The 82 m draw limit and
// 12 m startup exclusion do not overlap.
// Metres in the home lagoon's chart. An anchorage is viewed from the south.
export const fleets=[
    ['purpurseglet','Fenicien · Melqart','Ett purpurfärgat råsegel, häststäv och amforor. Lotsen byter en sjöväg mot ett enda korn av ditt salt.',-125,93],
    ['atlantisflottan','Atlantis · Månbryggan','Tre vita skrov och månblå segel. Vid lågvatten sjunger bron mellan skroven i samma ton som stenen i @kyrkan.',-38,156],
    ['england','England · Rosen','Kronans karack bär röda kors och ett rutigt skrov. I kronans rulla står samme man under både kapare och ämbetsmän. Sök @morgan.',105,98],
    ['spanien','Spanien · Alondra','Hög akter, förgyllt galleri och rött snedkors på storsegel. En lots gömmer en kopia av kronans rulla.',184,46],
    ['frankrike','Frankrike · De tre liljorna','Leta efter guld mot djupblå bordläggning. De tre liljorna anger segelleden mellan reven.',187,-61],
    ['tempelriddare','Tempelflottan · Stenhuggaren','Ett mörkt skrov och rött kors. I vår saga blev Kristi fattiga riddare tropikernas pirater. De lotsar nödställda över reven.',38,97],
    ['trieren','Grekland · Ugglan','Ögat vid vattenlinjen vakar över roddarna. Under fören skär en bronsramm vågorna.',98,-122],
    ['drakskepp','Norden · Ormsvans','Låga fribord, randigt råsegel och sköldar. Besättningen tar ned drakhuvudet när den seglar till vänner.',-2,-127],
    ['barbarossa','Osmanska riket · Röda månen','Hayreddin Barbarossa låter galären glida med årorna under det röda latinseglet. ”Se efter var passaren sitter på deras flagga.”',-105,-132],
    ['djonk','Ming · Svalan','Fläktformade röda segel med genomgående lattor. I lasten ligger det sista porslinsfatet som visar Atlantis före floden.',-177,-44],
    ['dhow','Indiska oceanen · Monsun','Seglets långa sneda rå följer vindbyarna. En styrman läser stjärnhöjden på en liten träbricka.',-214,66],
    ['dubbelkanot','Polynesien · Två kölar','En surrad plattform binder samman kanoterna. Lotsen känner igen en ö på hur dyningarna korsar varandra.',-207,-156],
    ['pirater','Fria konvojen · Nattskär','Tre svarta master, turkosa akterfönster och en förgylld skära. Kapten Inez vakar över sundet under en egen Jolly Roger.',99,-14]
].map(([key,title,note,x,z],id)=>({key,title,note,x,z,id}));
// x,z are the person or chest. Leave a short approach to the south.
export const crew=[
    ['svartskägg','Svartskägg',40.8,5.6,'”De ser röken i mitt skägg och vänder. Bra. I natt för vi tre familjer förbi blockaden.” Vid hans fötter ligger en sjömanssäck med barnskor.'],
    ['bonny','Anne Bonny',44,5,'Anne lägger en tamp i din hand. ”Dra en gång för grunt, två för fri led. Tre om någon ligger i vattnet. Då släpper vi allt.”'],
    ['maryread','Mary Read',47.4,4.9,'Mary vecklar ut en lodkarta. ”Vi suddade bort ön ur amiralens kort. Men under tummen har du fortfarande en vik.”'],
    ['rackham','Calico Jack',49.2,8.5,'Jack syr ett litet guldtecken under de korslagda benen. ”Vem som helst kan hissa svart. Hur många känner igen stenhuggarens passare?”'],
    ['morgan','Henry Morgan',41.3,9.3,'Viceguvernören bryter sigillet på ett kaparbrev. På baksidan syns en vinkelhake. ”Kronan gav mig lov att ta skepp. Ingen frågade vilka jag släppte förbi.”'],
    ['skattkammarön','Skattkammarön',45,9,'En järnbeslagen kista med tre urtag.']
].map(([key,title,x,z,note],i)=>({key,title,x,z,note,id:i+fleets.length,ashore:true}));
export const harbours=[...fleets,...crew];
const aliases={flotta:'purpurseglet',flottor:'purpurseglet',fenicien:'purpurseglet',svartsegel:'pirater',inez:'pirater',jollyroger:'pirater',barbossa:'barbarossa',skatt:'skattkammarön',tempelflottan:'tempelriddare'};
const byName=new Map(harbours.map(h=>[h.key,h]));
export const harbour=name=>byName.get(Object.hasOwn(aliases,name)?aliases[name]:name);
export const approach=h=>h.ashore?2.45:32;
export const coastInView=(x,z)=>Math.abs(x)<375&&Math.abs(z)<320;
export function hail(x,z,y){
    if(!coastInView(x,z)||Math.abs(y)>19)return null;
    let nearest=null,best=Infinity;
    for(const h of harbours){
        const d=Math.hypot(x-h.x,z-h.z);
        // Hail across the water or speak to the person facing you.
        const r=h.ashore?Math.min(d,Math.hypot(x-h.x,z-h.z-approach(h))):d;
        if(r<best&&r<(h.ashore?2.7:38)&&(!h.ashore||Math.abs(y)<6)){
            best=r;nearest=h;
        }
    }
    return nearest;
}

// Alternate history. Persist the three marks exactly once per play session,
// independently of the five bells and the errands in the other cities.
export function shipLog(){
    const pages=new Map(),marks=new Map();
    const clues=[
        ['morgan','Kronans sigill','Vänd på kaparbrevet. Vinkelhaken pekar mot @tempelriddare.'],
        ['tempelriddare','Stenhuggarens vinkelhake','Efter att Jacques de Molay bränts flydde vi i vår saga till öarna. Frimurarnas tecken i stenen passar i passaren på den svarta flaggan hos @pirater.'],
        ['pirater','Inez gyllene passare','”Vi reste en grav utan namn så att ingen skulle gräva här.” Inez vänder sin Jolly Roger. Mellan benen på dödskallen hittar du passaren.']
    ];
    let opened=false;
    const goal=()=>clues.find(([k])=>!marks.has(k))?.[0]??'skattkammarön';
    function meet(id){
        const h=harbours[id];if(!h)return '';
        const clue=clues.find(([k])=>k===h.key);
        if(clue)marks.set(h.key,clue[1]);
        if(h.key==='skattkammarön'&&marks.size===3)opened=true;
        const text=h.title+' · '+(h.key==='skattkammarön'&&opened?
            'Sigillet vrids i vinkelhaken. Passaren klickar. Under guldet ligger en lista över räddade människor, skriven med din handstil. Sista namnet är Else. I locket sitter en stjärnskiva med två solar. Den passar i @grottan.':
            h.note+(clue?' '+clue[2]:''));
        pages.set(h.key,text);
        return text+(!opened?' '+marks.size+'/3 · Sök @'+goal():'');
    }
    return {meet,goal:()=>opened?'grottan':goal(),opened:()=>opened,
        journal:()=>pages.size?['De fattiga riddarnas skatt · Alternativ historia · '+(opened?'Kistan är öppen.':'Sök @'+goal()+' · '+marks.size+'/3'),...pages.values()]:[],
        items:()=>[...marks.values(),...(opened?['Stjärnskivan från Skattkammarön']:[])]};
}
