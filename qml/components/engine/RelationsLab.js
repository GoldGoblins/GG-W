/* Query exact voxel values directly in a shared hierarchy and a bitpacked array.
 * All pipelines use the same query coordinates, GPU, dispatches and outputs.
 */
(async () => {
    'use strict';
    const report = { schema: 'gg.game-engine.relations-query.v1', status: 'ERROR', energy: 'NOT_MEASURED' };
    let device;
    const owned = [];
    try {
        const cfg = window.ggLogicLabConfig;
        if (!navigator.gpu) { report.status = 'UNAVAILABLE'; report.error = 'WebGPU unavailable'; return; }
        const adapter = await navigator.gpu.requestAdapter({ powerPreference: 'high-performance' });
        if (!adapter) { report.status = 'UNAVAILABLE'; report.error = 'No WebGPU adapter'; return; }
        const info = adapter.info || {};
        report.adapter = { vendor: info.vendor, architecture: info.architecture, fallback: info.isFallbackAdapter };
        if (info.isFallbackAdapter === true || adapter.isFallbackAdapter === true) {
            report.status = 'SOFTWARE_ONLY'; report.error = 'Software adapter'; return;
        }
        const timestamp = adapter.features.has('timestamp-query');
        device = await adapter.requestDevice({ requiredFeatures: timestamp ? ['timestamp-query'] : [] });
        const errors = [];
        device.addEventListener('uncapturederror', event => errors.push(event.error.message));
        function decode(encoded) {
            const text = atob(encoded), data = new Uint8Array(text.length);
            for (let i = 0; i < text.length; ++i) data[i] = text.charCodeAt(i);
            return data;
        }
        function buffer(size, usage) {
            const result = device.createBuffer({ size, usage }); owned.push(result); return result;
        }
        const nodeBytes = decode(cfg.nodes), flatBytes = decode(cfg.flat), queryBytes = decode(cfg.queries), ruleBytes = decode(cfg.rules);
        const expectedBytes = decode(cfg.expected);
        const expected = new Uint32Array(expectedBytes.buffer);
        const storage = GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST;
        const nodes = buffer(nodeBytes.length, storage), flat = buffer(flatBytes.length, storage);
        const rules = buffer(ruleBytes.length, storage);
        const queries = buffer(queryBytes.length, storage);
        const out = buffer(cfg.count * 4, GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC);
        const read = buffer(cfg.count * 4, GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ);
        device.queue.writeBuffer(nodes, 0, nodeBytes); device.queue.writeBuffer(flat, 0, flatBytes);
        device.queue.writeBuffer(rules, 0, ruleBytes);
        device.queue.writeBuffer(queries, 0, queryBytes);
        await device.queue.onSubmittedWorkDone();
        const qs = timestamp ? device.createQuerySet({ type: 'timestamp', count: 2 }) : null;
        if (qs) owned.push(qs);
        const resolve = timestamp ? buffer(16, GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC) : null;
        const timesRead = timestamp ? buffer(16, GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ) : null;
        Object.assign(report, { depth: cfg.depth, count: cfg.count, rounds: cfg.rounds, trials: cfg.trials,
            dagPayloadBytes: nodeBytes.length, bitpackedPayloadBytes: flatBytes.length,
            proceduralPayloadBytes: ruleBytes.length,
            dagPayloadScope: 'whole retained arena for all layers and edit history',
            bitpackedPayloadScope: 'only the queried XOR layer',
            queryBytes: queryBytes.length, timing: timestamp ? 'GPU_TIMESTAMP_AND_COMPLETED_WALL' : 'COMPLETED_WALL_ONLY' });
        const common = `
@group(0) @binding(0) var<storage, read> data:array<u32>;
@group(0) @binding(1) var<storage, read> queries:array<vec4<u32>>;
@group(0) @binding(2) var<storage, read_write> out:array<u32>;
fn octant(q:vec4<u32>,bit:u32)->u32 {
    return ((q.x>>bit)&1u)|(((q.y>>bit)&1u)<<1u)|(((q.z>>bit)&1u)<<2u);
}
fn localbit(q:vec4<u32>)->u32 { return (q.z&3u)*16u+(q.y&3u)*4u+(q.x&3u); }
`;
        const functions = {
            dag: `var node=${cfg.root}u;
                for(var level=${cfg.depth}u; level>0u; level--) {
                    if(node==0u){return 0u;} if(node==1u){return 1u;}
                    node=data[node*10u+octant(q,level+1u)];
                }
                if(node==0u){return 0u;} if(node==1u){return 1u;}
                let bit=localbit(q); return (data[node*10u+8u+bit/32u]>>(bit&31u))&1u;`,
            bitpacked: `var word=0u;
                for(var bit=0u; bit<${cfg.depth}u; bit++) { word |= octant(q,bit+2u)<<(3u*bit); }
                let bit=localbit(q); return (data[word*2u+bit/32u]>>(bit&31u))&1u;`,
            procedural: `var a=0u; var b=0u;
                for(var level=${cfg.depth}u; level>0u; level--) {
                    let child=octant(q,level+1u); a=a^child; b=(b+child+level)&7u;
                }
                let bit=localbit(q);
                return ((data[a*2u+bit/32u]^data[(8u+b)*2u+bit/32u])>>(bit&31u))&1u;`
        };
        const pipelines = {};
        const compileStart = performance.now();
        for (const [name, body] of Object.entries(functions)) {
            const code = common + `fn value(q:vec4<u32>)->u32 {${body}}
@compute @workgroup_size(256) fn main(@builtin(global_invocation_id) id:vec3<u32>) {
    if(id.x>=arrayLength(&queries)){return;} out[id.x]=value(queries[id.x]);
}`;
            const module = device.createShaderModule({ code });
            const messages = await module.getCompilationInfo();
            if (messages.messages.some(m => m.type === 'error')) throw Error('Voxel query shader compilation failed');
            const pipeline = await device.createComputePipelineAsync({ layout: 'auto', compute: { module, entryPoint: 'main' } });
            const bind = device.createBindGroup({ layout: pipeline.getBindGroupLayout(0), entries: [
                { binding: 0, resource: { buffer: name === 'dag' ? nodes : name === 'bitpacked' ? flat : rules } },
                { binding: 1, resource: { buffer: queries } }, { binding: 2, resource: { buffer: out } }
            ] });
            pipelines[name] = { pipeline, bind };
        }
        report.compileMs = performance.now() - compileStart;
        async function execute(name) {
            const start = performance.now();
            const encoder = device.createCommandEncoder();
            const pass = encoder.beginComputePass(timestamp ? { timestampWrites: {
                querySet: qs, beginningOfPassWriteIndex: 0, endOfPassWriteIndex: 1 } } : {});
            pass.setPipeline(pipelines[name].pipeline); pass.setBindGroup(0, pipelines[name].bind);
            for (let round = 0; round < cfg.rounds; ++round) pass.dispatchWorkgroups(cfg.count / 256);
            pass.end();
            encoder.copyBufferToBuffer(out, 0, read, 0, cfg.count * 4);
            if (timestamp) {
                encoder.resolveQuerySet(qs, 0, 2, resolve, 0);
                encoder.copyBufferToBuffer(resolve, 0, timesRead, 0, 16);
            }
            device.queue.submit([encoder.finish()]);
            await read.mapAsync(GPUMapMode.READ);
            if (timestamp) await timesRead.mapAsync(GPUMapMode.READ);
            const wallMs = performance.now() - start;
            let gpuMs = null;
            if (timestamp) {
                const times = new BigUint64Array(timesRead.getMappedRange());
                gpuMs = Number(times[1] - times[0]) / 1e6; timesRead.unmap();
            }
            const actual = new Uint32Array(read.getMappedRange());
            let mismatches = 0;
            for (let i = 0; i < expected.length; ++i) if (actual[i] !== expected[i]) ++mismatches;
            read.unmap();
            if (errors.length) throw Error(errors.join('; '));
            if (mismatches) throw Error(`${name}: ${mismatches} coordinate mismatches`);
            return { wallMs, gpuMs, mismatches };
        }
        const results = { dag: [], bitpacked: [], procedural: [] };
        for (const name of Object.keys(results)) { await execute(name); await execute(name); }
        for (let trial = 0; trial < cfg.trials; ++trial) {
            const names = Object.keys(results);
            const order = names.slice(trial % 3).concat(names.slice(0, trial % 3));
            for (const name of order) results[name].push(await execute(name));
        }
        const stats = values => {
            const a = values.slice().sort((x, y) => x - y), mid = Math.floor(a.length / 2);
            return { median: a.length % 2 ? a[mid] : (a[mid - 1] + a[mid]) / 2, min: a[0], max: a[a.length - 1] };
        };
        report.results = {};
        for (const [name, rows] of Object.entries(results)) report.results[name] = {
            wallMs: stats(rows.map(r => r.wallMs)), gpuMs: timestamp ? stats(rows.map(r => r.gpuMs)) : null,
            gpuTimingResolved: timestamp && rows.every(r => r.gpuMs >= 1), mismatches: 0,
            checkedCoordinatesPerTrial: cfg.count
        };
        report.limitations = [
            'Only the structured XOR layer is queried on the GPU; CPU layer operations are separate.',
            'Direct-rule queries use the exact known synthetic generation program; this rule program does not represent the noise cases.',
            'DAG payload is the entire retained arena including other layers and edit history; flat/rule payloads describe the queried field.',
            'GPU timestamps cover compute only. Wall time adds recording, sync and readback, not initial upload or compilation.',
            'The same fixed query batch is repeated equally in all pipelines; not distinct independent information.',
            'Below 1 ms timestamp results are insufficient for speed ratios. Generated ISA was not inspected.'
        ];
        report.status = 'PASS';
    } catch (error) { report.status = 'ERROR'; report.error = String(error.message || error); }
    finally {
        for (const object of owned.reverse()) { try { object.destroy(); } catch (_) {} }
        if (device) device.destroy();
        window.ggLogicLabResult = report;
        console.info('GG_LOGIC_LAB_RESULT:' + JSON.stringify(report));
    }
})();
