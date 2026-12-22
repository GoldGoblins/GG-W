// One renderer at a time. Hand the current optical state to the projection,
// never a stream of pixels. Qt samples the projected texture for the inset.
import {sampleOwner} from './RelationCloudPbit.js';
const name='gg-aquarius-display-v1';

function output(canvas,state,report,fail,onProbe){
    let worker,sent=false,pending=null,queuedProbe,shown=false;
    const worldQueue=[];
    function inspect(x,y){
        queuedProbe={x,y,visit:state.view?.visitId};
        if(!worker)send({});
        else if(shown){worker.postMessage({probe:queuedProbe});queuedProbe=null;}
    }
    function stop(){
        if(!worker)return;
        worker.onmessage=worker.onerror=worker.onmessageerror=null;
        worker.terminate();worker=null;sent=false;pending=null;shown=false;
    }
    const send=change=>{
        Object.assign(state,change);
        if(!worker){
            try{start(canvas.cloneNode(false));}catch{fail('OFFSCREEN');}
            return;
        }
        if(sent){pending=Object.assign(pending??{},change);return;}
        worker.postMessage(change);sent=true;
    };
    function start(target){
        // A parked 4K bitmap can supply the next canvas clone. Start the
        // worker at the terrain resolution before the exterior pass resizes.
        target.width=1280;target.height=720;
        worker=new Worker(new URL('./RelationCloudDisplayWorker.js',import.meta.url),{type:'module'});
        worker.onmessage=({data})=>{
            if(data.modulesReady){report(data);return;}
            if('probe' in data){onProbe?.(data.probe);return;}
            if(data.world){report(data);return;}
            if(data.ready){
                shown=true;
                for(const worldAction of worldQueue)worker.postMessage({worldAction});
                worldQueue.length=0;
                if(queuedProbe){worker.postMessage({probe:queuedProbe});queuedProbe=null;}
            }
            if(data.accepted){
                if(data.coastFields)state.coastFields=data.coastFields;
                if(data.scenery)state.scenery=data.scenery;
                if(data.coastReady)report({coastReady:true});
                sent=false;
                if(pending){const next=pending;pending=null;send(next);}
            }else if(data.still){
                // A newer pose or a resume can cross the last frame in flight.
                if(sent||!state.frozen){data.still.close();return;}
                const held=canvas.cloneNode(false);
                const bitmap=held.getContext('bitmaprenderer');
                if(!bitmap){data.still.close();return;}
                bitmap.transferFromImageBitmap(data.still);
                held.dataset.parked='true';
                canvas.replaceWith(held);canvas=held;
                stop();report({parked:true});
            }else{
                if(data.ready&&target!==canvas){
                    canvas.replaceWith(target);canvas=target;
                }
                report(data,canvas);
            }
        };
        worker.onerror=event=>{event.preventDefault();fail(event.message);};
        worker.onmessageerror=()=>fail('DISPLAY_MESSAGE');
        try{
            delete target.dataset.parked;
            const surface=target.transferControlToOffscreen();
            worker.postMessage({canvas:surface,state},[surface]);sent=true;
        }catch(error){stop();throw error;}
    }
    start(canvas);
    // Clicks must survive coalescing of camera poses, including while a
    // parked worker is waking. The worker processes these in input order.
    return {send,inspect,world(action){
        if(!worker)send({});
        if(shown)worker.postMessage({worldAction:action});
        else if(worldQueue.length<64)worldQueue.push(action);
        else worldQueue[63]=action;
    },close(){stop();canvas.remove();}};
}

