// One local terminal for the model. The same view runs in the offline HTML.
// Only the owning host supplies commands. Never interpret text as shell or HTML.
export function createLabStream({commands, ask, scene, reset, stop, intro}) {
    const byId=id=>document.getElementById(id);
    const input=byId('geom-context-prompt'), send=byId('geom-context-resolve');
    const root=byId('scene-composer'), log=byId('qwen-log'), empty=byId('stream-empty');
    const clear=byId('qwen-clear'), label=byId('stream-edit'), history=[];
    let cursor=0,draft='',editing=null;
    const follow=()=>log.scrollHeight-log.scrollTop-log.clientHeight<24;
    function scroll(){log.scrollTop=log.scrollHeight;}
    function fit(){
        const bottom=follow();
        input.style.height='auto';
        input.style.height=input.scrollHeight+'px';
        send.disabled=!editing&&!input.value.trim();
        if(bottom)scroll();
    }
    function fill(value=''){
        input.value=value;
        fit();
        input.setSelectionRange(value.length,value.length);
    }
    function turn(question){
        const row=document.createElement('div'), head=document.createElement('strong');
        const origin=document.createElement('small'), body=document.createElement('div');
        head.textContent=question;
        origin.textContent='LOGIKLABB';
        row.append(head,origin,body);
        log.hidden=false;empty.hidden=true;
        if(log.childElementCount>=64)log.firstElementChild.remove();
        log.append(row);
        scroll();
        function write(text,source,append){
            if(!row.isConnected)return;
            const bottom=follow();
            if(source)origin.textContent=source;
            if(append)body.append(document.createTextNode(text));
            else body.textContent=text;
            if(bottom)scroll();
        }
        return {attach(canvas){
            if(!row.isConnected)return;
            for(const old of log.querySelectorAll('canvas'))old.remove();
            body.append(canvas);scroll();
        },choices(items){
            if(!row.isConnected)return;
            const options=document.createElement('div');options.className='colony-picks';
            for(const [text,command] of items){
                const b=document.createElement('button');b.type='button';b.textContent=text;b.title=command;
                b.onclick=()=>{if(!editing)dispatch(command);};
                options.append(b);
            }
            body.append(options);scroll();
        },reply:(text,source)=>write(String(text??''),source,false),
            delta:text=>write(text,null,true),get text(){return body.textContent;}};
    }
    function closeEdit(){
        const previous=editing.previous;
        editing=null;label.hidden=true;label.textContent='';
        input.maxLength=4104;
        fill(previous);
    }
    function edit(name,value,limit,save){
        if(editing)closeEdit();
        editing={previous:input.value,save,name};
        label.textContent=name+' · Enter sparar · Esc avbryter';
        label.hidden=false;
        input.maxLength=limit>0?limit:Math.max(value.length,131072);
        fill(value);
        input.focus();
        input.select();
    }
    function clearLog(){
        reset();
        root.dispatchEvent(new Event('lab-clear'));
        if(editing)closeEdit();
        history.length=cursor=0;draft='';
        log.replaceChildren();log.hidden=true;empty.hidden=false;
        fill();input.focus();
    }
    function help(){
        return intro+'\n'+Object.entries(commands).map(([name,[hint]])=>'/'+name+'  '+hint).join('\n')+
            '\n/ny  Rensa samtalet\n↑ ↓  Historik · Skift + Enter  Ny rad · Esc  Till vyn';
    }
    function submit(){
        if(editing){
            try{
                const {name,save}=editing;
                const result=save(input.value);
                closeEdit();
                turn(name).reply(result||'Uppdaterat.');
            }catch(error){turn(editing.name).reply(error.message,'FEL');}
            input.focus();
            return;
        }
        const raw=input.value.trimStart(),line=raw.trimEnd();
        if(!line)return;
        if(/^\/(?:ny|clear)$/i.test(line)){clearLog();return;}
        if(line!==history.at(-1))history.push(line);
        if(history.length>64)history.shift();
        cursor=history.length;draft='';
        fill();input.focus();
        dispatch(raw);
    }
    function dispatch(raw){
        const line=raw.trimEnd();
        const item=turn(line);
        const run=async()=>{
            if(/^\/(?:hjälp|help|\?)$/i.test(line)){item.reply(help(),'KOMMANDON');return;}
            if(/^@(qbit|colony|softspace|pbit|brot|liquidlight)(?:\s|$)/i.test(line))
                return commands[line.split(/\s/)[0].slice(1).toLowerCase()][1](line.slice(line.split(/\s/)[0].length).trim(),item);
            if(line.startsWith('@'))return scene(line,item);
            if(!line.startsWith('/'))return ask(line,item);
            const [,key,args]=/^(\S+)\s*([\s\S]*)$/.exec(raw);
            const op=commands[key.slice(1).toLowerCase()];
            if(!Array.isArray(op))throw Error('Okänt kommando. Skriv /hjälp.');
            return op[1](args,item);
        };
        run().catch(error=>item.reply(error?.message||String(error),'FEL'));
    }
    function focus(prefix=''){
        if(!editing&&!input.value)fill(prefix);
        input.focus();
    }
    send.addEventListener('click',submit);
    byId('work-summary').addEventListener('click',()=>{
        commands.sammanfatta[1]('',turn('/sammanfatta'));
    });
    clear.addEventListener('click',clearLog);
    byId('qwen-stop').addEventListener('click',stop);
    byId('stream-help').addEventListener('click',()=>{turn('/hjälp').reply(help(),'KOMMANDON');input.focus();});
    input.addEventListener('input',()=>{cursor=history.length;fit();});
    input.addEventListener('keydown',event=>{
        event.stopPropagation();
        if(event.isComposing||event.keyCode===229)return;
        if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();submit();return;}
        if(event.key==='Escape'){
            event.preventDefault();
            if(editing)closeEdit();else input.blur();
            return;
        }
        if(editing||event.shiftKey||event.ctrlKey||event.altKey||event.metaKey)return;
        if(event.key==='Tab'&&/^\/\S+$/.test(input.value)){
            const options=['hjälp','ny',...Object.keys(commands)].filter(k=>('/'+k).startsWith(input.value.toLowerCase()));
            if(options.length===1){event.preventDefault();fill('/'+options[0]+' ');}
        }
        if(!['ArrowUp','ArrowDown'].includes(event.key)||!history.length||
           input.selectionStart!==input.selectionEnd||input.value.includes('\n')&&
           (event.key==='ArrowUp'?input.selectionStart!==0:input.selectionEnd!==input.value.length))return;
        event.preventDefault();
        if(cursor===history.length)draft=input.value;
        cursor=Math.max(0,Math.min(history.length,cursor+(event.key==='ArrowUp'?-1:1)));
        fill(history[cursor]??draft);
    });
    input.addEventListener('keyup',event=>event.stopPropagation());
    let width=0;
    new ResizeObserver(()=>{if(width!==root.clientWidth){width=root.clientWidth;fit();}}).observe(root);
    fit();
    return {turn,focus,edit,clearLog};
}
