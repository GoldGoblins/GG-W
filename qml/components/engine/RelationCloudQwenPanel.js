import {createQwenTutor} from './RelationCloudQwenTutor.js';

export {connectLab} from './RelationCloudConsole.js';

// Only model questions and their completed replies belong to the teacher context.
export function createQwenPanel(isActive,askLab=()=>null,teaching=isActive) {
    const get = name => document.getElementById('qwen-' + name);
    const input=document.getElementById('geom-context-prompt'),status=get('status');
    const timing = get('time');
    const duration = ms => ms<1 ? '<1 ms' : ms<1000 ? Math.round(ms)+' ms' : (ms/1000).toFixed(1)+' s';
    const stop=get('stop');
    let currentTurn=null,partial=false;
    const openWorker = () => new Worker(new URL('./RelationCloudQwenWorker.js', import.meta.url), {type:'module'});
    const history = [];
    let worker = null, pending = false, timer = null, serial = 0, typingUntil = 0;
    const tutor = createQwenTutor({
        output:document.getElementById('geom-qwen3-status'),
        active:teaching, chatting:()=>pending && !!worker,
        composing:()=>performance.now()<typingUntil,
        openWorker() {
            const idle=worker;
            worker=null;
            sync();
            return idle ?? openWorker();
        }
    });

    function sync() {
        stop.disabled=!worker&&!pending;
        stop.hidden=stop.disabled;
        stop.textContent=pending?'Stoppa':'Frigör';
        if(pending&&!partial)currentTurn.reply(status.textContent,'GG');
    }

    function release(note) {
        serial++;
        tutor.cancelHandoff();
        clearTimeout(timer);
        worker?.terminate();
        worker = null;
        if(pending)currentTurn.reply((partial?currentTurn.text+'\n':'')+note,'GG');
        currentTurn=null;
        pending = false;
        status.textContent = note;
        sync();
    }

    function suspend() {
        if (worker || pending) release(pending ? 'Avbruten · minnet frigjort' : 'Minnet frigjort');
    }

    function watch() {
        clearTimeout(timer);
        timer = setTimeout(() => release('Ingen respons på två minuter. Försök igen.'), 120000);
    }

    function remember(question, answer) {
        history.push({question, answer});
        if (history.length > 3) history.shift();
    }

    async function submit(prompt,turn) {
        if(pending)throw Error('GG svarar redan. Välj Stoppa eller vänta på svaret.');
        if(!isActive())throw Error('Aktivera Logiklabb för att fråga GG.');
        if(!prompt||prompt.length>2048)throw Error('Skriv en fråga på högst 2 048 tecken.');
        currentTurn=turn;
        partial=false;
        const sent=performance.now();
        let first=null;
        timing.textContent='—';
        pending = true;
        const turnId = ++serial;
        try {
            typingUntil=0;
            const local = askLab(prompt);
            if (local) {
                let result = local;
                if (typeof local.then === 'function') {
                    status.textContent = 'GG läser i Logiklabb…';
                    sync();
                    watch();
                    result = await local.catch(()=>null);
                    if (turnId !== serial) return;
                    if (!isActive()) return suspend();
                }
                if (result?.answer) {
                    clearTimeout(timer);
                    turn.reply(result.answer,'GG · '+result.source);
                    currentTurn=null;
                    remember(prompt, result.answer);
                    pending = false;
                    status.textContent = 'GG · ' + result.source + ' · ' + result.domain;
                    sync();
                    timing.textContent = duration(performance.now()-sent);
                    return;
                }
            }
            if (!worker) {
                const offered=tutor.yieldToChat();
                if (offered instanceof Promise) {
                    status.textContent = 'Qwen3 avslutar pågående övning…';
                    sync();
                    watch();
                    const idle=await offered;
                    if (turnId !== serial) { idle?.terminate(); return; }
                    worker=idle;
                    if (!isActive()) return suspend();
                } else worker=offered;
            }
            status.textContent = worker ? 'Läser frågan…' : 'Laddar Qwen3 · 1,28 GB…';
            worker ??= openWorker();
            const current = worker;
            current.onerror = event => {
                event.preventDefault();
                if (worker === current) release('Qwen3 kunde inte starta. Kontrollera modellfilerna.');
            };
            current.onmessage = ({data}) => {
                if (worker !== current || !pending) return;
                if (data.type === 'error') {
                    release(data.stage === 'load' ? 'Kontrollera Qwen3-filerna och ledigt RAM.' : 'Kunde inte skapa svaret. Försök igen.');
                } else if (data.type === 'tooLong') {
                    turn.reply('Korta frågan till högst 1 536 token.','GG');
                    currentTurn=null;
                    clearTimeout(timer);
                    pending = false;
                    status.textContent = 'Korta frågan till högst 1 536 token.';
                    sync();
                } else if (data.type === 'generating') {
                    turn.reply("Skriver…","GG · Qwen3");
                    status.textContent = 'Skriver… · tidigare svar i minnet ' + data.prior;
                    watch();
                } else if (data.type === 'text') {
                    if(first===null&&data.text){
                        first=performance.now()-sent;
                        timing.textContent='Första text '+duration(first);
                    }
                    if(data.text){
                        if(!partial)turn.reply('','GG · Qwen3');
                        partial=true;
                        turn.delta(data.text);
                    }
                    watch();
                } else if (data.type === 'done') {
                    clearTimeout(timer);
                    pending = false;
                    currentTurn=null;
                    if (partial&&turn.text.trim()) {
                        remember(prompt, turn.text);
                        status.textContent = data.limited ? 'Qwen3 · 192 token' : 'Qwen3 · klar';
                        timing.textContent=(first===null?'':'Första '+duration(first)+' · ')+duration(performance.now()-sent)+' totalt';
                    } else turn.reply(status.textContent='Tomt svar. Försök igen.','GG');
                    sync();
                }
            };
            current.postMessage({prompt, history});
            watch();
        } catch {
            release('Kunde inte starta Qwen3.');
        }
        sync();
    }
    function reset(){
        if(pending)suspend();
        history.length=0;
        timing.textContent='—';
        typingUntil=0;
        status.textContent='Redo för frågor';
        sync();
    }
    input.addEventListener('input',()=>{
        typingUntil=input.value.trim().length>4?performance.now()+3500:0;
    });
    document.addEventListener('visibilitychange',()=>{if(document.hidden)suspend();});
    sync();
    return {submit,reset,stop:suspend,suspend(){suspend();tutor.stop();},tutor};
}
