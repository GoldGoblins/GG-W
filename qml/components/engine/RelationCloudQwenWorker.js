// Dedicated to the embedded Logiklabb panel. Only fixed local assets and plain text cross this boundary.
const base = new URL('../../../.runtime/logiklabb-language/', import.meta.url);
const weights = 'Qwen3-1.7B-Q4_K_M.gguf';
const system = "Svara på svenska om inget annat språk efterfrågas. Följ användarens instruktioner om längd och format. Svara direkt och koncist.";
let model;
let busy = false;

function readBlob(name) {
    return new Promise((resolve, reject) => {
        const request = new XMLHttpRequest();
        request.open('GET', new URL(name, base));
        request.responseType = 'blob';
        request.timeout = 120000;
        request.onload = () => {
            if ((request.status === 0 || request.status === 200) && request.response?.size) resolve(request.response);
            else reject(new Error('Missing asset'));
        };
        request.onerror = request.ontimeout = () => reject(new Error('Asset unavailable'));
        request.send();
    });
}

async function load() {
    const {Wllama} = await import(new URL('index.js', base).href);
    const wasm = await readBlob('wllama.wasm');
    const blob = await readBlob(weights);
    if (blob.size !== 1282439264) throw new Error('Invalid model size');
    // Chromium cannot fetch file: URLs for WebAssembly streaming compilation.
    const url = URL.createObjectURL(new Blob([wasm], {type:'application/wasm'}));
    try {
        const engine = new Wllama({default:url}, {
            suppressNativeLog:true, logger:{debug(){}, log(){}, info(){}, warn(){}, error(){}}
        });
        await engine.loadModel([blob], {n_ctx:2048, n_batch:128, n_threads:1, n_gpu_layers:0});
        return engine;
    } finally {
        URL.revokeObjectURL(url);
    }
}

// Reserve space for the system message, template and response. Discard only whole older turns.
async function conversation(prompt, history) {
    let remaining = 1536 - (await model.tokenize(prompt)).length;
    if (remaining < 0) return null;
    const messages = [{role:'user', content:prompt}];
    for (const turn of history.slice(-3).reverse()) {
        const size = (await model.tokenize(turn.question)).length + (await model.tokenize(turn.answer)).length;
        if (size > remaining) break;
        remaining -= size;
        messages.unshift({role:'user', content:turn.question}, {role:'assistant', content:turn.answer});
    }
    return [{role:'system', content:system}, ...messages];
}

self.onmessage = async ({data}) => {
    if (busy) return;
    busy = true;
    try {
        model ??= await load();
        if (data.type === 'lesson') {
            // No chat transcript, tool calls or answer key. Return only the final text.
            const reply = await model.createChatCompletion({
                messages:[
                    {role:'system', content:'Reply with the single requested letter or integer only. No explanation, units, or punctuation.'},
                    {role:'user', content:data.prompt}
                ],
                chat_template_kwargs:{enable_thinking:false}, temperature:0, max_tokens:16
            });
            postMessage({type:'lesson', answer:reply.choices[0].message.content});
            return;
        }
        const messages = await conversation(data.prompt, data.history);
        if (!messages) {
            postMessage({type:'tooLong'});
            return;
        }
        postMessage({type:'generating', prior:(messages.length - 2) / 2});
        let limited = false;
        await model.createChatCompletion({
            messages, chat_template_kwargs:{enable_thinking:false}, temperature:0,
            max_tokens:192, stream:true,
            onData(chunk) {
                const choice = chunk.choices?.[0];
                if (choice?.finish_reason === 'length') limited = true;
                const text = choice?.delta?.content;
                if (text) postMessage({type:'text', text});
            }
        });
        postMessage({type:'done', limited});
    } catch {
        postMessage({type:'error', stage:model ? 'generation' : 'load'});
    } finally {
        busy = false;
    }
};
