/* Foreground game control by the existing primary head. This owns observations,
 * key lifetimes and a small outcome-selected TRAIN queue, never another net. */
const need=(ok,code)=>{if(!ok)throw new Error(code);};
const ACTIONS=Object.freeze({a:[],b:[0xad],c:[0xaf],d:[0xac],e:[0xae],f:[0x9d],g:[32],
    h:[0xad,0x9d],i:[0xac,0x9d],j:[0xae,0x9d],k:[13]});
const SENSORS=['m','n','p'],digit=n=>String(Math.max(0,Math.min(9,Math.floor(n))));
const OBSERVATION_FIELDS=['schema','sequence','gameTic','episode','phase','map','health','ammo','kills','dead','levelComplete','x','y'],
    integer=(value,min,max)=>Number.isInteger(value)&&value>=min&&value<=max;
export const DOOM_POLICY_SCHEMA='gg.cloud-doom.policy.v1';
export function frameBins(frame){
    need(frame?.format==='rgba8'&&frame.pixels instanceof Uint8Array&&integer(frame.width,1,320)&&integer(frame.height,1,200)
        &&integer(frame.stride,frame.width*4,4096)&&frame.pixels.length>=frame.stride*frame.height,'DOOM_POLICY_FRAME_INVALID');
    const bins=[];
    for(let tile=0;tile<8;tile++){
        let sum=0;for(let sample=0;sample<16;sample++){
            const x=Math.min(frame.width-1,Math.floor(((tile%4)+(sample%4+.5)/4)*frame.width/4)),
                y=Math.min(frame.height-1,Math.floor((Math.floor(tile/4)+(Math.floor(sample/4)+.5)/4)*frame.height/2)),at=y*frame.stride+x*4;
            sum+=(frame.pixels[at]*.2126+frame.pixels[at+1]*.7152+frame.pixels[at+2]*.0722)/256;
        }bins.push(digit(sum*10/16));
    }return bins;
}
export function admitDoomObservation(o){
    const execution=o?.schema==='gg.guest-doom.observation.v4',world=execution||o?.schema==='gg.guest-doom.observation.v3',
        spatial=world||o?.schema==='gg.guest-doom.observation.v2',
        names=spatial?[...OBSERVATION_FIELDS,'angle','clearance','enemy','target',...(world?['world','reference']:[]),...(execution?['execution']:[])]:OBSERVATION_FIELDS;
    need((spatial||o?.schema==='gg.guest-doom.observation.v1')&&Object.keys(o).length===names.length
        &&Object.keys(o).every(key=>names.includes(key))&&integer(o.sequence,1,0xffffffff)
        &&integer(o.gameTic,0,0xffffffff)&&integer(o.episode,0,255)
        &&['menu','demo','level','intermission','finale'].includes(o.phase)&&integer(o.map,0,255)
        &&integer(o.health,-2147483648,2147483647)&&integer(o.ammo,-1,2147483647)&&integer(o.kills,0,2147483647)
        &&integer(o.x,-2147483648,2147483647)&&integer(o.y,-2147483648,2147483647)
        &&typeof o.dead==='boolean'&&typeof o.levelComplete==='boolean','DOOM_POLICY_OBSERVATION_INVALID');
    if(spatial){
        const relative=(value,size)=>Array.isArray(value)&&value.length===size
            &&integer(value[size===4?1:0],-180,180)&&integer(value[size===4?2:1],0,2048);
        need(integer(o.angle,0,0xffffffff)&&Array.isArray(o.clearance)&&o.clearance.length===5&&o.clearance.every(n=>integer(n,0,1024))
            &&(o.enemy===null||relative(o.enemy,2))
            &&(o.target===null||relative(o.target,4)&&integer(o.target[0],1,5)&&integer(o.target[3],1,0xffffffff)),
            'DOOM_POLICY_OBSERVATION_INVALID');
        if(world){
            const w=o.world,r=o.reference;
            need(Array.isArray(w)&&w.length===9&&integer(w[0],0,65535)&&integer(w[1],0,65535)
                &&integer(w[2],-1,Math.max(-1,w[0]-1))&&integer(w[3],0,8192)&&integer(w[4],0,8192)
                &&integer(w[5],0,131070)&&integer(w[6],0,63)&&integer(w[7],0,7)&&integer(w[8],0,o.gameTic)
                &&(r===null||Array.isArray(r)&&r.length===8&&integer(r[0],1,execution?7:6)&&integer(r[1],-180,180)
                    &&integer(r[2],0,65535)&&integer(r[3],1,0xffffffff)&&integer(r[4],2,5)
                    &&integer(r[5],1,0xffffffff)&&integer(r[6],0,7)&&integer(r[7],0,4096)),
                'DOOM_POLICY_OBSERVATION_INVALID');
        }
        if(execution)need(Array.isArray(o.execution)&&o.execution.length===3&&integer(o.execution[0],0,1)&&o.execution[1]===7
            &&integer(o.execution[2],0,1)&&(o.execution[2]===0||o.execution[0]===1),'DOOM_POLICY_OBSERVATION_INVALID');
        return {...o,clearance:[...o.clearance],enemy:o.enemy?[...o.enemy]:null,target:o.target?[...o.target]:null,
            ...(world?{world:[...o.world],reference:o.reference?[...o.reference]:null}:{}),...(execution?{execution:[...o.execution]}:{})};
    }
    return {...o};
}
const phase=o=>({menu:'m',demo:'d',level:'l',intermission:'i',finale:'f'}[o.phase]);
function statusBins(o){return [digit(o.health/10),digit(Math.max(0,o.ammo)/10),digit(o.kills),digit(o.map),
    digit(Math.abs(Math.floor((o.x??0)/65536))%10),digit(Math.abs(Math.floor((o.y??0)/65536))%10),String(+o.dead),String(+o.levelComplete)];}
