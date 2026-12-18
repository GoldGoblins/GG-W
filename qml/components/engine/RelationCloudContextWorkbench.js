import {MAX_BYTES,combine} from './RelationCloudContext.js';
import {loadSurvey,survey} from './RelationCloudSurvey.js';
import {atlas,bands,catalogue,neighbours,location as spaceDistance,physicsLabel,timeLabel,setOrbitTick,moonList} from './RelationCloudCosmos.js';
import {nearby,shiftTick} from './RelationCloudEncounters.js';
import {harbours} from './RelationCloudFleet.js';
import {propose} from './RelationCloudGuilds.js';
import {motionLearner} from './RelationCloudMotion.js';
import {instruments} from './RelationCloudAdventure.js';
import {cityList,zodiac,chronicle,introduction} from './RelationCloudCities.js';
import {atlasText,visit} from './RelationCloudPlanet.js';
import {sceneNavigation} from './RelationCloudSceneCamera.js';
import {liveDisplay} from './RelationCloudDisplay.js';
import {coastLearner,coastPrompt,coastHome,coastSeed,coastSerial} from './RelationCloudCoast.js';

// One pending operation across all spheres. A new job can never consume
// callbacks from a previous build, including one cancelled during file I/O.
function lane(progress,partial){
    const worker=new Worker(new URL('./RelationCloudContextWorker.js',import.meta.url),{type:'module'});
    let pending,failed=false;
    function fail(){
        failed=true;
        clearTimeout(pending?.timeout);
        pending?.reject(Error('CONTEXT_WORKER'));
        pending=null;
    }
    worker.onerror=worker.onmessageerror=fail;
    worker.onmessage=({data})=>{
        if(!pending)return;
        if(data.partial){partial(data.partial);return;}
        if(data.progress!==undefined){
            clearTimeout(pending.timeout);pending.timeout=setTimeout(fail,60000);
            progress(data.progress);return;
        }
        const job=pending;pending=null;clearTimeout(job.timeout);
        if(data.error)job.reject(Error(data.error));else job.resolve(data.value);
    };
    return {
        request(data){
            return new Promise((resolve,reject)=>{
                if(failed||pending)throw Error('CONTEXT_WORKER');
                const timeout=setTimeout(fail,60000);
                pending={resolve,reject,timeout};
                const buffer=data.fields?.buffer??data.bytes?.buffer??data.neural?.weights.buffer;
                worker.postMessage(data,buffer?[buffer]:[]);
            });
        },
        close(){clearTimeout(pending?.timeout);fail();worker.terminate();}
    };
}

