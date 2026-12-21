// Hard-label distillation inside Logiklabb. The only training inputs are
// bundled exercises and this synthetic, reviewed conversation set.
// The seven labels are greeting, thanks, goodbye, identity, help, wellbeing,
// and other. The strings record actual Qwen3-1.7B Q4_K_M lesson outputs,
// generated in the embedded worker at temperature zero. Incorrect labels
// are rejected, including a greeting followed by a substantive request.
import {teachArithmetic} from './RelationCloudLabLessons.js';
import {teachCompact} from './RelationCloudOmni.js';
import {fitQuestions,parseQuestion,questionAnswer} from './RelationCloudLabLanguage.js';

// Reproduction: one message per lesson in RelationCloudQwenWorker with
// this prefix and no history. Only one-digit responses enter the audit.
export function dialogueProbes(){
    const prefix='Classify this Swedish chat message. 1 = greeting. 2 = thanks. 3 = goodbye. 4 = asks your identity. 5 = asks your capabilities or requests help without a topic. 6 = asks how you feel. 7 = anything else, including a specific request, even with a greeting. One digit only. Message: ';
    return lessons.flatMap(([samples,received],i)=>samples.map((text,j)=>({
        prompt:prefix+text,expected:String(i+1),received:received[j],column:j
    }))).sort((a,b)=>a.column-b.column);
}
const lessons=[
    [["Hej","Hejsan","Tjena","God morgon","Hello","Hej GG","Hallå","Hej på dig","God kväll","Halloj","Tja","Tjenare"],'111113111113'],
    [["Tack","Tack så mycket","Tack för hjälpen","Tusen tack","Stort tack","Tack GG"],'222222'],
    [["Hej då","Vi ses","Ha det bra","Adjö","God natt","Hejdå"],'312133'],
    [["Vad heter du","Vem är du","Vad kallas du","Vad är du för något","Vem är du GG"],'44443'],
    [["Vad kan du","Vad kan jag fråga","Vad kan du hjälpa mig med","Hjälp","Ge mig exempel","Vad gör du"],'555355'],
    [["Hur mår du","Hur är det","Hur är läget","Läget","Hur har du det"],'66631'],
    [["Vad är 3 plus 8","Skriv en dikt","Vad är klockan","Tack men nej","Vad är ett hus","Hej kan du skriva kod","Vad gör solen","Hur mår katten","Vad heter du på franska","Hej vad är en atom"],'7712431641']
];
const vocabulary=['','Hej!','Varsågod!','Vi ses!','Jag är GG i Logiklabb.',
    'Jag kan bland annat räkna, omvandla enheter och slå upp platser och grundämnen. Prova ”Var ligger Göteborg?” eller ”12 kg i g”.',
    'Jag är igång och redo att hjälpa dig.'];
const direction=['norr','öst','söder','väst'];
const normalize=s=>s.toLowerCase().normalize('NFC').trim().replace(/\s+/g,' ').replace(/[?!.]+$/,'').trim();
function tokens(s){
    const words=s.split(' ');
    return words.concat(words.slice(1).map((w,j)=>words[j]+' '+w));
}
function dialogueExamples(){
    const examples=[];
    lessons.forEach(([texts,labels],i)=>texts.forEach((text,j)=>{
        if(Number(labels[j])===i+1)examples.push([normalize(text),i]);
    }));
    const verified=examples.length;
    // Additional authored TRAIN phrases teach out-of-scope examples and
    // disambiguate 'hej då' from 'hej'. They are not credited to Qwen.
    for(const [text,label] of [['hej hej',0],['tjena gg',0],['tjenare',0],['vi ses',2],['ha det bra',2],['adjö',2],
        ['vem är du gg',3],['hjälp',4],['vad gör du',4],['hur är det',5],['hur har du det',5],['hej då gg',2],['hej då',2],['vad kan gg göra',4],
        ['vad kan du göra',4],['hur är det med dig',5],['vad är det',6],['vad gör jag',6],['vad är gg',3],
        ['vem är jag',6],['du',6],['vad',6],['hur',6],['är',6],['det',6],['gg',6],['kan du',6]])examples.push([text,label]);
    return {examples,verified};
}
function dialogue(){
    const {examples,verified}=dialogueExamples(),index=new Map();
    const rows=examples.map(([text,label])=>[tokens(text).map(word=>{
        if(!index.has(word))index.set(word,index.size);
        return index.get(word);
    }),label]);
    // Multinomial logistic regression with sparse word features. Quantize
    // the fitted coefficients. Inference retains neither prompts nor rows.
    const weights=new Float32Array(index.size*7);
    for(let epoch=0;epoch<96;epoch++)for(const [row,label] of rows){
        const scores=Array.from({length:7},(_,k)=>Math.exp(row.reduce((s,j)=>s+weights[7*j+k],0)));
        const sum=scores.reduce((a,b)=>a+b,0);
        for(const j of row)for(let k=0;k<7;k++)
            weights[7*j+k]+=.32*(Number(k===label)-scores[k]/sum)/row.length;
    }
    const scale=126/Math.max(...weights.map(Math.abs));
    // A word seen exclusively in substantive requests should defer to
    // the teacher even when the greeting alone scores very highly.
    const chatWords=new Set(examples.flatMap(([s,i])=>i===6?[]:s.split(' ')));
    const otherOnly=[...index.keys()].filter(w=>!w.includes(' ')&&!chatWords.has(w));
    return {responses:[...vocabulary],otherOnly,words:[...index.keys()],weights:Array.from(weights,n=>Math.round(scale*n)),verified};
}

