import {createQwenTutor} from './RelationCloudQwenTutor.js';

// A pending chat reply owns Qwen exclusively. Teacher prompts never use the chat history.
export function createQwenPanel(isActive, askLab=()=>null) {
    const get = name => document.getElementById('qwen-' + name);
    const panel = get('panel'), input = get('prompt'), transcript = get('log'), status = get('status');
    const timing = get('time');
    const duration = ms => ms<1 ? '<1 ms' : ms<1000 ? Math.round(ms)+' ms' : (ms/1000).toFixed(1)+' s';
    const send = get('send'), stop = get('stop'), clear = get('clear');
    const openWorker = () => new Worker(new URL('./RelationCloudQwenWorker.js', import.meta.url), {type:'module'});
    const history = [];
    let worker = null, pending = false, timer = null, serial = 0, typingUntil = 0;
    const tutor = createQwenTutor({
        output:document.getElementById('geom-qwen3-status'),
        active:isActive, chatting:()=>pending && !!worker,
        composing:()=>panel.open && performance.now()<typingUntil,
        openWorker() {
            const idle=worker;
            worker=null;
            sync();
            return idle ?? openWorker();
        }
    });

    function sync() {
        send.disabled = pending || !input.value.trim();
        input.readOnly = pending;
        stop.disabled = !worker && !pending;
        stop.textContent = pending ? 'Stoppa' : 'Frigör';
        clear.disabled = pending || !(transcript.childElementCount || input.value);
        transcript.hidden = !transcript.childElementCount;
        transcript.setAttribute('aria-busy', String(pending));
    }

    function release(note) {
        serial++;
        tutor.cancelHandoff();
        clearTimeout(timer);
        worker?.terminate();
        worker = null;
        if (pending && !transcript.lastElementChild?.lastElementChild?.textContent) {
            transcript.lastElementChild?.remove();
        }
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
        input.value = '';
    }

    async function submit() {
        const prompt = input.value.trim();
        if (!prompt || pending || !panel.open || !isActive()) return;
        const sent=performance.now();
        let first=null;
        timing.textContent='—';
        const turn = document.createElement('div');
        const question = document.createElement('strong'), answer = document.createElement('div');
        question.textContent = prompt;
        turn.append(question, answer);
        transcript.append(turn);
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
                    if (!panel.open || !isActive()) return suspend();
                }
                if (result?.answer) {
                    clearTimeout(timer);
                    while (transcript.childElementCount > 4) transcript.firstElementChild.remove();
                    answer.textContent = result.answer;
                    remember(prompt, result.answer);
                    pending = false;
                    status.textContent = 'GG · ' + result.source + ' · ' + result.domain;
                    sync();
                    transcript.scrollTop = transcript.scrollHeight;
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
                    if (!panel.open || !isActive()) return suspend();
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
                    turn.remove();
                    clearTimeout(timer);
                    pending = false;
                    status.textContent = 'Korta frågan till högst 1 536 token.';
                    sync();
                } else if (data.type === 'generating') {
                    while (transcript.childElementCount > 4) transcript.firstElementChild.remove();
                    status.textContent = 'Skriver… · tidigare svar i minnet ' + data.prior;
                    watch();
                } else if (data.type === 'text') {
                    if(first===null&&data.text){
                        first=performance.now()-sent;
                        timing.textContent='Första text '+duration(first);
                    }
                    const follow = transcript.scrollHeight - transcript.clientHeight - transcript.scrollTop < 24;
                    answer.textContent += data.text;
                    if (follow) transcript.scrollTop = transcript.scrollHeight;
                    watch();
                } else if (data.type === 'done') {
                    clearTimeout(timer);
                    pending = false;
                    if (answer.textContent.trim()) {
                        remember(prompt, answer.textContent);
                        status.textContent = data.limited ? 'Qwen3 · 192 token' : 'Qwen3 · klar';
                        timing.textContent=(first===null?'':'Första '+duration(first)+' · ')+duration(performance.now()-sent)+' totalt';
                    } else status.textContent = 'Tomt svar. Försök igen.';
                    sync();
                }
            };
            current.postMessage({prompt, history});
            watch();
        } catch {
            release('Kunde inte starta Qwen3.');
        }
        sync();
        transcript.scrollTop = transcript.scrollHeight;
    }

    send.addEventListener('click', submit);
    stop.addEventListener('click', suspend);
    clear.addEventListener('click', () => {
        history.length = 0;
        transcript.replaceChildren();
        input.value = '';
        timing.textContent='—';
        typingUntil=0;
        status.textContent = 'Redo för frågor';
        sync();
        input.focus();
    });
    input.addEventListener('input', () => {
        typingUntil=input.value.trim().length>4?performance.now()+3500:0;
        sync();
    });
    input.addEventListener('keydown', event => {
        if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
            event.preventDefault();
            submit();
        }
    });
    panel.addEventListener('toggle', () => { if (!panel.open) suspend(); });
    document.addEventListener('visibilitychange', () => { if (document.hidden) suspend(); });
    sync();
    return {suspend() { suspend(); tutor.stop(); }, tutor};
}
