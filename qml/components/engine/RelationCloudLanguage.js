/* Small geometric character predictor. Geometry enters the trained numerical
 * dependency, not just its display: learned pair fields generate input weights
 * and modulate readout weights. Hidden width is independent of context/vocab.
 * This is a bounded CPU research model, not an LLM or a free-compute claim. */
import * as Scene from './RelationCloudLanguageScene.js';

export const MODEL_SCHEMA='gg.cloud-language.model.v1';
export const SCENE_MODEL_SCHEMA='gg.cloud-language.model.v2';
export const DATASET_SCHEMA='gg.cloud-language.dataset.v1';
export const FEATURES=8,MAX_HIDDEN=1024,MAX_VOCAB=64,MAX_CONTEXT=8;
export const ARRAY_FIELDS=['input','hiddenBias','output','outputBias','generator','positions','velocities'];
const PARAM_FIELDS=ARRAY_FIELDS.slice(0,5),UNK='�';
const nowDefault=()=>globalThis.performance?.now?.()??Date.now();
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
const int=(x,a,b,code)=>{need(Number.isInteger(x)&&x>=a&&x<=b,code);return x;};
function finite(x,a,b,code){need(Number.isFinite(x)&&x>=a&&x<=b,code);return x;}
function vocabulary(v){
    need(Array.isArray(v)&&v.length>=2&&v.length<=MAX_VOCAB&&v[0]===UNK,'LANGUAGE_VOCAB_INVALID');
    const seen=new Set();for(const c of v){need(typeof c==='string'&&Array.from(c).length===1
        &&!(c.codePointAt(0)>=0xd800&&c.codePointAt(0)<=0xdfff)&&!seen.has(c),'LANGUAGE_VOCAB_INVALID');seen.add(c);}return v;
}
function random(state){state.value=(state.value+0x6d2b79f5)>>>0;let t=Math.imul(state.value^(state.value>>>15),1|state.value);t^=t+Math.imul(t^(t>>>7),61|t);return ((t^(t>>>14))>>>0)/4294967296;}
function normalized(p,scale=1){const n=Math.hypot(...p);return p.map(x=>n>scale?x*scale/n:x);}
function shape(m){return {input:m.hidden*m.context*FEATURES,hiddenBias:m.hidden,output:m.vocab.length*m.hidden,
    outputBias:m.vocab.length,generator:FEATURES,positions:m.hidden*3,velocities:m.hidden*3};}