export function createContextWorkbench({ready,snapshot,corpus,learn,readSource,previewAquarius,hud,caption,fireState,hasPreview,environment=()=>null,clearPreview,coastPolicy,retainCoast,motionPolicy,retainMotion}){
    const el=name=>document.getElementById('geom-context-'+name);
    if(!el('train'))return null;
    loadSurvey();
    const navigation=sceneNavigation(el('image'),environment,refreshCamera,act);
    el('image').addEventListener('click',()=>{
        const canvas=el('image').querySelector('canvas');
        if(canvas)previewAquarius?.(canvas,true);
    });
    const fmt=n=>n.toLocaleString('sv-SE'),encode=text=>new TextEncoder().encode(text);
    const put=(id,value)=>{
        const node=el(id);node.textContent=value;
        if(['time','output','decoder'].includes(id))node.hidden=value==='—'||!value;
    };
    let worker=null,reference=null,busy=false,run=0,loaded=false,retainedBytes=0;
    let staging=null,aquarius=null,lesson='',history=null,adding=false,player=null;
    let scene=null,live=false,rendering=null,revision=0,queued='',booting=false,resolving=false,seconds=0,light=null,weather='';
    const turns=[];
    function sceneFrame(width,steps=0,parallel=false){
        return worker.request({op:scene.fire?'fire':'field',width,steps,parallel,view:navigation.view,
            seconds,light,wind:scene.wind});
    }
    // Paused views are redrawn on demand. Coalesce all motion received during
    // a render into a single next view, sharing the same simulation worker.
    function refreshCamera(){
        adventure.paint();
        if(player?.display)player.display.send({view:navigation.view,light,weather});
        if(!scene||scene.island||busy||player||reference)return;
        revision++;
        if(rendering)return;
        const owner=scene;
        rendering=(async()=>{
            try{
                while(owner===scene&&!busy&&!player){
                    const version=revision;
                    const {image}=await sceneFrame(320);
                    if(owner!==scene||busy)return;
                    presentImage(image);
                    if(version===revision)return;
                }
            }catch{if(owner===scene)put('status','Kunde inte uppdatera kameran.');}
            finally{rendering=null;}
        })();
    }
    let coast=null,edition=0,coastName='',coastLesson=0,round=0,lastLesson='',ramOnly=false;
    let predictor=null,encounter=null,ramMotion=false;
    // This is the displayed scene's epoch, including freeze/restore time.
    // Time travel is only defined on analytic actors and timed effects.
    function sceneTick(){
        const now=player.frozen?player.freezeTime:performance.timeOrigin+performance.now();
        return player.frozen&&player.cursor!=null?player.cursor:
            Math.max(0,Math.round((seconds+(now-player.epoch-(player.delay??0))*.001)*60));
    }
    // Playback is tied to the existing pauseable scene clock and stops
    // on a change of destination. Each rendered frame carries its own epoch.
    let orbitFrame=0;
    function orbitTime(space,arg){
        const help='@tid spela · @tid bakåt · @tid stopp · @tid +30 · @tid -30 · @tid 0';
        if(!arg)return timeLabel(space)+' · '+help;
        const sign=arg==='spela'?1:arg==='bakåt'?-1:0;
        if(!sign&&arg!=='stopp'&&!/^[+-]?\d+$/.test(arg))return help;
        const start=Math.round((space.days??0)*60);
        const limit='JPL-modellen täcker åren 1800–2050. Välj ett kortare steg.';
        const offset=sign||arg==='stopp'?start:arg==='0'?0:start+Number(arg)*60;
        if(!setOrbitTick(space,offset))return limit;
        cancelAnimationFrame(orbitFrame);orbitFrame=0;
        if(sign&&player?.running&&player.hd){
            freezeIsland(false);
            const epoch=sceneTick(),owner=player;
            let previous=start;
            function advance(){
                orbitFrame=0;
                if(player!==owner||!owner.running||navigation.view?.space!==space||owner.frozen)return;
                const tick=start+sign*(sceneTick()-epoch);
                if(!setOrbitTick(space,tick)){put('status',limit);return;}
                if(previous!==tick){
                    refreshCamera();
                    if(Math.floor(previous/60)!==Math.floor(tick/60))put('status',timeLabel(space)+' · @tid stopp');
                    previous=tick;
                }
                orbitFrame=requestAnimationFrame(advance);
            }
            orbitFrame=requestAnimationFrame(advance);
        }
        refreshCamera();
        return timeLabel(space)+(orbitFrame?' · '+sign+' dygn/s · @tid stopp':' · B/N ±1 dygn');
    }
    const story=chronicle(),adventure=instruments(hud,()=>navigation.view,()=>scene,story);
    let offerSerial=0;
    async function advise(){
        const offer=story.society.offer(),serial=++offerSerial;
        if(!offer||!live||!ready()||busy)return;
        const stale=()=>serial!==offerSerial||!live||!ready();
        try{
            const {neural}=await snapshot(()=>{if(stale())throw Error('STALE');});
            if(!neural||stale())return;
            const scores=await propose(offer,neural,stale);
            if(scores&&!stale()&&story.society.advise(offer,scores))adventure.action('panel','h');
        }catch(error){
            if(!stale())put('status','Rådet från modellen uteblev. Du kan välja uppdrag själv.');
        }
    }
    function act(key){
        if(key==='arrive'){
            const arrival=introduction(navigation.view.inside?'agartha':navigation.view.nara?'lyshamn':'porten');
            caption?.(arrival);put('status',arrival);return;
        }
        if(!scene?.island||!player?.hd||!player.running||busy)return;
        if(key==='b'||key==='n'){
            if(!player.frozen)freezeIsland(true);
            const space=navigation.view?.space;
            if(space&&space.days!==undefined){
                put('status',orbitTime(space,key==='b'?'-1':'+1'));return;
            }
            const tick=sceneTick();
            player.cursor=shiftTick(tick,key==='b'?-Math.min(60,tick):60);
            player.delay=player.freezeTime-player.epoch+(seconds-player.cursor/60)*1000;
            player.display.send({cursor:player.cursor,delay:player.delay,view:navigation.view});
            put('time','Scenklocka · '+(player.cursor/60).toFixed(2)+' s · pausad · spela för att fortsätta');
            put('status','Rutter, vågor och väder följer tiden. Kamera, flockminne och träning ligger kvar.');
            return;
        }
        const t=1.25+sceneTick()/60;
        if(key==='v'){
            if(encounter?.kind!=='forest'||t<encounter.start||t>=encounter.start+14){
                put('status','Använd E vid @varg och sedan V under de första 14 sekunderna.');return;
            }
            encounter={...encounter,side:-encounter.side};
            encounter.text='Vargens väg · '+(encounter.side===1?'höger':'vänster');
        }else{
            const next=nearby(navigation.view,scene.ground[17],t,encounter);
            if(!next){put('status','Gå nära en invånare, vargen eller segelbåten. E vid @porten leder till Agartha.');return;}
            if(next.kind==='lanterns'){
                next.text=story.followLights();
                adventure.action('pin','grottan');
            }
            if(next.clue)next.text=story.inspect(next.clue);
            if(!next.clue&&!['fleet','legend'].includes(next.kind)&&encounter&&next.kind===encounter.kind&&next.city===encounter.city&&next.id===encounter.id&&t>=encounter.start&&t<encounter.start+(next.kind==='forest'?14:6)){
                caption?.(encounter.text);put('status',encounter.text);return;
            }
            if(!next.clue&&next.kind==='town')next.text=story.meet(next);
            let place=next.clue;
            if(next.kind==='fleet'){
                next.text=story.fleet.meet(next.id);
                place=harbours[next.id].key;
                next.opened=story.fleet.opened();
            }else if(next.kind==='legend'){
                next.text=story.tales.hear(next.id);place=next.id;
            }
            if(place){
                const reaction=story.society.visit(place);
                next.text+=reaction;
                if(story.society.target())adventure.action('pin',story.society.target());
                else if(next.kind==='fleet'&&['morgan','tempelriddare','pirater','skattkammarön'].includes(place))
                    adventure.action('pin',story.fleet.goal());
            }
            encounter=next;
        }
        player.display.send({encounter,view:navigation.view});
        put('status',encounter.text);
        put('output',encounter.text);caption?.(encounter.text);
    }
    function studyMotion(batch){
        if(!batch||!predictor||!live||!ready())return;
        if(predictor.learn(batch)){
            const motion=predictor.memory;
            ramMotion=!retainMotion?.(motion);
            player.display.send({motion});
        }
        const {intervals,trials,accepted}=predictor.stats;
        const row=el('prediction');
        if(!row||!intervals)return;
        row.hidden=false;
        row.textContent='Rörelse · '+fmt(intervals)+' mätningar · '+accepted+'/'+trials+' förbättringar'+(ramMotion?' · bara RAM':'');
    }
    function study(count){
        if(!coast||!live||!ready())return;
        if(coast.stats.attempts>=90){
            // Survey three future layouts against the displayed coast. Never
            // replace an active mesh or spin a second simulation in the background.
            if(round>=3)return;
            const g=scene.ground,serial=edition+(++round);
            coast=coastLearner(g,coastSeed(g,serial),coastPolicy?.(),g[41]);
            coastName='Provö '+serial;
        }
        const improved=count?coast.advance(count):coast.stats.accepted>0;
        if(improved){
            ramOnly=!retainCoast?.(coast.memory);
            if(!ramOnly)lastLesson=coast.stats.lesson;
        }
        const {attempts,accepted,control,start}=coast.stats;
        const row=el('coast');
        row.hidden=false;
        row.textContent=coastName+' · RSI '+attempts+'/90 · '+accepted+' förbättringar · under 18 cm '+start.wet+' → '+control.wet+'/72'+(ramOnly?' · bara RAM':'');
        const first=scene.priority&&!round?'GG provade sektor '+(scene.priority[0]+1)+' först. ':'';
        row.title=first+'Kontrollfel för höjd och lutning '+start.loss.toFixed(5)+' → '+control.loss.toFixed(5)+
            '. För brant '+start.steep+' → '+control.steep+' av 72. Öppna en ny vy för att använda senare förbättringar.';
    }
    function setScene(camera,query=''){
        coast=null;round=0;lastLesson='';ramOnly=false;
        el('coast').hidden=true;
        encounter=null;
        predictor=camera?.island?motionLearner(motionPolicy?.()):null;
        ramMotion=false;
        if(el('prediction'))el('prediction').hidden=true;
        if(camera?.island){
            const name=query.toLowerCase();
            const serial=coastSerial(name,edition);
            if(name==='@ny ö'||name.startsWith('@ö '))edition=serial;
            const id=name==='@atoll'?1:serial%2;
            coastName=serial?'Ö '+serial:name==='@strand'?'Strand':id?'Atoll':'Lagun';
            // The GG-selected Sphere144 program remains the source of relief.
            const seed=coastSeed(camera.ground,serial);
            coast=coastLearner(camera.ground,seed,camera.initialCoast,seed,camera.priority);
            if(live&&ready())coast.advance(9);
            camera.ground=coast.ground;
            if(name!=='@strand')camera.home=coastHome(camera,id);
        }
        scene=camera??null;seconds=0;light=null;weather='';
        navigation.set(scene);adventure.paint(true);
        el('motion').hidden=el('nav').hidden=!scene;
        el('back').hidden=el('forward').hidden=!scene?.fire;
        if(scene)put('nav',scene.ground?'WASD · Högerdra för att styra · Space upp · Ctrl ned'+(scene.island?' · P racer · @båt och E ombord/av · G tredje person · Space hoppa ×2, håll andra för flyg, dubbeltryck för att landa · Shift sprint · Ctrl dyk · E möt vid @torget eller @varg · V byt vargens väg · B −1 s · N +1 s · Klicka på ljus · W flyg · Shift ökar farten · Alt finstyr · F sikta mot solen · @1561 · @städer · @biomer · @rymd':'')+' · R återställer':
            'Dra eller A/D för att rotera · hjul eller W/S för avstånd · R återställer vyn');
    }
    function presentImage({width,height,pixels}={width:320,height:180}){
        let canvas=el('image').querySelector('canvas');
        if(!canvas){
            canvas=document.createElement('canvas');
            el('image').append(canvas);el('image').hidden=false;
        }
        if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height;}
        canvas.toggleAttribute('data-awaiting-island',!pixels);
        if(pixels)canvas.getContext('2d').putImageData(new ImageData(pixels,width,height),0,0);
        previewAquarius?.(canvas,false);
    }
    function updatePlay(){
        const available=!!scene,playing=!!player?.running&&!player.frozen;
        const button=el('play');
        button.textContent=playing?'Ⅱ PAUSA':'▶ SPELA';
        button.setAttribute('aria-pressed',String(playing));
        button.disabled=!available||busy||adding||!!player&&!player.running;
        el('reset').disabled=busy||!available;
        fireState?.(available,playing,!button.disabled,!!scene?.fire,!!player?.hd,!!scene?.island);
    }
    function stopPlayback(){
        if(!player)return;
        player.running=false;
        if(!player.hd)player.display?.close();
        player.wake?.();
        updatePlay();
        return player.done;
    }
    async function playHD(session){
        const {fire,program}=scene;
        if(!(fire||program))return;
        if(!globalThis.OffscreenCanvas||!globalThis.BroadcastChannel){
            session.displayFailure='NO_CANVAS';
            return;
        }
        const fields=fire?(await sceneFrame(320,0,'display')).fields:null;
        if(player!==session||!session.running||fire&&!fields)return;
        const stepMs=aquarius.fireStepMs;
        let failed=false,from,steps=0;
        const start=performance.now();
        session.epoch=performance.timeOrigin+start;
        function report(data,popup){
            if(data.ready||player!==session||!session.hd||session.frozen)return;
            const now=performance.now(),elapsed=now-from;
            if(elapsed<500)return;
            if(scene.island&&!data.hidden&&data.fps>0){study(3);studyMotion(data.motion);}
            const stats=(popup?'Fönster':'Scen')+' · 1280 × 720 · '+data.fps.toFixed(1)+' bilder/s';
            const gpu=data.gpuMs>0?' · GPU '+data.gpuMs.toFixed(2)+' ms':'';
            const physics=fire?' · '+(steps*1000/elapsed).toFixed(1)+' steg/s · '+
                (steps*stepMs/elapsed).toFixed(2)+'× realtid · interpolerad':'';
            put('time',stats+gpu+physics);
            steps=0;from=now;
        }
        try{
            session.display=liveDisplay(el('image'),{fire,fields,program,stepMs,seconds,island:scene.island,
                coast:scene.island?scene.ground:undefined,
                epoch:session.epoch,encounter,motion:predictor?.memory,view:navigation.view,light,weather},hasPreview,report,
                reason=>{failed=true;session.displayFailure=reason;session.wake?.();});
            if(!await session.display.ready||player!==session||!session.running)return;
            session.hd=true;
            // Only admit the initial search when WebGL has shown this coast.
            if(scene.island&&!session.pauseWhenReady)study(0);
            if(session.pauseWhenReady)freezeIsland(true);
            updatePlay();
            from=performance.now();
            el('time').classList.add('live-display');
            el('time').title='Färdiga GPU-bilder per sekund. GPU visar medianen för ritning. Elden interpoleras mellan World-stegen.';
            while(player===session&&session.running&&!failed){
                const then=performance.now();
                if(fire){
                    const result=await sceneFrame(320,1,'display');
                    if(player!==session)return;
                    if(history!==result.history){
                        history=result.history;
                        put('output','Eld · '+history+' steg kan spolas tillbaka i simuleringen.');
                    }
                    steps++;
                    if(!result.fields||failed||!session.running)break;
                    session.display.send({fields:result.fields,sampledAt:performance.timeOrigin+performance.now()});
                }
                const wait=fire?stepMs-(performance.now()-then):Infinity;
                if(wait>0)await new Promise(resolve=>{
                    const timer=fire?setTimeout(resolve,wait):null;
                    session.wake=()=>{clearTimeout(timer);resolve();};
                });
                session.wake=null;
            }
        }finally{
            if(player===session){
                if(!fire&&session.hd){
                    const end=session.frozen?session.freezeTime-performance.timeOrigin:performance.now();
                    seconds+=Math.max(0,end-start-(session.delay??0))/1000;
                }
                el('time').classList.remove('live-display');el('time').removeAttribute('title');
            }
            session.display?.close();session.display=null;session.hd=false;
            if(player===session)updatePlay();
        }
    }
    async function animate(session){
        // One simulation request and at most one render. No queued frames.
        const fire=scene.fire,kind=fire?'World':'Plato';
        const dt=fire?aquarius.fireStepMs:1000/30,widths=[320,256,192,160,128];
        const baseBytes=aquarius.wasmBytes;
        let level=1,spare=0,frames=0,simMs=0,sample,painting=null;
        async function preparePainter(){
            // Admit parallel rendering only if it reproduces the current
            // paused canvas byte for byte, without advancing the simulation.
            const {fields}=await sceneFrame(320,0,true);
            if(!fields||player!==session||!session.running)return;
            try{
                session.painter=lane();
                const {image,bytes}=await session.painter.request({op:'paint-fire',fields,width:320,view:navigation.view});
                if(player!==session)return;
                const c=el('image').querySelector('canvas');
                const ref=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
                if(ref.length!==image.pixels.length||!ref.every((v,i)=>v===image.pixels[i]))
                    throw Error('PAINT_MISMATCH');
                showHeap(baseBytes+bytes);
            }catch{
                session.painter?.close();session.painter=null;
            }
        }
        function deliver(image,depth,steps,cost){
            if(player!==session)return;
            presentImage(image);
            if(fire&&history!==depth){
                history=depth;
                put('output','Eld · '+history+' steg kan spolas tillbaka i simuleringen.');
            }
            if(cost>dt){level=Math.min(widths.length-1,level+1);spare=0;}
            else if(cost<dt*.70&&++spare>=12){level=Math.max(0,level-1);spare=0;}
            else if(cost>=dt*.70)spare=0;
            frames++;simMs+=steps*dt;
            const now=performance.now(),elapsed=now-sample;
            if(elapsed>=1000){
                put('time',kind+' · '+(frames*1000/elapsed).toFixed(1)+' bilder/s · '+
                    (simMs/elapsed).toFixed(2)+'× realtid · '+image.width+' × '+image.height);
                frames=simMs=0;sample=now;
            }
        }
        async function paint(result,width,steps){
            try{
                const started=performance.now();
                const {image}=await session.painter.request({op:'paint-fire',width,fields:result.fields,view:navigation.view});
                deliver(image,result.history,steps,performance.now()-started);
            }catch{
                session.painter?.close();session.painter=null;
                if(player===session)showHeap(baseBytes);
            }
        }
        try{
            if(rendering)await rendering;
            if(player!==session)return;
            if(session.running)await playHD(session);
            if(player!==session)return;
            // A stopped island is being replaced. The normal pause path
            // freezes its GPU frame, so no Optics still belongs here.
            if(scene.island&&!session.running)return;
            if(scene.island){
                // The reference renderer has no archipelago. Keep the requested
                // scene and its camera intact for retry, including the popup.
                session.running=false;
                const cause=session.displayFailure==='NO_CANVAS'?'Öarna kräver OffscreenCanvas, BroadcastChannel och WebGL 2.':
                    session.displayFailure==='TIMEOUT'?'Renderingen tog för lång tid.':
                    /SOFTWARE|NO_GL/.test(session.displayFailure)?'WebGL 2 med grafikacceleration krävs.':'Öarna kunde inte visas.';
                put('time',cause+' Tryck på Spela för att försöka igen.');
                return;
            }
            if(fire&&session.running)await preparePainter();
            let next=performance.now();sample=next;
            while(player===session&&session.running){
                const wait=next-performance.now();
                if(wait>1){
                    await new Promise(resolve=>{
                        const timer=setTimeout(resolve,wait);
                        session.wake=()=>{clearTimeout(timer);resolve();};
                    });
                    session.wake=null;
                    continue;
                }
                const started=performance.now();
                if(started-next>dt*4)next=started;
                // While the painter overlaps simulation, give every solver
                // step a chance to reach the camera, even under heavy load.
                const steps=session.painter?1:Math.min(3,1+Math.floor(Math.max(0,started-next)/dt));
                next+=steps*dt;
                const width=widths[level];
                if(!fire)seconds+=steps*dt/1000;
                const result=await sceneFrame(width,steps,!!session.painter);
                if(painting)await painting;
                if(player!==session)return;
                if(result.fields&&session.painter)painting=paint(result,width,steps);
                else if(result.image)deliver(result.image,result.history,steps,performance.now()-started);
            }
            if(painting)await painting;
            if(player!==session)return;
            const still=await sceneFrame(320);
            if(player!==session)return;
            presentImage(still.image);if(fire)history=still.history;
            put('time',kind+' · pausad · 320 × 180');
        }catch(error){
            if(player!==session)return;
            if(error.message==='CONTEXT_WORKER')release('Aquarius svarar inte. Ladda textminnet igen.');
            else put('time','Scenen stannade. Skicka frågan igen.');
        }finally{
            session.painter?.close();
            if(player===session){showHeap(baseBytes);player=null;buttons();}
        }
    }
    function freezeIsland(frozen){
        if(!scene?.island||!player?.running)return false;
        if(!player.hd){
            player.pauseWhenReady=frozen;
            return true;
        }
        if(!!player.frozen!==frozen){
            const now=performance.timeOrigin+performance.now();
            if(frozen)player.freezeTime=now;
            else player.delay=(player.delay??0)+now-player.freezeTime;
            player.frozen=frozen;
            player.cursor=null;
            player.display.send({frozen,cursor:null,freezeTime:player.freezeTime,delay:player.delay??0});
            put('time',frozen?'Öar · pausad · 1280 × 720':'Öar · spelar…');
            updatePlay();
        }
        return true;
    }
    function togglePlayback(paused=false){
        if(el('play').disabled)return;
        if(freezeIsland(!player?.frozen))return;
        if(player){stopPlayback();return;}
        player={running:true,pauseWhenReady:paused===true};
        buttons();
        put('time',scene.island?'Bygger öarna och beräknar vågorna…':(scene.fire?'World':'Plato')+' · spelar…');
        player.done=animate(player);
    }
    function clearAnswer(replacing=false){
        lesson='';history=null;setScene(null);
        if(!replacing&&hasPreview?.())clearPreview?.();
        el('image').replaceChildren();el('program').open=false;
        put('code','');put('lesson','');
        el('files').replaceChildren();
        for(const name of ['program','image','motion','lesson','learn','files','import'])el(name).hidden=true;
    }
    function buttons(){
        const active=live&&!!aquarius;
        put('live',active?'SYSTEMET ÄR LIVE':booting?'STARTAR…':live?'MODELLEN ÄR IGÅNG':'PAUSAD');
        el('live').dataset.live=String(active);
        for(const name of ['train','aquarius','file','weights','token'])el(name).disabled=busy||adding;
        for(const name of ['generate','document','check','project'])el(name).disabled=busy||adding||!loaded;
        el('prompt').disabled=!booting&&!loaded;
        el('coach').disabled=!aquarius;
        if(!aquarius)put('rounds',booting?'laddar…':'ej laddad');
        el('guide').hidden=!aquarius&&!booting;
        el('resolve').disabled=!booting&&(!loaded||adding||busy&&!resolving);
        el('forward').disabled=busy||adding||!!player||!aquarius;
        el('back').disabled=busy||adding||!!player||!history;
        updatePlay();
        el('learn').disabled=busy||adding||!lesson;
        el('import').disabled=el('files').disabled=busy||adding;
        el('stop').disabled=!!reference||(!busy&&!loaded);
        el('cancel-reference').hidden=!reference;
    }
    function release(message='Textminnet frigjort.'){
        el('time').classList.remove('live-display');el('time').removeAttribute('title');
        booting=resolving=false;queued='';turns.length=0;put('turns','');el('log').hidden=true;
        if(player){player.running=false;player.wake?.();player.display?.close();player.painter?.close();player=null;}
        stopReference();
        run++;busy=loaded=false;retainedBytes=0;
        staging?.close();staging=null;
        worker?.close();aquarius=null;el('coach').checked=false;clearAnswer();
        worker=null;buttons();
        for(const id of ['source','size','factors','time','score','decoder','output','projection'])put(id,'—');
        put('status',message);
    }
    function stopReference(){
        if(!reference)return;
        run++;reference.close();reference=null;busy=false;
        put('reference','Avbruten.');buttons();
    }
    async function compareTeacher(files){
        if(!files.length||busy)return;
        if(player)await stopPlayback();
        if(rendering)await rendering;
        if(busy)return;
        const token=el('token').valueAsNumber;
        if(!Number.isInteger(token)||token<0||token>=128256){
            put('reference','Ange ett tokennummer mellan 0 och 128 255.');return;
        }
        const id=++run,started=performance.now();
        busy=true;put('reference','Granskar lokala viktfiler…');
        try{
            reference=lane(p=>put('reference','Läser vikter · '+(100*p).toFixed(1)+' %'));
            buttons();
            const result=await reference.request({op:'teacher',files,token});
            if(run===id)put('reference','Nästa token '+result.token+' · '+(100*result.probability).toFixed(2)+
                ' % · '+fmt(result.parameters)+' parametrar · '+Math.round((performance.now()-started)/1000)+' s');
        }catch{
            if(run===id)put('reference','Kunde inte läsa alla vikter. Kontrollera filuppsättning och BF16-format.');
        }finally{
            if(run===id){reference?.close();reference=null;busy=false;buttons();}
        }
    }
    async function job(task){
        if(busy)return;
        if(!ready()){put('status','Vänta tills modellen har lästs in.');return;}
        const token=++run;
        const check=()=>{if(token!==run||!ready())throw Error('CANCELLED');};
        busy=true;buttons();
        try{
            if(player){await stopPlayback();check();}
            if(rendering){await rendering;check();}
            await task(check);
        }
        catch(error){
            if(run!==token)return;
            if(error.message==='FILE')put('status','Välj ren UTF-8-text på 2–4 000 000 byte.');
            else release(error.message==='CANCELLED'?'Avbrutet.':'Kunde inte läsa textminnet. Ladda texten igen.');
        }finally{if(run===token){busy=false;buttons();}}
    }
    function build(file,plato=false,slot=null){
        return job(async check=>{
            put('status',plato?'Kontrollerar lokal Aquarius-kristall…':'Läser text…');
            let bytes,filename='';
            if(slot!==null){
                const reply=await readSource(slot);check();
                if(reply?.status!=='PASS'){
                    put('status','Källfilen saknas eller avviker från originalet. Textminnet är kvar.');return;
                }
                bytes=encode(reply.text);filename=reply.name;
                if(bytes.length+1+aquarius.length>MAX_BYTES){
                    put('status','Filen och kristallen överskrider textgränsen. Välj filen separat.');return;
                }
            }else if(file){
                if(file.size<2||file.size>MAX_BYTES)throw Error('FILE');
                bytes=new Uint8Array(await file.arrayBuffer());check();
                try{new TextDecoder('utf-8',{fatal:true}).decode(bytes);}
                catch{throw Error('FILE');}
                if(bytes.includes(0))throw Error('FILE');
            }else if(!plato)bytes=encode(corpus('train'));
            const {pose}=await snapshot(check,true);check();
            const started=performance.now();
            let length=bytes?.length,stats,info=null;
            const update=value=>put('status',(staging?'Bygger textminne · ':'Läser · ')+Math.floor(value*100)+' %');
            const next=staging=lane(update,bytes=>put('output',new TextDecoder().decode(bytes,{stream:true})));
            try{
                if(plato){
                    const result=await next.request({op:'aquarius',pose,bytes});
                    ({stats,length,...info}=result);
                    info.length=filename?aquarius.length:length;
                }else{
                    update(0);stats=await next.request({op:'build',bytes,pose});
                }
            }catch(error){
                check();next.close();staging=null;
                if(!plato)throw error;
                put('status','Aquarius kunde inte laddas. Kontrollera installationen med node packaging/build_aquarius.mjs.');
                return;
            }
            const previous=aquarius;
            check();worker?.close();worker=next;staging=null;loaded=true;aquarius=info;
            if(!plato&&!el('prompt').value)el('prompt').value='hej ';
            if(plato&&el('prompt').value==='hej ')el('prompt').value='';
            if(!filename)el('coach').checked=false;
            if(plato){info.cursor=filename?previous.cursor:0;put('rounds',fmt(info.rows.length)+' texter');}
            clearAnswer();
            for(const id of ['size','factors','time','score','decoder','output','projection'])put(id,'—');
            put('source',(plato?'Aquarius · ' + fmt(info.operators)+' operatorer · '+info.valid+'/'+info.paths+
                ' kontrollerade kopplingar · '+fmt(info.files)+' filer i registret'+(filename?' + '+filename:''):
                file?'Lokal fil':'Modellens text')+' · '+fmt(length)+' byte');
            const total=key=>stats.reduce((n,s)=>n+s[key],0);
            retainedBytes=total('bytes')+total('indexBytes')+length+(info?.wasmBytes??0);
            put('size',fmt(total('entries'))+' matrisvärden · '+(total('bytes')/1048576).toFixed(2)+' MiB koordinater · '+
                ((total('indexBytes')+length)/1048576).toFixed(2)+' MiB index och text');
            put('factors',fmt(total('touched'))+' av '+fmt(total('slots'))+' faktorplatser med data');
            if(plato)showHeap(info.wasmBytes);
            put('status','9/9 klot redo · byggtid '+Math.round(performance.now()-started)+' ms');
        });
    }
    function showHeap(bytes){
        retainedBytes+=bytes-aquarius.wasmBytes;aquarius.wasmBytes=bytes;
        if(!aquarius.size)aquarius.size=el('size').textContent;
        put('size',aquarius.size+' · '+(bytes/1048576).toFixed(2)+' MiB WASM · JS-objekt tillkommer');
    }
    function remember(query,reply){
        turns.unshift('› '+query+'\n'+reply.slice(0,200));
        turns.length=Math.min(6,turns.length);
        put('turns',turns.join('\n\n'));el('log').hidden=false;
    }
    let lastPickByAngle=true;
    async function resolve(move=0,query=move?'@eld':el('prompt').value.trim()){
        if((booting||resolving)&&!move&&query){
            queued=query;put('status','Nästa kommando · '+query);return;
        }
        if(!aquarius||!query||busy)return;
        const name=!move&&query.startsWith('@')?query.slice(1).toLowerCase():'';
        const space=navigation.view?.space;
        const moons=/^månar(?:\s+(.+))?$/.exec(name);
        if(moons){
            const msg=moonList(moons[1]);
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        const time=/^tid(?:\s+(.+))?$/.exec(name);
        if(time||name==='fysik'){
            const msg=!space?'Öppna ett rymdmål, till exempel @jorden.':
                time?orbitTime(space,time[1]):physicsLabel(space);
            put('output',msg);put('status',msg);remember(query,msg);caption?.(msg);return;
        }
        if(space&&(name==='synligt'||bands.includes(name))){
            space.band=bands.indexOf(name)+1;
            refreshCamera();
            const info=spaceDistance(space);
            put('output',info);put('status',info);remember(query,info);return;
        }
        if(scene?.island&&name==='racer'){
            navigation.input('key',1,0,'p');
            put('status',navigation.view.actor?.ride==='racer'?'Racer · W gas · S broms/back · A/D styr · Håll Shift för att accelerera · P kliv av':'På marken kan P växla till racer.');return;
        }
        if(scene?.island&&name==='spelare'){
            navigation.input('key',1,0,'g');
            put('status',navigation.view.actor?'Spelare · dubbelhopp och håll Space för flyg · G fri kamera':
                space||navigation.view.diving?'Välj en plats på land för spelarläge.':'Fri kamera · G spelare');return;
        }
        if(scene?.island&&['möt','bakåt','framåt','väg'].includes(name)){
            act(({'möt':'e','bakåt':'b','framåt':'n','väg':'v'})[name]);return;
        }
        if(name==='synligt'){
            put('status','Synligt ljus');return;
        }
        if(name==='rymd'||name==='avstånd'){
            const msg=name==='rymd'?atlas:space?spaceDistance(space):'Öppna @rymd för resmål utanför hemvärlden.';
            put('output',msg);put('status',msg);remember(query,msg);return;
        }
        if(['regn','dimma','klart'].includes(name)){
            if(!scene?.island||navigation.view?.space){put('status','Öppna @strand eller en biom för att byta väder.');return;}
            weather=name;refreshCamera();
            put('status','Väder · '+name);remember(query,'Väder · '+name);return;
        }
        if(name==='1561'||name==='lore'||name==='dagbok'){
            const msg=story.journal();
            put('output',msg);put('status',msg.split('\n').at(-1));remember(query,msg);return;
        }
        if(name==='städer'||name==='stjärntecken'){
            const msg=name==='städer'?cityList:zodiac;
            put('output',msg);put('status',msg);remember(query,msg);return;
        }
        if(name==='biomer'){
            put('output',atlasText);put('status',atlasText);
            remember(query,atlasText);return;
        }
        const search=name==='kalender'?['','kalender']:/^sök(?:\s+(.*))?$/.exec(name);
        const point=/^sikta(?:\s+(.*))?$/.exec(name);
        const inspect=name==='nära'||name==='identifiera';
        if(name==='modell'&&space){
            space.model=space.model===false;
            const msg=space.model?'Modellagret med 10²⁴ stjärnor visas · @modellstjärna 1':'Lagret med 10²⁴ modellstjärnor är dolt.';
            refreshCamera();put('status',msg);remember(query,msg);return;
        }
        if(name==='splat'&&space){
            space.splats=!space.splats;
            const msg=space.splats?'Gaussiska ljuspunkter · @splat återställer gasen':'Gas, stoft och ljuspunkter';
            refreshCamera();put('status',msg);remember(query,msg);return;
        }
        const direct=/^dit(?:\s+([1-6]))?$/.exec(name);
        if(name==='filter'&&space){
            space.spectrum=((space.spectrum??0)+1)%4;
            const msg='Orion A · '+(space.spectrum%2?'Webb IR':'Webb + Chandra/XMM')+' · Pelarna · '+['Hubble','Webb NIRCam','Webb MIRI','Hubble närbild'][space.spectrum]+
                ' · Klipporna · '+['Webb + Chandra','Webb','Chandra','Webb'][space.spectrum]+
                ' · Kattögat · '+(space.spectrum%2?'Chandra':'Hubble')+' · Även Södra ringen, Katthuvudet, Lejonet, Centaurus A och M77 har alternativ';
            refreshCamera();put('output',msg);put('status',msg);remember(query,msg);return;
        }
        if(name==='kosmos'||inspect||direct||search||point||name&&!survey&&!visit(name)){
            if(!survey){
                resolving=true;
                try{await loadSurvey();}finally{resolving=false;}
            }
            if(direct){
                const target=space&&survey&&neighbours(navigation.view,lastPickByAngle,Number(direct[1]||1));
                const msg=!space?'Öppna @rymd först.':target&&navigation.aim(target)?
                    'Mot '+target.name+' · håll Shift + ↑':'Ingen träff på den raden. Prova @identifiera.';
                put('status',msg);remember(query,msg);caption?.(msg);return;
            }
            if(inspect){
                lastPickByAngle=name==='identifiera';
                const msg=neighbours(navigation.view,lastPickByAngle);
                put('output',msg);put('status',msg);remember(query,msg);return;
            }
            if(point||search||name==='kosmos'){
                const msg=point&&point[1]?(!navigation.view?.space?'Öppna @rymd och välj ett resmål först.':
                    navigation.aim(point[1])?spaceDistance(navigation.view.space)+' · Shift + ↑':catalogue(point[1])):
                    catalogue(search?.[1]);
                put('output',msg);put('status',msg);remember(query,msg);
                if(point)caption?.(msg);
                return;
            }
        }
        const landmark=name&&visit(name);
        if(landmark){
            if(navigation.visit(name)){
                caption?.(introduction(name)||(landmark.space?spaceDistance(landmark.space):''));
                encounter=null;
                player?.display?.send({encounter:null,view:navigation.view});
                const msg=introduction(name)|| (landmark.space?'Rymd · @'+name+' · '+spaceDistance(landmark.space)+' · R hem':'Planet · @'+name+' · @biomer · R hem');
                put('status',msg);remember(query,msg);return;
            }
            query='@strand';
        }
        const wind=/^@(?:eld\s+(?:vind\s+)?|vind\s+)(lugn|vänster|höger)$/i.exec(query);
        if(wind&&scene?.fire){
            scene.wind=wind[1].toLowerCase();
            put('status','Vind · '+scene.wind);remember(query,'Vind · '+scene.wind);
            if(live&&!player)togglePlayback();
            else refreshCamera();
            return;
        }
        if(/^@vind\b/i.test(query)){put('status','Öppna @eld och skriv @vind höger, @vind vänster eller @vind lugn.');return;}
        const phase=query.toLowerCase().replace(/^@/,'');
        if(/^(dag|natt|gryning|skymning)$/.test(phase)){
            const profile=environment()?.lights?.[phase];
            if(!scene||scene.fire||!profile){put('status','Öppna ett landskap för att byta ljus.');return;}
            light=profile;refreshCamera();
            put('status','GG · ljus · '+phase);remember(query,'Samma landskap · '+phase);
            return;
        }
        let auto=false;
        resolving=true;
        const request=job(async check=>{
            const start=performance.now(),local=query.startsWith('@')&&!coastPrompt.test(query)&&!/^@landskap$/i.test(query)&&
                !(live&&!move&&/^@eld$/i.test(query));
            put('status','Arbetar lokalt i Aquarius…');
            const model=local?{}:await begin(check);
            let result;
            const layout=coastPrompt.test(query)?{serial:coastSerial(query,edition),memory:coastPolicy?.()}:null;
            try{result=await worker.request({op:'resolve',query,move,live,coast:layout,view:move?navigation.view:undefined,...model});}
            catch(error){
                check();if(error.message==='CONTEXT_WORKER')throw error;
                clearAnswer();put('output','—');put('time','—');
                put('status','Aquarius kunde inte behandla frågan. Prova en annan formulering.');return;
            }
            const visual=!!result.image||!!result.camera?.island;
            check();if(!move)clearAnswer(visual);put('output',result.answer);
            if(!move)remember(landmark?'@'+name:query,result.answer+(result.camera?.island?' · @biomer':''));
            if(result.sources?.length){
                for(const [path,,slot] of result.sources)el('files').add(new Option(path,String(slot)));
                el('files').hidden=el('import').hidden=false;
            }
            if(result.wasmBytes)showHeap(result.wasmBytes);
            if(visual){
                if(!move)setScene(result.camera,query);
                if(landmark){navigation.visit(name);caption?.(introduction(name)||(landmark.space?spaceDistance(landmark.space):''));}
                presentImage(result.image);
                auto=!move&&!!scene&&(live||scene.island);
            }
            if(result.history!=null){history=result.history;el('motion').hidden=false;}
            if(result.code){put('code',result.code);el('program').hidden=false;}
            if(result.lesson){
                lesson=result.lesson;
                put('lesson','GG:s övningsförslag av '+result.choices+' operatorer\n'+lesson);
                el('lesson').hidden=el('learn').hidden=false;
            }
            if(local||!result.lesson&&!result.ranked&&!coastPrompt.test(query)&&!/^@landskap$/i.test(query))put('decoder','Aquarius · lokalt');
            put('time',(performance.now()-start).toFixed(1)+' ms · '+result.kind+
                (result.ports?' · '+result.ports+' WASM-laganrop':''));
            put('status',landmark&&introduction(name)?introduction(name):landmark?.space?'Rymd · @'+name+' · '+spaceDistance(landmark.space)+' · R hem':result.camera?.island?'Planet · '+(landmark?'@'+name:query)+' · @biomer · R hem':result.profile?(result.ranked?'GG valde vind · ':'Vind · ')+result.profile:
                result.lesson?'Aquarius · 9/9 klot redo':'Klar · '+result.kind);
            // A prompt sent from the overlay can arrive with the inspector
            // scrolled down. Reveal the new answer once, never during playback.
            if(!move&&el('prompt').closest('.workspace > #scene-composer')){
                const answer=el(visual?'image':'output');
                if(!answer.hidden)answer.scrollIntoView({block:'nearest'});
            }
        });
        const token=run;
        await request;
        if(token!==run)return;
        resolving=false;
        if(auto&&scene&&(live||scene.island)&&!player&&!busy)togglePlayback(!live);
        const next=queued;queued='';
        if(next&&aquarius)resolve(0,next);
    }
    async function teach(){
        if(!lesson||adding||busy||!ready())return;
        const id=run;
        adding=true;buttons();
        try{
            const result=await learn(lesson);
            if(id!==run)return;
            if(result.status==='FULL'){put('status','Övningsminnet är fullt. Tidigare övningar är kvar.');return;}
            put('status',result.status==='QUEUED'?'Övningen köad till nästa arbetsgräns.':
                result.admission?.accepted?'Övningen tillagd. Kontrollprov avgör vilka vikter som behålls.':'Övningen finns redan.');
            lesson='';el('learn').hidden=true;
        }catch{if(id===run)put('status','Kunde inte bekräfta övningen. Kontrollera modellens status.');}
        finally{adding=false;buttons();}
    }
    async function begin(check){
        const {neural,pose}=await snapshot(check);check();
        put('decoder',neural?'Textminne + AI vid steg '+fmt(neural.steps):'Enbart textminne · ingen språkmodell laddad');
        return {neural,pose};
    }
    function generate(){
        const input=encode(el('prompt').value);
        if(!input.length||!loaded||busy)return;
        job(async check=>{
            const start=performance.now();
            clearAnswer();put('status','Fortsätter texten…');put('output','');
            const {bytes,count}=await worker.request({op:'generate',...await begin(check),prefix:input});
            check();
            const text=new TextDecoder().decode(bytes,{stream:true});
            const elapsed=performance.now()-start;
            put('output',text||'Inget förslag');
            put('time',elapsed.toFixed(1)+' ms totalt · '+(elapsed/count).toFixed(2)+' ms/steg i snitt');
            put('status',count+' läsningar · 9/9 klot redo');
        });
    }
    function evaluate(){
        if(!loaded||busy)return;
        job(async check=>{
            const start=performance.now(),data=encode(corpus('validation'));
            put('status','Jämför på samma kontrolltext…');
            const {neural,pose}=await begin(check);
            const {count,jointHits,baseHits}=await worker.request({op:'check',neural,pose,data});
            check();
            put('score',(neural?'AI '+baseHits+'/'+count+' · med minne ':'Minne ')+jointHits+'/'+count+' rätt');
            put('status','Kontroll klar · '+Math.round(performance.now()-start)+' ms');
        });
    }
    function scan(){
        if(!loaded||busy)return;
        const prefix=encode(el('prompt').value);
        job(async check=>{
            const start=performance.now();
            clearAnswer();put('output','—');put('time','—');
            const {neural}=await begin(check);
            if(!neural){
                put('status','Starta AI-träning för att aktivera språkmodellen.');return;
            }
            const logits=await worker.request({op:'document',prefix,neural});check();
            const {distribution}=combine([],logits);
            const label=i=>i===256?'Slut':i===257?'Start':i>=32&&i<=126?
                '«'+String.fromCharCode(i)+'»':'Byte '+i;
            const top=Array.from(distribution.keys()).sort((a,b)=>distribution[b]-distribution[a]).slice(0,3);
            put('output',top.map(i=>label(i)+' '+(distribution[i]*100).toFixed(2)+' %').join(' · '));
            put('time',(performance.now()-start).toFixed(1)+' ms för en hel läsning');
            put('decoder','AI · första blockets sista fråga över hela texten');
            put('status','Tre troligaste nästa byte · läsning klar');
        });
    }
    el('train').addEventListener('click',()=>build(null));
    el('aquarius').addEventListener('click',()=>build(null,true));
    el('import').addEventListener('click',()=>build(null,true,el('files').value));
    function submit(){
        if(el('resolve').disabled)return;
        if(aquarius||booting)resolve();else generate();
        el('prompt').select();
    }
    el('resolve').addEventListener('click',submit);
    el('play').addEventListener('click',togglePlayback);
    el('reset').addEventListener('click',()=>navigation.input('reset'));
    el('forward').addEventListener('click',()=>resolve(1));
    el('back').addEventListener('click',()=>resolve(-1));
    el('learn').addEventListener('click',teach);
    el('file').addEventListener('change',()=>{
        const file=el('file').files[0];el('file').value='';if(file)build(file);
    });
    el('generate').addEventListener('click',generate);
    el('prompt').addEventListener('keydown',event=>{
        if(event.key==='Enter'&&!event.isComposing){event.preventDefault();submit();}
    });
    el('check').addEventListener('click',evaluate);
    el('project').addEventListener('click',()=>job(async check=>{
        const start=performance.now(),{pose}=await snapshot(check,true);check();
        const {nonzero,activeRows}=await worker.request({op:'project',pose});check();
        put('projection',fmt(nonzero)+' nollskilda matrisvärden · '+fmt(activeRows)+' av 12 000 000 rader ger utslag');
        put('status','Hel matris · '+(performance.now()-start).toFixed(1)+' ms');
    }));
    el('document').addEventListener('click',scan);
    el('weights').addEventListener('change',()=>{
        const files=Array.from(el('weights').files);el('weights').value='';compareTeacher(files);
    });
    el('stop').addEventListener('click',()=>release());
    el('cancel-reference').addEventListener('click',stopReference);
    function pause(){
        live=false;queued='';navigation.stop();if(!freezeIsland(true))stopPlayback();
        if(reference)stopReference();
        else if(busy)release('Avbrutet · textminnet frigjort.');
        buttons();
    }
    buttons();
    return {get retainedBytes(){return retainedBytes+(coast?coast.bytes+scene.ground.byteLength:0)+(player?.display?.retainedBytes??0);},
        get teaching(){return !!aquarius&&el('coach').checked;},
        nextExample(){
            if(!this.teaching)return null;
            const {cursor,rows}=aquarius;
            const choice=story.society.lesson();
            if(choice)return {text:choice,tour:0,guild:true};
            if(coast&&++coastLesson%4===2){
                const text=predictor?.lesson();
                if(text)return {text,tour:0,motion:true};
            }
            if(coast&&lastLesson&&coastLesson%8===0){
                const text=lastLesson;lastLesson='';
                return {text,tour:0,coast:true};
            }
            aquarius.cursor++;
            put('rounds','text '+fmt(cursor%rows.length+1)+'/'+fmt(rows.length));
            return {text:rows[cursor%rows.length],tour:Math.floor(cursor/rows.length)};
        },
        start(){
            live=true;
            // A user-selected text or file remains the active source.
            if(!loaded&&!busy&&!adding&&ready()){
                booting=true;
                const launch=build(null,true);
                const token=run;
                launch.finally(()=>{
                    if(token!==run)return;
                    booting=false;buttons();
                    const query=queued;queued='';
                    if(query&&aquarius&&live)resolve(0,query);
                });
            }else{
                buttons();
                if(!busy&&!freezeIsland(false)&&scene&&!player)togglePlayback();
            }
        },
        cameraInput(kind,x,y,key){
            if(kind==='society'&&scene?.island){
                if(story.society.action(key,x)){
                    if(['take','cancel','rival','back','share'].includes(key))adventure.action('pin',story.society.target());
                    adventure.action('panel','h');advise();
                }
                return;
            }
            if(kind==='panel'||kind==='pin'){
                offerSerial++;
                adventure.action(kind,key);
                if(kind==='panel'&&key==='h')advise();
                return;
            }
            if(kind==='travel'){
                if(scene?.island&&typeof key==='string'&&visit(key)){
                    const walking=!!navigation.view.actor;
                    if(navigation.visit(key)){
                        encounter=null;
                        if(walking&&!navigation.view.actor&&!navigation.view.space&&!navigation.view.diving)
                            navigation.input('key',1,0,'g');
                        caption?.(introduction(key)||(navigation.view.space?spaceDistance(navigation.view.space):''));
                        player?.display?.send({encounter:null,view:navigation.view});
                        adventure.paint(true);
                    }
                }
                return;
            }
            navigation.input(kind,x,y,key);
        },
        fireCommand(play){
            if(play===null){
                if(!ready()&&scene&&!busy)release();
                else player?.display?.restore?.();
                return;
            }
            if(scene&&play!==(!!player?.running&&!player.frozen))togglePlayback();
        },
        pause,
        close(){live=false;navigation.stop();if(!busy&&scene&&hasPreview?.()){buttons();return;}if(busy||loaded)release();}};
}
