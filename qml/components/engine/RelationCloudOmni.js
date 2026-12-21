/* One bounded learning stream over the existing geometric model. Text windows
 * and coded exercises share tokens, parameters and validation. The replay
 * state stores added materials and optional coastal, motion and dialogue policies. Seed splits regenerate
 * deterministically. No oracle participates in prediction. */
import * as L from './RelationCloudLanguage.js';
import {validMotion} from './RelationCloudMotion.js';
import {curriculum} from './RelationCloudLearning.js';

export const SESSION_SCHEMA='gg.cloud-omni.session.v1';
export const DOOM_REPLAY_OWNER='doom-policy-v1';
export const CONTEXT=4,MAX_CONTEXT=16,MAX_SESSION_BYTES=8192,MAX_MATERIAL_BYTES=4096,MAX_MATERIALS=16;
export const DOMAINS=Object.freeze(['language','arithmetic','logic','geometry','science','state','replay']);
export const OMNI_VOCAB=Object.freeze(['�','\ue103',...Array.from('abcdefghijklmnopqrstuvwxyzåäö0123456789 .,!?:;\n\'"-+=/*_()[]<>%')]);
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const encoder=new TextEncoder(),UNK='�';
const reserved=token=>token===UNK||(/[\ue100-\ue10f]/u).test(token);
const symbol=token=>typeof token==='string'&&Array.from(token).length===1&&token!=='\u0000'&&!reserved(token)
    &&!(token.codePointAt(0)>=0xd800&&token.codePointAt(0)<=0xdfff);
const unicode=text=>!text.includes('\u0000')&&Array.from(text).every(c=>!(c.codePointAt(0)>=0xd800&&c.codePointAt(0)<=0xdfff));
const canonical=value=>value===null||typeof value!=='object'?JSON.stringify(value):Array.isArray(value)?'['+value.map(canonical).join(',')+']':
    '{'+Object.keys(value).sort().map(key=>JSON.stringify(key)+':'+canonical(value[key])).join(',')+'}';
const bytes=text=>encoder.encode(text).length;
const fields=(value,names)=>value&&typeof value==='object'&&!Array.isArray(value)
    &&Object.keys(value).sort().join('|')===[...names].sort().join('|');
function normalized(value){return value.normalize('NFKC').replace(/\r\n?/g,'\n').replace(/[^\S\n]+/gu,' ')
    .replace(/[“”]/g,'"').replace(/[‘’]/g,"'").replace(/[–—−]/g,'-').replace(/[×·]/g,'*').toLowerCase();}
function parseRows(value){
    const lines=value.split(/\r?\n/).filter(line=>line.trim());
    need(lines.length>=1&&lines.length<=64,'OMNI_ROW_COUNT_INVALID');
    return lines.map(line=>{
        let row;try{row=JSON.parse(line);}catch{need(false,'OMNI_ROW_JSON_INVALID');}
        // Consume whole strings, including values. In ["f",":"] the quotes
        // around the comma otherwise look like a third property name.
        const keys=[];try{for(const match of line.matchAll(/"((?:\\.|[^"\\])*)"(\s*:)?/g)){
            if(match[2])keys.push(JSON.parse('"'+match[1]+'"'));
        }}
        catch{need(false,'OMNI_ROW_JSON_INVALID');}
        need(keys.length===2&&new Set(keys).size===2&&keys.every(key=>['input','target'].includes(key)),'OMNI_ROW_INVALID');
        need(fields(row,['input','target'])&&Array.isArray(row.input)&&row.input.length>=CONTEXT&&row.input.length<=MAX_CONTEXT
            &&row.input.every(symbol)&&symbol(row.target),'OMNI_ROW_INVALID');
        return {input:[...row.input],target:row.target};
    });
}
export function validateSession(session){
    const coast=Object.hasOwn(session??{},'coast');
    const motion=Object.hasOwn(session??{},'motion');
    const rsi=Object.hasOwn(session??{},'rsi');
    if(rsi){
        // v1, accepted generations, step index, 7 word and 7 pair gains.
        const a=session.rsi;
        need(Array.isArray(a)&&a.length===17&&Array.from(a).every((n,i)=>Number.isInteger(n)&&
            (i===0?n===1:i===1?n>=0&&n<=0xffffffff:i===2?n>=0&&n<8:n>=128&&n<=512)),'OMNI_RSI_INVALID');
    }
    if(motion)need(validMotion(session.motion),'OMNI_MOTION_INVALID');
    need(fields(session,['schema','revision','materials',...(coast?['coast']:[]),...(motion?['motion']:[]),...(rsi?['rsi']:[])])&&session.schema===SESSION_SCHEMA,'OMNI_SESSION_INVALID');
    if(coast){
        const a=session.coast;
        need(Array.isArray(a)&&a.length===18&&Array.from(a).every((n,i)=>Number.isInteger(n)&&
            (i<9?Math.abs(n)<=48:n!==0&&Math.abs(n)<=8)),'OMNI_COAST_INVALID');
    }
    need(Number.isInteger(session.revision)&&session.revision>=0&&session.revision<=0xffffffff,'OMNI_REVISION_INVALID');
    need(Array.isArray(session.materials)&&session.materials.length<=MAX_MATERIALS,'OMNI_MATERIAL_COUNT_INVALID');
    let owned=0;
    for(const material of session.materials){
        const controller=Object.hasOwn(material??{},'owner');
        need(fields(material,controller?['kind','value','owner','returns']:['kind','value'])&&['text','rows'].includes(material.kind)&&typeof material.value==='string'
            &&material.value.trim().length>0&&unicode(material.value)&&bytes(material.value)<=MAX_MATERIAL_BYTES,'OMNI_MATERIAL_INVALID');
        const rows=material.kind==='rows'?parseRows(material.value):null;
        if(controller){
            need(material.owner===DOOM_REPLAY_OWNER&&rows&&++owned===1&&rows.length<=16&&Array.isArray(material.returns)
                &&material.returns.length===rows.length&&material.returns.every(value=>Number.isFinite(value)&&value>0&&value<=1000000)
                &&new Set(rows.map(row=>JSON.stringify(row.input))).size===rows.length
                &&rows.every(row=>row.input.length===16&&row.input[0]==='d'&&['o','a'].includes(row.input[1])
                    &&(row.input[1]==='o'?'mnp':'abcdefghijk').includes(row.target)),'OMNI_CONTROLLER_REPLAY_INVALID');
        }
    }
    need(bytes(canonical(session))<=MAX_SESSION_BYTES,'OMNI_SESSION_SIZE_INVALID');return session;
}
export function initSession(){return {schema:SESSION_SCHEMA,revision:0,materials:[]};}
export function withRSI(session,rsi){
    try{return validateSession({...session,rsi});}
    catch(error){if(error.message==='OMNI_SESSION_SIZE_INVALID')return null;throw error;}
}
export function withMotion(session,motion){
    try{return validateSession({...session,motion});}
    catch(error){if(error.message==='OMNI_SESSION_SIZE_INVALID')return null;throw error;}
}
export function withCoast(session,coast){
    // User material takes priority even when the policy changes while saving.
    try{return validateSession({...session,coast});}
    catch(error){if(error.message==='OMNI_SESSION_SIZE_INVALID')return null;throw error;}
}
export function cloneSession(session){validateSession(session);return {schema:SESSION_SCHEMA,revision:session.revision,
    ...(session.rsi?{rsi:session.rsi.slice()}:{}),
    ...(session.motion?{motion:session.motion.slice()}:{}),
    ...(session.coast?{coast:session.coast.slice()}:{}),
    materials:session.materials.map(material=>({...material,...(material.returns?{returns:[...material.returns]}:{})}))};}