export function validateModel(m){
    need(m&&typeof m==='object'&&!Array.isArray(m),'LANGUAGE_MODEL_INVALID');
    const bound=m.schema===SCENE_MODEL_SCHEMA;
    const fields=['schema','vocab','context','hidden','seed','rng','steps',...ARRAY_FIELDS,...(bound?['scene']:[])].sort();
    need(Object.keys(m).sort().join('|')===fields.join('|')&&(m.schema===MODEL_SCHEMA||bound),'LANGUAGE_MODEL_FIELDS_INVALID');
    vocabulary(m.vocab);int(m.context,1,MAX_CONTEXT,'LANGUAGE_CONTEXT_INVALID');int(m.hidden,4,MAX_HIDDEN,'LANGUAGE_HIDDEN_INVALID');
    for(const k of ['seed','rng','steps'])int(m[k],0,0xffffffff,'LANGUAGE_COUNTER_INVALID');
    const arrays=shape(m),buffers=new Set();
    for(const k of ARRAY_FIELDS){const a=m[k];need(a instanceof Float32Array&&a.length===arrays[k],'LANGUAGE_ARRAY_INVALID');
        need(!buffers.has(a.buffer),'LANGUAGE_ARRAY_ALIAS');buffers.add(a.buffer);for(const x of a)finite(x,-64,64,'LANGUAGE_PARAMETER_INVALID');}
    for(const key of ['positions','velocities'])for(let i=0;i<m.hidden;i++)need(Math.hypot(...m[key].subarray(i*3,i*3+3))<=1.00001,'LANGUAGE_GEOMETRY_INVALID');
    if(bound){Scene.validateScene(m.scene);for(const field of Scene.GEOMETRY_ARRAY_FIELDS)need(!buffers.has(m.scene.geometry[field].buffer),'LANGUAGE_ARRAY_ALIAS');const observed=Scene.captureOperands(m.scene,m);
        for(let i=0;i<m.hidden*3;i++)need(Object.is(m.positions[i],observed.hiddenPositions[i])&&Object.is(m.velocities[i],observed.hiddenVelocities[i]),'LANGUAGE_SHARED_GEOMETRY_MISMATCH');}
    return m;
}
export function cloneModel(m){validateModel(m);const out={...m,vocab:[...m.vocab]};for(const k of ARRAY_FIELDS)out[k]=m[k].slice();if(m.scene)out.scene=Scene.cloneScene(m.scene);return out;}
// Appending symbol roles keeps old learned arrays and old operand point IDs.
// New output rows start inactive; existing logits are unchanged (softmax gains
// extra categories). No training counter or RNG is reset by this expansion.
export function extendVocabulary(original,symbols){
    validateModel(original);need(Array.isArray(symbols),'LANGUAGE_VOCAB_INVALID');
    const vocab=[...original.vocab];for(const token of symbols)if(!vocab.includes(token))vocab.push(token);
    vocabulary(vocab);const out=cloneModel(original);
    if(vocab.length===out.vocab.length)return out;
    need(!!out.scene,'LANGUAGE_VOCAB_REQUIRES_SHARED_SCENE');
    const old=out.vocab.length,h=out.hidden;
    if(!out.scene.roles)out.scene.roles={schema:'gg.cloud-language.roles.v1',baseVocab:old,
        hiddenBank:Math.min(MAX_HIDDEN,out.scene.geometry.count-(out.context+1)*old)};
    out.vocab=vocab;out.output=new Float32Array(vocab.length*h);out.output.set(original.output);
    out.outputBias=new Float32Array(vocab.length);out.outputBias.fill(-12);out.outputBias.set(original.outputBias);
    return validateModel(out);
}
export function createModel(vocab,{context=4,hidden=16,seed=20261204}={}){
    vocabulary(vocab);int(context,1,MAX_CONTEXT,'LANGUAGE_CONTEXT_INVALID');int(hidden,4,MAX_HIDDEN,'LANGUAGE_HIDDEN_INVALID');int(seed,0,0xffffffff,'LANGUAGE_COUNTER_INVALID');
    const m={schema:MODEL_SCHEMA,vocab:[...vocab],context,hidden,seed,rng:seed,steps:0};for(const [k,n] of Object.entries(shape(m)))m[k]=new Float32Array(n);
    const r={value:seed};for(let i=0;i<m.input.length;i++)m.input[i]=(random(r)-.5)*.8;
    for(let i=0;i<m.output.length;i++)m.output[i]=(random(r)-.5)*.5/Math.sqrt(hidden);
    m.generator.set([.15,.05,-.03,.04,.02,.1,-.05,.08]);
    for(let i=0;i<hidden;i++){
        const z=2*random(r)-1,a=2*Math.PI*random(r),radius=.85*Math.cbrt(random(r));
        m.positions.set([radius*Math.sqrt(1-z*z)*Math.cos(a),radius*Math.sqrt(1-z*z)*Math.sin(a),radius*z],i*3);
        m.velocities.set([(random(r)-.5)*.3,(random(r)-.5)*.3,(random(r)-.5)*.3],i*3);
    }
    m.rng=r.value;return validateModel(m);
}
export function builtinCorpus(){
    // Self-authored small grammar. Splits contain different complete sentences;
    // shared letters/grammar are intentional, not disjoint-character testing.
    const train=[
        'solen lyser över sjön. vinden rör vattnet. fågeln flyger över skogen.',
        'barnet ser en röd båt. båten går över sjön. hunden går nära barnet.',
        'katten sover i huset. huset står nära skogen. regnet faller över taket.',
        'en liten fågel ser solen. en stor hund ser båten. ett barn hör vinden.',
        'vinden rör träden. solen värmer huset. regnet fyller sjön.',
        'en röd fågel flyger. en liten katt sover. en stor båt går över vattnet.',
        'barnet går till huset. hunden går till båten. katten ser en fågel.',
        'sjön är blå. båten är röd. skogen är grön. vinden är varm.',
        'när solen lyser går barnet ut. när regnet faller sover katten inne.',
        'fågeln hör vinden i skogen. barnet hör regnet i huset.'
    ].join('\n');
    const validation=['en liten hund går nära sjön. barnet ser en blå båt.',
        'när vinden rör träden flyger fågeln över huset.',
        'regnet faller över skogen. katten sover nära barnet.'].join('\n');
    const test=['en stor fågel flyger över sjön. solen värmer den röda båten.',
        'barnet hör vinden nära huset. en liten katt ser regnet.'].join('\n');
    return {name:'Egen svensk minigrammatik',train,validation,test};
}
export function swedishPracticeCorpus(){
    // Original practice material. Each stage has separate complete sentences;
    // the combined training text defines one alphabet for every later stage.
    // The test text is never consulted by training or by growth selection.
    const stages=[{
        name:'vardag och beskrivningar',
        train:[
            'jag läser en bok. du skriver en rad. vi övar svenska varje dag.',
            'en stol står vid bordet. en lampa lyser över boken. rummet är ljust.',
            'på morgonen äter vi frukost. på kvällen dricker vi vatten och vilar.',
            'katten är liten och hunden är stor. den gröna dörren är öppen.',
            'maria går till skolan. ali väntar vid huset. de går hem tillsammans.',
            'frågan börjar med varför. svaret börjar med därför. vi läser långsamt.',
            'ett äpple ligger i skålen. två päron ligger på bordet. tre barn delar frukten.',
            'jag ser blått, grönt och rött. du hör regnet. vi känner den varma vinden.',
            'tal skrivs 0, 1, 2, 3, 4, 5, 6, 7, 8 och 9. ett exempel är: vad ser du?',
            'jag ser en fågel. fågeln flyger över sjön. träden växer nära vattnet.'
        ],
        validation:['du läser vid bordet medan lampan lyser. vi skriver en fråga om den lilla katten.',
            'två barn går hem på kvällen. i skålen ligger ett grönt päron.'],
        test:['ali läser en bok i det ljusa rummet. maria ser tre fåglar nära skolan.',
            'på bordet står vatten och frukt. varför är dörren öppen?']
    },{
        name:'ordning, orsaker och jämförelser',
        train:[
            'först läser jag frågan. sedan tänker jag. till sist skriver jag ett svar.',
            'om det regnar tar vi en jacka. om solen lyser kan vi sitta ute.',
            'vattnet rinner nedåt eftersom marken lutar. en tom kopp kan fyllas med vatten.',
            'en vecka har sju dagar. måndag kommer före tisdag. fredag kommer efter torsdag.',
            'en timme har sextio minuter. en minut har sextio sekunder. en dag har tjugofyra timmar.',
            'tre är större än två. två är mindre än fyra. fem och fem blir tio.',
            'vi jämför samma sak två gånger. om svaret ändras undersöker vi varför.',
            'det som händer först kan påverka det som händer sedan. ett påstående behöver stöd.',
            'bröd bakas av deg. ett frö behöver vatten för att växa. trädet ger skugga.',
            'fråga: vad kommer efter ett? svar: två. fråga: vad kommer före tre? svar: två.'
        ],
        validation:['först skriver du en fråga och sedan läser jag den. när det regnar väntar vi inne.',
            'en minut är kortare än en timme. fyra är större än tre men mindre än fem.'],
        test:['om marken lutar rinner vattnet nedåt. efter måndag kommer tisdag.',
            'vi söker stöd för svaret innan vi bestämmer oss. två och tre blir fem.']
    },{
        name:'information, kontroll och minne',
        train:[
            'information kan beskrivas med symboler. en symbol får mening genom en bestämd regel.',
            'ett minne bevarar ett tillstånd. en beräkning ändrar ett tillstånd enligt regler.',
            'en punkt har ett läge i rummet. två punkter har ett avstånd och en riktning mellan sig.',
            'när en punkt flyttas ändras dess relation till andra punkter. vi mäter det nya läget.',
            'ett litet nät kan lära enkla mönster. träning ändrar vikter för att minska ett mätbart fel.',
            'vi tränar med en text och validerar med en annan. slutprovet används bara för utvärdering.',
            'en större modell behöver prövas. fler neuroner hjälper bara om resultatet blir bättre.',
            'vi sparar parametrar och slumpgeneratorns tillstånd. när filen laddas kan träningen fortsätta.',
            'en kontroll jämför samma arbete med samma indata. tid och minne mäts var för sig.',
            'en hypotes är ett förslag som kan undersökas. ett försök kan stödja eller försvaga hypotesen.'
        ],
        validation:['två lägen kan jämföras genom avstånd och riktning. vi mäter modellens fel på separat text.',
            'en sparad fil innehåller tillståndet. fler punkter behöver ge en mätbar förbättring.'],
        test:['ett experiment behöver tydliga regler och en jämförbar kontroll. vi läser tillståndet ur minnet.',
            'träningen fortsätter efter att parametrarna har laddats. resultatet jämförs med ny text.']
    }].map(stage=>({...stage,train:stage.train.join('\n'),validation:stage.validation.join('\n'),test:stage.test.join('\n')}));
    return {name:'Egna svenska övningar · tre steg',stages,train:stages.map(s=>s.train).join('\n'),
        validation:stages.map(s=>s.validation).join('\n'),test:stages.map(s=>s.test).join('\n')};
}
function splitExamples(text,vocab,context,maxExamples){
    const chars=Array.from(text),map=new Map(vocab.map((c,i)=>[c,i])),count=Math.min(maxExamples,chars.length-context);
    need(count>=8,'LANGUAGE_TEXT_TOO_SHORT');const contexts=new Uint16Array(count*context),targets=new Uint16Array(count);
    // Evenly sample a bounded number of windows across the whole supplied split.
    const available=chars.length-context;
    for(let j=0;j<count;j++){const at=Math.floor(j*available/count);for(let k=0;k<context;k++)contexts[j*context+k]=map.get(chars[at+k])??0;targets[j]=map.get(chars[at+context])??0;}
    return {contexts,targets,count,context,vocab:[...vocab]};
}
export function prepareDataset({train,validation,test=''},{context=4,maxExamples=2048,vocab:providedVocab=null}={}){
    int(context,1,MAX_CONTEXT,'LANGUAGE_CONTEXT_INVALID');int(maxExamples,8,4096,'LANGUAGE_EXAMPLE_BUDGET_INVALID');
    for(const [k,s] of Object.entries({train,validation,test}))need(typeof s==='string'&&s.length<=(k==='train'?32768:16384),'LANGUAGE_TEXT_INVALID');
    need(train.trim()!==validation.trim()&&(!test||test.trim()!==train.trim()&&test.trim()!==validation.trim()),'LANGUAGE_SPLIT_LEAK');
    const vocab=providedVocab?[...vocabulary(providedVocab)]:[UNK,...[...new Set(Array.from(train).filter(c=>c!==UNK))].sort()];vocabulary(vocab);
    return {schema:DATASET_SCHEMA,vocab,context,train:splitExamples(train,vocab,context,maxExamples),
        validation:splitExamples(validation,vocab,context,maxExamples),test:test?splitExamples(test,vocab,context,maxExamples):null,
        sourceLengths:{train:Array.from(train).length,validation:Array.from(validation).length,test:Array.from(test).length}};
}
function checkSplit(m,s){
    need(s&&Number.isInteger(s.count)&&s.count>=8&&s.count<=4096&&s.context===m.context&&Array.isArray(s.vocab)
        &&s.vocab.join('')===m.vocab.join('')&&s.contexts instanceof Uint16Array&&s.contexts.length===s.count*m.context
        &&s.targets instanceof Uint16Array&&s.targets.length===s.count,'LANGUAGE_SPLIT_INVALID');
    for(const a of [s.contexts,s.targets])for(const x of a)need(x<m.vocab.length,'LANGUAGE_TOKEN_INVALID');return s;
}
function checkDataset(m,d){need(d?.schema===DATASET_SCHEMA&&d.context===m.context&&d.vocab.join('')===m.vocab.join(''),'LANGUAGE_DATASET_INVALID');checkSplit(m,d.train);checkSplit(m,d.validation);return d;}
function tokenIndices(m,context){
    if(typeof context==='string'){const map=new Map(m.vocab.map((c,i)=>[c,i])),chars=Array.from(context).slice(-m.context),out=new Uint16Array(m.context);
        chars.forEach((c,j)=>out[m.context-chars.length+j]=map.get(c)??0);return out;}
    need((Array.isArray(context)||context instanceof Uint16Array)&&context.length===m.context,'LANGUAGE_PROMPT_INVALID');
    const out=Uint16Array.from(context);for(let i=0;i<context.length;i++)int(context[i],0,m.vocab.length-1,'LANGUAGE_TOKEN_INVALID');return out;
}
function node(token,slot,vocabSize,context){
    const z=context===0?.12*Math.sin(token*1.7):-.8+1.6*(slot+.5)/context;
    const a=(token+1)*Math.PI*(3-Math.sqrt(5))+(slot+1)*.719;
    const radius=(.3+.65*(token+.5)/vocabSize)*Math.sqrt(1-z*z);
    return {p:[radius*Math.cos(a),radius*Math.sin(a),z],v:[.09*Math.sin(token+slot),.08*Math.cos(2*token-slot),.03*(slot-1.5)]};
}
function pair(p,v,q,u,out,offset=0){
    const dx=p[0]-q[0],dy=p[1]-q[1],dz=p[2]-q[2],vx=v[0]-u[0],vy=v[1]-u[1],vz=v[2]-u[2];
    out[offset]=1;out[offset+1]=dx;out[offset+2]=dy;out[offset+3]=dz;
    out[offset+4]=(dx*dx+dy*dy+dz*dz)/4;out[offset+5]=p[0]*q[0]+p[1]*q[1]+p[2]*q[2];
    out[offset+6]=vx*dx+vy*dy+vz*dz;out[offset+7]=v[0]*u[0]+v[1]*u[1]+v[2]*u[2];return out;
}
function geometry(m){
    const h=m.hidden,v=m.vocab.length,k=m.context,bound=m.scene?Scene.captureOperands(m.scene,m):null;
    const input=bound?.input??Array.from({length:k*v},(_,i)=>node(i%v,Math.floor(i/v),v,k));
    const output=bound?.output??Array.from({length:v},(_,i)=>node(i,-1,v,0)),features=new Float64Array(v*h*FEATURES);
    for(let j=0;j<v;j++)for(let i=0;i<h;i++)pair(m.positions.subarray(i*3,i*3+3),m.velocities.subarray(i*3,i*3+3),output[j].p,output[j].v,features,(j*h+i)*FEATURES);
    return {input,output,features,feature:new Float64Array(FEATURES)};
}
function readout(m,g){
    const n=m.output.length,weights=new Float64Array(n),scales=new Float64Array(n),tanh=new Float64Array(n);
    for(let at=0;at<n;at++){let z=0;for(let d=0;d<FEATURES;d++)z+=m.generator[d]*g.features[at*FEATURES+d];
        tanh[at]=Math.tanh(z);scales[at]=1+.25*tanh[at];weights[at]=m.output[at]*scales[at];}
    return {weights,scales,tanh};
}
function compute(m,tokens,g,r){
    const h=m.hidden,v=m.vocab.length,k=m.context,hidden=new Float64Array(h),logits=Float64Array.from(m.outputBias);
    for(let i=0;i<h;i++){
        let a=m.hiddenBias[i];const p=m.positions.subarray(i*3,i*3+3),velocity=m.velocities.subarray(i*3,i*3+3);
        for(let slot=0;slot<k;slot++){const q=g.input[slot*v+tokens[slot]],f=pair(p,velocity,q.p,q.v,g.feature),base=(i*k+slot)*FEATURES;
            for(let d=0;d<FEATURES;d++)a+=m.input[base+d]*f[d]/k;}
        hidden[i]=Math.tanh(a);
    }
    for(let j=0;j<v;j++)for(let i=0;i<h;i++)logits[j]+=r.weights[j*h+i]*hidden[i];
    const max=Math.max(...logits),probabilities=Float64Array.from(logits,x=>Math.exp(x-max)),sum=probabilities.reduce((a,b)=>a+b,0);
    for(let j=0;j<v;j++)probabilities[j]/=sum;
    let best=0;for(let j=1;j<v;j++)if(probabilities[j]>probabilities[best])best=j;
    return {hidden,logits,probabilities,tokenIndices:tokens,next:m.vocab[best]};
}
export function forward(m,context){validateModel(m);const g=geometry(m);return compute(m,tokenIndices(m,context),g,readout(m,g));}
function evaluateInternal(m,s,g){
    const r=readout(m,g);let loss=0,correct=0,unknown=0;
    for(let j=0;j<s.count;j++){const f=compute(m,s.contexts.subarray(j*m.context,(j+1)*m.context),g,r),t=s.targets[j];
        loss-=Math.log(Math.max(1e-300,f.probabilities[t]));correct+=f.next===m.vocab[t]?1:0;unknown+=t===0?1:0;}
    return {loss:loss/s.count,accuracy:correct/s.count,examples:s.count,unknownTargets:unknown};
}
export function evaluate(m,s){validateModel(m);checkSplit(m,s);return evaluateInternal(m,s,geometry(m));}
// Every long async path shares one admission clock. A completed metric always
// covers its full split; partial passes return null rather than a partial mean
// that could be mistaken for a full validation result.
function operationClock(o){const began=o.now();return {o,began,deadline:began+o.budgetMs,lastYield:began,activeBegan:began,cpuMs:0,yields:0};}
async function checkpoint(c){
    cancelled(c.o);let stamp=c.o.now();if(stamp>=c.deadline)return false;
    if(stamp-c.lastYield>=c.o.sliceMs){
        c.cpuMs+=Math.max(0,stamp-c.activeBegan);await c.o.yieldControl();cancelled(c.o);
        stamp=c.o.now();c.activeBegan=c.lastYield=stamp;c.yields++;
    }
    return stamp<c.deadline;
}
function clockResult(c){const ended=c.o.now();return {elapsedMs:ended-c.began,cpuMs:c.cpuMs+Math.max(0,ended-c.activeBegan),yields:c.yields,expired:ended>=c.deadline};}
async function geometryCooperative(m,c){
    if(!await checkpoint(c))return null;
    const h=m.hidden,v=m.vocab.length,k=m.context,input=[],output=[],bound=m.scene?Scene.captureOperands(m.scene,m):null;
    for(let i=0;i<k*v;i++){input.push(bound?bound.input[i]:node(i%v,Math.floor(i/v),v,k));if((i&31)===31&&!await checkpoint(c))return null;}
    for(let i=0;i<v;i++){output.push(bound?bound.output[i]:node(i,-1,v,0));if((i&31)===31&&!await checkpoint(c))return null;}
    const features=new Float64Array(v*h*FEATURES);
    for(let j=0;j<v;j++)for(let i=0;i<h;i++){
        pair(m.positions.subarray(i*3,i*3+3),m.velocities.subarray(i*3,i*3+3),output[j].p,output[j].v,features,(j*h+i)*FEATURES);
        if(((j*h+i)&31)===31&&!await checkpoint(c))return null;
    }
    return await checkpoint(c)?{input,output,features,feature:new Float64Array(FEATURES)}:null;
}
async function readoutCooperative(m,g,c){
    if(!await checkpoint(c))return null;
    const n=m.output.length,weights=new Float64Array(n),scales=new Float64Array(n),tanh=new Float64Array(n);
    for(let at=0;at<n;at++){let z=0;for(let d=0;d<FEATURES;d++)z+=m.generator[d]*g.features[at*FEATURES+d];
        tanh[at]=Math.tanh(z);scales[at]=1+.25*tanh[at];weights[at]=m.output[at]*scales[at];
        if((at&63)===63&&!await checkpoint(c))return null;
    }
    return await checkpoint(c)?{weights,scales,tanh}:null;
}
async function scoreCooperative(m,s,g,c,{hard=false}={}){
    const r=await readoutCooperative(m,g,c);let loss=0,correct=0,unknown=0,worst=-Infinity,chosen=0,completedExamples=0;
    if(r)for(let j=0;j<s.count;j++){
        if(!await checkpoint(c))break;
        const f=compute(m,s.contexts.subarray(j*m.context,(j+1)*m.context),g,r),t=s.targets[j],error=-Math.log(Math.max(1e-300,f.probabilities[t]));
        loss+=error;correct+=f.next===m.vocab[t]?1:0;unknown+=t===0?1:0;completedExamples++;
        if(hard&&error>worst){worst=error;chosen=j;}
    }
    const complete=completedExamples===s.count&&await checkpoint(c);
    return {metric:complete?{loss:loss/s.count,accuracy:correct/s.count,examples:s.count,unknownTargets:unknown}:null,
        completedExamples,hardContext:complete&&hard?s.contexts.slice(chosen*m.context,(chosen+1)*m.context):null};
}
export async function evaluateAsync(m,s,options={}){
    const o=trainOptions(options),c=operationClock(o);validateModel(m);checkSplit(m,s);cancelled(o);
    const g=await geometryCooperative(m,c),value=g?await scoreCooperative(m,s,g,c):{metric:null,completedExamples:0};
    const time=clockResult(c),complete=!!value.metric&&!time.expired;
    return {status:complete?'PASS':'BUDGET',complete,loss:complete?value.metric.loss:null,accuracy:complete?value.metric.accuracy:null,
        examples:s.count,totalExamples:s.count,completedExamples:value.completedExamples,unknownTargets:complete?value.metric.unknownTargets:null,
        elapsedMs:time.elapsedMs,cpuMs:time.cpuMs,yields:time.yields};
}
function gradients(m){return Object.fromEntries(PARAM_FIELDS.map(k=>[k,new Float64Array(m[k].length)]));}
function accumulate(m,s,indices,g,r,gradient){
    const h=m.hidden,v=m.vocab.length,k=m.context,raw=new Float64Array(v*h),dh=new Float64Array(h);let loss=0;
    for(const index of indices){
        const tokens=s.contexts.subarray(index*k,(index+1)*k),f=compute(m,tokens,g,r),target=s.targets[index];
        loss-=Math.log(Math.max(1e-300,f.probabilities[target]));dh.fill(0);
        for(let j=0;j<v;j++){
            const delta=f.probabilities[j]-(j===target?1:0);gradient.outputBias[j]+=delta;
            for(let i=0;i<h;i++){const at=j*h+i;raw[at]+=delta*f.hidden[i];dh[i]+=delta*r.weights[at];}
        }
        for(let i=0;i<h;i++){
            const delta=dh[i]*(1-f.hidden[i]*f.hidden[i]);gradient.hiddenBias[i]+=delta;
            for(let slot=0;slot<k;slot++){
                const q=g.input[slot*v+tokens[slot]],features=pair(m.positions.subarray(i*3,i*3+3),m.velocities.subarray(i*3,i*3+3),q.p,q.v,g.feature),base=(i*k+slot)*FEATURES;
                for(let d=0;d<FEATURES;d++)gradient.input[base+d]+=delta*features[d]/k;
            }
        }
    }
    for(let at=0;at<raw.length;at++){
        gradient.output[at]+=raw[at]*r.scales[at];const z=raw[at]*m.output[at]*.25*(1-r.tanh[at]*r.tanh[at]);
        for(let d=0;d<FEATURES;d++)gradient.generator[d]+=z*g.features[at*FEATURES+d];
    }
    return loss/indices.length;
}
export function lossAndGradient(m,s,index=0){
    validateModel(m);checkSplit(m,s);int(index,0,s.count-1,'LANGUAGE_EXAMPLE_INVALID');const g=geometry(m),gradient=gradients(m);
    return {loss:accumulate(m,s,[index],g,readout(m,g),gradient),gradients:gradient};
}
function trainOptions(options){
    const o={updates:200,batchSize:16,learningRate:.08,budgetMs:10000,sliceMs:4,now:nowDefault,
        yieldControl:()=>new Promise(resolve=>setTimeout(resolve,0)),isCancelled:()=>false,onProgress:()=>{},...options};
    int(o.updates,1,2000,'LANGUAGE_UPDATE_BUDGET_INVALID');int(o.batchSize,1,64,'LANGUAGE_BATCH_INVALID');
    finite(o.learningRate,.00001,1,'LANGUAGE_RATE_INVALID');finite(o.budgetMs,1,30000,'LANGUAGE_TIME_BUDGET_INVALID');finite(o.sliceMs,.1,20,'LANGUAGE_SLICE_INVALID');
    for(const key of ['now','yieldControl','isCancelled','onProgress'])need(typeof o[key]==='function','LANGUAGE_CALLBACK_INVALID');return o;
}
function cancelled(o){if(o.isCancelled())throw new Error('LANGUAGE_CANCELLED');}
async function accumulateCooperative(m,s,indices,g,r,gradient,c){
    const h=m.hidden,v=m.vocab.length,k=m.context,raw=new Float64Array(v*h),dh=new Float64Array(h);let loss=0;
    for(const index of indices){
        if(!await checkpoint(c))return null;
        const tokens=s.contexts.subarray(index*k,(index+1)*k),f=compute(m,tokens,g,r),target=s.targets[index];
        loss-=Math.log(Math.max(1e-300,f.probabilities[target]));dh.fill(0);
        for(let j=0;j<v;j++){
            const delta=f.probabilities[j]-(j===target?1:0);gradient.outputBias[j]+=delta;
            for(let i=0;i<h;i++){const at=j*h+i;raw[at]+=delta*f.hidden[i];dh[i]+=delta*r.weights[at];}
        }
        for(let i=0;i<h;i++){
            const delta=dh[i]*(1-f.hidden[i]*f.hidden[i]);gradient.hiddenBias[i]+=delta;
            for(let slot=0;slot<k;slot++){
                const q=g.input[slot*v+tokens[slot]],features=pair(m.positions.subarray(i*3,i*3+3),m.velocities.subarray(i*3,i*3+3),q.p,q.v,g.feature),base=(i*k+slot)*FEATURES;
                for(let d=0;d<FEATURES;d++)gradient.input[base+d]+=delta*features[d]/k;
            }
        }
    }
    for(let at=0;at<raw.length;at++){
        gradient.output[at]+=raw[at]*r.scales[at];const z=raw[at]*m.output[at]*.25*(1-r.tanh[at]*r.tanh[at]);
        for(let d=0;d<FEATURES;d++)gradient.generator[d]+=z*g.features[at*FEATURES+d];
        if((at&63)===63&&!await checkpoint(c))return null;
    }
    return await checkpoint(c)?loss/indices.length:null;
}
export async function trainAsync(original,dataset,options={}){
    const o=trainOptions(options),c=operationClock(o);validateModel(original);checkDataset(original,dataset);cancelled(o);
    need(original.steps<=0xffffffff-o.updates,'LANGUAGE_STEP_COUNTER_LIMIT');
    const model=cloneModel(original),g=await geometryCooperative(model,c),gradient=g?gradients(model):null,state={value:model.rng};
    const before={train:null,validation:null},after={train:null,validation:null};
    let updates=0,trainedExamples=0,status='PASS',stage='geometry';const history=[];
    if(g){stage='before-train';before.train=(await scoreCooperative(model,dataset.train,g,c)).metric;
        if(before.train){stage='before-validation';before.validation=(await scoreCooperative(model,dataset.validation,g,c)).metric;}}
    if(!before.train||!before.validation)status='BUDGET';
    for(let step=0;status==='PASS'&&step<o.updates;step++){
        stage='training';if(!await checkpoint(c)){status='BUDGET';break;}
        for(const k of PARAM_FIELDS)gradient[k].fill(0);
        const priorRng=state.value;
        const indices=Array.from({length:o.batchSize},()=>Math.floor(random(state)*dataset.train.count));
        const r=await readoutCooperative(model,g,c),loss=r?await accumulateCooperative(model,dataset.train,indices,g,r,gradient,c):null;
        if(loss===null){state.value=priorRng;status='BUDGET';break;}let norm=0;
        for(const k of PARAM_FIELDS)for(const x of gradient[k])norm+=(x/o.batchSize)**2;
        const scale=Math.min(1,5/Math.max(1e-12,Math.sqrt(norm))),rate=o.learningRate/(1+.0002*model.steps);
        for(const k of PARAM_FIELDS)for(let i=0;i<model[k].length;i++)model[k][i]=Math.max(-16,Math.min(16,model[k][i]-rate*gradient[k][i]/o.batchSize*scale));
        model.steps++;updates++;trainedExamples+=o.batchSize;
        if(step===0||(step+1)%25===0||step+1===o.updates){history.push({updates,loss});o.onProgress({updates,loss,hidden:model.hidden,model,sample:snapshotInternal(model,dataset.train.contexts.subarray(indices[0]*model.context,(indices[0]+1)*model.context),g)});}
    }
    model.rng=state.value;cancelled(o);
    if(updates){stage='after-train';after.train=(await scoreCooperative(model,dataset.train,g,c)).metric;
        if(after.train){stage='after-validation';after.validation=(await scoreCooperative(model,dataset.validation,g,c)).metric;}}
    else {after.train=before.train;after.validation=before.validation;}
    cancelled(o);validateModel(model);const time=clockResult(c);if(time.expired||!after.train||!after.validation)status='BUDGET';
    return {status,model,before,after,selectedMetrics:after,metricsComplete:!!after.train&&!!after.validation,stage,updates,trainedExamples,
        elapsedMs:time.elapsedMs,cpuMs:time.cpuMs,yields:time.yields,history,
        workingBytes:(gradient?Object.values(gradient).reduce((n,a)=>n+a.byteLength,0):0)+(g?.features.byteLength||0)+model.output.length*32,
        optimizer:'bounded minibatch SGD; RNG and update count retained'};
}
export function expandModel(original,add,{contextTokens=null}={}){
    validateModel(original);int(add,1,MAX_HIDDEN-original.hidden,'LANGUAGE_GROWTH_LIMIT');const old=original.hidden,hidden=old+add,v=original.vocab.length,k=original.context;
    const m={...original,vocab:[...original.vocab],hidden,...(original.scene?{scene:Scene.cloneScene(original.scene)}:{})};for(const [field,n] of Object.entries(shape(m)))m[field]=new Float32Array(n);
    for(const field of ['input','hiddenBias','generator','positions','velocities','outputBias'])m[field].set(original[field]);
    for(let j=0;j<v;j++)m.output.set(original.output.subarray(j*old,(j+1)*old),j*hidden);
    const state={value:(original.rng^Math.imul(hidden,0x9e3779b9)^original.steps)>>>0};
    const tokens=contextTokens?tokenIndices(original,contextTokens):new Uint16Array(k),center=[0,0,0],velocity=[0,0,0];
    const shared=original.scene?Scene.captureOperands(original.scene,m):null;
    for(let slot=0;slot<k;slot++){const q=shared?shared.input[slot*v+tokens[slot]]:node(tokens[slot],slot,v,k);for(let d=0;d<3;d++){center[d]+=q.p[d]/k;velocity[d]+=q.v[d]/k;}}
    for(let i=old;i<hidden;i++){
        m.positions.set(normalized(center.map(x=>x+(random(state)-.5)*.65),.98),i*3);
        m.velocities.set(normalized(velocity.map(x=>x+(random(state)-.5)*.2),.9),i*3);
        for(let j=0;j<k*FEATURES;j++)m.input[i*k*FEATURES+j]=(random(state)-.5)*1.8;
        m.hiddenBias[i]=(random(state)-.5)*.2;
    }
    if(shared){m.positions.set(shared.hiddenPositions);m.velocities.set(shared.hiddenVelocities);}
    // The added output columns are exactly zero. The existing function and RNG
    // for future minibatch selection therefore survive expansion unchanged.
    return validateModel(m);
}
export async function growCandidateAsync(original,dataset,options={}){
    const {add=8,minDelta=.002,...rest}=options,o=trainOptions(rest);int(add,1,64,'LANGUAGE_GROWTH_SIZE_INVALID');finite(minDelta,0,1,'LANGUAGE_GROWTH_DELTA_INVALID');
    const c=operationClock(o);validateModel(original);checkDataset(original,dataset);cancelled(o);const held=cloneModel(original),initial={train:null,validation:null};
    let controlResult=null,candidateResult=null,stage='geometry';
    const incomplete=(reason,status='BUDGET')=>{const time=clockResult(c);return {status,model:held,accepted:false,reason,added:0,
        before:initial.validation,control:controlResult?.after.validation??null,candidate:candidateResult?.after.validation??null,
        selectedMetrics:initial,stage,updates:(controlResult?.updates||0)+(candidateResult?.updates||0),
        trainedExamples:(controlResult?.trainedExamples||0)+(candidateResult?.trainedExamples||0),elapsedMs:time.elapsedMs,cpuMs:time.cpuMs,yields:time.yields,
        workingBytes:Math.max(controlResult?.workingBytes||0,candidateResult?.workingBytes||0),trainingOrderMatched:false};};
    const hiddenLimit=held.scene?Scene.captureOperands(held.scene,held).capacity:MAX_HIDDEN;
    if(held.hidden>=hiddenLimit)return incomplete(held.scene?'SHARED_SCENE_CAPACITY':'HIDDEN_LIMIT','LIMIT');
    let g=await geometryCooperative(held,c);if(!g)return incomplete('GEOMETRY_BUDGET');
    stage='proposal-training-score';const proposal=await scoreCooperative(held,dataset.train,g,c,{hard:true});initial.train=proposal.metric;
    if(!proposal.metric)return incomplete('PROPOSAL_BUDGET');
    stage='before-validation';initial.validation=(await scoreCooperative(held,dataset.validation,g,c)).metric;g=null;
    if(!initial.validation||!await checkpoint(c))return incomplete('INITIAL_VALIDATION_BUDGET');
    const amount=Math.min(add,hiddenLimit-held.hidden),candidate=expandModel(held,amount,{contextTokens:proposal.hardContext});
    let remaining=c.deadline-o.now();if(remaining<2)return incomplete('UNEQUAL_TRAINING_BUDGET');
    // Child training gets a bounded portion of the one outer deadline. Exclude
    // its awaited wall time from this clock's active CPU interval, then add its
    // measured active work once; both comparisons still use matched updates.
    stage='control';c.cpuMs+=Math.max(0,o.now()-c.activeBegan);
    controlResult=await trainAsync(held,dataset,{...o,budgetMs:Math.max(1,Math.min(30000,remaining/2)),onProgress:event=>o.onProgress({...event,phase:'control'})});
    c.activeBegan=c.lastYield=o.now();c.cpuMs+=controlResult.cpuMs;c.yields+=controlResult.yields||0;cancelled(o);
    remaining=c.deadline-o.now();
    if(controlResult.status!=='PASS'||remaining<1||!controlResult.after.validation)return incomplete('UNEQUAL_TRAINING_BUDGET');
    stage='candidate';c.cpuMs+=Math.max(0,o.now()-c.activeBegan);
    candidateResult=await trainAsync(candidate,dataset,{...o,updates:controlResult.updates,budgetMs:Math.max(1,Math.min(30000,remaining)),onProgress:event=>o.onProgress({...event,phase:'candidate'})});
    c.activeBegan=c.lastYield=o.now();c.cpuMs+=candidateResult.cpuMs;c.yields+=candidateResult.yields||0;cancelled(o);
    const control=controlResult.after.validation,candidateMetric=candidateResult.after.validation,time=clockResult(c);
    const complete=candidateResult.status==='PASS'&&candidateResult.updates===controlResult.updates&&candidateMetric&&!time.expired;
    const accepted=!!(complete&&candidateMetric.loss+minDelta<control.loss&&candidateMetric.loss+minDelta<initial.validation.loss);
    const keepControl=complete&&!accepted&&control.loss<=initial.validation.loss;
    const selected=accepted?candidateResult.model:keepControl?controlResult.model:held;
    return {status:complete?'PASS':'BUDGET',model:selected,accepted,reason:accepted?'VALIDATION_IMPROVED':complete?'NO_VALIDATION_GAIN':'UNEQUAL_TRAINING_BUDGET',
        added:accepted?amount:0,proposedHidden:candidate.hidden,before:initial.validation,control,candidate:candidateMetric,
        selectedMetrics:accepted?candidateResult.after:keepControl?controlResult.after:initial,stage,updates:controlResult.updates+candidateResult.updates,
        trainedExamples:controlResult.trainedExamples+candidateResult.trainedExamples,elapsedMs:time.elapsedMs,cpuMs:time.cpuMs,yields:time.yields,
        workingBytes:Math.max(controlResult.workingBytes,candidateResult.workingBytes),trainingOrderMatched:complete};
}
function snapshotInternal(m,tokens,g){
    const r=readout(m,g),f=compute(m,tokens,g,r),inputPositions=new Float32Array(m.context*3),outputPositions=new Float32Array(m.vocab.length*3),edges=[];
    for(let slot=0;slot<m.context;slot++)inputPositions.set(g.input[slot*m.vocab.length+tokens[slot]].p,slot*3);
    g.output.forEach((n,j)=>outputPositions.set(n.p,j*3));
    const samples=Math.min(32,m.hidden);
    for(let at=0;at<samples;at++){
        const i=Math.floor(at*m.hidden/samples),slot=at%m.context,q=g.input[slot*m.vocab.length+tokens[slot]],features=pair(m.positions.subarray(i*3,i*3+3),m.velocities.subarray(i*3,i*3+3),q.p,q.v,g.feature);
        let w=0;for(let d=0;d<FEATURES;d++)w+=m.input[(i*m.context+slot)*FEATURES+d]*features[d]/m.context;
        edges.push({from:[...q.p],to:Array.from(m.positions.subarray(i*3,i*3+3)),weight:w,kind:'input',source:slot,target:i});
        let best=0;for(let j=1;j<m.vocab.length;j++)if(f.probabilities[j]>f.probabilities[best])best=j;
        edges.push({from:Array.from(m.positions.subarray(i*3,i*3+3)),to:[...g.output[best].p],weight:r.weights[best*m.hidden+i],kind:'output',source:i,target:best});
    }
    return {positions:m.positions.slice(),velocities:m.velocities.slice(),activations:Float32Array.from(f.hidden),inputPositions,outputPositions,
        outputProbabilities:Float32Array.from(f.probabilities),tokenIndices:tokens.slice(),edges,epoch:0};
}
export function snapshot(m,context){validateModel(m);return snapshotInternal(m,tokenIndices(m,context),geometry(m));}
export async function generateAsync(original,prompt,{length=64,temperature=.7,seed=original.rng,budgetMs=5000,sliceMs=4,
    isCancelled=()=>false,onProgress=()=>{},yieldControl=()=>new Promise(r=>setTimeout(r,0)),now=nowDefault}={}){
    validateModel(original);need(typeof prompt==='string'&&Array.from(prompt).length<=4096,'LANGUAGE_PROMPT_INVALID');int(length,1,256,'LANGUAGE_GENERATION_BUDGET_INVALID');
    finite(temperature,0,2,'LANGUAGE_TEMPERATURE_INVALID');int(seed,0,0xffffffff,'LANGUAGE_COUNTER_INVALID');finite(budgetMs,1,30000,'LANGUAGE_TIME_BUDGET_INVALID');
    for(const fn of [isCancelled,onProgress,yieldControl,now])need(typeof fn==='function','LANGUAGE_CALLBACK_INVALID');
    const began=now(),model=cloneModel(original),g=geometry(model),r=readout(model,g),state={value:seed};let text=prompt,generated='',generatedTokens=0,lastYield=began,activeBegan=began,cpuMs=0,status='PASS';
    for(let step=0;step<length;step++){
        if(isCancelled())throw new Error('LANGUAGE_CANCELLED');if(now()-began>=budgetMs){status='BUDGET';break;}
        const f=compute(model,tokenIndices(model,text),g,r);let chosen=0;
        if(temperature===0){for(let j=1;j<f.probabilities.length;j++)if(f.probabilities[j]>f.probabilities[chosen])chosen=j;}
        else{const max=Math.max(...f.logits),p=Float64Array.from(f.logits,x=>Math.exp((x-max)/temperature)),sum=p.reduce((a,b)=>a+b,0);let t=random(state)*sum;
            for(let j=0;j<p.length;j++){t-=p[j];if(t<=0){chosen=j;break;}}}
        text+=model.vocab[chosen];generated+=model.vocab[chosen];generatedTokens++;
        if(step===0||(step+1)%8===0||step+1===length)onProgress({text,generated,generatedTokens,model,sample:snapshotInternal(model,tokenIndices(model,text),g)});
        if(now()-lastYield>=sliceMs){cpuMs+=Math.max(0,now()-activeBegan);await yieldControl();if(isCancelled())throw new Error('LANGUAGE_CANCELLED');activeBegan=lastYield=now();}
    }
    model.rng=state.value;if(isCancelled())throw new Error('LANGUAGE_CANCELLED');
    const lastSample=snapshotInternal(model,tokenIndices(model,text),g),ended=now();cpuMs+=Math.max(0,ended-activeBegan);if(ended-began>budgetMs)status='BUDGET';
    return {status,model,text,generated,generatedTokens,lastSample,elapsedMs:ended-began,cpuMs};
}
export function describe(m){validateModel(m);const sceneBytes=m.scene?Scene.sceneBytes(m.scene):0,modelBytes=ARRAY_FIELDS.reduce((n,k)=>n+m[k].byteLength,sceneBytes),parameters=PARAM_FIELDS.reduce((n,k)=>n+m[k].length,0);
    return {hidden:m.hidden,vocabulary:m.vocab.length,context:m.context,parameters,modelBytes,geometryBytes:m.positions.byteLength+m.velocities.byteLength+sceneBytes,
        inputConnections:m.hidden*m.context*m.vocab.length,outputConnections:m.hidden*m.vocab.length,epoch:0,optimizer:'SGD',steps:m.steps};}
