import {gaiaCounts} from './RelationCloudGaiaCounts.js';
import {programRows} from './RelationCloudProgramData.js';
import {omni} from './RelationCloudOmniBrain.js';
import {tritAnswer,tritBytes} from './RelationCloudTritMemory.js';
// The studio owns a single finite exercise run. No timers survive a stop,
// no survey data is copied into a user checkpoint and no network is used.
import {survey,surveyStatus,loadSurvey} from './RelationCloudSurvey.js';
import {relationLessons} from './RelationCloudRelationLessons.js';
import {createLabLessons,lessonLimit,orbitSample} from './RelationCloudLabLessons.js';
import {fitNumbers,readNumbers,numberProbe,trainNumbers} from './RelationCloudLabNumerics.js';
import {fitQuestions,parseQuestion,questionAnswer,questionBytes} from './RelationCloudLabLanguage.js';
import {labMemory} from './RelationCloudLabMemory.js';
import {modelFocus} from './RelationCloudFocus.js';
import {trainStudent,studentAnswer,improveDialogue} from './RelationCloudDistillation.js';
import {findPlace} from './RelationCloudGeography.js';
import {nuclide} from './RelationCloudAtoms.js';
import {skyStudy,tuneSky} from './RelationCloudSkyStudy.js';
import {viewLessons} from './RelationCloudViewLessons.js';
import {universeLessons} from './RelationCloudUniverseLessons.js';
import {labRounds} from './RelationCloudLabRounds.js';
import {scoreCausalKnowledgeAsync} from './RelationCloudGeometricComputer.js';