// Only this explicitly owned material can be replaced/evicted by game replay.
// A full user's session is retained unchanged; its rows never become our FIFO.
export function updateDoomReplay(session,examples){
    const next=cloneSession(session);need(Array.isArray(examples)&&examples.length<=16,'OMNI_CONTROLLER_REPLAY_INVALID');
    const old=next.materials.find(row=>row.owner===DOOM_REPLAY_OWNER),rows=old?parseRows(old.value):[],
        selected=rows.map((row,index)=>({...row,score:old.returns[index]}));
    for(const example of examples){
        need(example&&Array.isArray(example.input)&&example.input.length===16&&example.input.every(symbol)
            &&example.input[0]==='d'&&['o','a'].includes(example.input[1])
            &&typeof example.target==='string'&&example.target.length===1
            &&(example.input[1]==='o'?'mnp':'abcdefghijk').includes(example.target)
            &&Number.isFinite(example.score)&&example.score>0&&example.score<=1000000,'OMNI_CONTROLLER_REPLAY_INVALID');
        const index=selected.findIndex(row=>JSON.stringify(row.input)===JSON.stringify(example.input));
        if(index>=0){if(example.score<=selected[index].score)continue;selected.splice(index,1);}
        selected.push({input:[...example.input],target:example.target,score:example.score});
        if(selected.length>16){
            // Keep rare measured successes when low-return exploration fills
            // the ring. Equal returns retain the existing oldest-first rule.
            // Reserve at most two rows per new spatial role. Old novelty
            // scores must not exclude every new geometric observation, while
            // the remaining twelve places still favour stronger outcomes.
            const family=row=>'fghijkp'.includes(row.input[3])?row.input[1]:'legacy',counts={o:0,a:0,legacy:0};
            for(const row of selected)counts[family(row)]++;
            let lowest=-1;for(let i=0;i<selected.length;i++){
                const group=family(selected[i]);if(group!=='legacy'&&counts[group]<=2)continue;
                if(lowest<0||selected[i].score<selected[lowest].score)lowest=i;
            }
            need(lowest>=0,'OMNI_CONTROLLER_REPLAY_INVALID');
            selected.splice(lowest,1);
        }
    }
    if(!selected.length)return {status:'UNCHANGED',session:next};
    const material={kind:'rows',owner:DOOM_REPLAY_OWNER,value:selected.map(({input,target})=>JSON.stringify({input,target})).join('\n'),
        returns:selected.map(row=>row.score)};
    if(old&&canonical(old)===canonical(material))return {status:'UNCHANGED',session:next};
    if(!old&&next.materials.length>=MAX_MATERIALS)return {status:'FULL',session:next};
    if(old)next.materials[next.materials.indexOf(old)]=material;else next.materials.push(material);
    if(bytes(canonical(next))>MAX_SESSION_BYTES||bytes(material.value)>MAX_MATERIAL_BYTES)return {status:'FULL',session:cloneSession(session)};
    need(next.revision<0xffffffff,'OMNI_REVISION_INVALID');next.revision++;validateSession(next);
    return {status:'PASS',session:next};
}
// Select one real SGD direction without repeating the source RNG's same row
// after every rejected proposal. Both roles receive a turn, independently of
// their population; all stored rows remain the replay-fit validation panel.
// This cursor is caller-owned search metadata, never a learned step counter.
export function doomReplayTraining(session,attempt,{vocab=OMNI_VOCAB,context=16}={}){
    validateSession(session);checkVocab(vocab);
    need(Number.isInteger(attempt)&&attempt>=0&&attempt<=0xffffffff&&context===16,'OMNI_CONTROLLER_TRAINING_INVALID');
    const material=session.materials.find(row=>row.owner===DOOM_REPLAY_OWNER);
    if(!material)return {rows:[],selectedIndex:null,role:null};
    const rows=parseRows(material.value).map((row,index)=>({...row,score:material.returns[index]}));
    need(rows.every(row=>[...row.input,row.target].every(c=>vocab.includes(c))),'OMNI_CONTROLLER_TRAINING_VOCABULARY_INVALID');
    const action=[],sensor=[];for(let index=0;index<rows.length;index++)(rows[index].input[1]==='a'?action:sensor).push(index);
    const mixed=action.length>0&&sensor.length>0,role=mixed?(attempt%2===0?'action':'sensor'):action.length?'action':'sensor',
        pool=role==='action'?action:sensor,round=mixed?Math.floor(attempt/2):attempt;
    return {rows,selectedIndex:pool[round%pool.length],role};
}
export function serializeSession(session){validateSession(session);return canonical(session);}
export function sessionBytes(session){return bytes(serializeSession(session));}
export function isOmniModel(model){return Array.isArray(model?.vocab)&&model.vocab[0]===UNK&&model.vocab[1]==='\ue103';}
function checkVocab(vocab){need(Array.isArray(vocab)&&vocab.length>=2&&vocab.length<=64&&vocab[0]===UNK
    &&new Set(vocab).size===vocab.length&&vocab.every(c=>typeof c==='string'&&Array.from(c).length===1&&unicode(c)),'OMNI_VOCAB_INVALID');return vocab;}
function compatible(token,vocab){if(vocab.includes(token))return token;const upper=token.toUpperCase();return Array.from(upper).length===1&&vocab.includes(upper)?upper:token;}
function* textRowStream(text,context,limit=1024){
    let tokens=Array.from(normalized(text));if(tokens.length>1&&tokens.length<=context)tokens=fit(tokens,context+1);
    const count=Math.max(0,tokens.length-context),n=Math.min(count,limit);
    for(let i=0;i<n;i++){const at=Math.floor(i*count/n);yield {input:tokens.slice(at,at+context),target:tokens[at+context]};}
}
function textRows(text,context,limit=1024){return [...textRowStream(text,context,limit)];}
function codedRows(text,context){return parseRows(text).map(row=>{
    const input=row.input.map(normalized);return {
        input:fit(input,context),target:normalized(row.target)};
});}
const practice=L.swedishPracticeCorpus(),simple=L.builtinCorpus(),coded=curriculum('mixed');
const seedText=Object.freeze(Object.fromEntries(['train','validation','test'].map(key=>[key,normalized(practice[key]+'\n'+simple[key])])));
const seedRows=Object.freeze(Object.fromEntries(['train','validation','test'].map(key=>[key,coded[key].split('\n').map(line=>{
    const row=JSON.parse(line);return {input:row.input.map(normalized),target:normalized(row.target)};
})])));
// Reuse the authored splits and this same machine's admitted material for
// its byte decoder. No generated answer is fed back as a training fact.
export function languageCorpus(session,{split='train'}={}){
    validateSession(session);need(['train','validation','test'].includes(split),'OMNI_SPLIT_INVALID');
    const exercises=seedRows[split].map(row=>row.input.join('')+'='+row.target).join('\n'),
        added=split==='train'?session.materials.map(material=>material.value).join('\n'):'',
        sources=[seedText[split],exercises,added].filter(Boolean);
    // Interleave bounded pieces so newly admitted material is represented
    // even when the authored corpus already fills this operation's budget.
    let result='';for(let at=0;at<8192;at+=128)for(const source of sources)result+=source.slice(at,at+128)+'\n';
    const encoded=new TextEncoder().encode(result);return new TextDecoder().decode(encoded.subarray(0,8192)).replace(/�$/u,'');
}
const SPLITS=['train','validation','test'];
const fit=(input,context)=>[...Array(Math.max(0,context-input.length)).fill(' '),...input.slice(-context)];
const domain=row=>['c','p'].includes(row.input[0])?'geometry':['+','-','*'].includes(row.input[0])?'arithmetic':
    ['f','h','v'].includes(row.input[0])?'science':['s','u'].includes(row.input[0])?'state':'logic';
