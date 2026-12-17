// The divergent centuries, the codex, the builders and their signals are
// fiction. Distinguish the coronation sword from the Lady's gift.
export const legends=[
 ['camelot','Camelots port','kelter',0,127,37,8,.12,'castle','Arthur öppnar porten. ”När kronan valde mig stod tolv stolar här. Den trettonde står alltid tom när jag räknar.” Sök @rundabordet.'],
 ['rundabordet','Den tomma stolen','kelter',0,146,4.7,2.51,-.31,'table','Lancelot håller sin tomma bägare mot ljuset. I den ser du Guinevere som syr igen en reva i tiden. Galahads tomma plats pekar på @stenen.'],
 ['stenen','Svärdet i stenen','kelter',-10,153,3,1.66,-.16,'stone','Du drar i fästet. En spricka löper genom stålet. Merlin håller upp två fingrar. ”Det här svärdet gav Arthur riket. Fråga sjön vilket han fick bära sedan.” Sök @morgana.'],
 ['morgana','Morganas svarta torn','kelter',-19,131,16,2.3,.32,'tower','Häxan Morgana har stängt in Merlins röst i ett timglas. När sanden rinner uppåt hör du Mordreds steg vid Camlann. Leta efter @excalibur.'],
 ['excalibur','Sjöns andra svärd','kelter',16,150,6.6,2.54,-.22,'lake','Sjöns dam räcker upp Excalibur. På klingan speglas Bedivere när han återlämnar svärdet. Under båten mot Avalon syns en svart spegel. Sök @dee.'],
 ['dee','Drottningens spegel','nürnberg',0,116,3.8,1.75,-.13,'mirror','I vår saga kallar Elisabet I sin rådgivare John Dee för 007. Edward Kelley ser sju ljus i spegeln. Ett meddelande från en framtida bokverkstad lyser igenom. Sök @folion.'],
 ['folion','Den trettonde folion','nürnberg',-8,123,3,1.65,-.16,'folio','I den påhittade verkstaden skriver Francis Bacon gåtor, Christopher Marlowe repliker och Edward de Vere vers på ett löst blad i en framtida bibelöversättning. Bredvid står en äldre kabbalistisk kommentar om tio sefirot. Följ den röda tråden till @flamel.'],
 ['flamel','Flamels degel','nürnberg',8,123,3,1.67,-.17,'ruby','Nicolas och Pernelle Flamel vakar över de vises sten. ”Du ville ha guld”, säger Pernelle. ”Du fick minnet av allt som guldet en gång betalade för.” På ytan syns @janus.'],
 ['janus','Janus två röster','rom',0,156,9,2.9,.05,'janus','Den ena munnen minns hur Neptunus sänkte en hamn. Den andra minns romerska dykare som bar upp dess arkiv. ”Båda dagarna är i morgon.” Följ bronsrännan mot Atlantis. Sök också @isis.'],
 ['isis','Isis segel','egypten',0,156,9,2.9,.05,'isis','”I vår värld byggde de grå den inre porten. Våra stenhuggare gav den ett ansikte.” Isis minns när prästerna i Sais anförtrodde en främling berättelsen om ön. Sök @athena.'],
 ['athena','Athenas uggla','grekland',-6,26,9,2.9,.05,'athena','”Solon hörde berättelsen om havet. Min uggla hörde bråket om vem som ägde det.” En skärva av Poseidons treudd darrar i handen. Sök @melqart.'],
 ['melqart','Melqarts last','fenicier',0,156,9,2.9,.05,'melqart','”Vi exporterade purpur. Hem kom vi med minnen.” En amfora rymmer rösterna från en hel atlantisk kaj. Sök @tidvatten.'],
 ['tidvatten','Poseidons minnesvalv','atlantis',0,156,9,2.9,.05,'poseidon','En tom trident svarar med ett eko. Statyerna talar om Janus, Isis, Athena och Melqart.']
].map(([key,title,site,x,z,back,lift,pitch,model,text])=>({key,title,site,x,z,back,lift,pitch,model,text}));
const alias={arthur:'camelot',lancelot:'rundabordet',kelley:'dee',elisabet:'dee',elizabeth:'dee',babel:'folion',
    bacon:'folion',marlowe:'folion',devere:'folion',svärdet:'stenen',sjön:'excalibur',poseidon:'tidvatten'};
