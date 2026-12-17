import {BOS,forwardSelectedAsync} from './RelationCloudCausalLanguage.js';
// The adventure owns the facts. Logiklabb's byte decoder can suggest a
// partner among unfinished jobs, never change allegiance or grant rewards.
const factions=[
 ['Kronans lotsar','Fraktion','Morgan','Ordning i farleden','Kaparbrevet',1,
    ['morgan','england','För Morgans förseglade rulla till Rosen.','Lämna rullan till kronan','Varna öborna','Morgan stryker de räddades namn.'],
    ['england','maryread','Följ Rosens lots och kontrollera Marys kort.','Märk ut sundet','Dölj flyktvägen','Mary ritar en säker omväg.']],
 ['De fattiga riddarna','Brödraskap','Anne','Skydd åt de skeppsbrutna','Svarta seglet',0,
    ['bonny','pirater','Lär dig Annes signal. Anropa Nattskär och led ut flyktingarna.','Göm de räddade','Visa passagerarlistan','Anne går i god för varje resenär.'],
    ['svartskägg','tempelriddare','Hjälp Svartskägg att föra nödlampan till Stenhuggaren.','Släck fyrarna','Märk ut vaktposten','Inez signalerar med täckt lykta.']],
 ['Stenhuggarnas gille','Gille','Gjutaren','Bevara hantverket','Klockstenen',4,
    ['kyrkan','flamel','Bär gjutarens prov från katedralen till Flamels degel.','Försegla receptet','Låt Dee trycka det','Pernelle delar ett säkert recept.'],
    ['tempelriddare','janus','Följ murarmärket från havet till Janus andra ansikte.','Återställ inskriften','Ta loss en avgjutning','Gjutaren formar en kopia i vax.']],
 ['Tidvattnets arkiv','Förbund','Purpurlotsen','Förvalta Atlantis farleder','Sjöminnet',0,
    ['melqart','atlantisflottan','För Melqarts amfora till Månbryggan.','Sänk sjökortet','Överlämna det till kronan','Lotsen ritar en led utan djupmått.'],
    ['isis','tidvatten','Följ Isis bronslinje och återför minnet av Sais.','Skydda namnen','Öppna arkivet','Isis läser upp en enda anonym berättelse.']],
 ['Spegelkollegiet','Sällskap','Kelley','Öppna böcker för alla','Dees chiffer',2,
    ['dee','folion','Läs drottningens sigill med Kelley. Sök sedan verkstaden.','Tryck hela bladet','Lås in originalet','Kelley skriver en kommentar för lärlingar.'],
    ['folion','grottan','Följ Flamels röda tråd till passets stjärnristning.','Kopiera ristningen','Täck över tecknen','En lärling ritar bara stjärnorna.']],
 ['Runda bordet','Orden','Lancelot','Hålla löften även i krig','Den tomma stolen',4,
    ['rundabordet','excalibur','Bär Lancelots bägare till sjöns dam.','Återlämna bägaren','Ge den till Dee','Lancelot återlämnar bägaren och sparar spegelbilden.'],
    ['morgana','stenen','Hämta timglaset vid tornet och befria Merlins röst vid stenen.','Bryt förtrollningen','Studera glaset först','Merlin läser formeln baklänges.']]
];
const relation=n=>n<=-2?'Fientlig':n<0?'Misstänksam':n===0?'Neutral':n<3?'Vänligt sinnad':'Förtrogen';
const level=n=>Math.min(6,Math.max(-6,n));
// Run only on a panel request. Use the same short prefix as the retained
// replay row and read the last distribution only. No inference in draw().
export async function propose(offer,{config,weights},shouldCancel=()=>false){
    const prompt=Uint16Array.from([BOS,...new TextEncoder().encode(offer.input)]);
    if(prompt.length>config.context||shouldCancel())return null;
    const pass=await forwardSelectedAsync(config,weights,prompt,{
        targetStart:prompt.length-1,targetCount:1,budgetMs:125,shouldCancel});
    return pass.status==='PASS'?pass.logits:null;
}
export function recommend(scores,eligible){
    let best=-Infinity,chosen=-1;
    for(const i of eligible){
        const score=scores[48+i];
        if(Number.isFinite(score)&&score>best){best=score;chosen=i;}
    }
    return chosen;
}
export function guilds(){
    const rows=factions.map(([name,type,partner,goal,badge,rival,...jobs],id)=>
        ({id,name,type,partner,goal,badge,rival,jobs,member:false,score:0,done:0}));
    const turns=[],samples=[];
    let active=null,last=6,decision=3,revision=0,suggestion=-1;
    const target=()=>active&&active.step<2?rows[active.id].jobs[rows[active.id].done][active.step]:'';
    const prompt=()=>'lag '+last+decision+Math.min(6,rows.filter(r=>r.member).length)+
        (last===6?0:Math.sign(rows[last].score)+1)+'=';
    function action(code,id){
        const row=rows[id];
        if(!Number.isInteger(id)||!row)return false;
        if(code==='join'&&!row.member)row.member=true;
        else if(code==='leave'&&row.member)row.member=false;
        else if(code==='take'&&!active&&row.done<row.jobs.length){
            active={id,step:0,prefix:prompt()};
        }else if(code==='cancel'&&active?.id===id)active=null;
        else if(active?.id===id&&active.step===2&&['back','rival','share'].includes(code)){
            const choice=['back','rival','share'].indexOf(code);
            if(choice===2&&!row.member)return false;
            const rival=rows[row.rival],job=row.jobs[row.done];
            const a=[2,-1,1][choice],b=[-1,2,1][choice];
            row.score=level(row.score+a);rival.score=level(rival.score+b);
            turns.push(row.name+' · '+job[3+choice]+' · '+row.name+' '+(a>0?'+':'')+a+' · '+rival.name+' '+(b>0?'+':'')+b);
            samples.push(active.prefix+id);
            last=id;decision=choice;row.done++;active=null;
        }else return false;
        revision++;suggestion=-1;
        return true;
    }
    function visit(key){
        if(!key)return '';
        if(active&&target()===key){
            const r=rows[active.id];active.step++;revision++;
            return '\n'+r.partner+' · '+(active.step===1?'Nästa möte vid @'+target()+'.':'Vi är framme. Välj vårt svar i H.');
        }
        const r=rows.find(o=>o.jobs.some(j=>j[0]===key));
        if(!r)return '';
        const greeting=r.score<0?'Vi minns vem du valde. Vad vill du nu?':
            r.score>=3?'Du har vårt förtroende.':r.score>0?'Tack för hjälpen.':r.member?'Välkommen tillbaka.':'Vi tar emot obundna också.';
        return '\n'+r.name+' · '+greeting;
    }
    return {
        action,visit,target,
        offer(){
            if(active)return null;
            const eligible=rows.filter(r=>r.done<r.jobs.length).map(r=>r.id);
            return eligible.length?{revision,eligible,input:'@r:'+prompt()}:null;
        },
        advise(offer,logits){
            if(!offer||active||offer.revision!==revision)return false;
            suggestion=recommend(logits,offer.eligible);
            return suggestion!==-1;
        },
        lesson:()=>samples.shift(),
        items:()=>rows.filter(r=>r.member).map(r=>r.badge),
        journal:()=>[...turns,...(active?[rows[active.id].name+' · '+(target()?'E vid @'+target():'Välj svar i H')]:[])],
        info:()=>({suggestion,last:turns.at(-1)??'',active:active?.id??-1,step:active?.step??-1,target:target(),
            list:rows.map(r=>({name:r.name,partner:r.partner,type:r.type,goal:r.goal,member:r.member,
                rival:rows[r.rival].name,score:r.score,relation:relation(r.score),done:r.done,job:r.jobs[r.done]??null}))})
    };
}