const rawKey=row=>JSON.stringify(row.input);
function* additionalRows(context){
    const put=(group,input,target)=>({group,input:fit(input.map(String),context),target:String(target)});
    for(let a=0;a<8;a++)for(let b=0;b<8;b++){
        yield put('arithmetic',['-',a,b,'_'],Math.abs(a-b));
        if(a<5&&b<5)yield put('arithmetic',['+',a,b,'_'],a+b);
        if(a<4&&b<4){yield put('arithmetic',['*',a,b,'_'],a*b);yield put('science',['v',a,b,'_'],a*b);}
        for(let c=0;c<2;c++){
            // Ideal thermal contact: energy flows out of the first body only
            // when contact is enabled and its temperature is higher.
            yield put('science',['h',a,b,c],Number(c===1&&a>b));
            // Projection of the learner's committed step counter modulo 8.
            // Cancellation keeps the old counter; otherwise updates commit.
            yield put('state',['s',a,b,c],c?a:(a+b)%8);
        }
    }
    for(let a=0;a<2;a++)for(let b=0;b<2;b++)for(let c=0;c<2;c++){
        yield put('logic',['e',a,b,c],Number(a+b+c===2));yield put('logic',['z',a,b,c],Number(a+b+c===1));
    }
    if(context>=8)for(let a=0;a<8;a++)for(let b=0;b<8;b++)for(let c=0;c<2;c++){
        const prefix=(op,x,y,z)=>[op,String(x),String(y),String(z),...Array(context-8).fill('0')];
        const chain=(op,x,y)=>[op,String(x),String(y),...Array.from({length:context-7},(_,i)=>String(i<3?(b>>i)&1:0))];
        const finish=input=>[...input,'?','o','u','t'];
        // The fixed four-token suffix cannot determine these answers: the
        // operands, selected word and transition history come first.
        yield put('language',finish(prefix('l','abcdefgh'[a],'abcdefgh'[b],c)),c?'abcdefgh'[b]:'abcdefgh'[a]);
        yield put('science',finish(prefix('h',a,b,c)),Number(c===1&&a>b));
        yield put('logic',finish(prefix('x',a%2,b%2,c)),(a%2+b%2+c)%2);
        yield put('arithmetic',finish(prefix('+',a%5,b%5,c)),a%5+b%5+c);
        const moves=chain('p',a,c),updates=chain('s',a,c),extra=moves.slice(3).reduce((sum,x)=>sum+Number(x),0);
        yield put('geometry',finish(moves),(a+c+extra)%8);yield put('state',finish(updates),(a+c+extra)%8);
    }
}
// The same row batches drive the synchronous API and the cooperative path.
// No promise or caller-owned object is retained in the single seed cache.
function finish(iterator){let next;do{next=iterator.next();}while(!next.done);return next.value;}
function* seedPoolsSteps(context){
    const pools={};let n=0;
    for(const key of SPLITS){const text=[],rows=[];
        for(const row of textRowStream(seedText[key],context,key==='train'?1024:512)){
            text.push({...row,group:'language'});if((++n&63)===0)yield;
        }
        for(const row of seedRows[key]){rows.push({...row,input:fit(row.input,context),group:domain(row)});if((++n&63)===0)yield;}
        pools[key]={text,rows};
    }
    const seen=new Set(),extra=Object.fromEntries(DOMAINS.map(group=>[group,[]]));
    for(const key of SPLITS)for(const row of pools[key].rows){seen.add(rawKey(row));if((++n&63)===0)yield;}
    for(const row of additionalRows(context)){
        const key=rawKey(row);if(!seen.has(key)){seen.add(key);extra[row.group].push(row);}if((++n&63)===0)yield;
    }
    for(const group of DOMAINS)for(let i=0;i<extra[group].length;i++){
        pools[i%5===3?'validation':i%5===4?'test':'train'].rows.push(extra[group][i]);if((++n&63)===0)yield;
    }
    return pools;
}
function materialRows(material,context){return material.kind==='rows'?codedRows(material.value,context):textRows(material.value,context,1024);}
export function requiredSymbols(session,{vocab=OMNI_VOCAB,context=CONTEXT}={}){
    validateSession(session);checkVocab(vocab);checkContext(context);return finish(requiredSymbolSteps(session,vocab,context));
}
function* requiredSymbolSteps(session,vocab,context,seedSymbols){
    if(!seedSymbols)seedSymbols=(yield* fixedSeedSteps(context)).symbols;
    const symbols=new Set(seedSymbols);let n=0;
    for(const material of session.materials){
        const rows=yield* materialRowSteps(material,context),ids=yield* encodedSteps(rows,OMNI_VOCAB);
        const reserved=rows.length?(yield* fixedSeedSteps(context)).reservedInputs:null;
        for(let i=0;i<rows.length;i++){
            if(!reserved.has(inputKey(ids[i])))for(const token of [...rows[i].input,rows[i].target])symbols.add(token);
            if((++n&63)===0)yield;
        }
    }
    return [...symbols].map(token=>compatible(token,vocab)).filter(token=>!vocab.includes(token)).filter((token,i,all)=>all.indexOf(token)===i).sort();
}
function* materialRowSteps(material,context){
    if(material.kind==='rows')return codedRows(material.value,context);
    const rows=[];for(const row of textRowStream(material.value,context,1024)){rows.push(row);if((rows.length&63)===0)yield;}return rows;
}
function* encodedSteps(rows,vocab,sourceKind='text'){
    const indices=new Map(vocab.map((token,i)=>[token,i])),out=[];
    for(const row of rows){out.push({input:row.input.map(token=>indices.get(compatible(token,vocab))??0),sourceKind,group:row.group??'replay',
        target:indices.get(compatible(row.target,vocab))??0,unknownInputs:row.input.filter(token=>!indices.has(compatible(token,vocab))).length,
        unknownTarget:Number(!indices.has(compatible(row.target,vocab)))});if((out.length&63)===0)yield;}return out;
}
function encoded(rows,vocab,sourceKind='text'){return finish(encodedSteps(rows,vocab,sourceKind));}
const inputKey=row=>row.input.join(',');
function* disjointSteps(rows,excluded){const seen=new Set(),out=[];let n=0;for(const row of rows){const key=inputKey(row);
    if(!excluded.has(key)&&!seen.has(key)){seen.add(key);out.push(row);}if((++n&63)===0)yield;}return out;}
function* selectSteps(rows,budget,round=0,focus={}){
    const grouped=Object.fromEntries(DOMAINS.map(group=>[group,[]]));let seen=0;
    for(const row of rows){grouped[row.group].push(row);if((++seen&63)===0)yield;}
    const pools=DOMAINS.map(group=>({group,rows:grouped[group],weight:focus[group]??1,count:0})).filter(pool=>pool.rows.length);
    if(!pools.length)return [];
    const cap=Math.min(...pools.filter(pool=>pool.group!=='replay').map(pool=>pool.rows.length));
    for(const pool of pools)pool.cap=Math.min(pool.rows.length,Math.floor(cap*pool.weight));
    const order=[];
    for(let n=0;n<budget;n++){
        let chosen=null;for(const pool of pools)if(pool.count<pool.cap&&(!chosen||(pool.count+1)/pool.weight<(chosen.count+1)/chosen.weight))chosen=pool;
        if(!chosen)break;order.push({pool:chosen,at:chosen.count++});if(((n+1)&63)===0)yield;
    }
    const selected=[];for(const {pool,at} of order){selected.push(pool.rows[(Math.floor(at*pool.rows.length/pool.count)+round%pool.rows.length)%pool.rows.length]);if((selected.length&63)===0)yield;}return selected;
}
let seedBase=null;
const seedReserved=new Map(); // At most the 13 supported context widths; no replay material.
function* seedBaseSteps(vocab,context){
    const key=canonical(vocab);if(seedBase?.context===context&&seedBase.key===key)return seedBase;
    const source=yield* seedPoolsSteps(context),splits={},heldout=new Set(),symbols=new Set();let n=0;
    for(const name of SPLITS){
        if(name==='train')for(const row of [...source.train.text,...source.train.rows]){
            for(const token of [...row.input,row.target])symbols.add(token);if((++n&63)===0)yield;
        }
        const text=yield* encodedSteps(source[name].text,vocab,'text'),rows=yield* encodedSteps(source[name].rows,vocab,'structured');
        splits[name]=yield* disjointSteps([...text,...rows],heldout);
        if(name!=='test')for(const row of splits[name]){heldout.add(inputKey(row));if((++n&63)===0)yield;}
    }
    need(splits.validation.length>=8&&splits.test.length>=8,'OMNI_HELDOUT_TOO_SMALL');
    const reservedInputs=new Set();
    for(const name of SPLITS)for(const row of splits[name]){
        if(name!=='train')reservedInputs.add(inputKey(row));Object.freeze(row.input);Object.freeze(row);if((++n&63)===0)yield;
    }
    for(const name of SPLITS)Object.freeze(splits[name]);
    const base=Object.freeze({key,context,training:splits.train,validation:splits.validation,test:splits.test,reservedInputs,symbols:Object.freeze([...symbols])});
    // Publish only complete private rows. Returned datasets always copy them.
    if(key===canonical(OMNI_VOCAB))seedReserved.set(context,Object.freeze({reservedInputs,symbols:base.symbols}));
    seedBase=base;return base;
}
function* fixedSeedSteps(context){if(!seedReserved.has(context))yield* seedBaseSteps(OMNI_VOCAB,context);return seedReserved.get(context);}
function* countSourceSteps(rows){const counts={text:0,structured:0,replay:0};let n=0;
    for(const row of rows){if(row.group==='replay')counts.replay++;else if(row.sourceKind==='text')counts.text++;else if(row.sourceKind==='structured')counts.structured++;if((++n&63)===0)yield;}return counts;}