export function liveDisplay(button,state,hasPreview,report,fail){
    const book=sampleOwner(state);
    const still=button.querySelector('canvas');
    let channel;
    try{channel=new BroadcastChannel(name);}catch{return {ready:Promise.resolve(false),close(){}};}
    let resolve,local,started=false,closed=false,inFlight=false,popup=false,changes=null;
    let last=performance.now(),watch,parked=false,observer,hidden=false;
    let visit=state.view?.visitId,vehicle=state.view?.actor?.car?.code,loadingSite=false;
    function progress(data){
        last=performance.now();
        if(data.visitId===visit&&data.vehicle===vehicle)loadingSite=false;
    }
    // The archipelago compiles shadow, reflection and coast programs on a
    // cold driver. Give only the first frame extra time in either view.
    let loadingModules=true;
    function modulesReady(){
        if(loadingModules&&!started)last=performance.now();
        loadingModules=false;
    }
    const ready=new Promise(r=>{resolve=r;});
    let inset=null,opening=null,drag=null;
    const controls=new AbortController();
    const listen=(name,fn)=>button.addEventListener(name,fn,{capture:true,passive:false,signal:controls.signal});
    function dismiss(){
        opening=drag=null;inset?.close();inset=null;
        delete button.dataset.atlas;
    }
    async function chart(action){
        if(closed||!state.island)return;
        if(popup){channel.postMessage({chart:action});return;}
        if(action.key.startsWith('world:')){
            if(action.key==='world:reset')return;
            action={...action,key:action.key.slice(6)};
        }
        if(action.key==='panel:'){dismiss();return;}
        if(!inset){
            const load=opening??=import('./RelationCloudStarChart.js');
            const {starChart}=await load;
            if(load!==opening||closed||popup)return;
            if(!inset){
                inset=starChart(state,data=>{
                    if(data.range)button.dataset.atlas=data.range+' · M stänger';
                },request=>book(request).then(result=>inset?.samplePage(result)),button);
                inset.input({key:'panel:m'});
            }
        }
        inset.input(action);
    }
    listen('keydown',e=>{
        if(!state.island||popup||e.repeat||e.ctrlKey||e.altKey)return;
        if(e.key.toLowerCase()!=='m'&&!(inset&&e.key==='Escape'))return;
        e.preventDefault();e.stopImmediatePropagation();
        if(inset||opening)dismiss();else void chart({key:'panel:m'});
    });
    listen('wheel',e=>{
        if(!inset||e.ctrlKey)return;
        e.preventDefault();e.stopImmediatePropagation();
        inset.input({key:'zoom',x:-e.deltaY/(e.deltaMode?3:100)});
    });
    listen('pointerdown',e=>{
        if(!inset)return;
        e.stopImmediatePropagation();button.focus({preventScroll:true});button.setPointerCapture(e.pointerId);
        drag={id:e.pointerId,x:e.clientX,y:e.clientY,key:e.button===2?'move':'turn'};
    });
    listen('pointermove',e=>{
        if(!inset||drag?.id!==e.pointerId)return;
        e.stopImmediatePropagation();
        inset.input({key:drag.key,x:(e.clientX-drag.x)/button.clientWidth,y:(e.clientY-drag.y)/button.clientHeight});
        drag.x=e.clientX;drag.y=e.clientY;
    });
    listen('lostpointercapture',()=>{drag=null;});
    function releaseLocal(){
        dismiss();
        local?.close();local=null;
        still.hidden=false;
    }
    function close(){
        if(closed)return;
        controls.abort();
        state.coastFields=null;
        closed=true;clearInterval(watch);observer?.disconnect();channel.close();releaseLocal();resolve(false);
    }
    function failed(reason){
        if(closed)return;
        close();fail(reason);
    }
    function forward(change){
        if(!popup)return;
        if(inFlight){changes=Object.assign(changes??{},change);return;}
        channel.postMessage({change});inFlight=true;
    }
    function inline(){
        popup=started=parked=false;loadingModules=true;changes=null;inFlight=false;last=performance.now();
        state.hidden=hidden;
        // A 720p buffer already supplies at least four samples per visible
        // pixel in a small inset. Keep full MSAA in the large window.
        state.smallInset=button.clientWidth>0&&button.clientWidth*devicePixelRatio<=640;
        local=output(document.createElement('canvas'),state,(data,canvas)=>{
            if(closed)return;
            if(data.modulesReady){modulesReady();return;}
            // The one-time solver completion starts the first-frame budget.
            // Routine input acknowledgements must never postpone a timeout.
            if(data.coastReady){if(!started)last=performance.now();return;}
            progress(data);
            if(data.parked){parked=true;return;}
            if(data.ready){
                canvas.dataset.display=data.size[1]===2160?'4k':'720p';
                still.hidden=true;if(!canvas.isConnected)button.append(canvas);
                started=true;resolve(true);
            }else{
                if(data.size)canvas.dataset.display=data.size[1]===2160?'4k':'720p';
                report(data,false);
            }
        },failed);
    }
    function restore(){
        if(closed||!popup)return;
        try{inline();}catch{failed('OFFSCREEN');}
    }
    channel.onmessage=({data})=>{
        if(closed)return;
        if(data==='open'){
            if(!hasPreview?.())return;
            releaseLocal();
            popup=true;started=parked=false;loadingModules=true;last=performance.now();changes=null;inFlight=true;
            channel.postMessage({start:{...state,specimenLog:undefined,hidden:false,smallInset:false}});
        }else if(!popup)return;
        else if(data?.instrument){
            // Preserve a bounded set of body-relative destinations through
            // closing and reopening the projection of this simulation.
            const path=data.instrument.waypoints;
            if(data.instrument.book){
                book(data.instrument.book).then(result=>{
                    if(!closed&&popup&&result)channel.postMessage({samplePage:result});
                });
            }
            else if(Array.isArray(path)&&path.length<=8)state.waypoints=path;
            else report({instrument:data.instrument},true);
        }
        else if(data==='accepted'){
            inFlight=false;
            if(changes){forward(changes);changes=null;}
        }else if(data==='failed')failed('POPUP');
        else if(data?.stats){
            if(data.stats.modulesReady){modulesReady();return;}
            if(data.stats.coastReady){if(!started)last=performance.now();return;}
            started=true;progress(data.stats);
            if(data.stats.parked){parked=!!state.frozen&&!inFlight;return;}
            parked=false;report(data.stats,true);
        }
    };
    try{
        inline();
        if(globalThis.IntersectionObserver){
            // The chat and tabs can scroll the inline canvas completely out
            // of view. Suspend only its draw loop, never the simulation clock
            // or an independent, visible pop-out.
            observer=new IntersectionObserver(entries=>{
                const next=!entries.at(-1).isIntersecting;
                if(closed||hidden===next)return;
                hidden=next;
                if(popup)return;
                state.hidden=hidden;
                last=performance.now();
                if(!parked)local?.send({hidden});
            });
            observer.observe(button);
        }
        watch=setInterval(()=>{
            const now=performance.now();
            if(popup&&!hasPreview?.()){restore();return;}
            if(parked||!popup&&(document.hidden||hidden)&&started)last=now;
            const startupMs=loadingModules||state.island?22000:5000;
            if(now-last>(started&&!loadingSite?5000:startupMs))failed('TIMEOUT');
        },500);
    }catch{failed('OFFSCREEN');}
    return {ready,close,restore,chart,get pilotVisible(){return popup;},get retainedBytes(){
        const f=state.coastFields;
        return f?f.bed.byteLength+f.modes.byteLength+f.ground.byteLength:0;
    },send(change){
        if(closed)return;
        // A landmark jump may link new vegetation, animal and city shaders.
        // Allow one cold-start window until the new visit is actually shown.
        // Continuing input cannot extend it indefinitely.
        // First use of a generated body can also link new shader variants.
        if(state.island&&change.view&&(change.view.visitId!==visit||change.view.actor?.car?.code!==vehicle)){
            vehicle=change.view.actor?.car?.code;
            visit=change.view.visitId;
            if(!loadingSite)last=performance.now();
            loadingSite=true;
        }
        if(change.view&&change.view.visitId!==state.view?.visitId)dismiss();
        Object.assign(state,change);
        if(inset)inset.update();
        if(parked){parked=started=false;last=performance.now();}
        if(popup)forward(change);else local?.send(change);
    }};
}

