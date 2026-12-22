// A TRAIN-only extension of the existing causal head. The lab's answer
// functions never participate in inference. The sealed quiz has its own
// source partitions and never participates in optimisation or checkpointing.
import {surveyLessons} from './RelationCloudSurveyLessons.js';
import {gaiaCounts} from './RelationCloudGaiaCounts.js';
import {trainCount,tutorQuiz} from './RelationCloudTutorData.js';
import {eachTeacher,teacherRow,tritBytes} from './RelationCloudTritMemory.js';
import {periods,periodSource} from './RelationCloudOrbitPeriods.js';
import {FIRAS,TT,TE,EE,BB} from './RelationCloudRadiationData.js';
import {nuclides,ionSteps} from './RelationCloudAtomicData.js';
import {stations,nationalRow,quality} from './RelationCloudWeatherArchive.js';
import {solarState} from './RelationCloudEphemeris.js';
import {waterAt} from './RelationCloudThermodynamics.js';

export const lessonLimit=32*1024*1024;
const groups=['arithmetic','logic','state','science','geometry','language'];
const names=['Räkning','Vind','Vatten','Kärnor','Banor'];
const bodies=['merkurius','venus','jorden','mars','jupiter','saturnus','uranus','neptunus','pluto'];
const number=n=>n.toLocaleString('sv-SE');
const example=(i,input,target)=>({group:groups[i],input:'@x:'+input+'=',target:String(target)});
const fits=(row,context)=>row.input.length+row.target.length+1<=context; // ASCII + BOS

function arithmetic(){
    const bytes=Uint8Array.from(atob(tutorQuiz),c=>c.charCodeAt(0)),data=new DataView(bytes.buffer);
    if(bytes.length%9||bytes.length>lessonLimit)throw Error('LAB_TEACHER_DATA');
    const train={length:trainCount},quiz={length:bytes.length/9};
    const question=(i,test)=>{
        if(!test){
            const {a,b,y,op}=teacherRow(i);
            return example(0,a+'+-*/'[op]+b,y);
        }
        const offset=i*9,header=bytes[offset],op=header&3,mask=header>>2,
            a=data.getUint16(offset+1,true),b=data.getUint16(offset+3,true),y=data.getInt32(offset+5,true);
        if(!a||!b||mask<1||mask>3||[a+b,a-b,a*b,a/b][op]!==y||
            (Math.min(a,b)*43+Math.max(a,b)*19+op*7)%23!==0)throw Error('LAB_QUIZ_LABEL');
        return example(0,a+'+-*/'[op]+b,y);
    };
    return {train,quiz,question,bytes:bytes.byteLength+tritBytes};
}

// Source isolation also applies to the reversible recall path.
export function teachArithmetic(accept){
    const sources=[0,0,0,0];
    eachTeacher(({a,b,op,mask,y})=>{
        if(!a||!b||op>3||[a+b,a-b,a*b,a/b][op]!==y||
            (Math.min(a,b)*43+Math.max(a,b)*19+op*7)%23===0)throw Error('LAB_TEACHER_LABEL');
        sources[mask]++;
        accept(example(0,a+'+-*/'[op]+b,y));
    });
    return sources.slice(1);
}

function wind(){
    const seen=new Set(),train=[],quiz=[],good=quality('east')|quality('north');
    // September for training, November for the probe. Dedupe *after*
    // quantising m/s to cm/s so no September input leaks across the split.
    for(const period of [0,1])for(const site of stations){
        const hours=site.runs[period];
        for(let i=0;i<hours.length;i++)for(let j=0;j<hours[i].length;j++){
            const row=nationalRow(site,period,i,j);
            if(!row||(row.mask&good)!==good||!Number.isFinite(row.east)||!Number.isFinite(row.north))continue;
            const x=Math.round(100*row.east),y=Math.round(100*row.north);
            if(Math.abs(x)===Math.abs(y)||Math.max(Math.abs(x),Math.abs(y))>32767)continue;
            const code=(x<<16)|(y&65535);
            if(seen.has(code))continue;
            seen.add(code);(period?quiz:train).push(code);
        }
    }
    return {train:Int32Array.from(train),quiz:Int32Array.from(quiz),question:code=>{
        const x=code>>16,y=code<<16>>16;
        return example(1,'w'+x+','+y,Math.abs(x)>Math.abs(y)?'e':'n');
    }};
}

