const number=n=>n.toLocaleString('sv-SE');
const bytes=n=>n.toLocaleString('sv-SE',{maximumFractionDigits:3})+' GB';
const hex=n=>'0x'+n.toString(16).padStart(2,'0').toUpperCase();
const sources={bundled:'GG:s filer',folder:'Vald mapp',none:'Enbart modell · ursprungliga adresser'};
export const isRecoveryCommand=text=>/^@(återställ|aterstall|träna|trana)$/i.test(text);

export function recoveryPanel(){
    const panel=document.getElementById('geom-restore');
    if(!panel?.addEventListener)return null;
    const el=name=>document.getElementById('restore-'+name);
    const put=(name,text)=>{el(name).textContent=text;};
    let worker=null,mode='bundled',files=[],total=0,pending='';
    function status(text,error=false){
        put('state',text);
        el('state').dataset.error=String(error);
    }
    function controls(action=''){
        pending=action;
        const blocked=!!action||!files.length;
        for(const id of ['file','offset','read','key','go'])el(id).disabled=blocked;
        el('all').disabled=blocked||mode==='none';
        el('stop').disabled=!action;
        for(const id of Object.keys(sources)){
            el(id).disabled=!!action;
            el(id).setAttribute('aria-pressed',String(id===mode));
        }
    }
    function dispose(){
        if(worker)worker.terminate();
        worker=null;
        files=[];
        el('file').replaceChildren();
        el('input').value='';
        controls();
    }
    function stop(){
        const active=!!pending;
        dispose();
        if(active)status('Avbrutet. Välj källa för att börja om.');
        put('source','Källan frånkopplad.');
    }
    function clearPoint(){
        put('point','');
        el('key').value='';
    }
    function selectFile(){
        const file=files[el('file').selectedIndex];
        el('offset').max=file.size-1;
        el('offset').value='0';
        clearPoint();
    }
    function update(data){
        if(data.op==='error'){
            if(pending==='init')dispose();
            status(data.message,true);
        }else if(data.op==='ready'){
            files=data.files;
            total=data.total;
            el('file').replaceChildren(...files.map(file=>new Option(file.name+' · '+number(file.size)+' B',file.id)));
            selectFile();
            el('progress').max=total;
            put('source',sources[mode]+' · '+files.length+' filer · '+bytes(total/1e9)+
                (data.resized?' · '+data.resized+' ändrade längder':''));
            status(mode==='none'?'Välj en byte för att se modellens förutsägelse. Exakt återställning kräver restdata från källan.':
                'Redo för kontroll mot källan i block om högst 4 MiB.');
        }else if(data.op==='preview'){
            el('file').selectedIndex=data.id;
            selectFile();
            el('offset').value=String(data.offset);
            el('key').value=data.key;
            put('point','Modell '+hex(data.predicted)+(data.restored?
                ' · Återställt '+hex(data.restored[data.offset-data.start])+' · '+data.restored.length+' byte kontrollerade':' · Ingen källjämförelse'));
            status('XYZ-adressen återläst · byte '+number(data.offset));
        }else{
            const done=data.op==='done';
            el('progress').value=data.checked;
            status(done?'Klar · '+(data.ms/1000).toLocaleString('sv-SE',{maximumFractionDigits:2})+' s':'Läser '+data.name);
            put('count','Med restdata · '+data.good+' / '+files.length+' hela filer\n'+number(data.checked)+' / '+number(total)+' byte kontrollerade');
            put('model','Enbart modellen · '+data.matched+' / '+data.verified+' hela filer\n'+number(data.correct)+' rätt byte ('+
                (data.correct/data.checked).toLocaleString('sv-SE',{style:'percent',maximumFractionDigits:3})+')');
            if(!done)return;
        }
        controls();
    }
    function connect(next,selected){
        dispose();
        mode=next;
        clearPoint();
        el('progress').value=0;
        put('model','');put('count','');put('source',sources[mode]);
        status('Läser filregistret…');
        controls('init');
        try{
            const task=new Worker(new URL('./RelationCloudRecoveryWorker.js',import.meta.url),{type:'module'});
            worker=task;
            task.onmessage=event=>{if(task===worker)update(event.data);};
            task.onerror=()=>{
                if(task===worker){dispose();status('Kunde inte köra återställningen. Välj källa igen.',true);}
            };
            task.postMessage({op:'init',mode,selected});
        }catch{dispose();status('Kunde inte öppna källan.',true);}
    }
    function preview(byKey){
        const id=el('file').selectedIndex,offset=el('offset').valueAsNumber,key=el('key').value.trim();
        if(byKey?!/^[0-9]{1,978}$/.test(key):!el('offset').checkValidity()||!Number.isSafeInteger(offset)){
            status(byKey?'Ange adressen med enbart siffror.':'Välj en byte inom filen.',true);
            return;
        }
        controls('preview');
        put('point','');
        worker.postMessage(byKey?{op:'preview',key}:{op:'preview',id,offset});
    }
    el('all').onclick=()=>{
        controls('scan');
        put('count','');put('model','');el('progress').value=0;
        status('Återställer och jämför…');
        worker.postMessage({op:'scan'});
    };
    el('stop').onclick=stop;
    el('read').onclick=()=>preview(false);
    el('go').onclick=()=>preview(true);
    el('file').onchange=selectFile;
    el('offset').oninput=clearPoint;
    el('bundled').onclick=()=>connect('bundled');
    el('none').onclick=()=>connect('none');
    el('folder').onclick=()=>el('input').click();
    el('input').onchange=()=>{
        const selected=Array.from(el('input').files);
        if(selected.length)connect('folder',selected);
    };
    panel.addEventListener('toggle',()=>{
        if(panel.open){if(!worker)connect('bundled');}
        else stop();
    });
    window.addEventListener('pagehide',stop);
    return {
        show(){
            document.getElementById('section-work')?.click();
            panel.open=true;
            if(!worker)connect('bundled');
            panel.scrollIntoView({block:'nearest'});
            panel.querySelector('summary').focus({preventScroll:true});
        },
        close(){if(panel.open)panel.open=false;if(worker)stop();}
    };
}
