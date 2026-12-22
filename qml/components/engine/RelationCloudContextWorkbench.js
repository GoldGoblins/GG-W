import {garage,families} from './RelationCloudMotors.js';
import {isRecoveryCommand,recoveryPanel} from './RelationCloudRecoveryPanel.js';
import {presetEvent} from './RelationCloudInterception.js';
import {MAX_BYTES,combine} from './RelationCloudContext.js';
import {loadSurvey,survey} from './RelationCloudSurvey.js';
import {bondLabel} from './RelationCloudBonds.js';
import {plasmaReport} from './RelationCloudPlasma.js';
import {combustion} from './RelationCloudMatter.js';
import {stormColumn,stormLabel} from './RelationCloudFields.js';
import {epochOf,parseAge,epochLabel as cosmicLabel,year,endTime,today,historyTicks,epochIndex,setEpoch,timingHelp} from './RelationCloudCosmology.js';
import {webStatus,webStats,probeLabel} from './RelationCloudCosmicWeb.js';
import {forecastCurve} from './RelationCloudForecast.js';
import {lakeInventory} from './RelationCloudHydroAtlas.js';
import {underIceReport,prepareWater,profile,mapCentre,mapPoint,showMap,toPlace,drainageMap,drainageProfile} from './RelationCloudEarthMap.js';
import {lookup,starFor,starProperties} from './RelationCloudCosmos.js';
import {openTracks,identifyTrack,stellarLabel,stellarCurve,starYears,starEpoch,stellarValidation} from './RelationCloudStellarEvolution.js';
import {solarLabel,solarSource,incidentSolar} from './RelationCloudSolar.js';
import {pressureCurve} from './RelationCloudCompression.js';
import {trajectory,showCurve,depthCurve} from './RelationCloudTrajectories.js';
import {weatherClock} from './RelationCloudWeatherClock.js';
import {missingWeather,supplyWeather} from './RelationCloudHydrosphere.js';
import {atHour,utc,weatherHelp,weatherQuery,weatherBase,
    weatherLabel,weatherComparison,weatherCurve} from './RelationCloudStationWeather.js';
import {readWindow,weatherDistance,weatherAt} from './RelationCloudWeatherBoundary.js';
import {dayOf,dateOf} from './RelationCloudEphemeris.js';
import {clockStep} from './RelationCloudMicro.js';
import {microReadout,activityLabel} from './RelationCloudMicroReadout.js';
import {scaleLabel} from './RelationCloudScale.js';
import {lo,hi,spanText} from './RelationCloudChartSpace.js';
import {au,ly,pc} from './RelationCloudCosmos.js';
import {bodyFrame,current,geologyLabel,oceanLabel,atlas,bands,catalogue,neighbours,location as spaceDistance,physicsLabel,timeLabel,climateLabel,forecastRequest,advanceHistory,setTimeSeconds,setEarthStorm,setObservations,earthWater,groundSite,waterLabel,temperatureLabel,coastTemperature,moonList,gasData} from './RelationCloudCosmos.js';
import {nearby,shiftTick} from './RelationCloudEncounters.js';
import {harbours} from './RelationCloudFleet.js';
import {propose} from './RelationCloudGuilds.js';
import {motionLearner} from './RelationCloudMotion.js';
import {instruments} from './RelationCloudAdventure.js';
import {cityList,zodiac,chronicle,introduction} from './RelationCloudCities.js';
import {plantLabel,plantNamed,herbarium} from './RelationCloudFlora.js';
import {atlasText,visit} from './RelationCloudPlanet.js';
import {spectrumCommand} from './RelationCloudRadiometry.js';
import {sceneNavigation,photoControl} from './RelationCloudSceneCamera.js';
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