function nuclei(){
    const train=[],quiz=[];
    for(const [z,n,,mass,,estimated] of nuclides){
        if(!z||!mass||estimated)continue;
        (z%11?train:quiz).push(z<<9|z+n);
    }
    return {train:Uint16Array.from(train),quiz:Uint16Array.from(quiz),question:code=>{
        const z=code>>9,a=code&511;
        return example(3,'n'+z+','+a,a-z);
    }};
}

// Address the numerical models directly. No giant table of repeated
// constants. 5–200 kPa, 0–40 g/kg, temperatures 150–470 K inclusive.
// Reserve every 14th pressure, across all salinities and temperatures.
function phases(){
    const size=321*41;
    return {train:{length:182*size},quiz:{length:14*size},question:(index,test)=>{
        const i=Math.floor(index/size),p=5+(test?i*14+13:i+Math.floor(i/13)),
            T=150+index%321,S=Math.floor(index/321)%41,state=waterAt(T,p*1000,S);
        return example(2,'h'+T+','+p+','+S,state.ice?'i':state.vapour?'v':'l');
    }};
}

// Heliocentric range in 1000 km. 4096 weekly intervals on each body,
// entirely inside the ephemeris. Pluto is reserved, including every epoch.
export function orbitSample(k,week){
    const day=week*7-16000;
    const range=d=>{const [x,y,z]=solarState(bodies[k],d);return Math.round(Math.hypot(x,y,z)/1e6);};
    const a=range(day),b=range(day+7);
    return example(4,'r'+k+','+day+','+a+','+b,Math.sign(b-a));
}
function orbits(){
    return {train:{length:8*4096},quiz:{length:4096},question:(index,test)=>{
        return orbitSample(test?8:index%8,test?index:Math.floor(index/8));
    }};
}

// Count well-defined thresholds only. Alternate between subthreshold and
// suprathreshold photons. Use meV below 1 keV, whole eV above it.
// All 512 probes of an ion stay on one side of the split.
function ions(){
    const a=[],b=[];
    for(let i=0;i<ionSteps.length;i++){
        const [z,,,,,e]=ionSteps[i];
        if(Number.isFinite(e)&&e>0)(z%11? a:b).push(i);
    }
    const ids=[Uint16Array.from(a),Uint16Array.from(b)];
    return {name:'NIST · joner',group:'science',train:{length:a.length*512},quiz:{length:b.length*512},
        bytes:2*(a.length+b.length),question:(i,test)=>{
            const [z,q,,,,energy]=ionSteps[ids[Number(test)][Math.floor(i/512)]],units=Math.round(energy*(energy>=1000?1:1000)),
                photon=Math.round(units*(.5+((i%512)+.5)/512));
            return example(3,(energy>=1000?'J':'j')+z+','+q+','+units+','+photon,Number(photon>=units));
        }};
}
function satellite(){
    const slot=(i,test)=>test?i*11:i+1+Math.floor(i/10);
    const reserved=Math.ceil(periods.length/11);
    return {name:'NORAD · omlopp',group:'geometry',train:{length:periods.length-reserved},quiz:{length:reserved},
        question:(i,test)=>{
            const [motion]=periods[slot(i,test)];
            return example(4,'s'+Math.round(motion*100),Math.round(1440/motion));
        }};
}
function background(){
    // Disjoint neighbouring bins of identical instruments and spectra.
    const tables=[FIRAS,TT,TE,EE,BB],train=[],quiz=[];
    tables.forEach((data,k)=>{
        for(let i=0;i<data.length-1;i+=2)(i%10?train:quiz).push(k*256+i);
    });
    return {name:'COBE / Planck',group:'state',train:Uint16Array.from(train),quiz:Uint16Array.from(quiz),question:code=>{
        const k=code>>8,i=code&255,x=tables[k][i][1],y=tables[k][i+1][1];
        // Normalise both values by the same positive factor.
        const factor=10000/Math.max(Math.abs(x),Math.abs(y),1e-30);
        const a=Math.round(x*factor),b=Math.round(y*factor);
        return example(2,'b'+k+','+i+','+a+','+b,Math.sign(b-a));
    }};
}