// Separate the contribution of single words and adjacent word pairs.
// The stored coefficients are gains in units of 1/256, initially identity.
function featuresOf(s,model){
    const row=tokens(s);
    if(row.length>13)return null;
    const x=new Int16Array(14);
    for(const word of row){
        const j=model.words.indexOf(word),pair=word.includes(' ');
        if(j<0){if(pair)continue;return null;}
        for(let k=0;k<7;k++)x[k+(pair?7:0)]+=model.weights[7*j+k];
    }
    return x;
}
function logits(x,rule){
    const out=new Float64Array(7);
    for(let k=0;k<7;k++)out[k]=rule?(x[k]*rule[3+k]+x[k+7]*rule[10+k])/256:x[k]+x[k+7];
    return out;
}
function intent(scores){
    const best=Math.max(...scores),i=scores.indexOf(best);
    return best<32||scores.some((n,k)=>k!==i&&best-n<22)?6:i;
}
function talk(s,model,rule){
    if(!/^[a-zåäö ]{2,52}$/.test(s))return null;
    if(s.split(' ').some(word=>model.otherOnly.includes(word)))return null;
    const x=featuresOf(s,model);
    if(!x)return null;
    const i=intent(logits(x,rule));
    return i===6?null:model.responses[i+1];
}

// Each generation starts from the last qualifying student AND its step
// size. Only TRAIN supplies gradients and ranks the neighbouring steps.
// The fixed development set is a promotion gate, not an independent test.
const practice=[
    ['hej hej gg',0],['hallå gg',0],['hejsan gg',0],['tack tack',1],['tack för hjälpen gg',1],
    ['vi ses gg',2],['god natt gg',2],['vad heter gg',3],['vad kan du gg',4],
    ['hur mår gg',5],['hej vad är det',6],['hej skriv en dikt',6],['vad är en dikt',6],
    ['vad är det för något',6],['vad gör gg med det',6],['vad gör du med det',6],['hur gör jag',6]
];
const controls=[
    ['god morgon gg',0],['hej på dig gg',0],['tja gg',0],['halloj gg',0],
    ['tack så mycket gg',1],['tusen tack gg',1],['stort tack gg',1],
    ['hejdå gg',2],['ha det bra gg',2],['adjö gg',2],
    ['vad heter du gg',3],['gg vem är du',3],['vad kallas du gg',3],
    ['gg vad kan du',4],['ge mig exempel gg',4],['hjälp gg',4],
    ['hur mår du gg',5],['hur är läget gg',5],['gg hur är det',5],
    ['hej vad gör jag',6],['vad gör det',6],['vad kan det',6],['hur mår jag',6],
    ['hej vad är jag',6],['vad är jag',6],['hej vad är en dikt',6]
];
const steps=[.0625,.125,.25,.5,1,2,4,8];
function score(rows,rule,gradient=null){
    let loss=0;
    const hits=[];
    for(const [x,label,defer] of rows){
        const z=logits(x,rule),peak=Math.max(...z);
        hits.push((defer?6:intent(z))===label);
        const delta=(peak-z[label])/32;
        let sum=0;
        for(let k=0;k<7;k++)sum+=z[k]=Math.exp((z[k]-peak)/32);
        loss+=Math.log(sum)+delta;
        if(gradient)for(let k=0;k<14;k++)
            gradient[k]+=x[k]/32*(z[k%7]/sum-Number(k%7===label))/rows.length;
    }
    return {loss:loss/rows.length,hits,correct:hits.filter(Boolean).length};
}
export function improveDialogue(model,prior,round){
    const base=prior??[1,0,1,...Array(14).fill(256)];
    const prepare=rows=>rows.map(([s,label])=>[featuresOf(s,model),label,s.split(' ').some(w=>model.otherOnly.includes(w))]);
    const training=prepare([...dialogueExamples().examples,...practice]),check=prepare(controls);
    const grad=new Float64Array(14);
    // Interleave full, phrase-only and coordinate updates. A blocked
    // class must not prevent improvements in unrelated classes.
    const a=score(training,base,grad),b=score(check,base);
    let next=null,best=a.loss,after=b;
    for(const i of [base[2],base[2]-1,base[2]+1]){
        if(!steps[i])continue;
        const proposal=[1,Math.min(0xffffffff,base[1]+1),i,...grad.map((g,k)=>{
            const phase=round%9;
            const change=(phase===0||phase===1&&k>=7||phase===2+k%7)?256*steps[i]*g:0;
            return Math.max(128,Math.min(512,Math.round(base[3+k]-change)));
        })];
        const train=score(training,proposal);
        if(train.loss>=best-1e-8||a.hits.some((ok,j)=>ok&&!train.hits[j]))continue;
        best=train.loss;next=proposal;
    }
    if(next){
        const test=score(check,next);
        if(test.loss<b.loss-1e-8&&!b.hits.some((ok,j)=>ok&&!test.hits[j]))after=test;
        else next=null;
    }
    return {next,before:b.loss,previousCorrect:b.correct,loss:after.loss,correct:after.correct,total:check.length,step:steps[(next??base)[2]]};
}