const worldObservation=o=>['gg.guest-doom.observation.v3','gg.guest-doom.observation.v4'].includes(o.schema),
    spatialObservation=o=>worldObservation(o)||o.schema==='gg.guest-doom.observation.v2';
const keyColors=keys=>(keys&7)|((keys>>>3)&7),MOTION_KEYS='0123456789abcdefghijklmn';
const GOALS=Object.freeze({p:'Utforska och hitta vägen',f:'Hantera synlig fiende',g:'Undersök passage eller reglage',k:'Nå synlig utgång',
    i:'Hämta synlig nyckel',h:'Hämta synlig hälsa',j:'Hämta synlig ammunition'});
const WALL_RANGES=[16,24,48,64,96,160,256,512,1023],TARGET_RANGES=[24,48,64,96,160,256,512,1024,1536],
    BEARINGS=[-90,-45,-15,-5,5,15,45,90,179];
const rangeDigit=(value,edges)=>{const index=edges.findIndex(edge=>value<=edge);return String(index<0?9:index);};
function motionSince(o,previous){
    if(!previous||previous.observation.phase!=='level'||o.phase!=='level'||previous.observation.map!==o.map
        ||previous.observation.episode!==o.episode||previous.observation.dead||o.dead)return 'a';
    const distance=Math.hypot((o.x-previous.observation.x)/65536,(o.y-previous.observation.y)/65536);
    return distance>=1?'m':['b','c','h'].includes(previous.action)?'s':'a';
}
function spatialState(o,focus,previous){
    const target=o.target,reference=worldObservation(o)?o.reference:null,
        urgent=!worldObservation(o)&&target&&(target[0]===4&&o.health<40||target[0]===5&&o.ammo>=0&&o.ammo<4);
    let entity=null,goal='p',worldReference=false;
    if(urgent||target&&focus==='n'){
        goal={1:'g',2:'k',3:'i',4:'h',5:'j'}[target[0]];entity=[{1:'d',2:'x',3:'k',4:'h',5:'m'}[target[0]],target[1],target[2]];
    }
    if(reference&&focus==='n'){
        goal=[1,7].includes(reference[0])?'g':{2:'k',3:'i',4:'h',5:'j'}[reference[4]];
        entity=['r',reference[1],reference[2]];worldReference=true;
    }else if(!urgent&&o.enemy&&focus==='m'){goal='f';entity=['e',...o.enemy];}
    // Explicit active play seeks an effect. Idle remains available in menus
    // and the legacy diagnostic path; PAUSA/manual takeover still stops play.
    const motion=motionSince(o,previous),allowed=[...'bcdefghij'];
    // These are affordances, not a route or an externally supplied action.
    // A clear centre ray does not prove that the player's whole body fits;
    // measured failure also remains visible in the model's next input.
    const blocked=o.clearance[2]<=24||motion==='s'&&o.clearance[2]<48;
    // The mask may describe a later lock or the color of a key to fetch.
    // Only a one-portal exit-door reference binds it to this immediate door.
    const immediateLock=reference&&reference[0]===1&&reference[4]===2&&reference[7]===1,
        missingImmediateKey=immediateLock&&(reference[6]&~keyColors(o.world[6]))!==0;
    const usable=target&&[1,2].includes(target[0])&&target[2]<=96&&Math.abs(target[1])<=50
            &&(!missingImmediateKey||reference[3]!==target[3])
        ||reference&&reference[0]===1&&reference[2]<=96&&Math.abs(reference[1])<=50
            &&!missingImmediateKey;
    const actions=allowed.filter(action=>!(blocked&&['b','h'].includes(action))
        &&!((o.ammo===0||!o.enemy)&&['f','h','i','j'].includes(action))&&!(action==='g'&&!usable));
    return {goal,goalLabel:worldReference?GOALS[goal].replace('synlig ',''):GOALS[goal],entity,motion,blocked,allowed:actions,worldReference};
}
function spatialInput(o,kind,state,previous){
    const entity=state.entity;
    const inventory=worldObservation(o)?MOTION_KEYS[keyColors(o.world[6])+8*(state.motion==='s'?2:state.motion==='m'?1:0)]:state.motion;
    return ['d',kind,phase(o),state.goal,digit(o.health/10),digit(Math.max(0,o.ammo)/10),previous?.action??'a',inventory,
        ...o.clearance.map(distance=>rangeDigit(distance,WALL_RANGES)),entity?.[0]??'0',
        entity?rangeDigit(entity[1],BEARINGS):'4',entity?rangeDigit(entity[2],TARGET_RANGES):'9'];
}
export function createDoomPolicy({vocab,context=16,seed=1,now=()=>performance.now(),maxDecisions=256,maxMs=120000,untilPause=false,replayAvailable=false,goalDirected=true,continuousLearning=false}={}){
    need(context===16&&Array.isArray(vocab)&&[...'daomnp0123456789abcdefghijklf'].every(c=>vocab.includes(c))
        &&Number.isInteger(maxDecisions)&&maxDecisions>=1&&maxDecisions<=256
        &&Number.isFinite(maxMs)&&maxMs>0&&maxMs<=120000&&typeof untilPause==='boolean'&&typeof replayAvailable==='boolean'&&typeof goalDirected==='boolean'
        &&typeof continuousLearning==='boolean'
        &&integer(seed,0,0xffffffff)&&typeof now==='function','DOOM_POLICY_OPTIONS_INVALID');
    const began=now();let enabled=true,reason='',decisions=0,modelChoices=0,explorations=0,score=0,latest=null,
        last=null,cached=null,rng=(seed>>>0)||1,held=[],queue=[],trainingAt=0,continuousSegmentAt=0,lastSequence=-1,busy=false,lastTime=began,
        visitEpoch=null,previousDead=false,predictionCalls=0,predictionMs=0,maxPredictionMs=0,hasReplay=replayAvailable,
        decisionCalls=0,decisionMs=0,maxDecisionMs=0,perception=null,trace=[],guidedChoices=0,navigation=null;
    need(Number.isFinite(began)&&began>=0,'DOOM_POLICY_CLOCK_INVALID');
    const visited=new Set(),counts={kills:0,damage:0,ammoUsed:0,completed:0,deaths:0,newTiles:0};
    const targetBest=new Map(),spatialOutcomes={approach:0,alignment:0,keysAcquired:0,doorsOpened:0,healthGained:0,blockedIntervals:0};
    const random=()=>{rng^=rng<<13;rng^=rng>>>17;rng^=rng<<5;return (rng>>>0)/4294967296;};
    const release=()=>{const events=held.map(key=>({key,pressed:false}));held=[];return events;};
    const sampleClock=()=>{const time=now();need(Number.isFinite(time)&&time>=lastTime,'DOOM_POLICY_CLOCK_INVALID');lastTime=time;return time;};
    const expired=()=>{const elapsed=sampleClock()-began;return !untilPause&&(elapsed>=maxMs||decisions>=maxDecisions);};
    const trainingReady=()=>enabled&&(queue.length>0||hasReplay)&&decisions-trainingAt>=16;
    const stop=value=>{enabled=false;reason=value;last=null;trace=[];if(navigation)navigation.lastAction=null;return release();};
    const tile=o=>o.phase==='level'&&Number.isInteger(o.x)&&Number.isInteger(o.y)?o.episode+':'+o.map+':'+Math.floor(o.x/(64*65536))+':'+Math.floor(o.y/(64*65536)):null;
    const progressTarget=o=>worldObservation(o)&&o.reference?o.reference:o.target;
    const progressKey=o=>{const target=progressTarget(o);return target?o.episode+':'+o.map+':'+target[0]+':'+target[3]+':'+(target[5]??0):null;};
    function targetAdvance(o,credit){
        const target=progressTarget(o),none={approach:0,alignment:0};
        if(!spatialObservation(o)||o.phase!=='level'||o.dead||!target||worldObservation(o)&&target[0]===7)return none;
        const [,bearing,distance]=target,key=progressKey(o),best=targetBest.get(key),angle=Math.abs(bearing);
        if(best===undefined){if(targetBest.size<64)targetBest.set(key,{distance,angle});return none;}
        const approach=credit?Math.min(32,Math.max(0,best.distance-distance)):0,
            alignment=credit&&worldObservation(o)?Math.min(45,Math.max(0,best.angle-angle)):0;
        best.distance=Math.min(best.distance,distance);best.angle=Math.min(best.angle,angle);return {approach,alignment};
    }
    function observe(o){
        const epoch=o.episode+':'+o.map,reborn=previousDead&&!o.dead&&o.phase==='level',changed=visitEpoch!==epoch;
        if(changed||reborn){visited.clear();targetBest.clear();trace=[];navigation=null;visitEpoch=epoch;}
        previousDead=o.dead;
        if(!last||changed||reborn){const key=tile(o);if(key&&visited.size<64)visited.add(key);targetAdvance(o,false);return;}
        const old=last.observation;
        if(old.phase!=='level'){
            // Entering a level establishes the actual spawn tile. Standing
            // there next interval must not earn exploration credit.
            trace=[];const key=tile(o);if(o.phase==='level'&&key&&visited.size<64)visited.add(key);targetAdvance(o,false);return;
        }
        if(!['level','intermission','finale'].includes(o.phase))return;
        const raw={kills:Math.max(0,o.kills-old.kills),damage:Math.max(0,old.health-o.health),
            ammoUsed:old.ammo>=0&&o.ammo>=0?Math.max(0,old.ammo-o.ammo):0,
            completed:Number(o.levelComplete&&!old.levelComplete),deaths:Number(o.dead&&!old.dead),newTiles:0},key=tile(o);
        if(key&&!visited.has(key)&&visited.size<64){visited.add(key);raw.newTiles=1;}
        let reward=10*raw.kills-.1*raw.damage-.01*raw.ammoUsed+100*raw.completed-25*raw.deaths+.1*raw.newTiles-.005,spatial=null;
        if(spatialObservation(o)&&spatialObservation(old)){
            // Progress is a new best distance for a real local target, not a
            // repeated reward for walking towards/away from the same object.
            const sameTarget=progressKey(old)!==null&&progressKey(old)===progressKey(o),progress=targetAdvance(o,sameTarget),
                world=worldObservation(o)&&worldObservation(old),
                acquired=world?keyColors(o.world[6])&~keyColors(old.world[6]):0,
                doors=world&&[1,7].includes(old.reference?.[0])&&o.reference?.[0]===6
                    &&old.reference[3]===o.reference[3]&&old.reference[5]===o.reference[5]
                    &&o.clearance[2]>=old.clearance[2]+24&&Math.abs(o.reference[1])<=50?1:0;
            spatial={...progress,keysAcquired:(acquired&1)+((acquired>>>1)&1)+((acquired>>>2)&1),doorsOpened:doors,
                healthGained:Math.max(0,o.health-old.health),blockedIntervals:Number(motionSince(o,last)==='s')};
            // Ammo describes the ready weapon. A switch may change this count
            // without a pickup, so an increase alone must not earn a label.
            reward+=.002*spatial.approach+.001*spatial.alignment+2*spatial.keysAcquired+.5*spatial.doorsOpened
                +.1*spatial.healthGained-.02*spatial.blockedIntervals;
            for(const key of Object.keys(spatialOutcomes))spatialOutcomes[key]+=spatial[key];
        }
        score+=reward;for(const key of Object.keys(counts))counts[key]+=raw[key];
        // Only a measured positive outcome supplies a label. Repeating the
        // policy's own predictions without a positive result is not training.
        if(reward>0){
            const credited=spatial?trace.slice(-3):[last];
            for(let at=0;at<credited.length;at++)for(const row of credited[at].rows){
                queue.push({...row,input:[...row.input],score:Math.min(1000000,reward*2**(at-credited.length+1))});if(queue.length>16)queue.shift();}
        }
        latest={...o,reward,raw,...(spatial?{spatial}: {})};
    }
    // Programmed task guidance narrows the existing head's choices. It is not
    // learned navigation, a second net, or evidence that a suggested route
    // was traversed. Only subsequent engine outcomes may create replay.
    function directedPlan(o){
        const reference=o.reference,owned=keyColors(o.world[6]),enemy=o.enemy,
            missing=reference&&reference[0]===1&&reference[4]===2&&reference[7]===1?reference[6]&~owned:0,
            previous=navigation?.previous,damage=previous?Math.max(0,previous.health-o.health):0,
            threat=enemy&&o.ammo!==0&&(enemy[1]<=96||damage>0&&enemy[1]<=256),
            critical=reference&&((reference[4]===4&&o.health<40)||(reference[4]===5&&o.ammo>=0&&o.ammo<5));
        let target=null,focus='p',intent='Utforska',reason='Ingen användbar målreferens; följ fri geometri',goal='p',worldReference=false;
        if(o.dead){intent='Börja om';reason='Spelaren är död';}
        else if(o.phase!=='level'){intent=o.phase==='intermission'||o.phase==='finale'?'Fortsätt till nästa bana':'Starta spelet';reason='Avsluta menyn eller mellansekvensen';}
        else if(threat&&(!critical||enemy[1]<=48)){
            target=[0,...enemy,0];focus='m';goal='f';intent='Hantera hot';reason=damage?'Synlig fiende och faktisk skada':'Fiende nära spelaren';
        }else if(reference&&!missing){
            target=reference;focus='n';worldReference=true;goal=[1,7].includes(reference[0])?'g':{2:'k',3:'i',4:'h',5:'j'}[reference[4]];
            intent=reference[0]===7?'Vänta på passage':reference[0]===1?'Använd passage eller reglage':{2:'Nå utgången',3:'Hämta nödvändig nyckel',4:'Hämta hälsa',5:'Hämta ammunition'}[reference[4]];
            reason=reference[0]===7?'Spelet öppnar passagen; invänta verkligt fritt utrymme':reference[0]===1?'Använd passagen eller reglaget på vägen mot målet':reference[0]===6?'Följ geometrisk delpunkt mot målet':'Närma dig det aktuella målet';
        }else if(o.target&&([1,2,3].includes(o.target[0])||o.target[0]===4&&o.health<70||o.target[0]===5&&o.ammo>=0&&o.ammo<5)
            &&!(missing&&o.target[0]===1&&o.target[3]===reference[3])){
            target=o.target;focus='n';goal={1:'g',2:'k',3:'i',4:'h',5:'j'}[target[0]];
            intent={1:'Använd passage eller reglage',2:'Nå utgången',3:'Hämta nyckel',4:'Hämta hälsa',5:'Hämta ammunition'}[target[0]];reason='Använd en verklig lokal målobservation';
        }else if(missing){intent='Sök nödvändig nyckel';reason='Dörrens nyckel saknas; undvik upprepade användningsförsök';}
        else if(enemy&&o.ammo!==0){target=[0,...enemy,0];focus='m';goal='f';intent='Hantera hot';reason='Synlig fiende utan annan användbar målreferens';}
        const incompleteRoute=o.phase==='level'&&!o.dead&&!reference&&o.world[5]>0&&(o.world[7]&4)===0&&!target&&!enemy&&!damage;
        if(incompleteRoute){intent='Ruttunderlag ofullständigt';reason='Ofullständigt ruttunderlag; ingen verifierad delpunkt att följa';}
        const key=o.episode+':'+o.map+':'+o.phase+':'+(target?target[0]+':'+target[3]+':'+(target[4]??0)+':'+(target[5]??0):'utforska')+(focus==='m'?':kills:'+o.kills:''),
            bearing=target?.[1]??null,distance=target?.[2]??null;
        if(!navigation||navigation.key!==key)navigation={key,stalledIntervals:0,recoveryStep:0,useAttempts:0,attackIntervals:0,lastAction:null,previous:null,
            side:o.clearance[0]>=o.clearance[4]?'d':'e'};
        const nav=navigation,prior=nav.previous,moved=prior?Math.hypot((o.x-prior.x)/65536,(o.y-prior.y)/65536)>=2:false,
            // Correcting a detour is real control progress even before it
            // beats an earlier best. Historical extrema belong to reward
            // admission in targetBest, not to this interval's stall test.
            better=target&&prior&&(distance<prior.distance-2||Math.abs(bearing)<prior.angle-3),
            progressed=better||!target&&moved;
        if(progressed){nav.stalledIntervals=0;nav.recoveryStep=0;nav.useAttempts=0;nav.attackIntervals=0;}
        else if(prior&&focus==='m'&&['f','h'].includes(nav.lastAction)){
            nav.attackIntervals++;
            // Actual ammunition spent explains stationary combat progress,
            // without turning firing itself into a positive replay outcome.
            // A bounded attack window cannot hold the same target forever.
            if(nav.attackIntervals>=8)nav.stalledIntervals=3;
            else if(o.ammo===-1||prior.ammo>=0&&o.ammo>=0&&o.ammo<prior.ammo)nav.stalledIntervals=0;
            else nav.stalledIntervals++;
        }else if(prior&&nav.lastAction&&nav.lastAction!=='a')nav.stalledIntervals++;
        if(!nav.recoveryStep){const left=o.clearance[0]+o.clearance[1],right=o.clearance[3]+o.clearance[4];
            if(left!==right)nav.side=left>right?'d':'e';}
        nav.previous={x:o.x,y:o.y,health:o.health,ammo:o.ammo,kills:o.kills,distance,angle:bearing===null?null:Math.abs(bearing)};
        const state=spatialState(o,focus,last),clear=o.clearance[2]>=48&&o.clearance[1]>=24&&o.clearance[3]>=24;
        Object.assign(state,{goal,goalLabel:intent,entity:target?[worldReference?'r':focus==='m'?'e':{1:'d',2:'x',3:'k',4:'h',5:'m'}[target[0]],bearing,distance]:null,worldReference});
        let actions;
        if(o.dead)actions=[nav.lastAction==='g'?'a':'g'];
        else if(o.phase!=='level')actions=[nav.lastAction==='k'||nav.lastAction==='g'?'a':o.phase==='intermission'||o.phase==='finale'?'g':'k'];
        else if(worldReference&&target[0]===7)actions=['a'];
        else if(incompleteRoute)actions=['a'];
        else{
            if((nav.stalledIntervals>=3||nav.useAttempts>=3)&&nav.recoveryStep===0)nav.recoveryStep=1;
            if(nav.recoveryStep){
                intent='Ta sig loss';reason=['','Backa kort från hindret','Vrid mot den öppnare sidan','Pröva den nya fria riktningen','Bedöm målet igen'][nav.recoveryStep];
                actions=nav.recoveryStep===1?['c']:nav.recoveryStep>=3&&clear?['b']:[nav.side];
            }else if(target){
                if(Math.abs(bearing)>20)actions=[bearing>0?'d':'e'];
                else{
                    const sectorExit=worldReference&&target[0]===2&&target[3]>=0x80000000,
                        usable=!missing&&(target[0]===1||target[0]===2&&!sectorExit&&(!worldReference||target[7]===0))&&distance<=56;
                    if(usable){
                        actions=[nav.lastAction==='g'?'b':'g'];reason=nav.lastAction==='g'?'Släpp användning och pröva vägen vidare':'Pulsa användning nära passagen eller reglaget';
                    }else if(focus==='m'){actions=[!clear||distance<=64?'f':'h'];reason=actions[0]==='f'?'Skjut mot det nära eller blockerande hotet':'Närma dig och skjut mot hotet';}
                    else if(clear){actions=enemy&&Math.abs(enemy[0])<=20&&enemy[1]<=512&&o.ammo!==0?['b','h']:['b'];}
                    else {actions=[nav.side];reason='Främre geometri är blockerad; vrid mot en öppnare sida';}
                }
            }else actions=clear?['b']:[nav.side];
        }
        state.allowed=actions;
        return {focus,state,guidance:{mode:'goal-directed',source:'programmed-goal-guidance',intent,reason,action:null,allowedActions:[...actions],
            waypointKind:target?.[0]??null,goalKind:worldReference?target[4]:target?.[0]??null,bearing,distance,
            stalledIntervals:nav.stalledIntervals,recoveryStep:nav.recoveryStep,useAttempts:nav.useAttempts,attackIntervals:nav.attackIntervals,missingKeyColors:missing,
            incompleteRoute,coarseReference:worldReference&&(target[0]===6||o.world[7]!==7)}};
    }
    async function choose(input,allowed,predict,signal,directed=false){
        need(!signal?.aborted&&enabled&&!expired(),'DOOM_POLICY_CANCELLED');
        const started=sampleClock();let result;predictionCalls++;
        try{result=await predict(input,signal);}
        finally{const elapsed=sampleClock()-started;predictionMs+=elapsed;maxPredictionMs=Math.max(maxPredictionMs,elapsed);}
        need(!signal?.aborted&&enabled&&!expired(),'DOOM_POLICY_CANCELLED');
        need(result?.status==='PASS'&&result.probabilities?.length===vocab.length,'DOOM_POLICY_PREDICTION_INVALID');
        let selected=allowed[0],best=-Infinity;
        for(const target of allowed){const value=result.probabilities[vocab.indexOf(target)];
            need(Number.isFinite(value)&&value>=0&&value<=1,'DOOM_POLICY_PREDICTION_INVALID');
            if(value>best){best=value;selected=target;}}
        if(directed){if(allowed.length===1)guidedChoices++;else modelChoices++;}
        else if(random()<.1){selected=allowed[Math.floor(random()*allowed.length)];explorations++;}else modelChoices++;
        return selected;
    }
    return {
        stop,release,expired,trainingReady,
        suspend(){last=null;trace=[];if(navigation)navigation.lastAction=null;return release();},
        setReplayAvailable(value){need(typeof value==='boolean','DOOM_POLICY_REPLAY_INVALID');hasReplay=value;},
        status:()=>({schema:DOOM_POLICY_SCHEMA,enabled,reason,decisions,modelChoices,guidedChoices,goalDirected,continuousLearning,trainingReady:trainingReady(),explorations,score,
            continuous:untilPause,maxDecisions:untilPause?null:maxDecisions,maxMs:untilPause?null:maxMs,
            predictionCalls,predictionMs,maxPredictionMs,
            decisionCalls,decisionMs,maxDecisionMs,
            outcomes:{...counts},latest:latest?structuredClone(latest):null,pendingRows:queue.length,replayAvailable:hasReplay,
            perception:perception?structuredClone(perception):null,spatialOutcomes:{...spatialOutcomes},
            objective:'Överlev, hantera hinder och nå utgången; verklig spelarrelativ geometri och utfallsvalt replay. Förbättrad spelförmåga behöver mätas.'}),
        // Draining completed labels is independent of play. In continuous
        // mode the current action/trace still owns its next actual outcome;
        // the bounded trainer receives only these independently owned rows.
        takeReplay(){const result=queue.map(row=>({...row,input:[...row.input]}));queue=[];trainingAt=decisions;return result;},
        async decide({observation,frame},predict,{signal,withPredictor}={}){
            const o=admitDoomObservation(observation);
            need(withPredictor===undefined||typeof withPredictor==='function','DOOM_POLICY_PREDICTOR_INVALID');
            if(!enabled)return {events:release()};
            need(!spatialObservation(o)||['s','x'].every(token=>vocab.includes(token)),'DOOM_POLICY_SPATIAL_VOCABULARY_INVALID');
            need(!worldObservation(o)||[...MOTION_KEYS,'r'].every(token=>vocab.includes(token)),'DOOM_POLICY_WORLD_VOCABULARY_INVALID');
            if(signal?.aborted)return {events:stop('CANCELLED')};
            if(expired())return {events:stop('LIMIT'),stop:true};
            need(!busy&&(typeof predict==='function'||typeof withPredictor==='function'),'DOOM_POLICY_BUSY');busy=true;
            let decisionStarted=null;
            try{
            need(frame?.sequence===o.sequence&&frame.gameTic===o.gameTic,'DOOM_POLICY_STALE_FRAME');
            if(o.sequence<=lastSequence)return;lastSequence=o.sequence;
            if(last&&o.episode===last.observation.episode){
                need(o.gameTic>=last.observation.gameTic,'DOOM_POLICY_STALE_OBSERVATION');
                if(o.gameTic-last.observation.gameTic<7&&o.dead===last.observation.dead
                    &&o.levelComplete===last.observation.levelComplete&&o.phase===last.observation.phase)return;
            }
            observe(o);
            // End the action interval before any new prediction/keydown. The
            // post-training resume has no pending action to credit twice.
            if(!continuousLearning&&trainingReady()){last=null;trace=[];return {events:release(),stop:true};}
            // Preserve the bounded action replan that used to accompany a
            // training pause, while the same guest keeps executing. Replay
            // drains/worker completion cannot change this control cadence.
            if(continuousLearning&&(queue.length>0||hasReplay)&&decisions-continuousSegmentAt>=16){
                continuousSegmentAt=decisions;last=null;trace=[];if(navigation)navigation.lastAction=null;
                return {events:release(),stop:false};
            }
            decisionStarted=sampleClock();decisionCalls++;
            let invoked=false;
            const run=async predictCurrent=>{
            need(!invoked&&typeof predictCurrent==='function','DOOM_POLICY_PREDICTOR_INVALID');invoked=true;
            const spatial=spatialObservation(o),directed=goalDirected&&worldObservation(o),plan=directed?directedPlan(o):null,
                fresh=spatial?null:frameBins(frame),status=spatial?null:statusBins(o),rows=[];
            let bins=status,previousReward=digit((latest?.reward??0)+4);
            const input=kind=>['d',kind,phase(o),digit(o.health/10),digit(Math.max(0,o.ammo)/10),last?.action??'a',previousReward,
                cached?'0':'1',...bins];
            // One chosen source supplies the action input. A second source
            // choice used to replace the first completely, paying another
            // full prediction without retaining any combined information.
            const sensorInput=spatial?spatialInput(o,'o',plan?.state??spatialState(o,'n',last),last):input('o'),
                focuses=plan?[plan.focus]:worldObservation(o)&&o.reference&&!o.enemy?['n','p']:SENSORS,
                selected=await choose(sensorInput,focuses,predictCurrent,signal,directed);
            rows.push({input:sensorInput,target:selected});if(!spatial)bins=selected==='m'?fresh:selected==='n'?status:cached??status;
            const state=plan?.state??(spatial?spatialState(o,selected,last):null),
                values=spatial?spatialInput(o,'a',state,last):input('a'),
                allowed=plan?state.allowed:o.phase==='level'&&!o.dead?(state?state.allowed:[...'abcdefghij']):o.dead&&spatial?[...'agk']:[...'ak'],
                action=await choose(values,allowed,predictCurrent,signal,directed),nextKeys=ACTIONS[action],
                events=[...held.filter(key=>!nextKeys.includes(key)).map(key=>({key,pressed:false})),
                    ...nextKeys.filter(key=>!held.includes(key)).map(key=>({key,pressed:true}))];
            need(Number.isSafeInteger(decisions)&&decisions<2**48-1,'DOOM_POLICY_COUNTER_OVERFLOW');
            rows.push({input:values,target:action});held=[...nextKeys];cached=spatial?null:[...bins];last={observation:o,action,rows};
            if(plan){
                plan.guidance.action=action;navigation.lastAction=action;if(action==='g')navigation.useAttempts++;
                if(navigation.recoveryStep){navigation.recoveryStep++;if(navigation.recoveryStep>4){navigation.recoveryStep=0;navigation.stalledIntervals=0;navigation.useAttempts=0;navigation.attackIntervals=0;}}
            }
            if(spatial){trace.push(last);if(trace.length>3)trace.shift();
                perception={schema:o.schema,angle:o.angle,clearance:[...o.clearance],enemy:o.enemy?[...o.enemy]:null,target:o.target?[...o.target]:null,
                    goal:state.goal,goalLabel:state.goalLabel,motion:state.motion,blocked:state.blocked,allowed:[...allowed],
                    ...(plan?{guidance:plan.guidance}:{}),
                    focus:selected,focusLabel:{m:'Synlig fiende',n:'Målreferens',p:'Utforskning'}[selected],availableFocuses:[...focuses],
                    ...(o.execution?{execution:[...o.execution]}:{}),
                    ...(worldObservation(o)?{world:[...o.world],reference:o.reference?[...o.reference]:null,worldReference:state.worldReference,
                        worldComplete:o.world[7]===7,worldAgeTics:o.gameTic-o.world[8],keyColors:keyColors(o.world[6])}:{})};}
            else perception=null;
            decisions++;
            // Training requests a drained kernel boundary only for actual
            // outcome-selected examples, including already retained replay.
            if(expired())return {events:[...events.filter(event=>!event.pressed),...stop('LIMIT')],stop:true};
            return {events,stop:false};
            };
            const response=withPredictor?await withPredictor(run):await run(predict);
            need(invoked,'DOOM_POLICY_PREDICTOR_INVALID');return response;
            }catch(error){
                if(!enabled)return {events:release()};
                if(signal?.aborted)return {events:stop('CANCELLED')};
                if(expired())return {events:stop('LIMIT'),stop:true};
                throw error;
            }finally{
                busy=false;
                if(decisionStarted!==null){const elapsed=sampleClock()-decisionStarted;decisionMs+=elapsed;maxDecisionMs=Math.max(maxDecisionMs,elapsed);}
            }
        }
    };
}
