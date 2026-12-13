/* Bounded categorical exercises for the existing geometric CPU learner.
 * JSON rows describe supervised input/answer pairs, not executable rules.
 * Preset oracles build material only; inference uses learned parameters. */
import {DATASET_SCHEMA} from './RelationCloudLanguage.js';

const UNK='�',CONTEXT=4,MAX_ROWS=2048;
// Dedicated private-use symbol at vocab[1] tags categorical row encoding.
// No metadata/schema change, and ordinary text math symbols stay text.
const markers={relations:'\ue100',logic:'\ue101',mixed:'\ue102'};
const names={relations:'Geometriska relationer',logic:'Logik',mixed:'Blandade uppgifter'};
const descriptions={
    relations:'C jämför a och b. P jämför deras fas i en ring med åtta lägen, räknat från c. Svar: L mindre, E lika, G större.',
    logic:'Tre bitar a, b, c. X = XOR, A = AND, O = OR, M = majoritet, N = NAND, R = NOR. Svar: 0 eller 1.',
    mixed:'C/P = ordning/fas. X/A/O/M/N/R = logik. + = addition, - = absolut skillnad för heltal 0–3. F = kraften m·a i N för massa i kg och acceleration i m/s², heltal 0–2 i en begränsad klassisk skalärmodell. Egna kodade JSON-rader kan beskriva andra kategoriska ämnen.'
};
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const symbol=x=>typeof x==='string'&&Array.from(x).length===1&&!Object.values(markers).includes(x)
    &&x!==UNK&&!(x.codePointAt(0)>=0xd800&&x.codePointAt(0)<=0xdfff);