export const relic=name=>legends.find(r=>r.key===(Object.hasOwn(alias,name)?alias[name]:name));
export function readRelic(site,x,z){
    let best=null,range=Infinity;
    for(const r of legends){
        if(r.site!==site)continue;
        const d=Math.min(Math.hypot(x-r.x-r.back*Math.sin(r.angle),z-r.z-r.back*Math.cos(r.angle)),Math.hypot(x-r.x,z-r.z));
        if(d<3.6&&d<range){best=r;range=d;}
    }
    return best;
}
const voices=['janus','isis','athena','melqart'];
const cycle=['camelot','rundabordet','stenen','morgana','excalibur'];
const codex=['dee','folion','flamel'];
export function archive(){
    const pages=new Map(),loot=new Set();
    function hear(key){
        const r=relic(key);if(!r)return '';
        let text=r.text;
        if(r.key==='tidvatten'){
            const missing=voices.filter(k=>!pages.has(k));
            if(missing.length)text+=' Röster som fattas · @'+missing.join(' · @');
            else{
                text='När de fyra rösterna möts hörs den femte. ”Jag är den som grävde kanalen”, säger ett barn. ”Stjärnfolket byggde tempel för att hitta hem. Vi byggde hamnen för att de skulle komma tillbaka.” Du får en sjökarta till @atlantisflottan.';
                loot.add('Atlantis sjökarta');
            }
        }
        pages.set(r.key,r.title+' · '+text);
        for(const [keys,prize] of [[cycle,'Avalons skida'],[codex,'De vises sten']]){
            if(keys.every(k=>pages.has(k))&&!loot.has(prize)){loot.add(prize);text+=' Du får '+prize+'.';}
        }
        return text;
    }
    return {hear,items:()=>Array.from(loot),journal:()=>Array.from(pages.values())};
}
// Landmarks built once per model. The same bronze line in every sanctuary
// is rotated to the current great-circle bearing, in the site's tangent plane.
export function monumentMesh(kind,{box,oval,tube,branch,shaft,material}){
    const white=0xe6d4ad,slate=0x20385a,gold=0xf5ae33,red=0xa5211c,oak=0x582d17,black=0x212433;
    const pole=(x,y,z,h,c=gold,r=.04)=>tube(c,x,y+h/2,z,r,r,h,12);
    function turret(x,z,r,h,dark=false){
        const c=dark?0x474359:white;
        material(20);tube(c,x,h/2-.16,z,r,r*.93,h+.32,22);
        for(let j=1;j<=4;j++)tube(c,x,j*h/4,z,r+.21,r+.22,.31,22);
        for(let j=0;j<10;j++){
            const a=j*.628319,s=Math.sin(a),b=Math.cos(a);
            for(const f of [.34,.59,.84]){
                box(dark?0xc880ec:0x372533,x+.989*r*s,h*f,z+.989*r*b,.62,1.66,.25,0,a);
            }
            box(c,x+s*r,h+.46,z+b*r,.72,.95,.62,0,a);
        }
        material(21);tube(dark?0x522566:slate,x,h+r,z,1.2*r,.06,r*2,22);
        material(27);pole(x,h+r*2,z,2.1);
        material(26);box(dark?0x9141b3:red,x+1.25,h+r*2+1.55,z,2.5,1,.08);
    }
    function sword(y,c){
        material(27);box(0xc9d1da,0,y+.51,0,.146,1.02,.067);
        box(gold,0,y+1.02,0,.74,.071,.089);
        for(const s of [-1,1])oval(gold,s*.36,y+1.02,0,.058,.086,.055,12);
        pole(0,y+1.03,0,.396,c,.049);oval(gold,0,y+1.45,0,.095,.092,.073);
        oval(c,0,y+1.46,.065,.057,.055,.022);
    }
    if(kind==='castle'){
        turret(0,-8,5.7,22);
        for(const s of [-1,1]){
            material(20);box(white,8.52*s,4.35,0,12,9.12,3);
            box(white,5*s,10,-8,9.6,20.2,5);
            for(let n=0;n<8;n++)box(white,s*(2.9+1.6*n),9.35,0,.87,1.21,2.9);
            turret(s*13.4,0,2.95,12);turret(s*3.86,1.5,1.81,10.6);
            turret(s*8,-7,2.73,18);
        }
        material(20);box(white,0,7.15,0,6,3,3);
        material(24);for(let n=-4;n<=4;n++)box(oak,n*.48,5,0,.093,2.3,.16);
    }else if(kind==='tower'){
        turret(0,0,2.9,17,true);material(20);
        for(let k=0;k<80;k++){
            const a=k*.139;box(0x706685,3.54*Math.sin(a),k*.176,3.54*Math.cos(a),.69,.2,1.57,0,a);
        }
    }else if(kind==='table'){
        material(24);pole(0,.72,0,.22,oak,2.29);pole(0,0,0,.78,oak,.77);
        material(27);pole(0,.94,0,.032,gold,2.18);pole(0,.972,0,.02,oak,2.125);
        for(let k=0;k<13;k++){
            const a=k*2*Math.PI/13,x=Math.sin(a),z=-Math.cos(a);
            material(24);box(oak,x*2.7,.45,z*2.7,.71,.18,.58,0,-a);
            box(k?oak:gold,2.97*x,.77,2.97*z,.74,k?1.54:2.08,.14,0,-a);
            material(27);tube(gold,x*1.82,1.161,z*1.82,.042,.105,.3,12);
            pole(x*1.82,1,z*1.82,.03,gold,.19);
        }
    }else if(kind==='stone'){
        material(20);oval(0x746e69,0,.31,0,1.11,.61,.985,12);
        material(27);box(black,0,.92,0,1.01,.22,.46);sword(1.02,red);
    }else if(kind==='lake'){
        material(20);pole(0,-.22,0,.51,white,5.44);material(37);
        pole(0,.29,0,.08,0x138994,5.21);
        material(27);for(let k=1;k<=4;k++)pole(0,.37+.017*k,0,.014,k%2?0x168595:0x269da2,3.2/k);
        sword(.7,0x02987f);material(20);
        branch(white,[-.29,.43,0],[0,.91,0],.14,.097);
        oval(white,0,.94,0,.147,.158,.131);
    }else if(['folio','mirror','ruby'].includes(kind)){
        material(24);box(oak,0,.94,0,1.73,.11,.89);
        for(const x of [-.67,.67])for(const z of [-.33,.33])pole(x,0,z,.92,oak,.079);
        material(27);
        if(kind==='mirror'){
            oval(gold,0,1.58,0,.63,.63,.105,42);
            oval(0x080d18,0,1.58,.05,.579,.579,.091,42);
            for(const x of [-.57,.57])pole(x,1,0,.64);
        }else if(kind==='ruby'){
            tube(gold,0,1.19,0,.196,.413,.38,16);oval(0xff1426,0,1.52,0,.266,.35,.258,7);
        }else{
            for(const s of [-1,1]){
                box(white,s*.31,1.23,0,.611,.79,.095,-.85,.13*s,0);
                for(let j=0;j<8;j++)box(oak,s*.31,1.077+j*.038,.267-j*.043,.38,.012,.014,-.85,.13*s,0);
            }
        }
    }else{
        const c=kind==='isis'?0x32353e:kind==='melqart'?0xb27338:0xd9cdb5;
        material(20);box(white,0,.23,0,8.6,.6,6.6);
        for(const x of [-3.6,3.6])for(const z of [-2.46,2.46]){
            shaft(c,x,3.55,z,.478,.4,6.1);
            pole(x,.53,z,.37,white,.66);pole(x,6.31,z,.4,white,.68);
            for(const h of [.94,6.06,6.21])pole(x,h,z,.089,gold,.515);
            box(white,x,6.61,z,1.19,.176,1.21);
        }
        box(c,0,6.98,0,8.97,.59,6.81);
        material(27);box(gold,0,.55,0,.19,.05,6.6);
        box(gold,0,7.31,0,9.33,.106,7.19);
        // Keep the sight line along the floor exposed. The ridge follows
        // the bronze axis and the carved folds emerge from the plinth.
        const band=kind==='isis'?0x187687:kind==='melqart'?0x771b50:slate;
        for(const s of [-1,1]){
            box(band,0,6.989,s*3.414,8.94,.39,.066);
            for(let i=-9;i<=9;i++){
                box(gold,i*.464,6.99,s*3.479,.19,.19,.053,0,0,.785);
                box(white,i*.464,7.195,s*3.495,.216,.122,.226);
            }
            material(21);box(kind==='athena'?0xa44328:band,2.38*s,7.96,0,5.02,.224,7.51,0,0,-s*.238);
            material(27);
            box(gold,2.38*s,7.98,3.78,5.12,.156,.174,0,0,-s*.238);
        }
        material(20);
        for(let i=0;i<8;i++)box(white,0,7.377+i*.142,0,9.36-1.159*i,.155,7.27);
        material(27);tube(gold,0,8.59,0,.129,.129,7.75,12,Math.PI/2);
        material(20);pole(0,.56,0,.88,c,1.42);tube(c,0,2.57,0,.84,.59,2.35,18);
        oval(c,0,3.89,0,.95,.83,.58,18);oval(c,0,4.96,0,.56,.696,.57,24);
        for(let i=0;i<19;i++){
            const a=i*Math.PI*2/19;
            branch(c,[.827*Math.sin(a),1.457,.827*Math.cos(a)],
                [.59*Math.sin(a+.28),3.49,.59*Math.cos(a+.28)],.105,.056);
        }
        material(27);pole(0,3.346,0,.171,gold,.689);pole(0,1.449,0,.073,gold,.901);
        material(20);
        for(const s of [-1,1]){
            branch(c,[s*.76,4.02,0],[s*1.28,3.39,.82],.28,.21);
            branch(c,[s*1.28,3.39,.82],[s*1.49,4.11,1.36],.22,.16);
            oval(c,s*1.49,4.11,1.36,.21,.23,.26);
            for(const face of kind==='janus'?[-1,1]:[1]){
                oval(gold,s*.21,4.99,.53*face,.10,.043,.039);
                oval(c,0,4.88,.59*face,.085,.179,.104);
            }
        }
        material(27);pole(0,5.27,0,.132,gold,.61);
        // Insignia and silhouettes stay legible in the shade of the portico.
        for(let i=0;i<7;i++){
            const s=i-3;
            const h=8.57-.17*Math.abs(s);
            pole(.71*s,h,0,.36+.17*(3-Math.abs(s)),i%2?c:gold,.115);
            oval(gold,.71*s,h+.36+.17*(3-Math.abs(s)),0,.132,.194,.132);
        }
        if(kind==='isis'){
            for(const sign of [-1,1]){
                for(let j=0;j<12;j++){
                    const u=j/11;
                    branch(j%2?gold:0x187687,[sign*.55,4.21,.12],[sign*(1.15+1.93*u),2.69+2.25*u,.06],.113,.059);
                }
                oval(gold,.52*sign,4.65,.17,.104,.483,.107);
            }
            for(let i=0;i<4;i++)pole(0,3.98+.092*i,0,.068,i%2?0x17a394:gold,.93-i*.046);
        }
        if(kind==='athena'){
            oval(gold,0,5.34,0,.663,.38,.675);
            oval(0x754426,-1.49,3.18,1.58,1.156,1.156,.136,32);
            oval(gold,-1.49,3.18,1.65,1.081,1.081,.118,32);
            oval(0x293860,-1.49,3.18,1.72,.962,.962,.135,28);
            for(const s of [-1,1])oval(gold,-1.49+s*.32,3.39,1.84,.224,.225,.045);
            branch(gold,[-1.49,3.24,1.86],[-1.49,2.7,1.86],.22,.014);
            pole(1.47,1.2,1.35,4.51,oak);
            tube(gold,1.47,6.03,1.35,.157,.004,.71,8);
        }
        if(kind==='melqart'){
            for(let k=0;k<8;k++)branch(0x341827,[.54-k*.156,4.8,.34],[.49-k*.14,3.87,.63],.18,.06);
            tube(0x771b50,0,5.76,0,.54,.27,.87,12);
            pole(1.46,1.52,1.41,3,oak,.126);
            oval(gold,1.46,4.68,1.41,.295,.533,.31);
        }
        if(kind==='janus'){
            for(const side of [-1,1]){
                oval(c,side*.54,4.91,.37,.31,.52,.36);
                oval(gold,side*.756,4.98,.591,.11,.056,.084);
                oval(c,side*.852,4.8,.536,.119,.155,.118);
                pole(side*1.52,4.24,1.35,.51);
                oval(gold,side*1.52,4.82,1.35,.31,.31,.042);
                oval(black,side*1.52,4.82,1.403,.205,.205,.038);
            }
        }
        if(kind==='isis')oval(gold,0,5.86,0,.507,.52,.085,24);
        else if(kind==='athena')oval(red,0,5.65,0,.14,.53,.73,16);
        else if(kind==='janus')for(const s of [-1,1])oval(gold,.27*s,5.71,0,.16,.41,.13);
        else if(kind==='melqart')oval(0x9f4bd3,-1.49,4.52,1.36,.26,.38,.28);
        else{
            pole(1.49,1.42,1.36,4.2);box(gold,1.49,5.33,1.36,.86,.12,.1);
            for(const x of [1.12,1.49,1.86])tube(gold,x,5.76,1.36,.112,.004,.8);
        }
    }
}