const fmt=n=>n.toLocaleString('sv-SE');
const modes=new Map([['universum','model'],['gaia','observed'],['fel','error'],['normal','off']]);
const help='@hyperspace här · fält · par · fråga 1 · överlapp · kör · prov · rsi · universum · gaia · fel · normal · ångra · stopp · på / av';
const examples='@hyperspace 48*19 · vatten 293 101 0 · norad 15.34 · desi 0.6 · gaia 4';
function response(action,expert){
    const s=action.replaceAll(',','.').trim();
    if(/\.\.|(?:^| )\.(?: |$)/.test(s))return examples;
    let m,key,unit='';
    if(/^\d{1,5}[+*/-]\d{1,5}$/.test(s))key=s;
    else if((m=/^vatten ([\d.]+) ([\d.]+) ([\d.]+)$/.exec(s)))key='h'+m.slice(1).join(',');
    else if((m=/^norad ([\d.]+)$/.exec(s))){key='s'+Math.round(100*Number(m[1]));unit=' min';}
    else if((m=/^gaia ([\d.]+)$/.exec(s))){key='g0:'+m[1]+'mas>pc';unit=' pc';}
    else if((m=/^desi ([\d.]+)$/.exec(s))){key='dz0:100nm@z'+m[1];unit=' nm vid vilovåglängd 100 nm';}
    else return examples;
    const value=expert.answer('@x:'+key+'=');
    if(value===null)return 'Utanför modellens underlag. '+examples;
    return 'Numerisk uppskattning · '+action+' → '+({i:'is',v:'vattenånga',l:'flytande vatten'}[value]??value)+unit+
        (key.startsWith('h')?'\nIndata i K, kPa och g/kg. Upplösning omkring 1 K.':'');
}
// Read the atlas already used by the scene. The result identifies its
// source separately from the trained student and the generative teacher.
function localFact(text){
    const s=text.toLowerCase().trim().replace(/\s+/g,' ').replace(/[?.!]$/,'');
    let m;
    if((m=/^(?:var ligger|koordinater (?:för|till)) ([\p{L} .'-]+(?:, ?[a-z]{2})?)$/u.exec(s))){
        const p=findPlace(m[1]);
        if(p?.country)return {source:'GeoNames',group:'geometry',
            answer:p.name+' ('+p.country+') · '+p.lat.toFixed(5)+'°, '+p.lon.toFixed(5)+'°'};
    }
    if((m=/^(?:vilket atomnummer har|atomnummer (?:för )?|hur många (protoner|neutroner) har)\s*([a-zåäö]+(?:-?\d{1,3})?)$/.exec(s))){
        if(m[1]==='neutroner'&&!/\d/.test(m[2]))return null;
        const atom=nuclide(m[2]);
        if(atom?.z)return {source:'IAEA',group:'science',
            answer:m[1]==='neutroner'?atom.id+' har '+atom.n+' neutroner.':
                atom.name[0].toUpperCase()+atom.name.slice(1)+' ('+atom.symbol+') har atomnummer '+atom.z+'.'};
    }
    return null;
}
export function createLabStudio({head,enabled,fileSize,active,live=()=>{},progress=()=>{},onFocus=()=>{}}){
    let book=null,atlas=null,bank=null,epoch=null,last='',serial=0,frames=0,attempted=false,working=null;
    const view=viewLessons(),focus=modelFocus(onFocus);
    // One student bank per workbench. It has no chat data, and survives
    // individual training passes, pause and replacement of the survey.
    const studentReserve=192*1024+tritBytes; // also reserve Omni's XYZ bank and decoded weights
    let studentBank=null,studentSize=0,studentSetup=null,teacherCounts=null;
    function warmStudent(){
        if(studentSetup)return studentSetup;
        const model=head();
        if(!model?.scene||fileSize()+studentReserve>lessonLimit)return null;
        studentSetup=Promise.resolve().then(async()=>{
            const {domains,counts}=trainStudent(),memory=labMemory(model);
            if(!await focus.install(domains,memory))return false;
            // One XYZ bank. Keep the verified teacher record at the front
            // and replace only its Omni suffix. Count the bank once in omni.bytes().
            studentSize=memory.stats().cacheBytes;
            omni.bind(model.scene.geometry);
            omni.attach(memory,true);
            studentBank=memory;
            teacherCounts=counts;
            onFocus(studentStats());
            return true;
        }).catch(()=>{onFocus({...focus.stats(),failed:true});return false;});
        return studentSetup;
    }
    function improve(rule,round){
        if(!active()||!studentBank||fileSize()+studentReserve>lessonLimit)return null;
        return improveDialogue(focus.read('language'),rule,round);
    }
    function quick(text,rule){
        if(!text||text.length>160)return null;
        if(fileSize()+studentReserve<=lessonLimit){
            const match=tritAnswer(text);
            if(match)return match;
        }
        const projected=omni.answer(text);
        if(projected)return {source:'Omni',group:'science',answer:projected};
        const facts=localFact(text);
        if(facts)return facts;
        const predict=()=>studentBank&&fileSize()+studentReserve<=lessonLimit?
            studentAnswer(text,focus.read,rule):null;
        if(studentBank)return predict();
        return warmStudent()?.then(predict)??null;
    }
    function studentStats(){
        return {...focus.stats(),bytes:studentSize,teachers:teacherCounts?{...teacherCounts}:null};
    }
    let cached=null,hits=0,pairs=null,rounds=null,turn=0,extra=0;
    function read(){
        if(cached){hits++;return cached;}
        const bytes=bank.read(),questions=bytes.slice(0,questionBytes);
        const expert=readNumbers(bytes.subarray(questionBytes));
        const {mae,test,baseline}=skyStudy(expert.weights);
        cached={expert,questions,sky:{mae,test,baseline}};
        return cached;
    }
    function publish(memory,bytes){
        const packed=new Uint8Array(questionBytes+bytes.length);
        packed.set(cached?.questions??fitQuestions());
        packed.set(bytes,questionBytes);
        memory.put(packed);
        focus.numeric(memory.read());
        bank=memory;cached=null;
    }
    function stop(){
        serial++;if(epoch)epoch.cancel=true;
        frames=0;view.reset();live('');progress('');
    }
    let studying=false,course=0,paired=0,fileRows=0,lastSource='',savedTrials=0,savedTurn=0,savedVersion=0;
    // Link a generated training observation to its original exercise only
    // while it is a candidate. Never use a prompt or a guard as rehearsal.
    let origin=new WeakMap(),retry=null,rehearsed=0;
    const coverage=new Map();
    let pairSample=null,skyTrial=null;
    function remember(record){
        if(!record)return;
        savedTrials=record.trials.reduce((n,x)=>n+x,0);savedTurn=record.turn;
        savedVersion=atob(record.centres).length/17;
    }
    function resume(record){
        if(!record)return;
        coverage.clear();pairSample=skyTrial=null;lastSource='';
        omni.restore(record);origin=new WeakMap();retry=null;rehearsed=0;
        turn=record.turn;course=record.course;paired=record.pairs;fileRows=record.files;
        remember(record);
    }
    function snapshot(){
        if(!studying&&!savedTrials&&!savedTurn)return undefined;
        return {...omni.checkpoint(),course,turn,pairs:paired,files:fileRows};
    }
    function progressState(){
        const info=omni.stats();
        return {...info,course,paired,fileRows,rehearsed,turn,savedTrials,savedVersion,lastSource,
            pairSample,skyTrial,coverage:Array.from(coverage.values()),lesson:book?.stats(),
            dirty:studying&&(info.trials!==savedTrials||turn!==savedTurn),
            due:studying&&(info.trials-savedTrials>=256||turn-savedTurn>=256)};
    }
    function begin(){
        omni.bind(head()?.scene?.geometry);
        studying=true;
        if(surveyStatus==='idle')loadSurvey();
        practice();
    }
    function practice(){
        if(!studying||!active()||!enabled()?.checked||!fits())return;
        if(!pairs){
            const candidate=universeLessons(atlas);
            if(fileSize()+book.bytes+candidate.bytes+320*1024+32640+studentReserve<=lessonLimit)pairs=candidate;
        }
        // Prime the next six-subject round even when the main optimiser is
        // working on a fixed comparison batch. Never read a quiz row here.
        const seq=BigInt(course);
        observeRows(rounds.round(seq%rounds.count),0);
        observeRows(rounds.sample(Number(seq),false),0);
        // A geometry attempt also runs if the causal update was rejected.
        // Chat and the camera are independent of this clock.
        omni.step();course++;
        const {row,pred,ref}=omni.signal;
        if(pred!==ref&&origin.has(row))retry=origin.get(row);
    }
    function nextExtra(context,r){
        if(!studying||!enabled()?.checked)return null;
        if(r%4===0&&pairs?.decks.length){
            const decks=pairs.decks,deck=decks[paired%decks.length];
            const row=deck.trainAt(Math.floor(paired/decks.length));
            let x=row.x,y=row.y;
            // Keep the relative order even at the 16-byte context limit.
            if(context<18){
                x=Math.round(x/11);y=Math.round(y/11);
                if(x===y)x+=row.answer;
            }
            const input='@u:'+x+','+y+'=',target=String(row.answer);
            if(input.length+target.length+1>context)return null;
            return {group:deck.group,input,target,source:deck.name,
                sample:{name:deck.name,field:row.field,a:row.a,b:row.b,answer:row.answer}};
        }
        if(r%4===2){
            const index=fileRows%programRows.length,names=programRows[index];
            const prefix='@f:'+index.toString(36)+':',line=names.join(' ').toLowerCase();
            const j=1+Math.floor(fileRows/programRows.length)%(line.length-1);
            return {group:'language',input:prefix+line.slice(Math.max(0,j-context+prefix.length+2),j),
                target:line[j],source:names[0]};
        }
        return null;
    }
    function lessons(){
        if(!book||atlas!==survey){
            stop();
            const model=head();
            book=createLabLessons(turn||model?.language?.steps||0,survey,model?.scene?relationLessons(model):null);
            rounds=labRounds(book);turn||=model?.language?.steps??0;extra=0;
            if(bank)focus.numeric(null);
            atlas=survey;bank=null;cached=null;hits=0;last='';attempted=false;pairs=null;
        }
        return book;
    }
    function include(data,context){
        const dataBook=lessons(),slot=data.train.length;
        const bonus=slot<32&&context>=16?nextExtra(context,turn):null;
        let finish=bonus&&slot===31?null:dataBook.include(data,context,view,pairs);
        if(bonus&&data.train.length<32&&!data.train.some(row=>row.input===bonus.input)){
            const {source,sample,...exercise}=bonus;
            data.train.push(exercise);
            if(sample){
                paired++;
                pairSample=sample;
                coverage.set(source,{...sample,count:(coverage.get(source)?.count??0)+1});
            }else fileRows++;
            lastSource=source;
            finish??=()=>{};
        }
        if(!finish)finish=dataBook.include(data,context,view,pairs);
        if(!finish)return null;
        // Keep the live or priority row, then fill open seats in rotating
        // order. Never displace a teacher or touch validation examples.
        const primary=data.train[slot],r=turn++;
        // Feed mistakes back to the causal model using the source answer,
        // never the prediction. Reuse an open slot, preserving the teacher.
        if(studying&&retry&&data.train.length<32){
            if(retry.input.length+retry.target.length+1<=context&&
               !data.train.some(x=>x.input===retry.input)&&!data.validation?.some(x=>x.input===retry.input)){
                data.train.push(retry);rehearsed++;
            }
            retry=null;
        }
        if(data.train.length<32){
            const combined=r%4===3,rows=combined?rounds.round((BigInt(r)>>2n)%rounds.count):rounds.sample(r-Math.floor(r/4),false);
            for(let j=0;j<rows.length&&data.train.length<32;j++){
                const row=rows[(r+j)%rows.length];
                if(row.group===primary.group&&(!combined||slot>25)||row.input.length+row.target.length+1>context||
                    data.train.some(t=>t.input===row.input))continue;
                data.train.push(row);extra++;
            }
        }
        if(studying&&!enabled()?.checked)return finish;
        // Only generated science lessons enter the graph, never chat or quiz rows.
        observeRows(data.train,slot);
        return finish;
    }
    function observeRows(rows,slot){
        for(let i=slot;i<rows.length;i++){
            const {input,target,group}=rows[i];
            function submit(lane,row){
                if(omni.observe(lane,row)&&studying&&group)
                    origin.set(omni.views.get(lane),{input,target,group});
            }
            const wind=/^@x:w(-?\d+),(-?\d+)=$/.exec(input);
            if(wind)submit(0,[0,Number(wind[1]),Number(wind[2])]);
            const sky=/^@x:a(\d+):/.exec(input);
            if(sky){
                const k=Number(sky[1])&~1;
                if((k&63)>=4)submit(3,[k,gaiaCounts[k],gaiaCounts[k+1]]);
            }
            const sum=/^@x:(\d{1,2})\+(\d{1,2})=$/.exec(input);
            if(sum)submit(5,[-1,Number(sum[1]),Number(sum[2])]);
            const water=/^@x:h(\d+),(\d+),(\d+)=$/.exec(input);
            if(water)submit(1,['ilv'.indexOf(target),...water.slice(1).map(Number)]);
            const orbit=/^@x:r([0-7]),(-?\d+),(\d+),(\d+)=$/.exec(input);
            if(orbit)submit(2,orbit.slice(1).map(Number));
            const field=/^@x:dc(\d+):/.exec(input);
            if(field&&survey?.dr1){
                const k=Number(field[1])&~1,dr=survey.dr1;
                submit(4,[k,dr.count(k),dr.count(k+1)]);
            }
        }
    }
    // Reserve room for XYZ current + undo, decoded bytes and hard-row indices.
    const fits=()=>fileSize()+lessons().bytes+(pairs?.bytes??0)+320*1024+32640+studentReserve<=lessonLimit;
    const bytes=()=>studentSize+omni.bytes()+(book?0:tritBytes)+view.bytes+(book?.bytes??0)+(bank?.stats().bytes??0)+(book?.reviewBytes()??0)+(cached?182*11*2+questionBytes:0)+(pairs?.bytes??0);
    function observe(camera,apply){
        if(!active()||!enabled()?.checked||!fits())return null;
        view.observe(camera);
        if(bank&&pairs)pairs.advance(read().expert.order);
        const stats=book.stats();
        live(view.summary()+' · '+fmt(stats.saved)+'/'+fmt(stats.attempts)+' språkpass sparade');
        // One finite optimizer trial per atlas during active playback.
        // Do not overwrite a manual run's undo slot.
        if(++frames<8||working||epoch||attempted||bank?.stats().canUndo)
            return bank?read().expert.order:null;
        attempted=true;
        command('rsi').then(result=>{
            if(result?.weights)apply?.(result.weights);
        }).catch(error=>{if(error.message!=='LAB_CANCELLED')progress('Kunde inte slutföra Gaia-provet.');});
        return bank?read().expert.order:null;
    }
    function catalogueQuestion(action){
        const pair=/^(gaia|desi) cell (\d{1,8})$/.exec(action);
        if(pair){
            const i=Number(pair[2]),dr=survey?.dr1,gaia=pair[1]==='gaia';
            if(!gaia&&!dr)return 'Väntar på DESI-katalogen.';
            const count=gaia?k=>gaiaCounts[k]:dr.count;
            if(i+1>=(gaia?gaiaCounts.length:(dr.prefix.length-1)*16))return 'Cellen är utanför katalogen.';
            const a=count(i),b=count(i+1);
            return a===b?'Båda cellerna har '+a+' poster.':omni.forecast(gaia?3:4,[i,a,b],null,studying&&active());
        }
        const orbit=/^bana ([0-7]) (\d{1,4})$/.exec(action);
        if(orbit){
            const week=Number(orbit[2]);
            if(week>=4096)return 'Välj vecka 0–4095.';
            const row=orbitSample(Number(orbit[1]),week);
            const values=row.input.slice(4,-1).split(',').map(Number);
            return values[2]===values[3]?'Oförändrat avstånd vid den här upplösningen.':omni.forecast(2,values,null,studying&&active());
        }
        return null;
    }
    async function command(action='',notify=()=>{}){
        if(action==='omni')return omni.report();
        if(typeof action==='string'&&action.startsWith('omni ')){
            const answer=omni.query(action.slice(5))??catalogueQuestion(action.slice(5));
            if(answer)return answer;
        }
        const box=enabled();
        if(action==='stopp'||action==='av'){
            stop();attempted=true;
            if(action==='av'&&box)box.checked=false;
            return action==='av'?'Hyperspace · vyträning av':'Stoppar varvet. Föregående modell bevaras. @hyperspace av stänger även av vyträningen.';
        }
        if(action==='på'&&box)box.checked=true;
        if(action==='normal')return {mode:'off',message:'Gaia-lager av.'};
        if(action==='här'||action==='väder'||action==='fält')return view.report();
        if(working){
            const token=serial;
            await working;
            if(token!==serial||working)throw Error('LAB_CANCELLED');
        }
        const source=head();
        if(!source?.scene||!active())return 'Starta Logiklabb för att läsa modellens koordinater.';
        const data=lessons();
        if(!fits())return 'Övningarna vilar · modellfil och träningsdata överskrider 32 MiB.';
        pairs??=universeLessons(atlas);
        if(!fits())return 'Övningarna vilar · modellfil och träningsdata överskrider 32 MiB.';
        if(epoch&&['kör','ångra','rsi',''].includes(action))return epoch.message+' · @hyperspace stopp';
        const ticket=serial,cancel=()=>ticket!==serial||atlas!==survey||!active()||!fits();
        if(action==='ångra'){
            if(!bank?.undo())return 'Ingen tidigare numerisk version i minnet.';
            focus.numeric(bank.read());
            cached=null;last='';data.setReview(null);progress('');
            return {weights:read().expert.weights.slice(),message:'Föregående numeriska version återläst från 3D-minnet.'};
        }
        let finish;
        working=new Promise(resolve=>{finish=resolve;});
        try{return await execute(action,notify,source,data,ticket,cancel);}
        finally{working=null;finish();}
    }
    async function execute(action,notify,source,data,ticket,cancel){
        const box=enabled();
        if(!bank){
            const initial=await fitNumbers(data,{cancel});
            if(cancel())throw Error('LAB_CANCELLED');
            const study=skyStudy();
            const memory=labMemory(source);
            publish(memory,initial.exportState(study.weights));
        }
        const {expert:original,sky,questions}=read();
        if(action?.question)return questionAnswer(questions,action.question,original);
        if(action==='fråga'||action.startsWith('fråga '))return rounds.show(action.slice(6).replace(/\s/g,''),original);
        if(action==='överlapp'||action.startsWith('överlapp ')){
            const n=action==='överlapp'?16384:Number(action.slice(9));
            if(!Number.isSafeInteger(n)||n<1||n>1000000)return 'Välj 1–1 000 000 provomgångar.';
            const result=await rounds.probe(original,{n,cancel,progress:(r,n)=>notify('Överlapp · '+fmt(r)+' / '+fmt(n))});
            return result.report;
        }
        if(action==='par'||action.startsWith('par '))return pairs.show(action,original.order);
        if(action==='rsi'){
            attempted=true;
            const result=await tuneSky(original.weights,original.policy,{cancel,progress:(n,loss)=>{
                const text='Gaia · generation '+n+' · kontrollfel '+loss.toFixed(6)+' dex';
                progress(text);notify(text);
            }});
            if(cancel())throw Error('LAB_CANCELLED');
            if(result.history.length||result.improved)publish(bank,original.exportState(result.weights,result.policy));
            skyTrial={before:result.before,after:result.loss,steps:result.history.length,count:result.counts[2]};
            const text='Gaia · '+result.history.length+' godkända ändringar av träningsregeln · '+
                result.before.toFixed(6)+' → '+result.loss.toFixed(6)+' dex vid 16 steg';
            const message=text+'\n'+(result.improved?'Nya himmelsvikter i 3D-minnet.':'Tidigare himmelsvikter behålls.')+
                ' Kontroll på '+fmt(result.counts[2])+' träningsceller. @hyperspace universum visar separat prov.';
            progress(text);
            return {weights:result.weights,message};
        }
        if(action==='kör'){
            const job={message:'Hyperspace · startar ett varv',cancel:false};epoch=job;
            const update=message=>{job.message=message;if(active()&&ticket===serial){progress(message);notify(message);}};
            let tick=-Infinity;
            trainNumbers(data,original,{cancel:()=>job.cancel||cancel(),progress:(n,total,name)=>{
                const now=performance.now();
                if(now-tick>500){tick=now;update('Hyperspace · '+name+' · '+fmt(n)+' / '+fmt(total));}
            }}).then(result=>{
                if(job.cancel||cancel())return;
                const bytes=result.trained.exportState(original.weights,original.policy);
                if(result.changes)publish(bank,bytes);
                data.setReview(result.review);
                const count=result.review.reduce((n,x)=>n+x.length,0);
                last='Helt varv · '+fmt(result.seen)+' träningssvar · '+fmt(result.right)+' → '+fmt(result.right+result.gain)+
                    ' rätt · '+result.changes+' ändrade regler · '+count+' svåra exempel till språkhuvudet';
                update(last);
            }).catch(error=>{
                if(!job.cancel&&ticket===serial)update(error.message==='LAB_CANCELLED'?'Varvet avbröts.':'Varvet misslyckades. Föregående version bevaras.');
            }).finally(()=>{if(epoch===job)epoch=null;});
            return job.message+' · @hyperspace stopp';
        }
        if(modes.has(action)){
            const mode=modes.get(action);
            return {mode,weights:original.weights.slice(),message:'Gaia DR3 · '+({observed:'observationer',model:'modell i provområden',error:'provfel · orange för högt, cyan för lågt'}[mode])+
                '\n'+fmt(sky.test)+' provceller · medelabsolutfel '+sky.mae.toFixed(5)+' mot '+sky.baseline.toFixed(5)+' dex\n'+help};
        }
        if(action==='prov'){
            const numeric=numberProbe(data,original);
            let text='Numeriskt prov · '+numeric.correct+'/'+numeric.n+' rätt på separata frågor';
            if(source.language){
                const panel=data.panel(source.language.context);
                if(panel.length){
                    const score=await scoreCausalKnowledgeAsync(source,panel,{budgetMs:12000,shouldCancel:cancel});
                    if(cancel())throw Error('LAB_CANCELLED');
                    text+='\nSpråkhuvud vid steg '+source.language.steps+' · '+data.result(score);
                }
            }
            return text+'\n'+pairs.probe(original.order)+'\n'+numeric.rows.map(r=>r.name+' '+r.correct+'/'+r.n).join(' · ');
        }
        if(action&&action!=='på')return response(action,original);
        const stats=bank.stats();
        return ['Hyperspace · vyträning '+(box?.checked?'på':'av')+' · '+original.models+' numeriska samband',
            help,examples,last,'3D-minne '+fmt(stats.bytes)+' B · '+hits+' cacheträffar · '+(stats.canUndo?'ångra ett steg':'grundversion'),
            'Egen 3D-ordning används av '+original.shared.length+' frågetyper.',
            'Modellfil '+(fileSize()?fmt(fileSize())+' B':'ej mätt')+' · '+(atlas?'atlas ansluten':'katalogövningar väntar'),
            fmt(rounds.count)+' möjliga kombinationer med sex delfrågor · '+fmt(extra)+' extra delfrågor i språkpass',
            omni.report(),view.report(),data.report(),pairs.report()].filter(Boolean).join('\n');
    }
    function trainingRounds() {
        lessons();
        return rounds;
    }
    function ask(text){
        const question=active()&&parseQuestion(text);
        if(!question)return null;
        // A cold atlas may replace the lesson book during the first fit.
        // Join that existing load so the fit starts on the final book.
        const pending=surveyStatus==='loading'?loadSurvey():Promise.resolve();
        return pending.then(()=>active()?command({question}):null).then(result=>result?.answer?result:null);
    }
    return {begin,practice,end(){studying=false;retry=null;origin=new WeakMap();},progressState,snapshot,resume,remember,lessons,catalogueQuestion,command,stop,fits,bytes,observe,include,trainingRounds,ask,warmStudent,quick,improve,studentStats,checkpoint:focus.checkpoint};
}