if(globalThis.document?.getElementById?.('aquarius-projection')){
    const canvas=document.getElementById('aquarius-projection'),channel=new BroadcastChannel(name);
    let viewer,chart,closed=false,field=0n;
    const queue=[];
    const send=instrument=>{if(!closed)channel.postMessage({instrument});};
    function instruments(state){
        import('./RelationCloudStarChart.js').then(({starChart})=>{
            if(closed)return;
            chart=starChart(state,send,book=>send({book}));
            chart.setField(field);
            for(const item of queue)item.key==='inspect'?chart.inspect(item,viewer):chart.input(item);
            queue.length=0;
        }).catch(error=>{
            console.warn('Kartlager',error.message);
            send({error:'Kunde inte öppna 3D-kartan'});
        });
    }
    const failed=()=>channel.postMessage('failed');
    channel.onmessage=({data})=>{
        try{
            if(data.samplePage){chart?.samplePage(data.samplePage);return;}
            if(data.chart){
                if(viewer&&data.chart.key.startsWith('world:')){
                    if(data.chart.key==='world:focus')chart?.applyFocus(viewer);
                    else viewer.world(data.chart);
                    return;
                }
                if(data.chart.key==='inspect'&&viewer&&chart){chart.inspect(data.chart,viewer);return;}
                if(chart)chart.input(data.chart);
                else if(queue.length<48)queue.push(data.chart);
                return;
            }
            if(data.start&&!viewer){
                viewer=output(canvas,data.start,stats=>{
                    if(stats.world){
                        if(stats.world.field!=null){
                            field=BigInt(stats.world.field);
                            chart?.setField(field);
                        }
                        send(stats);return;
                    }
                    if(stats.modulesReady){channel.postMessage({stats});return;}
                    if(stats.coastReady)chart?.update();
                    if(stats.size)document.body.dataset.size=stats.size.join('x');
                    if(!stats.ready&&!stats.parked&&!stats.coastReady)document.body.dataset.frames=String(stats.frames);
                    channel.postMessage({stats});
                },failed,hit=>chart?.sample(hit));
                // The inline owner holds the only spare copy until close.
                // The popup worker already received its own scene data.
                data.start.coastFields=null;
                if(data.start.island)instruments(data.start);
            }else if(data.change&&viewer){
                viewer.send(data.change);
                if(data.change.view||data.change.frozen!==undefined||data.change.cursor!=null)chart?.update();
            }
            else return;
            channel.postMessage('accepted');
        }catch{failed();}
    };
    addEventListener('pagehide',()=>{closed=true;chart?.close();viewer?.close();channel.close();},{once:true});
    channel.postMessage('open');
}