// In NESTED HEALPix a parent owns four consecutive children. Predict
// each child's fraction of the parent (percent), keeping whole parents
// together and withholding one parent in sixteen.
function skyDensity(){
    const total=gaiaCounts.length;
    return {name:'Gaia · hela himlen',group:'geometry',bytes:gaiaCounts.byteLength,
        train:{length:total*15/16},quiz:{length:total/16},question:(i,test)=>{
            const k=test?64*Math.floor(i/4)+i%4:i+4*(Math.floor(i/60)+1),p=k&~3,
                sum=gaiaCounts[p]+gaiaCounts[p+1]+gaiaCounts[p+2]+gaiaCounts[p+3];
            return example(4,'a'+k+':'+gaiaCounts[k]+'/'+sum+'%',Math.round(100*gaiaCounts[k]/sum));
        }};
}
// Preserve commuted pairs in the same split by reserving matching low
// nibbles. No Latin-square expansion is materialised in memory.
function pairs(name,group,side,variants,make){
    const block=side>>4;
    return {name,group,train:{length:variants*side*block*15},quiz:{length:variants*side*block},
        question(i,test){
            const q=Math.floor(i/variants),a=q%side,b=Math.floor(q/side),
                delta=test?0:b%15+1,y=16*(test?b:Math.floor(b/15))+((a+delta)&15);
            const [s,target]=make(a,y,i%variants);
            return {group,input:'@x:'+s+'=',target:String(target)};
        }};
}
function comparisons(){
    return pairs('Språk · ordning','language',2048,2,(a,b,k)=>
        [a+(k?' efter ':' innan ')+b,(k?a>b:a<b)?'j':'n']);
}
function gates(){
    return pairs('Logik · bitar','logic',1024,3,(a,b,k)=>['t'+a+'&|^'[k]+b,[a&b,a|b,a^b][k]]);
}
function largeNumbers(){
    return pairs('Räkning · stora tal','arithmetic',1024,3,(a,b,k)=>{
        a+=65536;b+=80000;
        return [a+'+-*'[k]+b,[a+b,a-b,a*b][k]];
    });
}

function cycle(length){
    const gcd=(a,b)=>b?gcd(b,a%b):a;
    let stride=Math.max(1,Math.floor(length*.61803398875));
    while(gcd(length,stride)!==1)stride++;
    return stride;
}
function pool(deck,test){
    const keys=test?deck.quiz:deck.train,{length}=keys;
    if(!length)throw Error('LAB_EMPTY');
    const stride=cycle(length);
    return {length,bytes:keys.byteLength??0,ordered:j=>deck.question(keys[j]??j,test),at:i=>{
        const j=(i%length)*stride%length;
        return deck.question(keys[j]??j,test);
    }};
}