function* compileSteps(session,vocab,context,maxExamples,trainRound=0,focus={}){
    const base=yield* seedBaseSteps(vocab,context),{training,validation,test,reservedInputs}=base,user=[],materials=[],used=new Map();let n=0;
    for(const row of training){used.set(inputKey(row),row.target);if((++n&63)===0)yield;}
    let skippedHeldoutExamples=0,skippedConflictExamples=0,skippedDuplicateExamples=0;
    for(const material of session.materials){
        const rows=yield* materialRowSteps(material,context),all=yield* encodedSteps(rows,vocab,material.kind==='rows'?'structured':'text'),accepted=[];
        for(const row of all){const key=inputKey(row);
            if(reservedInputs.has(key))skippedHeldoutExamples++;
            else if(used.has(key)){if(used.get(key)!==row.target)skippedConflictExamples++;else skippedDuplicateExamples++;}
            else{used.set(key,row.target);accepted.push(row);}if((++n&63)===0)yield;
        }
        user.push(...accepted);materials.push({all,accepted});
    }
    const candidates=[...training,...user],train=yield* selectSteps(candidates,maxExamples,trainRound,focus),availableBySource=yield* countSourceSteps(candidates);
    const selectedBySource=yield* countSourceSteps(train),selectedValidation=yield* selectSteps(validation,maxExamples),selectedTest=yield* selectSteps(test,maxExamples);
    return {train,validation:selectedValidation,test:selectedTest,materials,skippedHeldoutExamples,
        skippedConflictExamples,skippedDuplicateExamples,sourceCounts:availableBySource,reservedInputs,
        seedSymbols:base.symbols,trainCoverage:{selected:train.length,available:candidates.length,selectedBySource,availableBySource}};
}
function compile(session,vocab,context,maxExamples,trainRound=0,focus={}){return finish(compileSteps(session,vocab,context,maxExamples,trainRound,focus));}
function fixedReserved(context){return finish(fixedSeedSteps(context)).reservedInputs;}
function* splitSteps(rows,vocab,context){const contexts=new Uint16Array(rows.length*context),targets=new Uint16Array(rows.length),groups=[];
    for(let i=0;i<rows.length;i++){contexts.set(rows[i].input,i*context);targets[i]=rows[i].target;groups.push(rows[i].group);if(((i+1)&63)===0)yield;}return {contexts,targets,count:rows.length,context,vocab:[...vocab],groups};}
const checkContext=context=>need(Number.isInteger(context)&&context>=CONTEXT&&context<=MAX_CONTEXT,'OMNI_CONTEXT_INVALID');
function checkFocus(focus){need(focus&&typeof focus==='object'&&!Array.isArray(focus)&&[null,Object.prototype].includes(Object.getPrototypeOf(focus))&&Object.keys(focus).every(group=>DOMAINS.includes(group)
    &&Number.isFinite(focus[group])&&focus[group]>=1&&focus[group]<=4),'OMNI_FOCUS_INVALID');return focus;}
function* domainCountSteps(rows){const counts=Object.fromEntries(DOMAINS.map(group=>[group,0]));let n=0;
    for(const row of rows){counts[row.group]++;if((++n&63)===0)yield;}return counts;}
