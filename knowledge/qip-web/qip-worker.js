/* GG QIP browser ABI. Standalone: load this script, then QipBrowser.start(plan).
 * No provider, fetch, filesystem, clock import or WASI is supplied to Wasm.
 * A fresh bounded Worker owns each step. The parent owns timeout/cancellation.
 * Explicit module memory/table maxima are required; memory is per instance.
 */
(function installQipBrowser(global) {
  "use strict";
  const INPUT = 65536, OUTPUT = 1048576, MODULE = 1048576, PAGES = 2048, TABLE = 4096;
  const PIPELINE = "gg.qip.pipeline.v1", SINGLE = "gg.qip.wasm-lab.v1";
  const fail = code => { throw new Error(code); };
  const integer = (value, max) => Number.isSafeInteger(value) && value >= 0 && value <= max;
  function decode(value, max) {
    if (typeof value !== "string" || value.length > 4 * Math.ceil(max / 3)
        || value.length % 4 || !/^[A-Za-z0-9+/]*={0,2}$/.test(value))
      fail("QIP_BASE64_INVALID");
    const text = atob(value);
    if (text.length > max || btoa(text) !== value) fail("QIP_BYTES_LIMIT");
    return Uint8Array.from(text, c => c.charCodeAt(0));
  }
  function encode(bytes) {
    let result = "";
    for (let i = 0; i < bytes.length; i += 8192)
      result += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192));
    return btoa(result);
  }
  function parameters(value, maximumSeconds) {
    if (!value || typeof value !== "object" || Array.isArray(value)
        || Object.keys(value).some(k => k !== "timeout_seconds" && k !== "max_output_bytes"))
      fail("QIP_PARAMETERS_INVALID");
    if (typeof value.timeout_seconds !== "number" || !Number.isFinite(value.timeout_seconds)
        || value.timeout_seconds <= 0 || value.timeout_seconds > maximumSeconds)
      fail("QIP_TIMEOUT_INVALID");
    if (!integer(value.max_output_bytes, OUTPUT)) fail("QIP_OUTPUT_LIMIT_INVALID");
  }
  function moduleLimits(bytes) {
    if (bytes.length < 8 || bytes[0] !== 0 || bytes[1] !== 97 || bytes[2] !== 115
        || bytes[3] !== 109 || bytes[4] !== 1 || bytes[5] || bytes[6] || bytes[7])
      fail("QIP_BAD_WASM_HEADER");
    let offset = 8, memoryCount = 0, tableCount = 0;
    function u32(end) {
      let n = 0, shift = 0;
      for (let count = 0; count < 5; count++) {
        if (offset >= end) fail("QIP_BAD_LEB");
        const byte = bytes[offset++];
        n += (byte & 127) * Math.pow(2, shift);
        if (!(byte & 128)) {
          if (n > 4294967295) fail("QIP_BAD_LEB");
          return n;
        }
        shift += 7;
      }
      fail("QIP_BAD_LEB");
    }
    while (offset < bytes.length) {
      const id = bytes[offset++], size = u32(bytes.length), end = offset + size;
      if (end > bytes.length) fail("QIP_TRUNCATED_SECTION");
      if (id === 2) { if (u32(end)) fail("QIP_HOST_IMPORTS"); }
      if (id === 4 || id === 5) {
        const count = u32(end), table = id === 4;
        if (table) tableCount += count; else memoryCount += count;
        if (memoryCount > 1 || tableCount > 1) fail("QIP_MEMORY_OR_TABLE_COUNT");
        for (let i = 0; i < count; i++) {
          if (table) {
            if (offset >= end || (bytes[offset] !== 112 && bytes[offset] !== 111)) fail("QIP_TABLE_TYPE");
            offset++;
          }
          const flags = u32(end), min = u32(end);
          if (flags !== 1) fail("QIP_BROWSER_DECLARED_MAX_REQUIRED");
          const max = u32(end), cap = table ? TABLE : PAGES;
          if (min > max || max > cap) fail(table ? "QIP_TABLE_LIMIT" : "QIP_MEMORY_LIMIT");
        }
        if (offset !== end) fail("QIP_BAD_WASM_LIMITS");
      }
      offset = end;
    }
  }
  function globalValue(exports, name, fallback = null) {
    const value = exports[name];
    if (value && typeof value === "object" && "value" in value) {
      return Number(value.value);
    }
    return fallback;
  }
  function runOnce(module, input, maxOutput) {
    return WebAssembly.instantiate(module, Object.create(null)).then((instance) => {
      const exp = instance.exports;
      if (typeof exp.render !== "function") throw new Error("QIP_RENDER_EXPORT_MISSING");
      if (!exp.memory || !(exp.memory instanceof WebAssembly.Memory)) {
        throw new Error("QIP_MEMORY_EXPORT_MISSING");
      }
      const ptr = globalValue(exp, "input_ptr", 0);
      const cap = globalValue(exp, "input_utf8_cap", exp.memory.buffer.byteLength - ptr);
      if (!Number.isSafeInteger(ptr) || ptr < 0 || ptr > exp.memory.buffer.byteLength) {
        throw new Error("QIP_INPUT_POINTER_INVALID");
      }
      if (!Number.isSafeInteger(cap) || cap < 0) throw new Error("QIP_INPUT_CAP_INVALID");
      if (input.length > cap) throw new Error("QIP_INPUT_TOO_LARGE");
      if (ptr + input.length > exp.memory.buffer.byteLength) throw new Error("QIP_INPUT_TOO_LARGE");
      new Uint8Array(exp.memory.buffer, ptr, input.length).set(input);
      const result = exp.render(input.length);
      let outputPtr = globalValue(exp, "output_ptr", null);
      let outputLen = globalValue(exp, "output_len", null);
      if (typeof result === "bigint") {
        outputPtr = Number((result >> 32n) & 0xffffffffn);
        outputLen = Number(result & 0xffffffffn);
      } else if (outputLen === null && Number.isSafeInteger(result) && result >= 0) {
        outputLen = Number(result);
      }
      if (!Number.isSafeInteger(outputPtr) || !Number.isSafeInteger(outputLen) || outputPtr < 0 || outputLen < 0) {
        throw new Error("QIP_OUTPUT_ABI_MISSING");
      }
      if (outputLen > maxOutput || outputPtr + outputLen > exp.memory.buffer.byteLength) {
        throw new Error("QIP_OUTPUT_LIMIT");
      }
      return new Uint8Array(exp.memory.buffer, outputPtr, outputLen).slice();
    });
  }
  async function execute(message) {
    parameters(message.parameters, 4);
    const input = decode(message.input_base64, INPUT), bytes = decode(message.module_base64, MODULE);
    moduleLimits(bytes);
    if (!/^[0-9a-f]{64}$/.test(message.component_revision || "")) fail("QIP_REVISION_INVALID");
    if (!global.crypto || !global.crypto.subtle) fail("QIP_BROWSER_SECURE_CONTEXT_REQUIRED");
    const digest = new Uint8Array(await global.crypto.subtle.digest("SHA-256", bytes));
    const revision = Array.from(digest, n => n.toString(16).padStart(2, "0")).join("");
    if (revision !== message.component_revision) fail("QIP_REVISION_MISMATCH");
    const module = await WebAssembly.compile(bytes);
    if (WebAssembly.Module.imports(module).length) fail("QIP_HOST_IMPORTS");
    const first = await runOnce(module, input, message.parameters.max_output_bytes);
    const second = await runOnce(module, input, message.parameters.max_output_bytes);
    return {output_base64: encode(first), output_bytes: first.length,
            deterministic: first.length === second.length && first.every((v, i) => v === second[i])};
  }
  if (typeof document === "undefined") {
    global.onmessage = event => {
      execute(event.data).then(result => global.postMessage({state: "DONE", ...result}),
        error => global.postMessage({state: "ERROR", reason: String(error.message || error).slice(0, 256)}));
    };
    return;
  }

  const workerSource = "(" + installQipBrowser.toString() + ")(self);";
  let current = null, worker = null, workerUrl = null, timer = null, generation = 0;
  let state = {schema: SINGLE, engine: "browser", state: "IDLE", reason: "", steps: []};
  function retire() {
    if (timer !== null) clearTimeout(timer);
    if (worker) worker.terminate();
    if (workerUrl) URL.revokeObjectURL(workerUrl);
    timer = null; worker = null; workerUrl = null;
  }
  function finish(status, reason) {
    retire();
    state.state = status; state.reason = reason || "";
    state.duration_ms = Math.round((performance.now() - current.started) * 100) / 100;
    current = null;
  }
  function record(index, result) {
    const step = current.plan.steps[index];
    return {schema: SINGLE, engine: "browser", step: index + 1,
      inspection: step.inspection, component_revision: step.component_revision,
      input_bytes: decode(current.input, INPUT).length,
      input_mime: step.input_mime, output_mime: step.output_mime, mime_declaration_only: true,
      budget: {max_module_bytes: MODULE, max_input_bytes: INPUT,
        max_output_bytes: step.parameters.max_output_bytes,
        timeout_seconds: Math.min(step.parameters.timeout_seconds, Math.max(0, (current.deadline-performance.now())/1000)),
        max_memory_bytes: PAGES * 65536, max_table_entries: TABLE},
      duration_ms: Math.round((performance.now() - current.stepStarted) * 100) / 100,
      state: result.state, reason: result.reason || "", ...result};
  }
  function step(index) {
    if (performance.now() >= current.deadline) return finish("TIMEOUT", "QIP_RUNTIME_TIMEOUT");
    const entry = current.plan.steps[index], run = generation;
    current.stepStarted = performance.now();
    const stepDeadline = Math.min(current.deadline, current.stepStarted + entry.parameters.timeout_seconds * 1000);
    workerUrl = URL.createObjectURL(new Blob([workerSource], {type: "text/javascript"}));
    worker = new Worker(workerUrl);
    function timedOut() {
      if (!current || generation !== run) return;
      state.steps.push(record(index, {state: "TIMEOUT", reason: "QIP_RUNTIME_TIMEOUT"}));
      state.failed_step = index + 1;
      finish("TIMEOUT", "QIP_RUNTIME_TIMEOUT");
    }
    timer = setTimeout(timedOut, Math.max(1, stepDeadline - performance.now()));
    function failed(reason) {
      if (!current || generation !== run) return;
      state.steps.push(record(index, {state: "ERROR", reason}));
      state.failed_step = index + 1;
      finish("ERROR", reason);
    }
    worker.onerror = event => { event.preventDefault(); failed("QIP_BROWSER_WORKER_ERROR"); };
    worker.onmessageerror = () => failed("QIP_RUNTIME_OUTPUT_INVALID");
    worker.onmessage = event => {
      if (!current || generation !== run) return;
      if (performance.now() >= stepDeadline) return timedOut();
      const result = event.data;
      if (!result || (result.state !== "DONE" && result.state !== "ERROR")) return failed("QIP_RUNTIME_OUTPUT_INVALID");
      if (result.state === "DONE") {
        try {
          const output = decode(result.output_base64, entry.parameters.max_output_bytes);
          if (output.length !== result.output_bytes || typeof result.deterministic !== "boolean")
            return failed("QIP_OUTPUT_INVALID");
        } catch (_) { return failed("QIP_OUTPUT_INVALID"); }
      }
      state.steps.push(record(index, result));
      retire();
      if (result.state !== "DONE") {
        state.failed_step = index + 1;
        return finish("ERROR", result.reason);
      }
      current.input = result.output_base64;
      if (index + 1 < current.plan.steps.length) return step(index + 1);
      state.output_base64 = result.output_base64; state.output_bytes = result.output_bytes;
      state.output_mime = entry.output_mime;
      state.deterministic = state.steps.every(r => r.deterministic);
      if (current.plan.text_output) state.output_text = new TextDecoder("utf-8", {ignoreBOM: true}).decode(decode(result.output_base64, OUTPUT));
      finish("DONE", "");
    };
    worker.postMessage({module_base64: entry.module_base64, component_revision: entry.component_revision,
      input_base64: current.input, parameters: entry.parameters});
  }
  function validate(plan) {
    if (!plan || plan.schema !== "gg.qip.browser-plan.v1" || plan.state !== "READY"
        || (plan.result_schema !== PIPELINE && plan.result_schema !== SINGLE)) fail("QIP_SPEC_INVALID");
    parameters(plan.budget, plan.result_schema === PIPELINE ? 32 : 4);
    if (!Array.isArray(plan.steps) || plan.steps.length > 8
        || plan.steps.length < (plan.result_schema === PIPELINE ? 2 : 1)
        || (plan.result_schema === SINGLE && plan.steps.length !== 1)) fail("QIP_STEP_COUNT");
    decode(plan.input_base64, INPUT);
    let mime = plan.steps[0].input_mime;
    for (let i = 0; i < plan.steps.length; i++) {
      const entry = plan.steps[i];
      if (!entry || typeof entry !== "object") fail("QIP_STEP_INVALID");
      parameters(entry.parameters, 4);
      decode(entry.module_base64, MODULE);
      if (i + 1 < plan.steps.length && entry.parameters.max_output_bytes > INPUT) fail("QIP_INTERMEDIATE_LIMIT");
      if (i + 1 === plan.steps.length && entry.parameters.max_output_bytes > plan.budget.max_output_bytes)
        fail("QIP_OUTPUT_LIMIT_INVALID");
      if (entry.input_mime !== mime) fail("QIP_MIME_MISMATCH");
      mime = entry.output_mime;
      if (!/^[0-9a-f]{64}$/.test(entry.component_revision || "")) fail("QIP_REVISION_INVALID");
    }
  }
  global.QipBrowser = Object.freeze({
    start(plan) {
      if (current) return {schema: state.schema, engine: "browser", state: "ERROR", reason: "QIP_ALREADY_RUNNING"};
      try {
        validate(plan);
        plan = JSON.parse(JSON.stringify(plan));
        generation++;
        const started = performance.now();
        current = {plan, started, deadline: started + plan.budget.timeout_seconds * 1000, input: plan.input_base64};
        state = {schema: plan.result_schema, engine: "browser", state: "RUNNING", reason: "",
          steps: [], budget: plan.budget, input_bytes: decode(plan.input_base64, INPUT).length};
        if (plan.result_schema === SINGLE) Object.assign(state, {
          inspection: plan.steps[0].inspection, component_revision: plan.steps[0].component_revision,
          input_mime: plan.steps[0].input_mime, output_mime: plan.steps[0].output_mime,
          mime_declaration_only: true});
        step(0);
      } catch (error) {
        retire(); current = null;
        state = {schema: SINGLE, engine: "browser", state: "BLOCKED", reason: String(error.message || error).slice(0, 256), steps: []};
      }
      return this.status();
    },
    status() { return JSON.parse(JSON.stringify(state)); },
    cancel() {
      if (current) { generation++; finish("CANCELLED", "QIP_RUNTIME_CANCELLED"); }
      return this.status();
    }
  });
})(self);