// Fit a one-feature predictor per structured task. Task names carry no
// operator mapping. A fit must be unique and match every teacher label.
const features=[(x,y)=>x+y,(x,y)=>x-y,(x,y)=>x*y,(x,y)=>x/y,(x,y)=>x%y,
    (x,y)=>y,(x,y)=>x,(x,y)=>Number(x<y),(x,y)=>Number(x>y),(x,y)=>Number(x===y),
    x=>x%2,x=>1-x%2,...[0,1,2,3].map(d=>x=>(x+d)%4)];
export function trainStudent(){
    const language=dialogue(),science={},state={},geometry={},logic={},arithmetic={};
    const domains={language,science,state,geometry,logic,arithmetic};
    const counts={qwen3:language.verified,qwen4:0,chatgpt:0};
    const fits=new Map(),nounRules=new Map();
    function observe(group,task,x,y,target,source){
        const key=group+':'+task;
        let fit=fits.get(key);
        if(!fit){
            const columns=group==='logic'?[7,8,9,10,11]:
                group==='geometry'&&task!=='area'?[12,13,14,15]:[0,1,2,3,4,5,6];
            fit={group,task,n:0,columns};
            fits.set(key,fit);
        }
        fit.columns=fit.columns.filter(j=>features[j](x,y)===target);
        fit.n++;
        if(source)counts[source]++;
    }
    const [deepseek,qwen235,shared]=teachArithmetic(({input,target})=>{
        const [,a,op,b]=/^@x:(\d+)([+\-*/])(\d+)=$/.exec(input);
        observe('arithmetic',op,+a,+b,+target);
    });
    Object.assign(counts,{deepseek,qwen235,shared});
    teachCompact((source,input,target)=>{
        let m;
        if((m=/^(?:räkna )?(\d+)([+\-*/%])(\d+)$/.exec(input))){
            observe('arithmetic',m[2],+m[1],+m[3],+target,source);
        }else if((m=/^är (\d+)([<>=])(\d+)\?$/.exec(input))){
            observe('logic',m[2],+m[1],+m[3],Number(target==='ja'),source);
        }else if((m=/^är (\d+) (jämnt|udda)\?$/.exec(input))){
            observe('logic',m[2],+m[1],0,Number(target==='ja'),source);
        }else if((m=/^x=(\d+);x([+*-]?)=(\d+);x$/.exec(input))){
            observe('state',m[2]||'set',+m[1],+m[3],+target,source);
        }else if((m=/^(\d+) (m i cm|kg i g|min i s)$/.exec(input))){
            const factor=+target/+m[1];
            if(science[m[2]]!==undefined&&science[m[2]]!==factor)throw Error('STUDENT_UNIT_CONFLICT');
            science[m[2]]=factor;counts[source]++;
        }else if((m=/^(\d+) kg \* (\d+) m\/s²$/.exec(input))){
            observe('science','force',+m[1],+m[2],parseInt(target,10),source);
        }else if((m=/^area (\d+)x(\d+)$/.exec(input))){
            observe('geometry','area',+m[1],+m[2],+target,source);
        }else if((m=/^([ns]) turn (right|left)$/.exec(input))){
            observe('geometry',m[2]==='right'?'höger':'vänster','nesw'.indexOf(m[1]),0,'nesw'.indexOf(target),source);
        }else if((m=/^(\w+|söder|öst|väst) åt (höger|vänster)$/.exec(input))){
            observe('geometry',m[2],direction.indexOf(m[1]),0,direction.indexOf(target),source);
        }else if(input.startsWith('motsatt ')){
            observe('geometry','motsatt',direction.indexOf(input.slice(8)),0,direction.indexOf(target),source);
        }else if(input.startsWith('plural:')){
            const word=input.slice(7);
            let n=word.length;
            while(n&&!target.startsWith(word.slice(0,n)))n--;
            const edit=[word.length-n,target.slice(n)];
            nounRules.set(word,edit);counts[source]++;
        }
    });
    for(const {group,task,n,columns} of fits.values()){
        if(n>=2&&columns.length===1)domains[group][task]=columns[0];
    }
    // A unit is inferred from a ratio. Multiple identical ratios above
    // must agree. Noun edits are limited to the vocabulary seen in TRAIN.
    geometry.compass=[...direction];
    language.nouns=Object.fromEntries(nounRules);
    language.phrases=Array.from(fitQuestions());
    return {domains,counts};
}