export function createLabLessons(start=0,atlas=null,spatial=null){
    const decks=[arithmetic(),wind(),phases(),nuclei(),orbits(),ions(),satellite(),background(),skyDensity(),...surveyLessons(atlas),comparisons(),gates(),largeNumbers()];
    if(spatial?.train.length&&spatial?.quiz.length)decks.push(spatial);
    const train=decks.map(d=>pool(d,false)),quiz=decks.map(d=>pool(d,true));
    const bytes=[...train,...quiz,...decks].reduce((n,p)=>n+(p.bytes??0),0);
    if(bytes>lessonLimit)throw Error('LAB_BUDGET');
    const lanes=train.map((p,i)=>({name:decks[i].name??names[i],group:decks[i].group??groups[i]??'geometry',length:p.length,next:start%p.length,
        used:0,saved:0,loss:null,wait:0}));
    let cursor=start%lanes.length,attempts=0,saved=0,last=null,hard=null;
    function include(data,context,view=null,pairs=null){
        if(context<16||data.train.length>=32)return null;
        // Even turns guarantee coverage. Odd turns prioritise high TRAIN
        // group loss, with a small age bonus. No validation score is read.
        const priority=l=>(l.loss??0)+.025*l.wait;
        const scene=attempts%4===3&&view?.source?view:null;
        const relevant=scene?lanes.findIndex(l=>l.name===scene.source):-1;
        const focus=relevant>=0||attempts%2===1&&lanes.every(l=>l.loss!==null);
        const first=relevant>=0?relevant:focus?lanes.reduce((k,l,i)=>priority(l)>priority(lanes[k])?i:k,0):cursor;
        const sample=attempts%8===5?pairs?.take():scene?.take();
        if(sample&&fits(sample,context)&&!data.train.some(r=>r.input===sample.input)){
            data.train.push(sample);attempts++;last=scene?'Aktuell vy':'Universum · par';
            let done=false;
            return (_,accepted)=>{if(!done&&accepted)saved++;done=true;};
        }
        for(let j=0;j<lanes.length;j++){
            const k=(first+j)%lanes.length,lane=lanes[k],deck=train[k];
            for(let s=0;s<Math.min(16,deck.length);s++){
                const review=hard?.[k],repeat=s===0&&review?.length&&lane.used%4===3,row=repeat?deck.ordered(review[Math.floor(lane.used/4)%review.length]):deck.at(lane.next);
                if(!repeat)lane.next=(lane.next+1)%deck.length;
                if(!fits(row,context)||data.train.some(r=>r.input===row.input))continue;
                data.train.push(row);
                for(const l of lanes)l.wait++;
                lane.wait=0;lane.used++;attempts++;
                if(!focus)cursor=(k+1)%lanes.length;
                last=lane.name;
                let done=false;
                return (before,accepted)=>{
                    if(done)return;
                    done=true;
                    const error=before?.groups?.[lane.group]?.loss;
                    if(Number.isFinite(error)&&error>=0)lane.loss=lane.loss===null?error:.75*lane.loss+.25*error;
                    if(accepted){lane.saved++;saved++;}
                };
            }
        }
        return null;
    }
    function panel(context){
        const quota=Math.min(4,Math.floor(32/quiz.length));
        return quiz.flatMap((deck,k)=>{
            const rows=[];
            for(let i=0;i<Math.min(64,deck.length)&&rows.length<quota;i++){
                const row=deck.at(i);
                if(!fits(row,context))continue;
                // Don't let a constant classifier ace the wind probe.
                if(k===1&&rows.filter(r=>r.target===row.target).length>=Math.ceil(quota/2))continue;
                rows.push(row);
            }
            return rows;
        });
    }
    let sourceCounts;
    function report(){
        const [r,q,both]=sourceCounts??=teachArithmetic(()=>{});
        return [number(train.reduce((n,t)=>n+t.length,0))+' uppgifter · '+number(bytes)+' B packade lektionsdata',
            'Räkning · enbart DeepSeek R1 '+number(r)+' · enbart Qwen3-235B '+number(q)+' · båda '+number(both),
            'CelesTrak · '+number(periodSource.count)+' poster i '+periods.length+' frekvensgrupper',
            'Tilldelade pass '+attempts+' · sparade med uppgift '+saved+(last?' · senast '+last:''),
            ...lanes.map(l=>l.name+' · '+number(l.length)+' · '+l.saved+'/'+l.used+' sparade · gruppfel '+(l.loss?.toFixed(3)??'—'))].join('\n');
    }
    function result(score){
        if(score.status!=='PASS')return 'Provet avbröts. Inget resultat sparat.';
        let hits=0;
        const parts=groups.flatMap((group,k)=>{
            const m=score.groups[group];
            if(!m)return [];
            const correct=Math.round(m.accuracy*m.examples);hits+=correct;
            return [['Räkning','Logik','Tillstånd','Vetenskap','Geometri','Språk'][k]+' '+correct+'/'+m.examples];
        });
        return 'Prov · '+hits+'/'+score.examples+' helt rätt · loggförlust '+score.loss.toFixed(3)+'\n'+parts.join(' · ')+
            '\nFör varje byte får modellen tidigare tecken i facit. Provet sparas inte.';
    }
    // Ordered TRAIN access lets the numerical expert locate phase changes
    // by bracketing temperature at a fixed pressure and salinity.
    const waterSample=(p,s,t)=>{
        if(![p,s,t].every(Number.isInteger)||p<0||p>=182||s<0||s>40||t<150||t>470)throw RangeError('LAB_PHASE_SAMPLE');
        return decks[2].question(321*(41*p+s)+t-150,false);
    };
    return {include,panel,report,result,bytes,train,quiz,waterSample,setReview:rows=>{hard=rows;},
        reviewBytes:()=>hard?.reduce((sum,a)=>sum+a.byteLength,0)??0,
        domains:lanes.map(l=>l.group),names:lanes.map(l=>l.name),stats:()=>({attempts,saved,last})};
}
