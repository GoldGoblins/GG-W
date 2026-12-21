// Qwen sees only the operands of one TRAIN exercise. The target, quiz, GG
// checkpoint, validation panels and personal chat stay outside its prompt.
const names = {language:'Språk', arithmetic:'Räkning', logic:'Logik',
    geometry:'Geometri', science:'Vetenskap', state:'Tillstånd'};
const fmt = n => n.toLocaleString('sv-SE');

export function tutorQuestion(input) {
    if (!input.startsWith('@x:') || !input.endsWith('=')) return null;
    const s = input.slice(3,-1);
    let m;
    if (/^\d+[+*/-]\d+$/.test(s)) return 'Calculate ' + s + '.';
    if ((m = /^(\d+) (innan|efter) (\d+)$/.exec(s)))
        return 'Är ' + m[1] + (m[2] === 'innan' ? ' mindre än ' : ' större än ') + m[3] + '? Svara j eller n.';
    if ((m = /^t(\d+)([&|^])(\d+)$/.exec(s)))
        return 'Decimal result of bitwise ' + ({'&':'AND','|':'OR','^':'XOR'})[m[2]] + ' on ' + m[1] + ' and ' + m[3] + '.';
    if ((m = /^w(-?\d+),(-?\d+)$/.exec(s)))
        return 'Wind components e=' + m[1] + ', n=' + m[2] + '. Which has greater absolute value? Reply e or n.';
    if ((m = /^h(\d+),(\d+),(\d+)$/.exec(s)))
        return 'Water phase at ' + m[1] + ' K, ' + m[2] + ' kPa, salinity ' + m[3] + ' g/kg? Reply i for ice, l for liquid, v for vapor.';
    if ((m = /^n(\d+),(\d+)$/.exec(s)))
        return 'Number of neutrons for atomic number ' + m[1] + ' and mass number ' + m[2] + '?';
    if ((m = /^[jJ]\d+,\d+,(\d+),(\d+)$/.exec(s)))
        return 'Ionization threshold ' + m[1] + '. Photon energy ' + m[2] + ' in the same units. Reply 1 if sufficient, else 0.';
    if ((m = /^(?:b|r)\d+,-?\d+,(-?\d+),(-?\d+)$/.exec(s)))
        return 'Value changes from ' + m[1] + ' to ' + m[2] + '. Reply 1 for increase, -1 for decrease, 0 if unchanged.';
    if ((m = /^k[a-z0-9]+,(-?\d+),(-?\d+)$/.exec(s)))
        return 'Is ' + m[1] + ' greater than ' + m[2] + '? Reply 1 for yes, 0 for no.';
    if ((m = /^(?:a|dc)\d+:(\d+)\/(\d+)%$/.exec(s)))
        return m[1] + ' out of ' + m[2] + ' as a percentage rounded to an integer, no percent sign.';
    if ((m = /^s(\d+)$/.exec(s)))
        return 'Satellite orbits per day: ' + Number(m[1])/100 + '. Orbital period in minutes, nearest integer?';
    if ((m = /^dz\d+:100nm@z([0-9.e+-]+)$/.exec(s)))
        return 'Round 100 * (1 + ' + m[1] + ') nanometers to the nearest integer.';
    if ((m = /^(?:dp|g)\d+:([0-9.e+-]+)mas>(10|100)?pc$/.exec(s)))
        return 'Round 1000 / ' + m[1] + ' / ' + (m[2] || 1) + ' to the nearest integer.';
    if ((m = /^p\d+\.\d+:([0-9.e+-]+)AU\/c>(s|min|h|d)$/.exec(s)))
        return 'Light time across ' + m[1] + ' AU in ' + m[2] + ', nearest integer. One AU takes 499.004784 seconds.';
    return null;
}