function checkPreparation(session,vocab,context,maxExamples,trainRound,focus){
    validateSession(session);checkVocab(vocab);checkContext(context);checkFocus(focus);
    need(Number.isInteger(maxExamples)&&maxExamples>=8&&maxExamples<=2048,'OMNI_EXAMPLE_BUDGET_INVALID');
    need(Number.isInteger(trainRound)&&trainRound>=0&&trainRound<=0xffffffff,'OMNI_TRAIN_ROUND_INVALID');
}
function* datasetSteps(session,vocab,context,maxExamples,trainRound,focus){
    const result=yield* compileSteps(session,vocab,context,maxExamples,trainRound,focus);
    need(result.train.length>=8&&result.validation.length>=8&&result.test.length>=8,'OMNI_SPLIT_TOO_SMALL');
    const all=[...result.train,...result.validation,...result.test],splits={},counts={};let unknownInputs=0,unknownTargets=0,n=0,contextTruncatedRows=0;
    for(const key of SPLITS){splits[key]=yield* splitSteps(result[key],vocab,context);counts[key]=yield* domainCountSteps(result[key]);}
    for(const row of all){unknownInputs+=row.unknownInputs;unknownTargets+=row.unknownTarget;if((++n&63)===0)yield;}
    const missing=yield* requiredSymbolSteps(session,vocab,context,result.seedSymbols);
    for(const material of session.materials)if(material.kind==='rows')for(const row of parseRows(material.value)){
        contextTruncatedRows+=Number(row.input.length>context);if((++n&63)===0)yield;
    }
    return {schema:L.DATASET_SCHEMA,vocab:[...vocab],context,train:splits.train,
        validation:splits.validation,test:splits.test,
        sourceLengths:{train:result.train.length,validation:result.validation.length,test:result.test.length},
        stats:{revision:session.revision,sessionBytes:sessionBytes(session),materialCount:session.materials.length,trainRound,
            trainCoverage:result.trainCoverage,domains:{names:[...DOMAINS],counts},
            ...result.sourceCounts,skippedHeldoutExamples:result.skippedHeldoutExamples,
            skippedConflictExamples:result.skippedConflictExamples,skippedDuplicateExamples:result.skippedDuplicateExamples,
            unknownInputs,unknownTargets,requiredSymbols:missing,contextTruncatedRows}};
}
export function prepareDataset(session,{vocab=OMNI_VOCAB,context=CONTEXT,maxExamples=2048,trainRound=0,focus={}}={}){
    checkPreparation(session,vocab,context,maxExamples,trainRound,focus);return finish(datasetSteps(session,vocab,context,maxExamples,trainRound,focus));
}
export async function prepareDatasetAsync(session,{vocab=OMNI_VOCAB,context=CONTEXT,maxExamples=2048,trainRound=0,focus={}}={},
    {yieldControl=()=>new Promise(resolve=>setTimeout(resolve,0)),isCancelled=()=>false,sliceMs=4}={}){
    checkPreparation(session,vocab,context,maxExamples,trainRound,focus);
    need(typeof yieldControl==='function'&&typeof isCancelled==='function'&&Number.isFinite(sliceMs)&&sliceMs>=0&&sliceMs<=16,'OMNI_ASYNC_OPTIONS_INVALID');
    // Everything mutable is copied before the first task handoff. Neither a
    // later material edit nor changing a vocabulary/focus array can mix jobs.
    const snapshot={schema:SESSION_SCHEMA,revision:session.revision,materials:session.materials.map(material=>({...material}))};
    const iterator=datasetSteps(snapshot,[...vocab],context,maxExamples,trainRound,{...focus}),now=()=>globalThis.performance?.now?.()??Date.now();
    const cancelled=()=>{if(isCancelled())throw new Error('OMNI_CANCELLED');};
    try{
        cancelled();await yieldControl();cancelled();let began=now();
        for(;;){const next=iterator.next();cancelled();if(next.done)return next.value;
            if(now()-began>=sliceMs){await yieldControl();cancelled();began=now();}
        }
    }finally{iterator.return();}
}
// The byte decoder learns the same authored six-domain problems. These are
// literal views of the existing split rows, not generated model answers or a
// second source of knowledge. The old alphabet is never used to encode user
// replay text: its Unicode codepoints remain exact UTF-8 data.
export const CAUSAL_KNOWLEDGE_DOMAINS=Object.freeze(DOMAINS.filter(group=>group!=='replay'));
const causalMarkers=Object.freeze({language:'l',arithmetic:'a',logic:'o',geometry:'g',science:'n',state:'t'});
function causalSettings(options){
    need(options&&typeof options==='object'&&!Array.isArray(options)
        &&Object.keys(options).every(key=>['round','context','examplesPerDomain','validationPerDomain','anchorValidation','trainingSelection','progressiveStage','qwen4','chatgpt','chatgptRound'].includes(key)),'OMNI_CAUSAL_OPTIONS_INVALID');
    need(options.qwen4===undefined||['one','all'].includes(options.qwen4),'OMNI_CAUSAL_OPTIONS_INVALID');
    need(options.chatgpt===undefined||typeof options.chatgpt==='boolean','OMNI_CAUSAL_OPTIONS_INVALID');
    need(options.anchorValidation===undefined||typeof options.anchorValidation==='boolean','OMNI_CAUSAL_OPTIONS_INVALID');
    need(options.trainingSelection===undefined||['sequential','spread'].includes(options.trainingSelection),'OMNI_CAUSAL_OPTIONS_INVALID');
    need(options.progressiveStage===undefined||Number.isInteger(options.progressiveStage)&&options.progressiveStage>=0&&options.progressiveStage<=3,
        'OMNI_CAUSAL_PROGRESSIVE_STAGE_INVALID');
    const round=options.round??0,context=options.context??32,examplesPerDomain=options.examplesPerDomain??1,validationPerDomain=options.validationPerDomain??2,
        anchorValidation=options.anchorValidation??false,trainingSelection=options.trainingSelection??'sequential',progressiveStage=options.progressiveStage;
    need(Number.isSafeInteger(round)&&round>=0&&round<=0xffffffff,'OMNI_CAUSAL_ROUND_INVALID');
    const chatgptRound=options.chatgptRound===undefined?round:options.chatgptRound;
    need(Number.isSafeInteger(chatgptRound)&&chatgptRound>=0&&chatgptRound<=0xffffffff,'OMNI_CAUSAL_ROUND_INVALID');
    need(Number.isInteger(context)&&context>=2&&context<=256,'OMNI_CAUSAL_CONTEXT_INVALID');
    need(Number.isInteger(examplesPerDomain)&&examplesPerDomain>=1&&examplesPerDomain<=4
        &&Number.isInteger(validationPerDomain)&&validationPerDomain>=(anchorValidation?2:1)&&validationPerDomain<=4,'OMNI_CAUSAL_EXAMPLES_INVALID');
    need(options.qwen4!=='all'||examplesPerDomain<=2,'OMNI_CAUSAL_EXAMPLES_INVALID');
    return {round,context,examplesPerDomain,validationPerDomain,anchorValidation,trainingSelection,progressiveStage,qwen4:options.qwen4,chatgpt:options.chatgpt===true,chatgptRound};
}
function causalRows(split){
    const result=[];
    for(let i=0;i<split.count;i++){
        const ids=split.contexts.subarray(i*split.context,(i+1)*split.context),target=split.targets[i];
        // ID0 means information was lost by the legacy alphabet. Do not
        // promote that placeholder into a literal byte-decoder answer.
        if(ids.includes(0)||target===0||!CAUSAL_KNOWLEDGE_DOMAINS.includes(split.groups[i]))continue;
        result.push({group:split.groups[i],input:Array.from(ids,id=>split.vocab[id]).join(''),target:split.vocab[target]});
    }
    return result;
}
function causalRow(row,context){
    // Coded exercises were left-padded by fit(). Remove that carrier padding
    // only; retain every operand, operation and language-context character.
    const rawInput=row.group==='language'?row.input:row.input.trimStart(),
        input='@'+causalMarkers[row.group]+':'+rawInput+'=';
    if(bytes(input+row.target)+1>context)return null;
    return {group:row.group,input,target:row.target};
}
// Offline TRAIN labels only. The regression test compares every byte with
// knowledge/datasets/geometric-teacher-seed.json. No teacher at inference.
const qwen4Train=[
    ['n turn right','e'],['s turn right','w'],['n turn left','w'],['s turn left','e'],
    [' 7%3','1'],[' 9%4','1'],['cat starts','c'],['sun starts','s'],
    ['not 0','1'],['1 and 0','0'],['x=2;x+=3;x','5'],['f:m2,a3','6']
].map(([prefix,target])=>({input:[...prefix],target}));
export const QWEN4_CONTEXT=Math.max(...qwen4Train.map(row=>1+bytes('@r:'+row.input.join('')+'='+row.target)));
// Short, offline responses authored by ChatGPT for this six-domain learner.
// TRAIN only. These are byte sequences, never a lookup path for prediction.
const chatgptTrain={
    language:[
        ['plural:katt','katter'],['plural:stol','stolar'],['plural:hus','hus'],['plural:bil','bilar'],
        ['plural:sol','solar'],['plural:flicka','flickor'],['plural:hund','hundar'],['plural:äpple','äpplen'],
        ['plural:träd','träd'],['plural:sak','saker'],['plural:boll','bollar'],['plural:ros','rosor'],
        ['plural:bord','bord'],['plural:lampa','lampor'],['plural:häst','hästar'],['plural:sten','stenar'],['plural:båt','båtar']
    ],
    arithmetic:[
        ['räkna 8+7','15'],['räkna 16-9','7'],['räkna 6*4','24'],['räkna 24/3','8'],
        ['räkna 4+9','13'],['räkna 35-12','23'],['räkna 3*9','27'],['räkna 30/5','6'],
        ['räkna 17+5','22'],['räkna 12-4','8'],['räkna 7*8','56'],['räkna 42/7','6'],
        ['räkna 9+9','18'],['räkna 25-8','17'],['räkna 5*7','35'],['räkna 36/4','9'],['räkna 3+4*2','11']
    ],
    logic:[
        ['är 3<8?','ja'],['är 9<2?','nej'],['är 7>7?','nej'],['är 5>2?','ja'],
        ['är 6=6?','ja'],['är 6=9?','nej'],['är 0<0?','nej'],['är 0<1?','ja'],
        ['är 8 jämnt?','ja'],['är 5 jämnt?','nej'],['är 6 udda?','nej'],['är 3 udda?','ja'],
        ['är 0 jämnt?','ja'],['är 1 jämnt?','nej'],['är 4 udda?','nej'],['är 7 udda?','ja'],['är 2>8?','nej']
    ],
    geometry:[
        ['norr åt höger','öst'],['öst åt vänster','norr'],['söder åt höger','väst'],['väst åt vänster','söder'],
        ['öst åt höger','söder'],['norr åt vänster','väst'],['väst åt höger','norr'],['söder åt vänster','öst'],
        ['motsatt norr','söder'],['motsatt öst','väst'],['motsatt söder','norr'],['motsatt väst','öst'],
        ['area 2x3','6'],['area 5x4','20'],['area 4x4','16'],['area 3x5','15'],['area 2x7','14']
    ],
    science:[
        ['2 kg * 3 m/s²','6 N'],['3 kg * 4 m/s²','12 N'],['5 kg * 2 m/s²','10 N'],['6 kg * 3 m/s²','18 N'],
        ['1 kg * 8 m/s²','8 N'],['4 kg * 5 m/s²','20 N'],['7 kg * 2 m/s²','14 N'],['3 kg * 3 m/s²','9 N'],
        ['1 m i cm','100'],['2 m i cm','200'],['5 m i cm','500'],['3 m i cm','300'],
        ['1 kg i g','1000'],['2 kg i g','2000'],['4 kg i g','4000'],['1 min i s','60'],['2 min i s','120']
    ],
    state:[
        ['x=3;x+=5;x','8'],['x=8;x-=2;x','6'],['x=4;x*=3;x','12'],['x=7;x=2;x','2'],
        ['x=5;x+=6;x','11'],['x=9;x-=7;x','2'],['x=6;x*=2;x','12'],['x=2;x=9;x','9'],
        ['x=1;x+=8;x','9'],['x=5;x-=5;x','0'],['x=3;x*=7;x','21'],['x=6;x=4;x','4'],
        ['x=4;x+=8;x','12'],['x=7;x-=3;x','4'],['x=5;x*=5;x','25'],['x=9;x=0;x','0'],['x=4;x+=2;x*=3;x','18']
    ]
};
export const CHATGPT_CONTEXT=Math.max(...Object.values(chatgptTrain).flatMap(rows=>rows.map(([input,target])=>5+bytes(input+target))));
// Primitive values only. Keep both source tables private and immutable
// from the perspective of the compact student's fitting code.
export function teachCompact(accept){
    for(const row of qwen4Train)accept('qwen4',row.input.join('').trim(),row.target);
    for(const rows of Object.values(chatgptTrain))
        for(const [input,target] of rows)accept('chatgpt',input,target);
}

