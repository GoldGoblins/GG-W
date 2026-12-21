// Small supervised context predictor for GG's existing @x: exercises.
// No numbers, answers, held-out rows or chat history enter the fit. Targets
// are fixed orthogonal embeddings of task types. This is not a text generator.
const tasks=[
    ['arithmetic','+', ['summan av','summa','addera','lägg ihop','plus','+']],
    ['arithmetic','-', ['skillnaden mellan','differensen mellan','minus','-']],
    ['arithmetic','*', ['produkten av','multiplicera','gånger','*']],
    ['language',' innan ', ['före','innan','mindre än']],
    ['language',' efter ', ['efter','större än']],
    ['logic','t&', ['bitvis och','bitvis and','&']],
    ['logic','t|', ['bitvis eller','bitvis or','|']],
    ['logic','t^', ['bitvis xor','bitvis exklusivt eller']],
    ['state','h', ['vatten','vattnets fas','vattenfas']],
    ['science','n', ['neutroner','antalet neutroner']],
    ['geometry','s', ['omloppstid','omloppstiden','omloppstid i minuter']]
];
const width=16, terms=new Map();
const tokens=phrase=>phrase.split(' ').map(word=>{
    if(!terms.has(word))terms.set(word,terms.size);
    return terms.get(word);
});
const training=tasks.map(([, ,phrases])=>phrases.map(tokens));
const embeddings=tasks.map((_,i)=>Array.from({length:width},(_,j)=>{
    let parity=1;
    for(let bits=(i+1)&j;bits;bits&=bits-1)parity=-parity;
    return parity;
}));
export const questionBytes=terms.size*width;
export function fitQuestions(){
    const weights=new Float32Array(questionBytes);
    for(let epoch=0;epoch<24;epoch++)training.forEach((rows,type)=>{
        for(const row of rows)for(let j=0;j<width;j++){
            const sum=row.reduce((acc,k)=>acc+weights[k*width+j],0);
            const delta=.35*(embeddings[type][j]-sum)/row.length;
            for(const k of row)weights[k*width+j]+=delta;
        }
    });
    const scale=126/Math.max(1,...weights.map(Math.abs));
    return new Uint8Array(Int8Array.from(weights,w=>Math.round(scale*w)).buffer);
}
function predict(weights,phrase){
    const row=phrase.split(' ').map(w=>terms.get(w));
    if(row.some(k=>k===undefined))return null;
    const context=Array.from({length:width},(_,j)=>row.reduce((a,k)=>a+weights[k*width+j],0));
    const norm=Math.hypot(...context)*Math.sqrt(width);
    if(!norm)return null;
    const scores=embeddings.map(t=>t.reduce((a,v,j)=>a+context[j]*v,0)/norm);
    const best=Math.max(...scores);
    if(best<.9||scores.filter(s=>s>best-.25).length!==1)return null;
    return tasks[scores.indexOf(best)];
}

// Parse only short, complete questions with known operand order and units.
// Unsupported grammar goes directly to the ordinary local chat.
export function parseQuestion(text){
    if(typeof text!=='string'||text.length>140)return null;
    const s=text.toLowerCase().trim().replace(/\s+/g,' ').replace(/[?=.]$/,'').trim()
        .replace(/^(?:vad (?:är|blir)|beräkna|räkna ut|är|kommer|hur många|vilken är) /,'');
    let m,phrase,values,kind;
    if((m=/^(\d{1,5}) *(plus|minus|gånger|innan|före|efter|större än|mindre än|bitvis och|bitvis eller|bitvis xor|[+*&|\-]) *(\d{1,5})$/.exec(s))){
        phrase=m[2];values=[+m[1],+m[3]];
    }else if((m=/^([a-zåäö]{2,16}(?: [a-zåäö]{2,16}){0,2}) (\d{1,5})(?: och | med | )(\d{1,5})$/.exec(s))){
        phrase=m[1];values=[+m[2],+m[3]];
        if(phrase.split(' ').some(word=>!terms.has(word)))return null;
    }else if((m=/^(vatten|vattnets fas|vattenfas)(?: vid)? (\d{3})(?: k)? (\d{1,3})(?: kpa)? (\d{1,2})(?: g\/kg)?$/.exec(s))){
        phrase=m[1];values=m.slice(2).map(Number);kind='h';
        if(values[0]<150||values[0]>470||values[1]<1||values[1]>200||values[2]>40)return null;
    }else if((m=/^(neutroner|antalet neutroner)(?: med)? atomnummer (\d{1,3}) och masstal (\d{1,3})$/.exec(s))){
        phrase=m[1];values=[+m[2],+m[3]];kind='n';
        if(values[0]<1||values[0]>118||values[1]<values[0]||values[1]>300)return null;
    }else if((m=/^(omloppstid|omloppstiden|omloppstid i minuter)(?: vid)? (\d{1,2}(?:[.,]\d{1,2})?) varv per dygn$/.exec(s))){
        phrase=m[1];values=[Math.round(100*Number(m[2].replace(',','.')))];kind='s';
        if(values[0]<1||values[0]>1800)return null;
    }else return null;
    return {phrase,values,kind};
}
export function questionAnswer(bytes,question,expert){
    const {phrase,values,kind}=question;
    const task=predict(new Int8Array(bytes.buffer,bytes.byteOffset,questionBytes),phrase);
    if(!task)return null;
    const [group,code]=task,[a,b]=values;
    if(kind?code!==kind:['h','n','s'].includes(code))return null;
    if((group==='language'||group==='logic')&&Math.max(a,b)>1023)return null;
    const key=kind?code+values.join(','):group==='logic'?'t'+a+code[1]+b:a+code+b;
    const value=expert.answer('@x:'+key+'=');
    if(value==null)return null;
    const answer=({j:'Ja',n:'Nej',i:'Is',v:'Vattenånga',l:'Flytande vatten'})[value]??String(value);
    return {group,answer:answer+(kind==='s'?' min':'')};
}