export function studentAnswer(text,read,rule){
    if(!text||text.length>160)return null;
    const s=normalize(text).replace(/, gg$/,' gg');
    const result=(group,answer)=>({group,answer:String(answer)});
    const short=talk(s,read('language'),rule);
    if(short)return result('language',short);
    const q=s.replace(/^(?:vad (?:är|blir)|beräkna|räkna ut|räkna|är) /,'').replace(/ ?=$/,'');
    function infer(group,key,x,y){
        const record=read(group);
        return Object.hasOwn(record,key)?features[record[key]](x,y):null;
    }
    function calc(x,op,y){
        if((op==='/'||op==='%')&&!y)return null;
        const value=infer('arithmetic',op,x,y);
        return Number.isFinite(value)?value:null;
    }
    let m;
    if((m=/^(\d{1,7}) *([+\-*/%×÷]) *(\d{1,7})$/.exec(q))){
        const value=calc(+m[1],({'×':'*','÷':'/'})[m[2]]??m[2],+m[3]);
        return value===null?null:result('arithmetic',value);
    }
    if((m=/^(\d{1,7}) *(<|>|=|innan|före|efter|mindre än|större än|lika med) *(\d{1,7})$/.exec(q.replace(/^kommer /,'')))){
        const task=({innan:'<',före:'<',efter:'>','mindre än':'<','större än':'>','lika med':'='})[m[2]]??m[2];
        const value=infer('logic',task,+m[1],+m[3]);
        return value===null?null:result('logic',value?'Ja':'Nej');
    }
    if((m=/^(\d{1,7}) (jämnt|udda)$/.exec(q))){
        const value=infer('logic',m[2],+m[1],0);
        return value===null?null:result('logic',value?'Ja':'Nej');
    }
    if((m=/^(?:vad är )?(?:plural(?: av|:| för) ?|(?:skriv )?(?:ordet )?)([a-zåäö]+)(?: i plural)?$/.exec(s))&&
        (s.includes(' i plural')||/^(?:vad är )?plural[: ]/.test(s))){
        const word=m[1],nouns=read('language').nouns;
        if(!Object.hasOwn(nouns,word))return null;
        const [cut,suffix]=nouns[word];
        return result('language',word.slice(0,word.length-cut)+suffix);
    }
    if((m=/^(?:area(?:n)?(?: av)? )(\d{1,6}) *[x×*] *(\d{1,6})$/.exec(q))){
        const value=infer('geometry','area',+m[1],+m[2]);
        return value===null?null:result('geometry',value);
    }
    if((m=/^(?:(?:motsatt|motsatsen till) (norr|öst|söder|väst)|(norr|öst|söder|väst) åt (höger|vänster))$/.exec(q))){
        const compass=read('geometry').compass;
        const value=infer('geometry',m[3]??'motsatt',compass.indexOf(m[1]??m[2]),0);
        return compass[value]?result('geometry',compass[value]):null;
    }
    if((m=/^(\d{1,7}) (m i cm|kg i g|min i s)$/.exec(q))){
        const scale=read('science')[m[2]];
        return scale?result('science',+m[1]*scale+' '+m[2].split(' ')[2]):null;
    }
    if((m=/^(\d{1,6}) kg *[×*] *(\d{1,6}) m\/s(?:²|\^2)$/.exec(q))){
        const value=infer('science','force',+m[1],+m[2]);
        return value===null?null:result('science',value+' N');
    }
    if((m=/^x *= *(\d{1,6}) *; *x *([+*-]?)= *(\d{1,6}) *; *x$/.exec(q))){
        const value=infer('state',m[2]||'set',+m[1],+m[3]);
        return value===null?null:result('state',value);
    }
    const parsed=parseQuestion(s);
    if(parsed&&!parsed.kind)return questionAnswer(Uint8Array.from(read('language').phrases),parsed,{
        answer(input){
            const parts=/^@x:(\d+)([+\-*])(\d+)=$/.exec(input);
            return parts?calc(+parts[1],parts[2],+parts[3]):null;
        }
    });
    return null;
}
