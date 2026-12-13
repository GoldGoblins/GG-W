/* Virtual binary circuits. Raw WebGPU shares GG's QtWebEngine installation.
 * No frame rendering, Three.js download, remote content or virtual gate-rate claims.
 */
(async () => {
    'use strict';
    const report = { schema: 'gg.game-engine.logic-lab.v1', status: 'ERROR',
        circuit: 'u32 sum modulo 2^32', energy: 'NOT_MEASURED',
        physicalSemiconductor: false, isaInspection: 'NOT_PERFORMED',
        seed: 0x6a09e667 };
    let device;
    const owned = [];
    try {
        if (!navigator.gpu) {
            report.status = 'UNAVAILABLE';
            report.error = 'WebGPU is not exposed by this QtWebEngine runtime';
            return;
        }
        const adapter = await navigator.gpu.requestAdapter({ powerPreference: 'high-performance' });
        if (!adapter) {
            report.status = 'UNAVAILABLE'; report.error = 'No WebGPU adapter'; return;
        }
        const timestamp = adapter.features.has('timestamp-query');
        const info = adapter.info || {};
        if (info.isFallbackAdapter === true || adapter.isFallbackAdapter === true) {
            report.status = 'SOFTWARE_ONLY';
            report.error = 'Software adapter: no physical GPU benchmark';
            return;
        }
        device = await adapter.requestDevice({ requiredFeatures: timestamp ? ['timestamp-query'] : [] });
        const errors = [];
        device.addEventListener('uncapturederror', event => errors.push(event.error.message));
        device.lost.then(info => { if (info.reason !== 'destroyed') errors.push(info.message); });
        report.adapter = { vendor: info.vendor, architecture: info.architecture,
            device: info.device, description: info.description, fallback: info.isFallbackAdapter };
        report.timing = timestamp ? 'GPU_TIMESTAMP_AND_COMPLETED_WALL' : 'COMPLETED_WALL_ONLY';
        const { count, rounds, trials } = window.ggLogicLabConfig;
        Object.assign(report, { count, rounds, trials, warmup: 2 });
        const a = new Uint32Array(count), b = new Uint32Array(count);
        let seed = report.seed;
        function random() {
            seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5;
            return seed >>> 0;
        }
        for (let i = 0; i < count; ++i) { a[i] = random(); b[i] = random(); }
        const fixtures = [0, 1, 2, 0x7fffffff, 0x80000000, 0xffffffff, 0xaaaaaaaa, 0x55555555];
        let fi = 0;
        for (const x of fixtures) for (const y of fixtures) { a[fi] = x; b[fi++] = y; }
        for (let bit = 0; bit < 32; ++bit) {
            a[fi] = (2 ** bit - 1) >>> 0; b[fi++] = 1;
            a[fi] = (2 ** bit) >>> 0; b[fi++] = (2 ** bit) >>> 0;
        }
        const bytes = a.byteLength;
        function buffer(size, usage) {
            const value = device.createBuffer({ size, usage }); owned.push(value); return value;
        }
        const storageUsage = GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST | GPUBufferUsage.COPY_SRC;
        const ping = buffer(bytes, storageUsage), pong = buffer(bytes, storageUsage);
        const operand = buffer(bytes, storageUsage);
        const readback = buffer(bytes, GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ);
        device.queue.writeBuffer(operand, 0, b);
        const qs = timestamp ? device.createQuerySet({ type: 'timestamp', count: 2 }) : null;
        if (qs) owned.push(qs);
        const queryResolve = timestamp ? buffer(16, GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC) : null;
        const queryRead = timestamp ? buffer(16, GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ) : null;
        report.explicitGpuBufferBytes = bytes * 4 + (timestamp ? 32 : 0);
        const header = `
@group(0) @binding(0) var<storage, read> a: array<u32>;
@group(0) @binding(1) var<storage, read> b: array<u32>;
@group(0) @binding(2) var<storage, read_write> out: array<u32>;
`;
        const algorithms = {
            ripple: `var s=0u; var c=0u;
                for(var bit=0u; bit<32u; bit++) {
                    let x=(x0>>bit)&1u; let y=(y0>>bit)&1u;
                    s |= (x^y^c)<<bit; c=(x&y)|((x^y)&c);
                } return s;`,
            prefix: `let p0=x0^y0; var p=p0; var g=x0&y0;
                for(var shift=1u; shift<32u; shift=shift*2u) {
                    g=g|(p&(g<<shift)); p=p&(p<<shift);
                } return p0^(g<<1u);`,
            native: 'return x0+y0;',
            copy: 'return x0;'
        };
        const pipelines = {};
        const compileStart = performance.now();
        for (const [name, body] of Object.entries(algorithms)) {
            const code = header + `fn add32(x0:u32,y0:u32)->u32 { ${body} }
@compute @workgroup_size(256) fn main(@builtin(global_invocation_id) id:vec3<u32>) {
    let i=id.x; if(i>=arrayLength(&a)) { return; }
    out[i]=add32(a[i],b[i]);
}`;
            const module = device.createShaderModule({ code });
            const compilation = await module.getCompilationInfo();
            const failures = compilation.messages.filter(m => m.type === 'error');
            if (failures.length) throw Error(`${name}: ${failures.map(m => m.message).join('; ')}`);
            const pipeline = await device.createComputePipelineAsync({ layout: 'auto', compute: { module, entryPoint: 'main' } });
            const layout = pipeline.getBindGroupLayout(0);
            // All entrypoints statically reference b, including copy's unused argument.
            const entries = (src, dst) => [{ binding: 0, resource: { buffer: src } },
                { binding: 1, resource: { buffer: operand } },
                { binding: 2, resource: { buffer: dst } }];
            pipelines[name] = { pipeline, groups: [
                device.createBindGroup({ layout, entries: entries(ping, pong) }),
                device.createBindGroup({ layout, entries: entries(pong, ping) })] };
        }
        report.compileMs = performance.now() - compileStart;
        async function execute(name, steps) {
            const { pipeline, groups } = pipelines[name];
            const wallStart = performance.now();
            device.queue.writeBuffer(ping, 0, a);
            const encoder = device.createCommandEncoder();
            const pass = encoder.beginComputePass(timestamp ? { timestampWrites: {
                querySet: qs, beginningOfPassWriteIndex: 0, endOfPassWriteIndex: 1 } } : {});
            pass.setPipeline(pipeline);
            for (let step = 0; step < steps; ++step) {
                pass.setBindGroup(0, groups[step & 1]);
                pass.dispatchWorkgroups(count / 256);
            }
            pass.end();
            encoder.copyBufferToBuffer(steps & 1 ? pong : ping, 0, readback, 0, bytes);
            if (timestamp) {
                encoder.resolveQuerySet(qs, 0, 2, queryResolve, 0);
                encoder.copyBufferToBuffer(queryResolve, 0, queryRead, 0, 16);
            }
            device.queue.submit([encoder.finish()]);
            await readback.mapAsync(GPUMapMode.READ);
            if (timestamp) await queryRead.mapAsync(GPUMapMode.READ);
            const wallMs = performance.now() - wallStart;
            let gpuMs = null;
            if (timestamp) {
                const times = new BigUint64Array(queryRead.getMappedRange());
                gpuMs = Number(times[1] - times[0]) / 1e6;
                queryRead.unmap();
            }
            const actual = new Uint32Array(readback.getMappedRange());
            let mismatches = 0;
            for (let i = 0; i < count; ++i) {
                // Exact integer oracle: the product stays below 2^40.
                const expected = name === 'copy' ? a[i] : (a[i] + steps * b[i]) >>> 0;
                if (actual[i] !== expected) ++mismatches;
            }
            readback.unmap();
            if (errors.length) throw Error(errors.join('; '));
            if (mismatches) throw Error(`${name}: ${mismatches} mismatches in ${steps} steps`);
            return { wallMs, gpuMs, mismatches };
        }
        const names = Object.keys(algorithms);
        report.correctness = {};
        for (const name of names) {
            report.correctness[name] = { checked: count, steps: 1, ...(await execute(name, 1)) };
            for (let warm = 0; warm < 2; ++warm) await execute(name, rounds);
        }
        const raw = Object.fromEntries(names.map(name => [name, []]));
        report.order = [];
        for (let trial = 0; trial < trials; ++trial) {
            const order = names.slice(trial % names.length).concat(names.slice(0, trial % names.length));
            report.order.push(order);
            for (const name of order) raw[name].push(await execute(name, rounds));
        }
        function stats(values) {
            const sorted = values.slice().sort((x, y) => x - y);
            const mid = Math.floor(sorted.length / 2);
            return { median: sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2,
                min: sorted[0], max: sorted[sorted.length - 1] };
        }
        report.results = {};
        for (const name of names) {
            const wall = stats(raw[name].map(r => r.wallMs));
            const gpu = timestamp ? stats(raw[name].map(r => r.gpuMs)) : null;
            report.results[name] = { wallMs: wall, gpuMs: gpu, samples: raw[name],
                gpuTimingResolved: timestamp && raw[name].every(r => r.gpuMs >= 1),
                checkedResultsPerTrial: count, measuredDispatchesPerTrial: rounds,
                actualAdditionsPerTrial: name === 'copy' ? 0 : count * rounds };
        }
        report.limitations = [
            'Author-defined binary adder, not fabricated semiconductor or AI inference.',
            'GPU compiler may rewrite the circuits; generated ISA was not inspected.',
            'The dependent memory-buffer dispatch chain measures memory and launch costs too.',
            'wallMs includes input upload, command recording, sync and full readback, excluding correctness check.',
            'gpuMs times only the compute pass. Values below 1 ms are marked insufficiently resolved for speed ratios.',
            'Fixed operand upload and shader compilation are separate from warm timing.',
            'Copy is a lower memory/dispatch floor: its unused b read may be optimized out.',
            'No speedup is inferred from virtual gate counts, logical depth, or state counts.',
            'Repeating fixed-operand addition admits a closed form; all compared kernels still dispatch the same steps.'
        ];
        report.status = 'PASS';
    } catch (error) {
        report.status = 'ERROR'; report.error = String(error.message || error);
    } finally {
        for (const object of owned.reverse()) { try { object.destroy(); } catch (_) {} }
        if (device) device.destroy();
        window.ggLogicLabResult = report;
        console.info('GG_LOGIC_LAB_RESULT:' + JSON.stringify(report));
    }
})();