export function createQwenTutor({output, active, openWorker, chatting=()=>false, composing=()=>false}) {
    const stats = Object.fromEntries(Object.keys(names).map(key=>[key,{asked:0,correct:0,trained:0,saved:0}]));
    let handoff = null;
    let worker = null, timer = null, failed = false, batch = null, next = 0, number = null;
    // Only the most recent checked answer from each domain can be pending.
    // Rotate it across regular TRAIN batches until saved or superseded.
    const practice = [];
    let request = null, blocked = false, rotation = 0, sampled = false, retryAt = 0;
    const asking = () => names[request.group] + (sampled ? ' · källrotation' : ' · fråga ' + fmt(number+1n));
    function report(message) {
        const totals = key => Object.values(stats).reduce((sum,s)=>sum+s[key],0);
        const summary = message + '\n' + fmt(totals('correct')) + '/' + fmt(totals('asked')) +
            ' rätt · träningspass ' + fmt(totals('trained')) + ' · sparade pass ' + fmt(totals('saved'));
        if (output.textContent !== summary) output.textContent = summary;
        output.title = Object.entries(stats).map(([key,s])=>names[key]+' · '+s.correct+'/'+s.asked+
            ' rätt · träningspass '+s.trained+' · sparade pass '+s.saved).join('\n');
    }
    function cancelHandoff() {
        handoff?.(null);
        handoff=null;
    }
    function stop(note) {
        cancelHandoff();
        clearTimeout(timer);
        worker?.terminate();
        worker = request = null;
        practice.length = 0;
        blocked = false;
        report(note || (failed ? 'Kontrollera Qwen3-filerna och starta om träningen.' : 'Qwen3 väntar på språkpass'));
    }
    function yieldToChat() {
        // Wait for the one bounded lesson already in flight. A second copy
        // of the model may not fit while a terminated worker is being freed.
        if(request)return new Promise(resolve=>{handoff=resolve;});
        const idle=worker;
        worker=null;
        if(idle)report('Qwen3 svarar i chatten');
        return idle;
    }
    function fail() {
        // A transient allocation failure must not stop ordinary GG training.
        // Retry once at a later training boundary, never on a background timer.
        if (!retryAt && enabled()) {
            retryAt = performance.now() + 5000;
            stop('Qwen3 · nytt försök efter fem sekunder');
        } else {
            failed = true;
            stop('Qwen3 kunde inte svara. Kontrollera filerna och starta om träningen.');
        }
    }
    function enabled() { return !failed && !chatting() && active(); }
    function ask(row, prompt) {
        try {
            worker ??= openWorker();
            const current = worker;
            request = row;
            current.onerror = event => {
                event.preventDefault();
                if (worker === current) fail();
            };
            current.onmessage = ({data}) => {
                if (worker !== current || request !== row) return;
                clearTimeout(timer);
                if (data.type !== 'lesson' || typeof data.answer !== 'string') return fail();
                if (!enabled()) return stop();
                request = null;
                retryAt = 0;
                next++;
                const stat = stats[row.group];
                stat.asked++;
                const answer = data.answer.trim().toLowerCase().replace(/^([-+]?\d+|[a-z])\.$/,'$1');
                const correct = answer === row.target;
                if (correct) {
                    stat.correct++;
                    const old = practice.findIndex(item=>item.group === row.group);
                    if (old >= 0) practice.splice(old,1);
                    practice.unshift({...row, target:answer});
                }
                report(names[row.group] + (correct ? ' · kontrollerat svar' : ' · fel svar bortvalt'));
                if(handoff){
                    const give=handoff;
                    handoff=null;
                    give(yieldToChat());
                }
            };
            timer = setTimeout(fail, 150000);
            current.postMessage({type:'lesson', prompt});
            report(asking());
        } catch { fail(); }
    }

    // The ordinary GG pass never waits for Qwen inference.
    function prepare(studio, language) {
        if (!enabled() || performance.now() < retryAt) return false;
        if (!studio.fits()) {
            if (!blocked) {
                stop('Qwen3 vilar · övningarna överskrider 32 MiB');
                blocked = true;
            }
            return false;
        }
        blocked = false;
        // Keep teaching from checked rows while someone types, but avoid
        // starting a new model generation just before they press Enter.
        if (request || composing()) return practice.length > 0;
        if (!batch || next === batch.length) {
            // Snapshot only the six short rows. If the sky survey finishes
            // loading, use the larger book next time without reloading Qwen.
            const rounds = studio.trainingRounds();
            // Alternate numbered combinations with a tour of every source.
            // This gives small decks (such as wind) a turn alongside bit logic.
            sampled = !!batch && !sampled;
            if (sampled) batch = rounds.sample(rotation++,false);
            else {
                // A stride coprime to 10^19 reaches every address at the lab cap.
                number = (number === null ? BigInt(language.steps) :
                    number + (rounds.count === 10n**19n ? 6180339887498948481n : 1n)) % rounds.count;
                batch = rounds.round(number);
            }
            next = 0;
        }
        const row = batch[next], prompt = tutorQuestion(row.input);
        if (!prompt || row.input.length + row.target.length + 1 > language.context) {
            next++;
        } else ask(row, prompt);
        return practice.length > 0;
    }

    function include(data) {
        if (!enabled() || !practice.length || data.train.length >= 32) return null;
        const row = practice[0];
        const panels = [data.train,data.validation,data.anchorValidation,data.discoveryValidation,data.discoveryRetentionValidation];
        if (panels.some(panel=>panel?.some(entry=>entry.input===row.input))) {
            practice.shift();
            return null;
        }
        data.train.push({...row});
        let done = false;
        return saved => {
            if (done) return;
            done = true;
            const index = practice.indexOf(row);
            if (index >= 0) {
                practice.splice(index, 1);
                if (!saved) practice.push(row);
            }
            stats[row.group].trained++;
            if (saved) stats[row.group].saved++;
            if (enabled()) report(request ? asking() :
                names[row.group] + (saved ? ' · passet sparat' : ' · tidigare modell kvar'));
            else stop();
        };
    }

    function resume() {
        if(failed){ failed=false; retryAt=0; report('Qwen3 väntar på språkpass'); }
    }
    return {prepare, include, stop, yieldToChat, cancelHandoff, resume};
}