function codedReplayRow(raw,context,heldout){
    const input=raw.input.join(''),key=fit(raw.input,16).join(''),value={group:'replay',input:'@r:'+input+'=',target:raw.target};
    return bytes(value.input+value.target)+1<=context&&!heldout.some(row=>key===row.input)?value:null;
}
function causalReplay(material,round,context,heldout){
    const protectedInput=input=>heldout.some(row=>input.includes(row.input));
    if(material.kind==='rows'){
        const rows=parseRows(material.value);
        for(let attempt=0;attempt<rows.length;attempt++){
            const value=codedReplayRow(rows[(round+attempt)%rows.length],context,heldout);
            if(value)return value;
        }
        return null;
    }
    const chars=Array.from(material.value);if(chars.length<2)return null;
    for(let attempt=0;attempt<Math.min(chars.length-1,1024);attempt++){
        const at=1+(round+attempt)%(chars.length-1),target=chars[at],allowed=context-1-bytes('@r:'+target);
        let input='',used=0;
        for(let i=at-1;i>=0;i--){const size=bytes(chars[i]);if(used+size>allowed)break;input=chars[i]+input;used+=size;}
        if(input&&!protectedInput(input+target))return {group:'replay',input:'@r:'+input,target};
    }
    return null;
}
// Only authored rows enter this single private cache. Its context key selects
// carrier fitting; round, counts and user replay are still selected per call.
// No promise or caller-owned row/session is retained, and returned rows copy
// these frozen records. A context change replaces the one complete entry.
let causalSeedCache=null;
function causalSeed(source,context){
    const raw={train:causalRows(source.train),validation:causalRows(source.validation),test:causalRows(source.test)},
        pools={train:{},validation:{}};
    for(const split of ['train','validation'])for(const group of CAUSAL_KNOWLEDGE_DOMAINS){
        pools[split][group]=Object.freeze(raw[split].filter(row=>row.group===group).map(row=>causalRow(row,context)).filter(Boolean).map(Object.freeze));
    }
    for(const split of ['train','validation'])Object.freeze(pools[split]);
    const protectedRows=Object.freeze([...raw.validation,...raw.test].map(Object.freeze));
    return Object.freeze({context,pools:Object.freeze(pools),protectedRows});
}
function* causalSourceSteps(){
    const source=yield* datasetSteps(initSession(),OMNI_VOCAB,16,2048,0,{}),
        authored=yield* seedBaseSteps(OMNI_VOCAB,16);
    // The legacy network balances a single bounded batch to its smallest
    // domain. That batch is not the byte decoder's entire training pool:
    // freezing it here omitted 1,466 authored examples, including most
    // language targets. Keep every admitted TRAIN row available to rotation;
    // validation/test and their protected inputs remain exactly as before.
    source.train=yield* splitSteps(authored.training,OMNI_VOCAB,16);
    return source;
}
function causalSeedSync(context){
    if(causalSeedCache?.context===context)return causalSeedCache;
    return causalSeedCache=causalSeed(finish(causalSourceSteps()),context);
}
async function causalSeedAsync(context,{yieldControl=()=>new Promise(resolve=>setTimeout(resolve,0)),isCancelled=()=>false,sliceMs=4}={}){
    need(typeof yieldControl==='function'&&typeof isCancelled==='function'&&Number.isFinite(sliceMs)&&sliceMs>=0&&sliceMs<=16,'OMNI_ASYNC_OPTIONS_INVALID');
    const cancelled=()=>{if(isCancelled())throw new Error('OMNI_CANCELLED');},cached=causalSeedCache;
    cancelled();
    if(cached?.context===context){await yieldControl();cancelled();return cached;}
    const iterator=causalSourceSteps(),now=()=>globalThis.performance?.now?.()??Date.now();let source;
    try{
        await yieldControl();cancelled();let began=now();
        for(;;){const next=iterator.next();cancelled();if(next.done){source=next.value;break;}
            if(now()-began>=sliceMs){await yieldControl();cancelled();began=now();}
        }
    }finally{iterator.return();}
    cancelled();const complete=causalSeed(source,context);cancelled();causalSeedCache=complete;return complete;
}
function causalSpreadPhase(length,round){
    const gcd=(left,right)=>{while(right){const next=left%right;left=right;right=next;}return left;};
    let stride=Math.max(1,Math.floor(length*.6180339887498949));
    while(gcd(stride,length)!==1)stride--;
    // Coprimality makes every TRAIN row reachable on a complete rotation.
    // A wide fixed phase step breaks adjacent authored-window correlation
    // without borrowing validation, changing counts or retaining a new cache.
    return round*stride%length;
}
function causalProceduralRow(domain,stage,index){
    // Targets are computed from these fixed, explicitly bounded tasks only.
    // No prediction, validation answer, caller code or generated prose is
    // consulted. The request index permutes32-bit positions without storage.
    let value=(Math.imul(index>>>0,1664525)+Math.imul(domain+1,1013904223)+Math.imul(stage+1,2246822519))>>>0;
    const take=radix=>{const digit=value%radix;value=Math.floor(value/radix);return digit;},
        group=CAUSAL_KNOWLEDGE_DOMAINS[domain],limit=[8,16,32,64][stage];
    let input,target;
    if(group==='language'){
        const length=[3,4,6,8][stage],count=[1,2,2,3][stage],text=Array.from({length},()=> 'abcdefgh'[take(8)]).join(''),start=take(length-count+1);
        input='@l:copy:'+text+':'+start+','+count+'=';target=text.slice(start,start+count);
    }else if(group==='arithmetic'){
        const op='+-*'[take(3)];let a=take(limit),b=take(limit);
        if(op!=='-'&&a>b)[a,b]=[b,a];
        input='@a:calc:'+op+a+','+b+'=';target=String(op==='+'?a+b:op==='-'?Math.abs(a-b):a*b);
    }else if(group==='logic'){
        const op='xaomnr'[take(6)],bits=Array.from({length:[3,5,7,9][stage]},()=>take(2)),total=bits.reduce((sum,bit)=>sum+bit,0),
            answer=op==='x'?total%2:op==='a'?Number(total===bits.length):op==='o'?Number(total>0):op==='m'?Number(total>bits.length/2):
                op==='n'?Number(total!==bits.length):Number(total===0);
        input='@o:bits:'+op+':'+bits.join('')+'=';target=String(answer);
    }else if(group==='geometry'){
        const a=take(limit),b=take(limit),origin=take(limit),left=(a-origin+limit)%limit,right=(b-origin+limit)%limit;
        input='@g:phase:'+limit+':'+a+','+b+','+origin+'=';target=left<right?'l':left>right?'g':'e';
    }else if(group==='science'){
        const mass=take(limit),acceleration=take(limit);
        // The same classical scalar F=m*a task as the authored curriculum:
        // integer kg and m/s^2, yielding integer N; no broader physics claim.
        input='@n:force:'+mass+','+acceleration+'=';target=String(mass*acceleration);
    }else{
        const initial=take(limit),deltas=Array.from({length:stage+1},()=>take(8)),committed=deltas.map(()=>take(2));
        let next=initial;for(let i=0;i<deltas.length;i++)if(committed[i])next=(next+deltas[i])%limit;
        input='@t:step:'+limit+':'+initial+':'+deltas.join('')+':'+committed.join('')+'=';target=String(next);
    }
    need(bytes(input+target)+1<=32,'OMNI_CAUSAL_PROGRESSIVE_ROW_INVALID');return {group,input,target};
}
function reservedCausalProbes(){
    const probes=[],reserved=new Set();
    // Every stage uses the SAME complete reservation, independent of the
    // active stage or request round. A later stage cannot train an old probe.
    for(let level=0;level<4;level++)for(let domain=0;domain<CAUSAL_KNOWLEDGE_DOMAINS.length;domain++){
        let found=null;
        for(let index=0;index<64&&!found;index++){
            const row=causalProceduralRow(domain,level,index);if(!reserved.has(row.input))found=row;
        }
        need(found,'OMNI_CAUSAL_PROGRESSIVE_SPLIT_INVALID');reserved.add(found.input);probes.push(found);
    }
    return {probes,reserved};
}
function causalProgressivePlan(source,session,stage,round){
    const {probes,reserved}=reservedCausalProbes();
    let baseOverlap=0;
    for(const group of CAUSAL_KNOWLEDGE_DOMAINS)for(const row of source.pools.train[group])if(reserved.has(row.input))baseOverlap++;
    const overlaps=new Set(),skippedMaterials=new Set();
    for(let index=0;index<session.materials.length;index++){
        const material=session.materials[index],inputs=material.kind==='rows'?parseRows(material.value).map(row=>row.input.join('')):[material.value];
        for(const input of inputs)for(const probe of probes)if(input.includes(probe.input)){
            overlaps.add(probe.input);skippedMaterials.add(index);
        }
    }
    const validation=probes.slice(stage*6,stage*6+6).map(row=>({...row})),retention=probes.slice(0,stage*6).map(row=>({...row})),
        train=[],fits=row=>bytes(row.input+row.target)+1<=source.context,
        heldout=row=>{const body=row.input.slice(3,-1);return source.protectedRows.some(old=>old.group===row.group
            &&(old.group==='language'?old.input:old.input.trimStart())===body);};
    for(let domain=0;domain<CAUSAL_KNOWLEDGE_DOMAINS.length;domain++){
        let found=null;
        for(let attempt=0;attempt<64&&!found;attempt++){
            const row=causalProceduralRow(domain,stage,(round+attempt+1)>>>0);
            if(!reserved.has(row.input)&&!heldout(row))found=row;
        }
        if(found)train.push(found);
    }
    const skipReason=baseOverlap?'SPLIT_OVERLAP':train.length!==6?'NO_DISTINCT_TRAIN':![...train,...validation,...retention].every(fits)?'CONTEXT_TOO_SMALL':null,
        supported=skipReason===null;
    return {train:supported?train:[],validation:supported?validation:[],retention:supported?retention:[],skippedMaterials:supported?skippedMaterials:new Set(),
        coverage:{stage,trainExamples:supported?6:0,validationExamples:supported?6:0,retentionExamples:supported?retention.length:0,reservedValidationExamples:24,
            replayOverlap:overlaps.size,skippedReplayMaterials:supported?skippedMaterials.size:0,baseOverlap,supported,skipReason}};
}
function causalKnowledgeFrom(source,session,settings){
    const {round,examplesPerDomain,validationPerDomain,anchorValidation,trainingSelection,progressiveStage}=settings,context=source.context,
        teacherCounts={qwen4:0,chatgpt:0},train=[],validation=[],anchors=[],progressive=progressiveStage===undefined?null:causalProgressivePlan(source,session,progressiveStage,round),
        chatgpt=settings.chatgpt&&context>=CHATGPT_CONTEXT,focused=settings.qwen4==='all',mix=chatgpt&&!focused,
        userInputs=chatgpt||settings.qwen4?new Set(session.materials.flatMap(material=>material.kind==='rows'?
            parseRows(material.value).map(old=>old.input.join('')):[])):null;
    function answerFor(group,index){
        const rows=chatgptTrain[group],[input,target]=rows[index%rows.length],row=causalRow({group,input,target},context);
        if(!row||userInputs.has(normalized(input))||userInputs.has(normalized(row.input))
            ||source.protectedRows.some(old=>old.input.trimStart()===input))return null;
        return row;
    }
    for(const group of CAUSAL_KNOWLEDGE_DOMAINS){
        const training=source.pools.train[group],heldout=source.pools.validation[group];
        need(training.length>=examplesPerDomain&&heldout.length>=validationPerDomain,'OMNI_CAUSAL_CONTEXT_TOO_SMALL');
        const answer=mix?answerFor(group,settings.chatgptRound):null;
        // Keep at least one original TRAIN row in each domain. Advance by
        // the number of regular slots so sequential sampling skips no rows.
        const regular=Math.max(1,examplesPerDomain-Number(mix)),spread=trainingSelection==='spread',
            phase=spread?causalSpreadPhase(training.length,round):round*regular,
            count=answer?regular:examplesPerDomain;
        for(let i=0;i<count;i++)train.push({...training[(phase+(spread?Math.floor(i*training.length/count):i))%training.length]});
        if(answer&&!train.some(old=>old.input===answer.input)){train.push(answer);teacherCounts.chatgpt++;}
        if(anchorValidation){
            // Preserve the ORIGINAL two fixed anchor rows exactly. Broader
            // panels add authored heldouts around them, never replace them
            // or turn a current score into a historical baseline.
            const fixed=[0,Math.floor(heldout.length/2)],indices=[...fixed];
            for(const fraction of [.25,.75]){
                const index=Math.floor(fraction*heldout.length);
                if(indices.length<validationPerDomain&&!indices.includes(index))indices.push(index);
            }
            need(indices.length===validationPerDomain,'OMNI_CAUSAL_CONTEXT_TOO_SMALL');
            for(const index of indices.sort((left,right)=>left-right))validation.push({...heldout[index]});
            // Each view owns its rows, including when a panel has only the
            // two anchors. Mutating either result cannot alter the other.
            for(const index of fixed)anchors.push({...heldout[index]});
        }else for(let i=0;i<validationPerDomain;i++)validation.push({...heldout[Math.floor(i*heldout.length/validationPerDomain)]});
    }
    // Factor trials leave one spare slot even with Qwen4, user replay
    // and procedural work. Preserve every row in the original panel.
    if(chatgpt&&focused){
        const n=CAUSAL_KNOWLEDGE_DOMAINS.length,at=settings.chatgptRound,
            answer=answerFor(CAUSAL_KNOWLEDGE_DOMAINS[at%n],Math.floor(at/n));
        if(answer&&!train.some(old=>old.input===answer.input)){train.push(answer);teacherCounts.chatgpt++;}
    }
    // Advance the row once per tour of the materials. Using the global
    // round for both choices skips rows whenever the counts share a factor.
    for(let i=0;i<session.materials.length;i++){
        const index=(round+i)%session.materials.length;if(progressive?.skippedMaterials.has(index))continue;
        const replay=causalReplay(session.materials[index],Math.floor(round/session.materials.length),context,source.protectedRows);
        if(replay){train.push(replay);break;}
    }
    if(progressive)train.push(...progressive.train);
    // At most 24 authored + 6 procedural + 1 user + 1 teacher, or
    // 12 + 1 + 6 + 1 + 12 in the focused sweep. User corrections take priority.
    if(settings.qwen4&&context>=QWEN4_CONTEXT){
        const questions=settings.qwen4==='all'?qwen4Train:[qwen4Train[round%qwen4Train.length]];
        for(const raw of questions){
            if(userInputs.has(raw.input.join('')))continue;
            const row=codedReplayRow(raw,context,source.protectedRows);
            if(row&&!train.some(old=>old.input===row.input)){train.push(row);teacherCounts.qwen4++;}
        }
    }
    return {groups:[...CAUSAL_KNOWLEDGE_DOMAINS],train,validation,teacherCounts,...(anchorValidation?{
        anchorValidation:anchors,validationCoverage:{domains:CAUSAL_KNOWLEDGE_DOMAINS.length,perDomain:validationPerDomain,
            examples:validation.length,anchorPerDomain:2,anchorExamples:anchors.length}}:{}),...(progressive?{
                discoveryValidation:progressive.validation,discoveryRetentionValidation:progressive.retention,curriculumCoverage:{...progressive.coverage}}:{})};
}
// One transient next-character example from the loaded crystal. Keep replay,
// held-outs, fixed probes and the existing 32-example transport limit intact.
// Both sides of a growth comparison use this same data object.
export function includeAquariusExample(data,context,sample){
    if(!sample||data.train.length>=32)return false;
    const {text,tour}=sample;
    if(typeof text!=='string'||!Number.isSafeInteger(tour)||tour<0||!text.trim())return false;
    const value=normalized(text.trim()),chars=Array.from(value);
    if(chars.length<2||reservedCausalProbes().probes.some(p=>value.includes(p.input)))return false;
    const coast=sample.coast===true,motion=sample.motion===true,guild=sample.guild===true;
    if(guild&&(!/^lag [0-6][0-3][0-6][0-2]=[0-5]$/.test(value)||bytes(value)+4>context))return false;
    if(motion&&(!/^move (0[0-9]|1[0-4])=[0-4]$/.test(value)||bytes(value)+4>context))return false;
    if(coast&&(!/^kust [0-9]{9}=[1-9]$/.test(value)||bytes(value)+4>context))return false;
    const offset=coast||motion||guild?chars.length-2:Math.min(context-5,Math.floor(chars.length/2));
    const row=causalReplay({kind:'text',value},Math.max(0,offset)+tour,context,causalSeedSync(context).protectedRows);
    if((coast||motion||guild)&&row?.input!=='@r:'+value.slice(0,-1))return false;
    if(!row||data.train.some(old=>old.input===row.input))return false;
    data.train.push(row);
    return true;
}
export function causalKnowledgeDataset(session,options={}){
    const snapshot=cloneSession(session),settings=causalSettings(options),
        source=causalSeedSync(settings.context);
    return causalKnowledgeFrom(source,snapshot,settings);
}
export async function causalKnowledgeDatasetAsync(session,options={},control={}){
    const snapshot=cloneSession(session),settings=causalSettings(options),
        source=await causalSeedAsync(settings.context,control);
    if(control.isCancelled?.())throw new Error('OMNI_CANCELLED');
    const result=causalKnowledgeFrom(source,snapshot,settings);
    if(control.isCancelled?.())throw new Error('OMNI_CANCELLED');return result;
}
// Only losses measured on the supplied split enter adaptation. No exercise
// answer function, validation score or test score is called here.
export function collectFeedback(split,observations){
    need(Number.isInteger(split?.count)&&split.count>0&&Array.isArray(split.groups)&&split.groups.length===split.count
        &&split.groups.every(group=>DOMAINS.includes(group)),'OMNI_FEEDBACK_INVALID');
    const present=new Set(split.groups),counts={},losses={};
    if(Array.isArray(observations)||ArrayBuffer.isView(observations)){
        need(observations.length===split.count,'OMNI_FEEDBACK_INVALID');
        for(let i=0;i<observations.length;i++){
            const loss=observations[i];if(loss===null||loss===undefined)continue;
            need(Number.isFinite(loss)&&loss>=0,'OMNI_FEEDBACK_INVALID');const group=split.groups[i];
            counts[group]=(counts[group]??0)+1;losses[group]=(losses[group]??0)*(1-1/counts[group])+loss/counts[group];
        }
    }else{
        need(fields(observations,['counts','losses'])&&observations.counts&&observations.losses
            &&!Array.isArray(observations.counts)&&!Array.isArray(observations.losses)
            &&Object.keys(observations.counts).sort().join('|')===Object.keys(observations.losses).sort().join('|'),'OMNI_FEEDBACK_INVALID');
        for(const group of Object.keys(observations.counts)){
            const count=observations.counts[group],loss=observations.losses[group];
            need(present.has(group)&&Number.isSafeInteger(count)&&count>0&&count<=Math.max(4096,split.count*4096)
                &&Number.isFinite(loss)&&loss>=0,'OMNI_FEEDBACK_INVALID');counts[group]=count;losses[group]=loss;
        }
    }
    const values=Object.values(losses),baseline=values.reduce((sum,value)=>sum+value/values.length,0);
    const focus=Object.fromEntries(Object.keys(losses).map(group=>[group,Math.max(1,Math.min(4,losses[group]/Math.max(.05,baseline)))]));
    return {counts,losses,focus};
}
export function addMaterial(session,text,{vocab=OMNI_VOCAB,context=CONTEXT}={}){
    validateSession(session);checkVocab(vocab);checkContext(context);
    need(typeof text==='string'&&text.trim().length>0&&unicode(text)&&bytes(text)<=MAX_MATERIAL_BYTES,'OMNI_MATERIAL_INVALID');
    const value=normalized(text.trim()),looksRows=/^\s*\{/.test(value)&&/"input"\s*:/.test(value);
    const material={kind:looksRows?'rows':'text',value};
    if(looksRows)material.value=parseRows(value).map(row=>JSON.stringify(row)).join('\n');
    else need(Array.from(value).length>CONTEXT,'OMNI_MATERIAL_TOO_SHORT');
    need(bytes(material.value)<=MAX_MATERIAL_BYTES,'OMNI_MATERIAL_INVALID');
    const duplicate=session.materials.some(old=>old.kind===material.kind&&old.value===material.value);
    if(duplicate)return {session:cloneSession(session),admission:{accepted:false,reason:'ALREADY_PRESENT',kind:material.kind,acceptedExamples:0,stagedExamples:0,evictedMaterials:0,bytes:sessionBytes(session),requiredSymbols:[]}};
    need(session.revision<0xffffffff,'OMNI_REVISION_LIMIT');
    const next=cloneSession(session);next.revision++;next.materials.push(material);let evictedMaterials=0;
    if(next.rsi&&bytes(canonical(next))>MAX_SESSION_BYTES)delete next.rsi;
    if(next.motion&&bytes(canonical(next))>MAX_SESSION_BYTES)delete next.motion;
    if(next.coast&&bytes(canonical(next))>MAX_SESSION_BYTES)delete next.coast;
    while(next.materials.length>MAX_MATERIALS||bytes(canonical(next))>MAX_SESSION_BYTES){need(next.materials.length>1,'OMNI_SESSION_SIZE_INVALID');next.materials.shift();evictedMaterials++;}
    validateSession(next);
    const all=encoded(materialRows(material,context),vocab),unknownInputs=all.reduce((sum,row)=>sum+row.unknownInputs,0),unknownTargets=all.reduce((sum,row)=>sum+row.unknownTarget,0);
    const missing=requiredSymbols({schema:SESSION_SCHEMA,revision:next.revision,materials:[material]},{vocab,context});
    const admissionRows=compile(next,OMNI_VOCAB,context,2048).materials.at(-1),
        filteredHeldoutExamples=admissionRows.all.filter(row=>fixedReserved(context).has(inputKey(row))).length;
    need(admissionRows.accepted.length>0,filteredHeldoutExamples===admissionRows.all.length?'OMNI_MATERIAL_HELDOUT_ONLY':'OMNI_MATERIAL_NO_NEW_EXAMPLES');
    const admitted=new Set(admissionRows.accepted),kept=new Set(admissionRows.all.flatMap((row,i)=>admitted.has(row)?[i]:[]));
    return {session:next,admission:{accepted:true,kind:material.kind,stagedExamples:all.length,
        acceptedExamples:all.filter((row,i)=>kept.has(i)&&!row.unknownTarget&&row.input.some(token=>token!==0)).length,
        representable:unknownInputs===0&&unknownTargets===0,unknownInputs,unknownTargets,requiredSymbols:missing,
        filteredHeldoutExamples,trainingExamples:admissionRows.accepted.length,evictedMaterials,bytes:sessionBytes(next)}};
}
export function encodeInput(value,model){
    checkVocab(model?.vocab);checkContext(model.context);
    let structured=typeof value!=='string';
    if(typeof value==='string'){
        need(value.length<=4096,'OMNI_INPUT_SIZE_INVALID');const trimmed=value.trim();
        if(/^\s*\[\s*"/.test(trimmed)||/^\s*\{\s*"input"\s*:/.test(trimmed)){
            try{value=JSON.parse(trimmed);structured=true;}catch{need(false,'OMNI_INPUT_JSON_INVALID');}
        }else value=Array.from(normalized(value)).slice(-model.context);
    }
    if(value&&typeof value==='object'&&!Array.isArray(value)){need(fields(value,['input']),'OMNI_INPUT_FIELDS_INVALID');value=value.input;}
    need(Array.isArray(value)&&value.length>0&&(structured?value.length>=CONTEXT&&value.length<=model.context:value.length<=model.context)&&value.every(symbol),'OMNI_INPUT_INVALID');
    const input=value.map(normalized).slice(-model.context),tokens=[...Array(model.context-input.length).fill(' '),...input],indices=new Map(model.vocab.map((token,i)=>[token,i]));
    need(input.some(token=>(indices.get(compatible(token,model.vocab))??0)!==0),'OMNI_INPUT_UNREPRESENTABLE');
    const out=Uint16Array.from(tokens,token=>indices.get(compatible(token,model.vocab))??0);
    return out;
}
export function encodeObservation(value,model){
    const structured=typeof value!=='string'||/^\s*(?:\[\s*"|\{\s*"input"\s*:)/.test(value.trim());
    if(structured)return {input:encodeInput(value,model),append:false};
    checkVocab(model?.vocab);checkContext(model.context);
    need(value.length<=4096,'OMNI_INPUT_SIZE_INVALID');const tokens=Array.from(normalized(value)).slice(-model.context);
    need(tokens.length>0&&tokens.every(symbol),'OMNI_INPUT_INVALID');const indices=new Map(model.vocab.map((token,i)=>[token,i]));
    const input=Uint16Array.from(tokens,token=>indices.get(compatible(token,model.vocab))??0);
    need(input.some(token=>token!==0),'OMNI_INPUT_UNREPRESENTABLE');return {input,append:true};
}
