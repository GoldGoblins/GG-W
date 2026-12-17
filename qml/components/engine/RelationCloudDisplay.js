// One renderer at a time. Hand the current optical state to the projection,
// never a stream of pixels. Qt samples the projected texture for the inset.
const name='gg-aquarius-display-v1';

function output(canvas,state,report,fail){
    canvas.width=1280;canvas.height=720;
    let worker,sent=false,pending=null;
    function stop(){
        if(!worker)return;
        worker.onmessage=worker.onerror=worker.onmessageerror=null;
        worker.terminate();worker=null;sent=false;pending=null;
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
        worker=new Worker(new URL('./RelationCloudDisplayWorker.js',import.meta.url),{type:'module'});
        worker.onmessage=({data})=>{
            if(data.accepted){
                if(data.coastFields)state.coastFields=data.coastFields;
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
    return {send,close(){stop();canvas.remove();}};
}

export function liveDisplay(button,state,hasPreview,report,fail){
    const still=button.querySelector('canvas');
    let channel;
    try{channel=new BroadcastChannel(name);}catch{return {ready:Promise.resolve(false),close(){}};}
    let resolve,local,started=false,closed=false,inFlight=false,popup=false,changes=null;
    let last=performance.now(),watch,parked=false,observer,hidden=false;
    let visit=state.view?.visitId,loadingSite=false;
    function progress(data){
        last=performance.now();
        if(data.visitId===visit)loadingSite=false;
    }
    // The archipelago compiles shadow, reflection and coast programs on a
    // cold driver. Give only the first frame extra time in either view.
    const startupMs=state.island?22000:5000;
    const ready=new Promise(r=>{resolve=r;});
    function releaseLocal(){
        local?.close();local=null;
        still.hidden=false;
    }
    function close(){
        if(closed)return;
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
        popup=started=parked=false;changes=null;inFlight=false;last=performance.now();
        state.hidden=hidden;
        // A 720p buffer already supplies at least four samples per visible
        // pixel in a small inset. Keep full MSAA in the large window.
        state.smallInset=button.clientWidth>0&&button.clientWidth*devicePixelRatio<=640;
        local=output(document.createElement('canvas'),state,(data,canvas)=>{
            if(closed)return;
            progress(data);
            if(data.parked){parked=true;return;}
            if(data.ready){
                canvas.dataset.display='720p';
                still.hidden=true;if(!canvas.isConnected)button.append(canvas);
                started=true;resolve(true);
            }else report(data,false);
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
            popup=true;started=parked=false;last=performance.now();changes=null;inFlight=true;
            channel.postMessage({start:{...state,hidden:false,smallInset:false}});
        }else if(!popup)return;
        else if(data==='accepted'){
            inFlight=false;
            if(changes){forward(changes);changes=null;}
        }else if(data==='failed')failed('POPUP');
        else if(data?.stats){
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
            if(now-last>(started&&!loadingSite?5000:startupMs))failed('TIMEOUT');
        },500);
    }catch{failed('OFFSCREEN');}
    return {ready,close,restore,get retainedBytes(){
        const f=state.coastFields;
        return f?f.bed.byteLength+f.modes.byteLength+f.ground.byteLength:0;
    },send(change){
        if(closed)return;
        // A landmark jump may link new vegetation, animal and city shaders.
        // Allow one cold-start window until the new visit is actually shown.
        // Continuing input cannot extend it indefinitely.
        if(state.island&&change.view&&change.view.visitId!==visit){
            visit=change.view.visitId;
            if(!loadingSite)last=performance.now();
            loadingSite=true;
        }
        Object.assign(state,change);
        if(parked){parked=started=false;last=performance.now();}
        if(popup)forward(change);else local?.send(change);
    }};
}

if(globalThis.document?.getElementById?.('aquarius-projection')){
    const canvas=document.getElementById('aquarius-projection'),channel=new BroadcastChannel(name);
    let viewer;
    const failed=()=>channel.postMessage('failed');
    channel.onmessage=({data})=>{
        try{
            if(data.start&&!viewer){
                viewer=output(canvas,data.start,stats=>{
                    if(stats.ready)document.body.dataset.size=stats.size.join('x');
                    else if(!stats.parked)document.body.dataset.frames=String(stats.frames);
                    channel.postMessage({stats});
                },failed);
                // The inline owner holds the only spare copy until close.
                // The popup worker already received its own scene data.
                data.start.coastFields=null;
            }else if(data.change&&viewer)viewer.send(data.change);
            else return;
            channel.postMessage('accepted');
        }catch{failed();}
    };
    addEventListener('pagehide',()=>{viewer?.close();channel.close();},{once:true});
    channel.postMessage('open');
}