export function createContextWorkbench({ready,snapshot,corpus,learn,readSource,previewAquarius,hud,caption,fireState,hasPreview,environment=()=>null,clearPreview,coastPolicy,retainCoast,motionPolicy,retainMotion,labCommand,labStop,labObserve}){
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
    let requestId=0,stopDecimals=()=>{};
    function stopLab(){
        requestId++;labStop?.();
        const row=document.getElementById('geom-lab-status');
        if(row)row.textContent='';
    }
    const climateClock=weatherClock();
    const nearerThan=(a,b,km)=>weatherDistance(a,b.lon,b.lat)<km;
    function localWeather(){
        const space=navigation.view?.space;
        const here=space?.skimming&&space.days!=null&&current(space)?.name==='jorden'?groundSite(space):null;
        const mode=space?.stationMode;
        climateClock.follow(space,here,{
            valid:()=>space===navigation.view?.space&&mode===space.stationMode&&space.skimming&&
                nearerThan(here,groundSite(space),.05),
            refresh:refreshCamera,error:()=>put('status','Kunde inte läsa lokalt väder. Visar bakgrundsfältet.')
        });
    }
    let currentScene=null,nextScene=null;
    function sceneFrame(width,steps=0,parallel=false){
        return worker.request({op:scene.fire?'fire':'field',width,steps,parallel,view:navigation.view,
            seconds,light,wind:scene.wind});
    }
    // Paused views are redrawn on demand. Coalesce all motion received during
    // a render into a single next view, sharing the same simulation worker.
    function refreshCamera(){
        localWeather();
        adventure.paint();
        el('output')?.querySelector('.geom-map')?.onLabTime?.(navigation.view?.space);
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
    let predictor=null,encounter=null,ramMotion=false,frameStats=null;
    // This is the displayed scene's epoch, including freeze/restore time.
    // Time travel is only defined on analytic actors and timed effects.
    function sceneTick(){
        const now=player.frozen?player.freezeTime:performance.timeOrigin+performance.now();
        return player.frozen&&player.cursor!=null?player.cursor:
            Math.max(0,Math.round((seconds+(now-player.epoch-(player.delay??0))*.001)*60));
    }
    // Playback is tied to the existing pauseable scene clock and stops
    // on a change of destination. Each rendered frame carries its own epoch.
    let orbitFrame=0,orbitSeek=0,orbitVersion=0,pendingSeek=false,afterSeek='';
    function completeSeek(){
        pendingSeek=false;
        if(!afterSeek)return;
        const next=afterSeek;afterSeek='';
        void resolve(0,next);
    }
    function cancelOrbit(){
        orbitVersion++;pendingSeek=false;afterSeek='';
        cancelAnimationFrame(orbitFrame);orbitFrame=0;
        clearTimeout(orbitSeek);orbitSeek=0;
    }
    // The map and the flight camera share the same clocks. A scrub has
    // one immutable origin. Never accumulate rounded move-event deltas.
    let timeDrag;
    function dialTime(action,offset,unit){
        const view=navigation.view,space=view?.space;
        if(!player?.hd||!view||!scene?.island||!Number.isFinite(offset)||!Number.isInteger(unit))return;
        if(action==='release'){timeDrag=null;return;}
        if(action==='resume'){
            timeDrag=null;cancelOrbit();freezeIsland(false);return;
        }
        if(action==='begin'||!timeDrag||timeDrag.view!==view||timeDrag.unit!==unit){
            cancelOrbit();
            timeDrag={view,unit,scene:sceneTick(),seconds:Math.round((space?.days??view.orbitDays??0)*86400),
                fine:(space??view).physics?.fine??0,age:epochOf(space??view)?.age??today()};
        }
        if(action==='begin')return;
        if(action==='pause'){freezeIsland(true);timeDrag=null;return;}
        const zero=action==='reset';
        if(unit===0){
            freezeIsland(true);
            player.cursor=zero?0:Math.min(60*86400*365,Math.max(0,Math.round(timeDrag.scene+offset*60)));
            player.delay=player.freezeTime-player.epoch+(seconds-player.cursor/60)*1000;
            player.display.send({cursor:player.cursor,delay:player.delay,view});
        }else if(unit===2){
            const host=space??view;
            const t=zero?0:Math.round(timeDrag.fine+offset);
            if(!Number.isSafeInteger(t))return;
            (host.physics??={}).fine=t;
            refreshCamera();
        }else if(unit===3){
            // Preserve the pilot's position. The chart samples the very
            // same epochs and mesh history used by @epok in the main view.
            const ticks=historyTicks(),a=Math.min(1,Math.max(0,offset))*(ticks.length-1);
            const left=Math.min(ticks.length-2,Math.floor(a)),t=a-left;
            const b=ticks[left],c=ticks[left+1],age=b?b*(c/b)**t:t*c;
            if(setEpoch(space??view,zero?today():Math.min(endTime(),age)))refreshCamera();
        }else if(unit===1){
            const next=zero?0:Math.max(-73048*86400,Math.min(18262*86400,Math.round(timeDrag.seconds+offset)));
            if(space){
                if(space.timeline){cosmicTime(space,'nu');timeDrag=null;return;}
                const delta=next-Math.round((space.days??0)*86400);
                if(delta)put('status',orbitTime(space,(delta>0?'+':'')+delta+' s').split('\n')[0]);
                else if(zero||space.days==null){setTimeSeconds(space,next,view);refreshCamera();}
            }else{
                view.orbitDays=next/86400;
                refreshCamera();
            }
        }
        if(zero)timeDrag=null;
    }
    let cosmicHome=null;
    // Keep an exact calendar offset instead of adding individual seconds
    // to a 10^17 second floating-point age. On return restore the original
    // place and all of its events, even when the map has been rotated.
    function epochLabel(s,short=false){
        const msg=cosmicLabel(s,short),stellar=stellarLabel(s,undefined,short);
        return [msg,stellar,activityLabel(s)].filter(Boolean).join(short?' · ':'\n');
    }
    function nowAt(space){return today()+(space.days??0)*86400;}
    function cosmicTime(s,arg='',forced=null){
        if(!s)return 'Öppna @nätet för att följa universums historia.';
        const dir=arg==='spela'||arg==='framåt'?1:arg==='bakåt'?-1:0;
        const t=epochOf(s)?.age??(s.timeline?today():nowAt(s));
        const ticks=historyTicks();
        const left=epochIndex(t,1),base=ticks[left],next=ticks[left+1];
        const ix=left+(next==null||t===base?0:base>0?Math.log(t/base)/Math.log(next/base):t/next);
        const one=arg==='nästa'?1:arg==='förra'?-1:0;
        const target=forced??(one?ticks[Math.max(0,Math.min(ticks.length-1,epochIndex(t,one)+one))]:
            dir||arg==='stopp'||!arg?t:parseAge(arg,t));
        if(target==null)return timingHelp;
        cancelOrbit();
        if(!arg&&forced==null||arg==='stopp')return epochLabel(s);
        const leave=()=>arg==='nu'||arg==='nutid'||arg==='idag';
        if(leave()){
            const restore=s.timeline&&s.cosmicMap;
            setEpoch(s,today());delete s.timeline;
            if(restore&&cosmicHome){
                navigation.restoreTimeView(cosmicHome,s.physics,s.days??0);cosmicHome=null;
            }
            cosmicHome=null;
            const home=navigation.view.space;
            refreshCamera();return epochLabel(home)+'\n'+(home?timeLabel(home):'Tillbaka på hemvärlden');
        }
        if(!s.cosmicMap){
            cosmicHome=navigation.timeView();
            navigation.visit('nätet hela');
            s=navigation.view.space;
        }
        if(!s)return timingHelp;
        s.timeline=true;s.band=0;
        if(s.physics?.web===1)s.physics.web=0;
        if(!setEpoch(s,target))return timingHelp;
        refreshCamera();
        if(dir){
            const begun=performance.now();
            const origin=ix;
            const update=time=>{
                orbitFrame=0;
                if(navigation.view?.space!==s||!s.timeline||!live&&!player?.running)return;
                const cursor=Math.min(ticks.length-1,Math.max(0,origin+dir*(time-begun)/95));
                const j=Math.floor(cursor),p=cursor-j;
                const a=ticks[j],b=ticks[Math.min(ticks.length-1,j+1)];
                const t=!p?a:a>0?a*(b/a)**p:p*b;
                setEpoch(s,t);
                refreshCamera();
                const done=dir>0?cursor>=ticks.length-1:cursor<=0;
                const status=epochLabel(s,true)+(done?'':' · @epok stopp');
                put('status',status);
                if(!el('output').querySelector('.geom-series'))put('output',epochLabel(s));
                if(!done)orbitFrame=requestAnimationFrame(update);
            };
            orbitFrame=requestAnimationFrame(update);
        }
        return epochLabel(s);
    }
    // Do not advance to an incompletely prepared state. All solver days
    // are tied to their own site and to the start of the experiment.
    const waterInFlight=new WeakMap();
    function requestWeather(item){
        const {run,day}=item;
        const previous=waterInFlight.get(run);
        if(previous?.day===day)return previous.promise;
        const promise=climateClock.daily(run.site,day).then(w=>supplyWeather(run,day,w))
            .finally(()=>{if(waterInFlight.get(run)?.promise===promise)waterInFlight.delete(run);});
        waterInFlight.set(run,{day,promise});
        return promise;
    }
    function weatherSeek(space,offset,start,arg,history){
        const jobs=missingWeather(space,offset);
        if(!jobs.length)return '';
        const token=orbitVersion,owner=player;
        const active=()=>orbitVersion===token&&player===owner&&navigation.view?.space===space&&
            Math.round((space.days??0)*86400)===start;
        const status=i=>'Läser nederbörd, vind och värme · '+i+'/'+jobs.length+' dygn · @tid stopp avbryter';
        async function supply(){
            for(let i=0;i<jobs.length;i++){
                if(!active())return;
                await requestWeather(jobs[i]);
                if(active()&&i+1<jobs.length)put('status',status(i+1));
            }
            if(!active())return;
            const next=afterSeek;
            const msg=orbitTime(space,arg,history);
            afterSeek=next;
            put('status',msg.split('\n')[0]);
            if(!el('output').querySelector('.geom-series'))put('output',msg);
            if(!pendingSeek)completeSeek();
        }
        pendingSeek=true;
        // Coalesce a stream of slider positions before scheduling reads.
        orbitSeek=setTimeout(()=>{
            orbitSeek=0;
            supply().catch(()=>{
                if(!active())return;
                cancelOrbit();put('status','Kunde inte läsa vattenområdets väder. Tiden är oförändrad.');
            });
        },timeDrag?100:0);
        return status(0);
    }
    function orbitTime(space,arg,history=false){
        const micro=clockStep(space,arg);
        if(micro){cancelOrbit();refreshCamera();return [micro,activityLabel(space)].filter(Boolean).join('\n');}
        if(space.timeline){
            if(!arg)return epochLabel(space);
            if(dayOf(arg)!=null){
                cosmicTime(space,'nu');space=navigation.view.space;
                if(!space)return 'Välj ett resmål på jorden för datumstyrning.';
            }else{
                const shift=/^[+-]?\d+$/.test(arg)&&arg!=='0'?arg+' dygn':arg;
                return cosmicTime(space,shift);
            }
        }
        const help='@tid 1986-02-09 · @tid spela · @tid bakåt · @tid stopp · @tid +30 · @tid -2 h · @tid +1 s · @tid 0';
        if(!arg)return timeLabel(space)+' · '+help;
        const sign=arg==='spela'?1:arg==='bakåt'?-1:0;
        const shift=/^([+-]?\d+)\s*(s|min|h|d|dygn|dag|dagar)?$/.exec(arg);
        const calendar=dayOf(arg);
        if(!sign&&arg!=='stopp'&&!shift&&calendar==null)return help;
        const start=Math.round((space.days??0)*86400);
        const size=({s:1,min:60,h:3600})[shift?.[2]]??86400;
        const limit='Tidsaxeln sträcker sig från '+dateOf(-73048)+' till '+dateOf(18262)+'.';
        const offset=sign||arg==='stopp'?start:calendar!=null?Math.round(calendar*86400):
            arg==='0'?0:start+Number(shift[1])*size;
        if(!Number.isSafeInteger(offset)||offset< -73048*86400||offset>18262*86400)return limit;
        cancelOrbit();
        if(arg!=='stopp'&&space.physics?.water?.length){
            const pending=weatherSeek(space,offset,start,arg,history);
            if(pending)return pending;
        }
        const describe=()=>[history&&current(space).name==='jorden'?climateLabel(space):timeLabel(space),activityLabel(space)].filter(Boolean).join('\n');
        if(Math.abs(offset-start)>86400&&space.physics?.water?.length){
            const owner=player;
            // A finite time seek must finish in the hidden inspector
            // as well. Unlike playback it needs no requestAnimationFrame.
            function warm(){
                orbitSeek=0;
                if(player!==owner||navigation.view?.space!==space||Math.round((space.days??0)*86400)!==start)return;
                const f=advanceHistory(space,offset);
                if(f<1){
                    put('status','Beräknar vattenbalans till '+dateOf(offset/86400).slice(0,10)+' · '+
                        Math.floor(f*100)+' % · @tid stopp avbryter');
                    orbitSeek=setTimeout(warm,0);return;
                }
                setTimeSeconds(space,offset,navigation.view);refreshCamera();
                put('status',describe().split('\n')[0]);
                if(!el('output').querySelector('.geom-series'))put('output',describe());
                completeSeek();
            }
            if(advanceHistory(space,offset)<1){
                pendingSeek=true;
                orbitSeek=setTimeout(warm,0);return 'Beräknar förloppet till '+dateOf(offset/86400)+' · @tid stopp avbryter';
            }
        }
        if(!setTimeSeconds(space,offset,navigation.view))return limit;
        if(sign&&player?.running&&player.hd){
            freezeIsland(false);
            const owner=player,version=orbitVersion;
            let epoch=sceneTick(),previous=start;
            function advance(){
                orbitFrame=0;
                if(player!==owner||!owner.running||navigation.view?.space!==space||owner.frozen)return;
                const tick=start+sign*(sceneTick()-epoch)*1440;
                if(space.physics?.water?.length){
                    const item=missingWeather(space,tick)[0];
                    if(item){
                        const from=sceneTick();
                        requestWeather(item).then(()=>{
                            if(orbitVersion!==version)return;
                            epoch+=sceneTick()-from;
                            orbitFrame=requestAnimationFrame(advance);
                        },()=>{if(orbitVersion===version)put('status','Uppspelningen stannade. Väderdata kunde inte läsas.');});
                        return;
                    }
                }
                if(!setTimeSeconds(space,tick,navigation.view)){put('status',limit);return;}
                if(previous!==tick){
                    refreshCamera();
                    if(Math.floor(previous/86400)!==Math.floor(tick/86400))put('status',timeLabel(space)+' · @tid stopp');
                    previous=tick;
                }
                orbitFrame=requestAnimationFrame(advance);
            }
            orbitFrame=requestAnimationFrame(advance);
        }
        refreshCamera();
        return describe()+(orbitFrame?' · '+sign+' dygn/s · @tid stopp':' · B/N ±1 dygn');
    }
    const story=chronicle(),adventure=instruments(hud,()=>navigation.view,()=>scene,story,true);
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
            if(space?.timeline){
                const msg=cosmicTime(space,key==='b'?'förra':'nästa');
                put('status',msg.split('\n')[0]);put('output',msg);return;
            }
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
        cancelOrbit();cosmicHome=null;
        coast=null;round=0;lastLesson='';ramOnly=false;
        el('coast').hidden=true;
        encounter=null;
        frameStats=null;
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
        if(scene)put('nav',scene.ground?'WASD · Högerdra för att styra · Space upp · Ctrl ned'+(scene.island?' · K bil · I ny variant · @fordon · P racer · @båt och E ombord/av · G tredje person · Space hoppa ×2, håll andra för flyg, dubbeltryck för att landa · Shift sprint · Ctrl dyk · E möt vid @torget eller @varg · V byt vargens väg · B −1 s · N +1 s · Klicka på ljus · W flyg · Shift ökar farten · Alt finstyr · F sikta mot solen · @1561 · @städer · @biomer · @rymd':'')+' · R återställer':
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
            if(data.instrument&&player===session&&scene.island){
                hud?.(JSON.stringify({instrument:data.instrument}));return;
            }
            if(data.ready||player!==session||!session.hd||session.frozen)return;
            const now=performance.now(),elapsed=now-from;
            if(elapsed<500)return;
            if(scene.island&&!data.hidden&&data.fps>0){
                study(3);studyMotion(data.motion);
                if(live&&ready()&&labObserve){
                    const target=navigation.view?.space;
                    const order=labObserve(navigation.view,weights=>{
                        const active=navigation.view?.space;
                        if(active?.gaiaMode){active.gaiaWeights=weights;refreshCamera();}
                    });
                    if(target&&(target.labOrder??null)!==order){
                        target.labOrder=order;refreshCamera();
                    }
                }
            }
            const size=data.size?.join(' × ')??'1280 × 720';
            const stats=(popup?'Fönster':'Scen')+' · '+size+' · '+data.fps.toFixed(1)+' bilder/s';
            const gpu=data.gpuMs>0?' · GPU '+data.gpuMs.toFixed(2)+' ms':'';
            const physics=fire?' · '+(steps*1000/elapsed).toFixed(1)+' steg/s · '+
                (steps*stepMs/elapsed).toFixed(2)+'× realtid · interpolerad':'';
            const paint=data.paint?.map(m=>m.before.toFixed(2)+' → '+m.loss.toFixed(2)+' ('+m.steps+')').join(' / ');
            frameStats={size,fps:data.fps,gpu:data.gpuMs,paint};
            put('time',stats+gpu+physics+(paint?' · Lack RGB-fel (RMSE) '+paint:'')+(data.skipped?' · '+fmt(data.skipped)+' färre katalogpunkter per bild':''));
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
            put('time',frozen?'Öar · pausad':'Öar · spelar…');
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
        el('prompt').disabled=false; // Local commands work before the text model starts.
        if(!aquarius)put('rounds',booting?'laddar…':'ej laddad');
        el('guide').hidden=!aquarius&&!booting;
        el('forward').disabled=busy||adding||!!player||!aquarius;
        el('back').disabled=busy||adding||!!player||!history;
        updatePlay();
        el('learn').disabled=busy||adding||!lesson;
        el('import').disabled=el('files').disabled=busy||adding;
        el('stop').disabled=!!reference||(!busy&&!loaded);
        el('cancel-reference').hidden=!reference;
    }
    function release(message='Textminnet frigjort.'){
        stopLab();
        cancelOrbit();climateClock.close();
        el('time').classList.remove('live-display');el('time').removeAttribute('title');
        booting=resolving=false;queued='';
        clearRequests(message);
        if(player){player.running=false;player.wake?.();player.display?.close();player.painter?.close();player=null;}
        stopReference();
        run++;busy=loaded=false;retainedBytes=0;
        staging?.close();staging=null;
        worker?.close();aquarius=null;clearAnswer();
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
    function clearRequests(message){
        for(const request of [currentScene,nextScene])request?.turn.reply(message,'SCEN');
        currentScene=nextScene=null;
    }
    function remember(query,reply){
        if(!currentScene||currentScene.query!==query)return;
        currentScene.turn.reply(reply||el('status').textContent,'AQUARIUS');
        currentScene=null;
    }
    let lastPickByAngle=true;
    function plantMenu(query,form=null){
        const index=Object.values(herbarium);
        const title=form?plantLabel(form):'Växter och revliv · '+index.length+' former';
        const message=title+'\n'+(form?'Modellprov · '+(form.group==='lagoon'?'Lagunen':navigation.view?.shoot?.site==='aggraba'?'Oasen':'Ängen')+
            ' · nominell höjd · WeedsJS':'Välj i listan eller skriv @växt solros, @växt blåbär eller @växt sjögräs.');
        put('output',message+'\n');put('status',title);remember(query,message);
        const list=document.createElement('select');
        list.setAttribute('aria-label','Välj växt eller organism');
        list.add(new Option('Välj modell…',''));
        const collator=new Intl.Collator('sv');
        for(const s of index.sort((a,b)=>collator.compare(a.label,b.label))){
            list.add(new Option(plantLabel(s),s.id,false,s===form));
        }
        list.onchange=()=>{if(list.value)resolve(0,'@växt '+list.value);};
        el('output').append(list);
    }
    async function resolve(move=0,query='@eld'){
        // Keep the response attached to its command even when startup defers it.
        const request=!move&&!booting&&!resolving&&nextScene?.query===query?nextScene:null;
        if(request){
            nextScene=null;
            currentScene=request;
        }
        try{return await runScene(move,query);}
        finally{
            if(request&&currentScene===request){
                request.turn.reply(el('status').textContent,'SCEN');
                currentScene=null;
            }
        }
    }
    async function runScene(move,query){
        const name=!move&&query.startsWith('@')?query.slice(1).toLowerCase():'';
        const lab=/^(?:hyperspace|softspace)(?: (.+))?$/.exec(name.trim().replace(/\s+/g,' '));
        const action=lab?.[1]??'';
        if(lab&&/^(stopp|av)$/.test(action)&&resolving)labStop?.();
        if((booting||resolving)&&!move&&query){
            queued=query;put('status','Nästa kommando · '+query);return;
        }
        if(!aquarius||!query||busy)return;
        let space=navigation.view?.space;
        if(pendingSeek&&/^(historik$|kurva väder|temperatur|värme|vattentryck|regn|tillrinning|vatten$|flöde|våg)/.test(name)){
            afterSeek=query;put('status','När vattenbalansen är klar · '+query);return;
        }
        if(space?.skimming&&space.days!=null&&current(space)?.name==='jorden'&&
            /^(historik$|kurva väder|temperatur|värme|vattentryck|regn|tillrinning|vatten$|flöde|våg)/.test(name)){
            localWeather();
            const token=run,date=space.days;
            resolving=true;
            try{await climateClock.settle(space);}
            finally{if(token===run)resolving=false;}
            if(token!==run)return;
            if(queued){const next=queued;queued='';return resolve(0,next);}
            if(space!==navigation.view?.space||date!==space.days)return;
        }
        if(/^(?:ljus|(?:kurva +)?spektrum)(?:\s|$)/.test(name)){
            const lens=scene?.island?navigation.view:null;
            const result=spectrumCommand(name,lens,space?current(space).name:'');
            if(result){
                const plot=({message,chart})=>{
                    const output=el('output');
                    put('output',message);
                    if(chart)showCurve(output,chart,w=>{
                        const target=scene?.island?navigation.view:null;
                        const next=spectrumCommand('ljus '+w+' nm',target);
                        if(!next.changed){
                            put('status','Välj @strand och ange @ljus '+w+' nm för att prova i miljön.');
                            return;
                        }
                        refreshCamera();
                        // Reflectance and absorption figures must use the new illuminant.
                        const sample=spectrumCommand(name,target);
                        if(sample.chart){
                            sample.chart.selected=w-360;
                            plot(sample);
                            output.querySelector('button').focus({preventScroll:true});
                        }
                        put('status',next.message.split('\n')[0]);
                    });
                };
                plot(result);put('status',result.message.split('\n')[0]);remember(query,result.message);
                if(result.changed)refreshCamera();
                return;
            }
        }
        const zoom=lab?action:name;
        if(zoom==='mining'){
            if(!scene?.island||!player?.display?.pilotVisible){
                put('status','Öppna @strand och förstora bilden före @mining.');return;
            }
            await player.display.chart({key:'world:level',x:6,y:0,mining:true});
            put('output','Hyperspace · välj antal virtuella miners med ↻ · Aquarius XYZ · WebGPU');
            put('status','Välj lokalt prov, delad pool eller BTC solo i bildfönstret.');return;
        }
        if(/^stjärnfält(?:\s|$)/.test(zoom)){
            const args=/^stjärnfält\s+([0-9]{1,78})$/.exec(zoom);
            const {fieldCount}=await import('./RelationCloudCurve.js');
            if(!args||BigInt(args[1])>fieldCount){
                put('status','Ange @stjärnfält och ett nummer från 0 till '+fieldCount+'.');return;
            }
            if(!scene?.island||!player?.display?.pilotVisible){
                put('status','Öppna bildfönstret i Logiklabb för att visa stjärnfältet.');return;
            }
            const field=BigInt(args[1]);
            await player.display.chart({key:'world:level',x:6,y:0,field});
            put('output',field?'Stjärnfält '+field+' · klicka på en stjärna för exakta koordinater.':'Kurvans stjärnor · översikt');
            put('status','Matematisk projektion utanför det kosmiska nätet.');return;
        }
        if(/^kurvpunkt(?:\s|$)/.test(zoom)){
            const pair=/^kurvpunkt\s+([0-9]{1,78})\s+([0-9]{1,78})$/.exec(zoom);
            const {curvePoint}=await import('./RelationCloudCurve.js');
            const point=pair&&{x:BigInt(pair[1]),y:BigInt(pair[2])};
            if(!point||!curvePoint(point.x,point.y)){
                put('status','Ange @kurvpunkt x y med två heltal på kurvan inom fältet.');return;
            }
            if(!scene?.island||!player?.display?.pilotVisible){
                put('status','Öppna bildfönstret i Logiklabb för att visa punkten.');return;
            }
            await player.display.chart({key:'world:level',x:6,y:0,point});
            put('output','Vald punkt på y² = x³ + 7 · markerad i guld i 3D-vyn.');
            put('status','Punkten ligger på kurvan.');return;
        }
        const leaveMap=()=>player?.display?.chart({key:'panel:'});
        if(/^zoom (?:karta )?av$/.test(zoom)){
            if(zoom==='zoom av')await player?.display?.chart({key:'world:reset'});
            await leaveMap();
            put('output','Tillbaka från zoom.');put('status','Tillbaka från zoom.');return;
        }
        const width=/^zoom (?:karta )?(?:(plats|område|planet|bana|stoft|nätet|universum)|([\d.,]+(?:e[+-]?\d+)?) (fm|pm|nm|µm|μm|um|mm|cm|m|km|au|ljusår|ly|pc|kpc|mpc|gpc))$/.exec(zoom);
        if(width){
            const level=['','plats','område','planet','bana','stoft','nätet','universum'].indexOf(width[1]);
            const units={fm:1e-15,pm:1e-12,nm:1e-9,'µm':1e-6,'μm':1e-6,um:1e-6,mm:.001,cm:.01,
                m:1,km:1e3,au,ljusår:ly,ly,pc,kpc:1e3*pc,mpc:1e6*pc,gpc:1e9*pc};
            const metres=level<0?Number(width[2].replace(',','.'))*units[width[3]]:null;
            const value=level<0?Math.log10(metres):Math.min(6,level);
            if(level<0&&!(value>=lo&&value<=hi)){put('status','Utanför kartans skala.');return;}
            if(!scene?.island||!player?.display){put('status','Öppna @strand eller @sol för 3D-kartan.');return;}
            const mapOnly=zoom.startsWith('zoom karta ');
            try{await player.display.chart({key:(mapOnly?'':'world:')+(level<0?'metres':'level'),x:value,y:0});}
            catch{put('status','Kunde inte öppna 3D-kartan.');return;}
            const message=(mapOnly?'3D-karta':'3D-skala')+' · '+(width[1]??spanText(metres))+' · rulla för att zooma · @zoom av stänger';
            put('output',message);put('status',message);return;
        }
        const optical=/^zoom(?: |$)/.test(zoom);
        if(lab&&labCommand&&!optical){
            const id=requestId;
            if(!space&&/^(universum|gaia|fel)$/.test(action)){
                await resolve(0,'@sol');
                if(id!==requestId||!aquarius)return;
                space=navigation.view?.space;
                if(!space){put('status','Kunde inte öppna @sol.');return;}
            }
            const ticket=run;resolving=true;
            const report=text=>{
                if(id!==requestId||ticket!==run)return;
                put('status',text.split('\n')[0]);put('output',text);
            };
            put('status',action==='prov'?'Kontrollerar separata prov…':'Läser träningskällorna…');
            try{
                const result=await labCommand(action,report);
                if(ticket===run&&id===requestId){
                    if(result.mode&&space){
                        if(result.mode==='off'){delete space.gaiaMode;delete space.gaiaWeights;}
                        else if(epochOf(space)||space.span){
                            report('Avsluta med @epok nu eller @skala av innan du visar Gaia.');return;
                        }else{
                            leaveMap();
                            space.band=0;space.gaiaMode=result.mode;space.gaiaWeights=result.weights;
                        }
                        refreshCamera();
                    }else if(result.weights&&space?.gaiaMode){
                        space.gaiaWeights=result.weights;refreshCamera();
                    }
                    const message=result.message??result;
                    report(message);remember(query,message);
                }
            }catch(error){
                report(error.message==='LAB_CANCELLED'?'Avbrutet.':'Kunde inte läsa modell eller övningar.');
            }finally{if(ticket===run)resolving=false;}
            if(ticket===run&&queued){const next=queued;queued='';return resolve(0,next);}
            return;
        }
        const press=pressureCurve(name);
        if(press){
            const output=el('output');
            put('output',press.message);put('status',press.message.split('\n')[0]);remember(query,press.message);
            const plotPress=data=>showCurve(output,data,i=>{
                const next=press.at(i);
                put('output',next);
                put('status',next.split('\n')[2]);
                data.selected=i;
                plotPress(data);
                output.querySelector('button')?.focus({preventScroll:true});
            });
            plotPress(press);
            return;
        }
        const photo=photoControl(optical?zoom:name,scene?.island?navigation.view:null);
        if(photo){
            if(optical)leaveMap();
            put('output',photo);put('status',photo.split('\n')[0]);remember(query,photo);
            if(scene?.island)refreshCamera();
            return;
        }
        if(name==='4k'||name==='720p'){
            if(space){
                space.ultra=name==='4k';
                refreshCamera();
            }
            const msg=!space?'Öppna ett rymdmål först, till exempel @orion a.':
                space.ultra?'4K i rymden · Håll kameran stilla för full detalj · @720p för lägre belastning':
                    'Rymdvyn återgår till 1280 × 720';
            put('status',msg);remember(query,msg);return;
        }
        const particle=microReadout(name,space);
        if(particle){
            const msg=particle.message;
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);
            if(name.startsWith('atom')&&space?.span)refreshCamera();
            showCurve(el('output'),particle,point=>{
                if(particle.at){
                    const info=particle.at(point);put('output',info);put('status',info.split('\n')[0]);return;
                }
                if(!space||space!==navigation.view?.space){put('status','Öppna @nätet och välj kurvan på nytt.');return;}
                const msg=cosmicTime(space,'',point);
                space=navigation.view.space;put('status',msg.split('\n')[0]);
            });
            return;
        }
        const life=/^(stjärnliv|stjärntid|kurva (?:stjärnliv|fusion|bränsle))(?:\s+(.+))?$/.exec(name);
        if(name==='stjärnprov'){
            const msg=stellarValidation();
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        if(life){
            if(!space){
                await resolve(0,'@sol');
                space=navigation.view?.space;
                if(!space){put('status','Välj en stjärna, till exempel @sol.');return;}
            }
            cancelOrbit();
            const p=space.physics??={},token=run,key=life[1],arg=life[2]?.trim();
            const say=msg=>{put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);};
            if(key==='stjärnliv'&&arg==='av'){delete p.stellar;say('Stjärnspårning av.');return;}
            resolving=true;
            try{
                await openTracks();
                if(run!==token||navigation.view?.space!==space)return;
                const subject=key==='stjärntid'?'':arg;
                let ref=!subject&&key!=='stjärnliv'?p.stellar:null;
                if(!ref){
                    const target=subject?lookup(subject):starFor(current(space));
                    const o=target?.type===1?target:target?.host;
                    ref=o?identifyTrack(o.name,starProperties(o),o.ageYears):identifyTrack(subject??'sol');
                }
                if(!ref){say('Prova @stjärnliv sol, @stjärnliv sirius eller en startmassa på 0,1–300 solmassor.');return;}
                if(key==='stjärntid'&&arg){
                    const age=parseAge(arg,starYears(space,ref)*year);
                    const epoch=age==null?null:starEpoch(ref,age/year);
                    if(epoch==null||epoch<0||epoch>endTime()){
                        say('Ange stjärnålder eller tidshopp, exempelvis @stjärntid 5 Gyr eller @stjärntid -100 Myr.');return;
                    }
                    p.stellar=ref;
                    say(cosmicTime(space,'',epoch));return;
                }
                p.stellar=ref;
                if(!key.startsWith('kurva ')){
                    say(stellarLabel(space)+(key==='stjärnliv'?'\n@stjärnprov · @stjärnliv av':''));return;
                }
                const chart=stellarCurve(ref,key.slice(6));
                say(chart.message);
                showCurve(el('output'),chart,t=>{
                    if(navigation.view?.space!==space)return;
                    const msg=cosmicTime(space,'',t);
                    space=navigation.view.space;put('status',msg.split('\n')[0]);
                    let readout=el('output').querySelector('.geom-star');
                    if(!readout){
                        readout=document.createElement('div');readout.className='geom-star';el('output').append(readout);
                    }
                    readout.textContent=stellarLabel(space,ref);
                });
            }catch{
                if(run===token)say('Utvecklingsbanan gick inte att läsa. Prova @stjärnliv sol.');
            }finally{
                if(run===token){
                    resolving=false;
                    const next=queued;queued='';
                    if(next)resolve(0,next);
                }
            }
            return;
        }
        const core=/^(solkärna|neutriner)(?:\s+(.+))?$/.exec(name);
        if(core||name==='solinstrålning'){
            const q=core?null:incidentSolar(space?.days??0,space?.physics?.projection);
            const msg=core?solarLabel(core[2],core[1]):solarSource(q)+
                '\nJorden · '+(q.incident==null?'utanför DE440':q.incident.toFixed(3)+' W/m² ovanför atmosfären, vinkelrät yta')+
                '\n@kurva solinstrålning 2003 2026 · @kurva jordsol 2024';
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        const moons=/^månar(?:\s+(.+))?$/.exec(name);
        if(moons){
            const msg=moonList(moons[1]);
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        const epoch=/^(?:epok|universumstid)(?:\s+(.+))?$/.exec(name);
        const first=/^(?:början|big bang|bigbang|tid (?:big bang|början)|t=0)$/.test(name);
        const layer=/^(?:nätet (mätning|observationer|osäkerhet|stöd|massa|modell|mörk materia)|mörk materia)$/.exec(name);
        const probe=/^nätdata(?:\s+(.+))?$/.exec(name);
        const cosmic=/^kurva (universum|expansion|bao|avstånd|galaxer|bakgrund|mörk materia|tillväxt|kosmisk temperatur|täthet|hubble)$/.test(name);
        if(first||epoch||layer||probe||cosmic){
            if(!space||layer&&!space.cosmicMap){
                const home=!layer&&!space&&navigation.timeView();
                await resolve(0,'@nätet hela');
                if(home)cosmicHome=home;
                space=navigation.view?.space;
                if(!space){put('status','Kunde inte öppna nätet.');return;}
            }
            if(!cosmic){
                let msg;
                if(layer){
                    const mode=({mätning:1,observationer:1,osäkerhet:2,stöd:4,massa:0,modell:0})[layer[1]]??3;
                    if(mode===1&&epochOf(space)){
                        cancelOrbit();
                        setEpoch(space,today());
                    }
                    (space.physics??={}).web=mode;
                    space.band=0;
                    msg=webStatus(space)+'\n'+(mode===1?'Mätpunkter, avståndsmodeller och rumsliga fack. Luckorna är tomma.':
                        mode===2?'Ljust orange där spridningen är stor · mörkare där lösningarna är lika.':
                        mode===3?'Kollisionsfri modell · mörk andel följer medeltätheten för materia.':
                        mode===4?'Vitt där galaxdata väger tungt · mörkt där sådant stöd saknas.':
                        'Bärnsten där katalogerna ger stöd · blåviolett där simuleringen dominerar.');
                    refreshCamera();
                }else if(probe)msg=probe[1]?probeLabel(space,probe[1]):webStats();
                else msg=cosmicTime(space,first?'början':epoch[1]);
                put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);caption?.(msg.split('\n')[0]);return;
            }
        }
        const predict=/^prognos(?:\s+(.+))?$/.exec(name);
        if(predict){
            const request=forecastRequest(space,predict[1]);
            if(!request){put('status','Välj en plats på jorden, till exempel @vatten Vänern.');return;}
            cancelOrbit();
            const physics=space.physics??={};
            if(predict[1]==='av'||predict[1]==='auto'){
                delete physics.projection;
                const msg='Lokal prognos av. Tidigare vattenförsök behåller sina startvillkor. @vatten auto avslutar ett sådant försök.';
                put('status',msg);put('output',msg);refreshCamera();return;
            }
            const prior=physics.projection;
            const reusing=prior&&prior.basin===request.basin&&prior.from===request.from&&Math.abs(prior.lon-request.lon)<1e-6&&Math.abs(prior.lat-request.lat)<1e-6;
            const token=run;
            resolving=true;
            try{
                put('status','Tränar och prövar tidsserier fram till '+dateOf(request.from).slice(0,10)+'…');
                const q=reusing?prior:await worker.request(request);
                if(run!==token||navigation.view?.space!==space)return;
                const now=forecastRequest(space,predict[1]);
                if(!now||now.from!==request.from||Math.abs(now.lat-request.lat)>1e-5||Math.abs(now.lon-request.lon)>1e-5){
                    put('status','Platsen eller tiden ändrades under beräkningen.');return;
                }
                const series=forecastCurve(q,predict[1]),msg=series.message;
                put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);
                if(series.values){
                    physics.projection=q;
                    refreshCamera();
                    showCurve(el('output'),series,d=>{
                        if(navigation.view?.space===space)put('status',orbitTime(space,dateOf(d)));
                    });
                }
            }catch{
                if(run===token)put('status','Prognosen kunde inte beräknas för denna serie.');
            }finally{
                if(run===token){
                    resolving=false;
                    const next=queued;queued='';
                    if(next)resolve(0,next);
                }
            }
            return;
        }
        const climate=/^(?:väder|vader|kurva väder)(?:\s+(.+))?$/.exec(name);
        if(climate){
            const arg=climate[1]?.trim()??'';
            const view=navigation.view,earth=space&&current(space)?.name==='jorden';
            const time=()=>1.25+(player?sceneTick()/60:seconds);
            const finish=msg=>{put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);};
            if(arg==='jämför'||arg==='jamfor'){finish(weatherComparison());return;}
            if(arg==='auto'){
                if(earth){setObservations(space,null);delete space.stationMode;delete space.weather;}
                if(view?.storm?.window){delete view.storm;weather='';}
                refreshCamera();finish('Valt väderfönster borttaget. '+weatherHelp);return;
            }
            const chart=name.startsWith('kurva väder');
            const variables={'':'air',temperatur:'air',tryck:'pressure',fukt:'humidity',moln:'cover',
                'vind öst':'east','vind nord':'north',ir:'brightness',infraröd:'brightness',derivata:'change',lutning:'change'};
            const at=earth&&space.skimming?groundSite(space):null;
            const here=at?{lon:at.lon,lat:at.lat,hour:atHour(space.days??0),label:at.lat.toFixed(3)+'° '+at.lon.toFixed(3)+'°'}:null;
            const previous=earth?weatherAt(space,atHour(space.days??0)):view?.storm?.window;
            const apply=(w,v,h)=>{
                if(!scene?.island||!navigation.view)return '';
                if(!space){
                    const start=time();
                    const base=weatherBase(w,h);
                    delete navigation.view.showers;
                    navigation.view.storm={window:{...w,focus:h},T:v.air??base.air,low:(v.pressure??base.pressure)/100,
                        rh:100*(v.humidity??base.humidity),start};
                    weather='station';refreshCamera();
                    return 'Strand · lokalt väder från '+w.label+' · omgivningen behåller sitt referensklimat.';
                }
                if(!earth)return 'Jordens data visas utan att ändra den valda himlakroppen.';
                const seconds=Math.round((h-atHour(0))*3600);
                if(seconds< -73048*86400||seconds>18262*86400)
                    return 'Utanför jordvyns kalender. Visar bara stationens serie.';
                if(space.physics?.projection)return 'Låst prognos pågår. Stationerna visas separat.';
                if(!here||weatherDistance(w,here.lon,here.lat)>.15){
                    if(!navigation.visit(toPlace(w).slice(1)))return 'Välj platsen på @jorden först.';
                    space=navigation.view.space;
                }
                cancelOrbit();
                delete space.weather;
                setObservations(space,w);
                space.stationMode={source:w.source,label:w.label,lon:w.lon,lat:w.lat,elevation:w.elevation};
                setTimeSeconds(space,seconds,navigation.view);
                refreshCamera();
                return 'Jorden · väderfönstret följer @tid vid vald plats.';
            };
            const plot=(w,k)=>{
                const data=weatherCurve(w,k);
                if(data)showCurve(el('output'),data,h=>{
                    if(!navigation.view||space!==navigation.view.space)return;
                    const x=readWindow(w,h);
                    if(x)put('status',utc(h)+' · '+apply(w,x,h));
                });
            };
            if(chart){
                if(variables[arg]==='brightness'&&(!previous||!weatherCurve(previous,'brightness'))){
                    finish('Ingen IR-bild för denna plats och tid. Prova @väder Visby 2025-07-06 08:00 och @kurva väder IR.');return;
                }
                if(!previous||!Object.hasOwn(variables,arg)){
                    finish('Välj @väder först. @kurva väder temperatur, derivata, vind öst, vind nord, moln, fukt eller tryck.');return;
                }
                finish(previous.label+' · '+previous.origin+' · '+utc(previous.focus));
                plot(previous,variables[arg]);return;
            }
            const token=run;
            resolving=true;
            const stamp=space?.days;
            put('status','Matchar stationer och prognoser i UTC…');
            try{
                const q=await weatherQuery(arg,here);
                if(token!==run||queued)return;
                if(q.error){finish(q.error);return;}
                const {at:site,hour,source}=q;
                const {sample:obs,window:w}=await climateClock.inspect(site,hour,source);
                if(token!==run||queued||navigation.view!==view||space?.days!==stamp)return;
                if(!obs){finish('Serien saknar stöd vid vald plats och tid. '+weatherHelp);return;}
                const applied=w?apply(w,obs,hour):'Inga lokala stationsvärden vid vald tid.';
                const tail=w?'\n@kurva väder derivata · @väder jämför · @väder auto':'';
                finish(weatherLabel(obs)+'\n'+applied+tail);
                if(w)plot(w,'air');
            }catch(error){
                if(token===run)finish('Kunde inte läsa väderserien. '+weatherHelp);
                console.warn('Väderanalys',error.message);
            }finally{
                if(token===run){
                    resolving=false;
                    const next=queued;queued='';
                    if(next)resolve(0,next);
                }
            }
            return;
        }
        const iceLake=/^underis(?:\s+(.+))?$/.exec(name);
        if(iceLake){
            const result=underIceReport(iceLake[1]??'',space),msg=result.message;
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);
            if(result.centre)showMap(el('output'),result.centre,space,command=>resolve(0,command));
            return;
        }
        let preparedWater;
        const here=space?.skimming&&current(space)?.name==='jorden'&&
            /^(?:kurva (?:sjötemperatur|glast)|flöde|temperatur|värme|vattentryck|våg|regn|tillrinning|vatten auto)(?: |$)/.test(name);
        if(here||/^(?:vatten|sjö|bäck|å|älv|flod|vattendrag|jorden|karta|mynning|flödesväg|profil|sjöar)(?: |$)/.test(name)){
            const token=run;
            resolving=true;
            try{
                preparedWater=await prepareWater(space,here?'vatten':name,()=>run===token&&!queued);
            }catch{
                put('status','Detaljskiktet för vatten är inte tillgängligt. Visar grundkartan.');
            }finally{if(run===token)resolving=false;}
            if(run!==token)return;
            if(queued){
                const next=queued;queued='';
                await resolve(0,next);return;
            }
            if(/^sjöar(?: |$)/.test(name)){
                const msg=lakeInventory(name.slice(5).trim());
                put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
            }
        }
        const earth=/^(karta|profil|flödesväg|mynning)(?:\s+(.+))?$/.exec(name);
        if(earth){
            if(!space?.timeline){cancelOrbit();}
            const arg=earth[2]??'';
            const arrive=async command=>{
                await resolve(0,command);
                const now=navigation.view?.space,here=mapCentre(now);
                if(!now||!here||!now.skimming||current(now)?.name!=='jorden')return;
                const msg=mapPoint(here,now);
                put('output',msg+'\n@karta · @profil Göteborg · @flöde · @geologi');
                put('status',msg.split('\n')[0]);refreshCamera();
            };
            if(earth[1]==='profil'||earth[1]==='flödesväg'){
                const data=earth[1]==='profil'?profile(space,arg):drainageProfile(space,arg,preparedWater);
                put('output',data.message);put('status',data.message.split('\n')[0]);remember(query,data.message);
                showCurve(el('output'),data,i=>arrive(toPlace(data.points[i])));
            }else{
                const path=/^(flödesväg|mynning)(?:\s+(.+))?$/.exec(arg);
                const flow=earth[1]==='mynning'?drainageMap(space,arg,true,preparedWater):
                    path?drainageMap(space,path[2]??'',path[1]==='mynning',preparedWater):null;
                const centre=flow?flow.centre:mapCentre(space,arg);
                const msg=flow?flow.message:centre?'Klicka för att läsa av. Dra för att flytta kartan. Byt lager eller välj Besök.\n'+
                    'Skalan gäller kartans mitt. Grått hav saknar klimatdata. Översiktens kust är förenklad.\n'+
                    'Natural Earth · SMHI SVAR · Syke · HydroLAKES · GLAKES · RiverATLAS · GeoNames · NOAA ETOPO och WOA23 · @sjöar · @underis':
                    'Okänd plats. Prova @karta hela, @karta Östersjön eller @karta 59.33 18.06.';
                put('output',msg);put('status',centre?'Jordkarta · '+centre.name:msg);remember(query,msg);
                if(centre)showMap(el('output'),centre,space,arrive,space&&!space.timeline?delta=>{
                    if(navigation.view?.space===space)put('status',orbitTime(space,delta).split('\n')[0]);
                }:null);
            }
            return;
        }
        const deep=/^djupkurva(?:\s+(.+))?$/.exec(name);
        if(deep){
            const series=depthCurve(space,deep[1]);
            put('output',series.message);put('status',series.message.split('\n')[0]);remember(query,series.message);
            showCurve(el('output'),series,d=>{
                if(!space||space!==navigation.view?.space)return;
                put('status',waterLabel(space,'vattentryck',String(d)));
            });
            return;
        }
        const chart=/^(kurva|parallax|bana)(?:\s+(.+))?$/.exec(name);
        if(chart){
            const series=trajectory(space,(chart[1]==='kurva'?'':chart[1]+' ')+(chart[2]??''));
            const msg=series.message;
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);
            showCurve(el('output'),series,d=>{
                if(!space||space!==navigation.view?.space){put('status','Öppna kurvan igen vid rätt mål.');return;}
                if(series.solar){
                    const msg=solarLabel(String(d)+' '+series.code);
                    put('output',msg);put('status',msg.split('\n')[0]);
                }else if(series.epoch){
                    const msg=cosmicTime(space,'',d);
                    space=navigation.view.space;put('status',msg.split('\n')[0]);
                }else put('status',orbitTime(space,dateOf(d)));
            });
            return;
        }
        const archive=/^historik(?:\s+(.+))?$/.exec(name);
        if(archive){
            const msg=!space?'Välj en plats, till exempel @vatten Vänern.':archive[1]?orbitTime(space,archive[1],true):
                (current(space).name==='jorden'?climateLabel(space):timeLabel(space))+
                '\n@historik 1999-12-01 · @prognos · @kurva nivå 2015 2025 · @kurva regn · @bana jorden · @parallax proxima';
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        const time=/^tid(?:\s+(.+))?$/.exec(name);
        const earthwork=/^(gräv|släpp|kasta|sten|lavin|lera|komet|återställ mark)(?:\s+(.+))?$/.exec(name);
        if(earthwork){
            const msg=navigation.earthwork(earthwork[1],earthwork[2]);
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        const sketch=/^stadskiss(?: (på|av))?$/.exec(name);
        if(sketch){
            const earth=space&&current(space)?.name==='jorden';
            if(earth&&sketch[1]){
                space.districtSketch=sketch[1]==='på';refreshCamera();
            }
            const msg=earth?'Stadsskiss i flygvyn '+(space.districtSketch?'på':'av')+
                ' · @stadskiss på fyller luckor med genererade kvarter, trafik och fotgängare. @stadskiss av visar enbart kartlagda hus.':
                'Välj en plats på @jorden först.';
            put('output',msg);put('status',msg);remember(query,msg);return;
        }

        const geo=/^geologi(?:\s+(.+))?$/.exec(name);
        if(geo){
            const msg=geologyLabel(space,geo[1]);
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        const scale=/^skala(?:\s+(.+))?$/.exec(name);
        if(scale){
            const msg=scaleLabel(space,scale[1]);
            if(space){if(space.span)navigation.stop();refreshCamera();}
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        const bonds=/^bindningar(?:\s+(.+))?$/.exec(name);
        if(bonds){
            const msg=bondLabel(bonds[1]?Number(bonds[1].replace(',','.')):undefined);
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        const hydro=/^(flöde|vatten|vattentryck|temperatur|värme|våg|tillrinning|regn)(?:\s+(.+))?$/.exec(name);
        if(hydro&&(hydro[1]!=='vatten'||!hydro[2]||hydro[2]==='auto')&&
            (hydro[1]!=='regn'||earthWater(space))){
            let msg=hydro[1]==='temperatur'?
                (scene?.island&&!space?coastTemperature(navigation.view,hydro[2]):temperatureLabel(space,hydro[2])):
                waterLabel(space,hydro[1],hydro[2],aquarius.wave);
            if(space?.physics?.water?.length&&hydro[2]&&['temperatur','regn','värme','tillrinning'].includes(hydro[1])){
                const token=run,date=space.days,stamp=Math.round((date??0)*86400);
                const start=missingWeather(space,stamp).filter(j=>j.run.start===stamp);
                if(start.length){
                    resolving=true;
                    try{
                        for(const item of start)await requestWeather(item);
                        if(space===navigation.view?.space&&date===space.days&&token===run)msg=waterLabel(space);
                    }catch(e){msg+='\nKunde inte läsa dygnets väder. Visar bakgrundsfältet.';}
                    finally{if(token===run)resolving=false;}
                    if(token!==run)return;
                    if(queued){const next=queued;queued='';return resolve(0,next);}
                    if(space!==navigation.view?.space||date!==space.days)return;
                }
            }
            if(space||scene?.island)refreshCamera();
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        const sea=/^hav(?:\s+(.+))?$/.exec(name);
        if(sea){
            const msg=oceanLabel(space,sea[1]);
            if(space)refreshCamera();
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        const plasma=/^plasma(?:\s+([0-9.,]+))?$/.exec(name);
        if(plasma){
            const msg=await plasmaReport(plasma[1]?Number(plasma[1].replace(',','.')):undefined);
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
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
        if(scene?.island&&name==='fordon'){
            const msg='K växlar bil · I ny variant · G kliv av\\n'+garage.map(c=>'@'+c.id+'  '+c.name).join(' · ')+
                '\\n@fordon typ frö  ·  t.ex. @fordon cross 17\\n'+families.join(' · ');
            put('output',msg);put('status','Fordon · @fordon tuner 42 · @focus · @yaris');return;
        }
        const motorCommand=/^(?:fordon\\s+)?([a-zåäö0-9]+)(?:\\s+(\\d{1,32}))?$/.exec(name);
        if(scene?.island&&motorCommand){
            const [,type,seed]=motorCommand;
            const fixed=garage.find(c=>c.id===type);
            const explicit=name.startsWith('fordon ');
            const generated=families.includes(type)&&(explicit||['rally','tuner','bil','cross','motorcykel','lastbil'].includes(type));
            if(fixed||generated){
                const code=fixed?fixed.id:type+':'+(seed||Math.floor(Math.random()*1e9));
                const msg=navigation.summon(code);
                put('status',msg);put('output',msg);refreshCamera();return;
            }
            if(explicit){put('status','Skriv @fordon för typer och exempel. Fröet kan ha 1–32 siffror.');return;}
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
        const hearth=/^brasa(?:\s+(.+))?$/.exec(name);
        if(hearth){
            if(!scene?.island||space){put('status','Öppna @strand först.');return;}
            const now=1.25+(player?sceneTick()/60:seconds);
            const view=navigation.view;
            const help='@brasa ved 2 16 21 · ved, kol eller halm · kg · fukt % · syre % (0–21)';
            const parts=hearth[1]?.replaceAll(',','.').split(/\s+/);
            let fire=view.fireBed??{};
            if(parts){
                const [fuel,mass='2',water='16',gas='20.95']=parts;
                fire={fuel,mass:Number(mass),moisture:Number(water),oxygen:Number(gas),start:now};
            }
            let state;
            try{state=combustion(fire,now);}catch{put('status',help);return;}
            if(parts?.length>4){put('status',help);return;}
            if(parts){view.fireBed=fire;refreshCamera();}
            const msg='Eldstad · '+(fire.fuel??'ved')+' · '+(state.watts/1000).toFixed(2)+' kW · '+
                state.remaining.toFixed(3)+' kg torrsubstans kvar · förbrukar '+(1000*state.oxygenUsed).toFixed(2)+' g syre/s'+
                '\nModell · avgiven energi '+(state.energy/1e6).toFixed(3)+' MJ · '+help;
            put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        const pressure=/^(?:åska|tryck)(?:\s+(.+))?$/.exec(name);
        if(pressure){
            const args=pressure[1]?.trim().replaceAll(',','.').split(/\s+/).map(Number)??[];
            if(!scene?.island||space&&(!space.skimming||current(space).name!=='jorden')){
                put('status','Öppna @strand eller @yta jorden för åskmodellen.');return;
            }
            if(args.length&&!((args.length===3||args.length===4&&args[3]>=250&&args[3]<=315)&&args[0]>=args[1]&&args[1]>=850&&args[0]<=1100&&args[2]>=0&&args[2]<=100)){
                put('status','@tryck 1020 995 85 293 · tryck 850–1100 hPa · fukt 0–100 % · valfri temperatur 250–315 K');return;
            }
            const c=stormColumn(...args);
            const view=navigation.view;
            c.start=space?.days!=null?space.days*86400:1.25+(player?sceneTick()/60:seconds);
            if(space){
                // Fix the weather cell to the ground at selection, even after turning.
                const axes=bodyFrame(current(space),space);
                c.frame=view.frame.map(v=>axes?axes.map(a=>a.reduce((s,q,i)=>s+q*v[i],0)):v.slice());
            }
            if(space)setEarthStorm(space,c);
            else{delete view.showers;view.storm=c;}
            if(!space)weather=c.water>0&&c.updraft>0?'regn':'klart';
            const msg=stormLabel(c);
            refreshCamera();put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
        }
        if(name==='klart'&&space?.storm){
            setEarthStorm(space,null);refreshCamera();put('status','Lokalt åskprov avslutat.');return;
        }
        if(['regn','snö','dimma','klart'].includes(name)){
            if(!scene?.island||navigation.view?.space){put('status','Öppna @strand eller en biom för att byta väder.');return;}
            presetEvent(navigation.view,name,time());
            delete navigation.view.storm;weather=name;refreshCamera();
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
        if(name==='gasdata'&&space){
            if(!survey)await loadSurvey();
            const msg=survey?gasData(space):'Atlasen är inte tillgänglig.';
            put('output',msg);put('status',msg);remember(query,msg);return;
        }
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
                const target=space&&neighbours(navigation.view,lastPickByAngle,Number(direct[1]||1));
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
        const plant=name.startsWith('växt ')?plantNamed(name.slice(5)):null;
        if(name==='växter'||name==='herbarium'||name.startsWith('växt ')&&!plant){
            plantMenu(query);
            if(name.startsWith('växt '))put('status','Saknar den växten. Välj en av formerna i listan.');
            return;
        }
        const landmark=name&&visit(name);
        const waterVisit=landmark?.space&&/^(vatten|sjö|bäck|å|älv|flod|vattendrag)( |$)/.test(name);
        const arrival=s=>waterVisit?waterLabel(s):webStatus(s)+'\n@början · @epok spela · @nätdata · @kurva universum · @mörk materia';
        if(landmark){
            if(navigation.visit(name)){
                if(!navigation.view?.space?.timeline)cosmicHome=null;
                caption?.(introduction(name)||(landmark.space?spaceDistance(landmark.space):''));
                encounter=null;
                player?.display?.send({encounter:null,view:navigation.view});
                if(plant){plantMenu(query,plant);caption?.(plantLabel(plant));return;}
                if(landmark.space?.cosmicMap||waterVisit){
                    const s=navigation.view.space;
                    if(name==='nätet hela')(s.physics??={}).web=0;
                    const msg=arrival(s);
                    refreshCamera();put('output',msg);put('status',msg.split('\n')[0]);remember(query,msg);return;
                }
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
            if(!move)remember(query,result.answer+(result.camera?.island?' · @biomer':''));
            if(result.sources?.length){
                for(const [path,,slot] of result.sources)el('files').add(new Option(path,String(slot)));
                el('files').hidden=el('import').hidden=false;
            }
            if(result.wasmBytes)showHeap(result.wasmBytes);
            if(visual){
                if(!move)setScene(result.camera,query);
                if(landmark){navigation.visit(name);caption?.(introduction(name)||(landmark.space?spaceDistance(landmark.space):''));}
                if(plant){plantMenu(query,plant);caption?.(plantLabel(plant));}
                if((waterVisit||landmark?.space?.cosmicMap)&&navigation.view?.space)put('output',arrival(navigation.view.space));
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
            put('status',plant?plantLabel(plant):landmark&&introduction(name)?introduction(name):landmark?.space?'Rymd · @'+name+' · '+spaceDistance(landmark.space)+' · R hem':result.camera?.island?'Planet · '+(landmark?'@'+name:query)+' · @biomer · R hem':result.profile?(result.ranked?'GG valde vind · ':'Vind · ')+result.profile:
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
    function generate(value){
        const input=encode(value);
        if(!input.length||!loaded||busy)return;
        return job(async check=>{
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
    function scan(value){
        if(!loaded||busy)return;
        const prefix=encode(value);
        return job(async check=>{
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
    async function showNumber(query){
        stopDecimals();
        const id=++requestId;
        const savedRun=run;
        const current=()=>id===requestId&&savedRun===run;
        const [key,...arg]=query.slice(1).toLowerCase().split(/\s+/);
        const output=el('decimals');
        put('status','Läser decimalregistret …');
        try{
            const {showDecimals,stopDecimalCalculation}=await import('./RelationCloudDecimals.js');
            stopDecimals=stopDecimalCalculation;
            if(!current())return;
            const message=await showDecimals(output,key,arg.join(' '),showNumber,current,closeDecimals);
            if(current())put('status',message);
        }catch(error){
            if(current()){
                put('status','Decimalregistret · '+error.message);
                output.hidden=true;
                output.replaceChildren();
            }
        }
    }
    function closeDecimals(){
        stopDecimals();
        requestId++;
        const output=el('decimals');
        if(output){output.hidden=true;output.replaceChildren();}
        el('prompt').focus();
    }
    const recovery=recoveryPanel();
    const isDecimalCommand=text=>/^@(pi|e)(?:\s|$)/i.test(text);
    async function send(query,turn,kind='scene'){
        if(!query||query.length>1030)throw Error('Ange högst 1 030 tecken.');
        if(kind==='scene'&&isDecimalCommand(query)){
            turn.reply('Läser decimalregistret…');
            await showNumber(query);
            turn.reply(el('status').textContent,'DECIMALER');
            return;
        }
        closeDecimals();
        if(kind==='scene'&&recovery&&isRecoveryCommand(query)){
            recovery.show();
            turn.reply('Filregistret är öppet. Välj fil eller skriv /adress och ett heltal.');
            return;
        }
        if(kind!=='scene'||(!aquarius&&!booting)){
            if(!loaded)throw Error('Skriv /start för att ladda scenen eller välj en källa i Textminne.');
            if(busy||adding)throw Error('Textminnet arbetar. Försök igen när det är klart.');
            if(kind==='scene'&&query.startsWith('@'))throw Error('Välj Ladda Aquarius i Textminne för scenkommandon.');
            turn.reply('Läser textminnet…');
            await (kind==='scan'?scan(query):generate(query));
            turn.reply([el('output').textContent,el('status').textContent].join('\n'),'TEXTMINNE');
            return;
        }
        if(!booting&&(adding||busy&&!resolving))throw Error('Scenen arbetar. Vänta tills den är klar.');
        nextScene?.turn.reply('Ersatt av ett senare scenkommando.');
        nextScene={query,turn};
        turn.reply(booting||resolving?'Kommandot väntar på scenen…':'Öppnar scenen…','SCEN');
        return resolve(0,query);
    }
    el('play').addEventListener('click',togglePlayback);
    el('reset').addEventListener('click',()=>navigation.input('reset'));
    el('forward').addEventListener('click',()=>resolve(1));
    el('back').addEventListener('click',()=>resolve(-1));
    el('learn').addEventListener('click',teach);
    el('file').addEventListener('change',()=>{
        const file=el('file').files[0];el('file').value='';if(file)build(file);
    });
    el('check').addEventListener('click',evaluate);
    el('project').addEventListener('click',()=>job(async check=>{
        const start=performance.now(),{pose}=await snapshot(check,true);check();
        const {nonzero,activeRows}=await worker.request({op:'project',pose});check();
        put('projection',fmt(nonzero)+' nollskilda matrisvärden · '+fmt(activeRows)+' av 12 000 000 rader ger utslag');
        put('status','Hel matris · '+(performance.now()-start).toFixed(1)+' ms');
    }));
    el('weights').addEventListener('change',()=>{
        const files=Array.from(el('weights').files);el('weights').value='';compareTeacher(files);
    });
    el('stop').addEventListener('click',()=>release());
    el('cancel-reference').addEventListener('click',stopReference);
    function pause(){
        recovery?.close();
        clearRequests('Avbruten vid paus.');
        stopLab();
        live=false;queued='';navigation.stop();if(!freezeIsland(true))stopPlayback();
        if(reference)stopReference();
        else if(busy)release('Avbrutet · textminnet frigjort.');
        buttons();
    }
    buttons();
    return {send,clearRequests,get retainedBytes(){return retainedBytes+(coast?coast.bytes+scene.ground.byteLength:0)+(player?.display?.retainedBytes??0);},
        get activity(){
            const c=coast?.stats;
            return {frameStats,motion:predictor?.checks,
                coastline:c?{name:coastName,attempts:c.attempts,start:c.start.loss,
                    loss:c.control.loss,accepted:c.accepted}:null};
        },
        get teaching(){return !!aquarius?.rows?.length;},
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
                    else if(query)clearRequests(el('status').textContent);
                });
            }else{
                buttons();
                if(!busy&&!freezeIsland(false)&&scene&&!player)togglePlayback();
            }
        },
        cameraInput(kind,x,y,key){
            if(kind==='garage'&&scene?.island){
                const code=garage.find(c=>c.id===key)?.id||
                    (families.includes(key)?key+':'+Math.floor(Math.random()*1e9):null);
                if(code){
                    const msg=navigation.summon(code);
                    put('status',msg);caption?.(msg);refreshCamera();
                }
                return;
            }
            if(kind==='dialTime'){dialTime(key,x,y);return;}
            if(kind==='chart'){
                if(scene?.island&&Number.isFinite(x)&&Number.isFinite(y)&&typeof key==='string'&&key.length<240)
                    player?.display?.chart?.({x,y,key});
                return;
            }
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
        close(){recovery?.close();stopDecimals();stopLab();live=false;navigation.stop();if(!busy&&scene&&hasPreview?.()){buttons();return;}if(busy||loaded)release();}};
}