const compare=(a,b)=>a<b?'L':a>b?'G':'E';
const line=row=>JSON.stringify(row);
const row=(op,a,b,c,target)=>({input:[op,String(a),String(b),String(c)],target:String(target)});
function mode(value){need(Object.hasOwn(markers,value),'LEARNING_CURRICULUM_INVALID');return value;}
function presetRows(kind){
    const rows=[];
    if(kind!=='logic'){
        for(let a=0;a<8;a++)for(let b=0;b<8;b++){
            rows.push(row('C',a,b,'_',compare(a,b)));
            for(let c=0;c<8;c++)if(kind!=='mixed'||c===(a+2*b)%8)
                rows.push(row('P',a,b,c,compare((a-c+8)%8,(b-c+8)%8)));
        }
    }
    if(kind!=='relations')for(let a=0;a<2;a++)for(let b=0;b<2;b++)for(let c=0;c<2;c++){
        const total=a+b+c;
        for(const [op,target] of [['X',total%2],['A',Number(total===3)],['O',Number(total>0)],
            ['M',Number(total>=2)],['N',Number(total!==3)],['R',Number(total===0)]])rows.push(row(op,a,b,c,target));
    }
    if(kind==='mixed')for(let a=0;a<4;a++)for(let b=0;b<4;b++){
        rows.push(row('+',a,b,'_',a+b),row('-',a,b,'_',Math.abs(a-b)));
    }
    if(kind==='mixed')for(let mass=0;mass<3;mass++)for(let acceleration=0;acceleration<3;acceleration++)
        rows.push(row('F',mass,acceleration,'_',mass*acceleration));
    return rows;
}
function partition(rows){
    // Fixed shuffle, independent of targets. Inputs belong to exactly one
    // split; held-out examples are never duplicated training rows.
    const ordered=rows.map((entry,i)=>({entry,key:Math.imul(i+1,2654435761)>>>0})).sort((a,b)=>a.key-b.key);
    const splits={train:[],validation:[],test:[]};
    ordered.forEach(({entry},i)=>splits[i%5===3?'validation':i%5===4?'test':'train'].push(line(entry)));
    return Object.fromEntries(Object.entries(splits).map(([key,entries])=>[key,entries.join('\n')]));
}
export function curriculum(kind){
    mode(kind);const splits=partition(presetRows(kind));
    const ds=prepareDataset(splits,{mode:kind});
    return {mode:kind,name:names[kind],description:descriptions[kind],context:CONTEXT,vocab:ds.vocab,...splits};
}
export function curriculumInfo(kind){mode(kind);return {mode:kind,name:names[kind],description:descriptions[kind],context:CONTEXT};}
export function modeForModel(model){
    if(!Array.isArray(model?.vocab)||model.context!==CONTEXT)return 'text';
    const found=Object.keys(markers).filter(key=>model.vocab[1]===markers[key]
        &&Object.values(markers).every(marker=>marker===markers[key]||!model.vocab.includes(marker)));
    return found.length===1?found[0]:'text';
}
export function encodeInput(value,model){
    need(modeForModel(model)!=='text','LEARNING_MODEL_MODE_INVALID');
    need(model.vocab.length>=3&&model.vocab.length<=64,'LEARNING_VOCAB_INVALID');
    if(typeof value==='string'){
        need(value.length<=4096,'LEARNING_INPUT_SIZE_INVALID');
        try{value=JSON.parse(value);}catch{need(false,'LEARNING_INPUT_JSON_INVALID');}
    }
    if(value&&typeof value==='object'&&!Array.isArray(value)){
        need(Object.keys(value).join('|')==='input','LEARNING_INPUT_FIELDS_INVALID');value=value.input;
    }
    need(Array.isArray(value)&&value.length===CONTEXT&&value.every(symbol),'LEARNING_INPUT_INVALID');
    const indices=new Map(model.vocab.map((token,i)=>[token,i]));
    return Uint16Array.from(value,token=>{need(indices.has(token),'LEARNING_UNKNOWN_SYMBOL');return indices.get(token);});
}
export function prepareDataset(source,{mode:kind,context=CONTEXT,vocab:provided=null,maxExamples=MAX_ROWS}={}){
    mode(kind);need(context===CONTEXT,'LEARNING_CONTEXT_INVALID');
    need(Number.isInteger(maxExamples)&&maxExamples>=8&&maxExamples<=MAX_ROWS,'LEARNING_ROW_BUDGET_INVALID');
    const parsed={},seen=new Set();
    for(const key of ['train','validation','test']){
        const text=source?.[key]??(key==='test'?'':undefined);
        need(typeof text==='string'&&text.length<=(key==='train'?32768:16384),'LEARNING_TEXT_INVALID');
        if(key==='test'&&!text.trim()){parsed[key]=null;continue;}
        const lines=text.split(/\r?\n/).filter(s=>s.trim());
        need(lines.length>=8&&lines.length<=maxExamples,'LEARNING_ROW_COUNT_INVALID');
        parsed[key]=lines.map(raw=>{
            let value;try{value=JSON.parse(raw);}catch{need(false,'LEARNING_ROW_JSON_INVALID');}
            need(value&&typeof value==='object'&&!Array.isArray(value)
                &&Object.keys(value).sort().join('|')==='input|target','LEARNING_ROW_FIELDS_INVALID');
            need(Array.isArray(value.input)&&value.input.length===CONTEXT&&value.input.every(symbol)&&symbol(value.target),'LEARNING_ROW_SYMBOL_INVALID');
            const id=JSON.stringify(value.input);need(!seen.has(id),'LEARNING_SPLIT_LEAK');seen.add(id);return value;
        });
    }
    need(provided===null||Array.isArray(provided),'LEARNING_VOCAB_INVALID');
    const vocab=provided?[...provided]:[UNK,markers[kind],...[...new Set(parsed.train.flatMap(r=>[...r.input,r.target]))].sort()];
    need(vocab.length>=3&&vocab.length<=64&&vocab[0]===UNK&&vocab[1]===markers[kind]
        &&vocab.slice(2).every(symbol)&&new Set(vocab).size===vocab.length,'LEARNING_VOCAB_INVALID');
    const indices=new Map(vocab.map((token,i)=>[token,i]));
    const encode=rows=>{
        if(!rows)return null;
        const contexts=new Uint16Array(rows.length*CONTEXT),targets=new Uint16Array(rows.length);
        rows.forEach((value,i)=>{
            for(const [slot,token]of value.input.entries()){
                need(indices.has(token),'LEARNING_UNKNOWN_SYMBOL');contexts[i*CONTEXT+slot]=indices.get(token);
            }
            need(indices.has(value.target),'LEARNING_UNKNOWN_SYMBOL');targets[i]=indices.get(value.target);
        });
        return {contexts,targets,count:rows.length,context:CONTEXT,vocab:[...vocab]};
    };
    return {schema:DATASET_SCHEMA,vocab,context:CONTEXT,train:encode(parsed.train),validation:encode(parsed.validation),test:encode(parsed.test),
        sourceLengths:Object.fromEntries(Object.entries(parsed).map(([key,rows])=>[key,rows?.length??0]))};
}
