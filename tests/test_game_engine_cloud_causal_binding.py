"""Sparse causal-worker deltas preserve the one retained geometric machine.

Actual coordinate models and Paged handles are used in bounded Node/RAM cases.
Shared fixtures own ArtifactBudget temporary data; no user checkpoint, GPU or
large logical-matrix allocation is needed.
"""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

from tests import test_game_engine_cloud_geometric_computer as fixture


def probe_packed_wasm_codec(checkpoint_path, *, rounds=3, iterations=20):
    """RAM-only codec feasibility probe, never a full-job speed claim.

    Uses current checkpoint cells and one real derivative's Float64 bit cells.
    A tiny import-free Wasm module is assembled in RAM, with no tool download,
    file binary, altered production module, or relaxed ownership/margin check.
    Pure codec times include input/output copies. Paged timings additionally
    include their existing ownership/pose/transaction guards; they therefore
    cannot be used as an apples-to-apples whole-engine speedup ratio.
    """
    if not fixture.NODE:
        raise RuntimeError('Installed Node required')
    if (type(rounds) is not int or not 1 <= rounds <= 5
            or type(iterations) is not int or not 1 <= iterations <= 100):
        raise ValueError('PACKED_PROBE_OPTIONS_INVALID')
    raw = Path(checkpoint_path).read_bytes()
    if not 0 < len(raw) <= 16 * 1024**2:
        raise ValueError('PACKED_PROBE_SOURCE_BUDGET')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        source = scratch.path / 'frozen.ggmodel'
        source.write_bytes(raw)
        program = PACKED_WASM_CODEC_PROBE.replace('__PACKED_PROBE_PATH__', json.dumps(str(source)))
        program = program.replace('__PACKED_PROBE_ROUNDS__', str(rounds))
        program = program.replace('__PACKED_PROBE_ITERATIONS__', str(iterations))
        scratch.check_budget()
        completed = subprocess.run([fixture.NODE, '--input-type=module'], input=program,
            cwd=fixture.PROJECT, capture_output=True, text=True, encoding='utf-8', timeout=60)
        scratch.check_budget()
        if completed.returncode:
            raise RuntimeError(completed.stderr[-4000:])
        if len(completed.stdout.encode('utf-8')) > 32768:
            raise RuntimeError('PACKED_PROBE_SUMMARY_BUDGET')
        return json.loads(completed.stdout)


PACKED_WASM_CODEC_PROBE = r"""
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import * as P from './qml/components/engine/RelationCloudPagedGeometry.js';
import * as L from './qml/components/engine/RelationCloudCausalLanguage.js';
import {unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
const raw=new Uint8Array(await readFile(__PACKED_PROBE_PATH__)),source=(await unpackModel(raw)).model,
 original=structuredClone(source),pose=G.observeGeometry(source.scene.geometry,source.scene.time).pose,
 config=Object.fromEntries(['width','layers','heads','ffn','context','factorRank'].filter(k=>Object.hasOwn(source.language,k)).map(k=>[k,source.language[k]])),
 count=L.layout(config).parameterCount,rounds=__PACKED_PROBE_ROUNDS__,iterations=__PACKED_PROBE_ITERATIONS__;
assert.equal(new Uint8Array(Uint16Array.of(1).buffer)[0],1,'Probe requires current little-endian host bit views');
// Small transparent binary assembler. Only integer operations appear in the
// Wasm transform: it never changes a floating-point arithmetic operation.
const flat=values=>values.flat(Infinity),uleb=value=>{const out=[];do{let b=value&127;value>>>=7;if(value)b|=128;out.push(b);}while(value);return out;},
 sleb=value=>{let v=value|0;const out=[];for(;;){let b=v&127;v>>=7;const done=(v===0&&(b&64)===0)||(v===-1&&(b&64)!==0);out.push(done?b:b|128);if(done)return out;}},
 icon=value=>[0x41,...sleb(value)],get=n=>[0x20,...uleb(n)],set=n=>[0x21,...uleb(n)],
 name=value=>{const b=[...new TextEncoder().encode(value)];return [...uleb(b.length),...b];},
 section=(id,value)=>[id,...uleb(value.length),...value],body=value=>[...uleb(value.length),...value],
 mix=flat([0,get(0),get(0),icon(16),0x76,0x73,icon(0x7feb352d),0x6c,set(0),
  get(0),get(0),icon(15),0x76,0x73,icon(0x846ca68b),0x6c,set(0),get(0),get(0),icon(16),0x76,0x73,0x0b]);
function transform(encode){
 const part=(shift,mask,salt)=>flat([get(5),...(shift?[icon(shift),0x76]:[]),icon(mask),0x71,
  get(salt),encode?0x6a:0x6b,icon(mask),0x71,...(shift?[icon(shift),0x74]:[])]),
  expression=flat([part(0,2047,7),part(11,2047,8),0x72,part(22,1023,9),0x72]);
 return flat([1,6,0x7f,0x02,0x40,0x03,0x40,get(4),get(3),0x4f,0x0d,1,
  get(0),get(4),icon(2),0x74,0x6a,0x28,2,0,set(5),get(2),get(4),0x6a,set(6),
  get(6),icon(0x9e3779b1),0x6a,0x10,0,set(7),
  get(6),icon(Math.imul(2,0x9e3779b1)),0x6a,0x10,0,set(8),
  get(6),icon(Math.imul(3,0x9e3779b1)),0x6a,0x10,0,set(9),
  get(1),get(4),icon(2),0x74,0x6a,expression,0x36,2,0,
  get(4),icon(1),0x6a,set(4),0x0c,0,0x0b,0x0b,0x0b]);
}
const binary=Uint8Array.from(flat([[0,97,115,109,1,0,0,0],
 section(1,[2,0x60,1,0x7f,1,0x7f,0x60,4,0x7f,0x7f,0x7f,0x7f,0]),
 section(3,[3,0,1,1]),section(5,[1,1,8,8]),
 section(7,flat([3,name('memory'),2,0,name('encode'),0,1,name('decode'),0,2])),
 section(10,flat([3,body(mix),body(transform(true)),body(transform(false))]))]));
assert.ok(WebAssembly.validate(binary));const module=new WebAssembly.Module(binary);
assert.equal(WebAssembly.Module.imports(module).length,0);
const e=new WebAssembly.Instance(module,{}).exports,outputPointer=262144;
assert.equal(e.memory.buffer.byteLength,524288);
function wasmCodec(operation,input,base){
 assert.ok(input instanceof Uint32Array&&input.length<=65536);
 new Uint32Array(e.memory.buffer,0,input.length).set(input);
 e[operation](0,outputPointer,base,input.length);
 return new Uint32Array(e.memory.buffer,outputPointer,input.length).slice();
}
function salt(word,axis){let x=(word+Math.imul(axis+1,0x9e3779b1))>>>0;
 x^=x>>>16;x=Math.imul(x,0x7feb352d)>>>0;x^=x>>>15;x=Math.imul(x,0x846ca68b)>>>0;x^=x>>>16;return x&(axis===2?1023:2047);}
function jsCodec(operation,input,base){const result=new Uint32Array(input.length),encode=operation==='encode';
 for(let i=0;i<input.length;i++){const value=input[i],word=base+i,sx=salt(word,0),sy=salt(word,1),sz=salt(word,2);
  result[i]=encode?((((value&2047)+sx)&2047)|(((((value>>>11)&2047)+sy)&2047)<<11)|((((value>>>22)+sz)&1023)<<22))>>>0
   :((((value&2047)-sx)&2047)|(((((value>>>11)&2047)-sy)&2047)<<11)|((((value>>>22)-sz)&1023)<<22))>>>0;
 }return result;}
const gather=(memory,base,n)=>{const pages=new Map(memory.pages.map(p=>[p.index,p.cells])),result=new Uint32Array(n);
 for(let i=0;i<n;i++){const word=base+i,page=pages.get(Math.floor(word/1024));result[i]=page?page[word%1024]:jsCodec('encode',Uint32Array.of(0),word)[0];}return result;},
 read=(handle,base,n)=>{const result=new Uint32Array(n);for(let first=0;first<n;first+=4096)result.set(P.read32Range(handle,4*(base+first),Math.min(4096,n-first)),first);return result;},
 write=(handle,base,words)=>{for(let first=0;first<words.length;first+=4096)P.write32Range(handle,4*(base+first),words.subarray(first,first+4096));},
 median=values=>{const s=[...values].sort((a,b)=>a-b);return s.length%2?s[s.length>>1]:(s[(s.length>>1)-1]+s[s.length>>1])/2;};
// Exercise all bit lanes, address wrap arithmetic, signed zero, subnormals,
// odd byte padding and preserved neighboring halfwords without f64 math.
const floats=Float64Array.of(-0,0,Number.MIN_VALUE,-Number.MIN_VALUE,Number.MAX_VALUE,-32,1/3),
 bits=new Uint32Array(floats.buffer),edge=Uint32Array.from([...bits,0,0xffffffff,0x80000000,0x1234abcd]);
for(const base of [0,1,137,1023,134217000]){
 const cells=wasmCodec('encode',edge,base);assert.deepEqual(cells,jsCodec('encode',edge,base));
 assert.deepEqual(wasmCodec('decode',cells,base),edge);
 const bytes=new Uint8Array(edge.buffer.slice(0));new DataView(bytes.buffer).setUint16(2,0x55aa,true);
 const patched=new Uint32Array(bytes.buffer);assert.equal(patched[0]&65535,edge[0]&65535);
 assert.equal(patched[1],edge[1]);assert.deepEqual(wasmCodec('decode',wasmCodec('encode',patched,base),base),patched);
}
const data=O.causalKnowledgeDataset(O.initSession(),{round:1,context:source.language.context,examplesPerDomain:4}),
 derivative=await C.gradientCausalKnowledgeAsync(source,data.train[0],{budgetMs:15000});
assert.equal(derivative.status,'PASS');assert.ok(derivative.gradients instanceof Float64Array&&derivative.gradients.length===count);
const gradientWords=new Uint32Array(derivative.gradients.buffer.slice(0)),gradientBase=137,
 gradientMemory=P.createMemory({byteLength:Math.ceil((gradientBase+gradientWords.length)/1024)*4096,fixedCloud:source.tensor.memory.fixedCloud}),
 gradientWriter=P.prepareMemory(gradientMemory,pose,{admitted:true});
try{write(gradientWriter,gradientBase,gradientWords);}finally{P.releaseMemory(gradientWriter);}
const cases=[{label:'actual-checkpoint-weight-cells',memory:source.tensor.memory,base:Math.floor(source.language.offset/2),
 length:Math.ceil((source.language.offset%2+count)/2)},
 {label:'actual-derivative-f64-bit-cells',memory:gradientMemory,base:gradientBase,length:gradientWords.length}],results=[];
for(const c of cases){const handle=P.prepareMemory(c.memory,pose,{admitted:true}),shadow=P.cloneMemory(c.memory,{admitted:true}),
 writer=P.prepareMemory(shadow,pose,{admitted:true});
 try{
  const cells=gather(c.memory,c.base,c.length),words=read(handle,c.base,c.length);
  assert.deepEqual(wasmCodec('decode',cells,c.base),words);assert.deepEqual(jsCodec('decode',cells,c.base),words);
  assert.deepEqual(wasmCodec('encode',words,c.base),cells);assert.deepEqual(jsCodec('encode',words,c.base),cells);
  if(c.label.includes('derivative'))assert.deepEqual(words,gradientWords);
  const methods={jsDecode:()=>jsCodec('decode',cells,c.base),wasmDecodeWithCopies:()=>wasmCodec('decode',cells,c.base),
   pagedObserveWithGuards:()=>read(handle,c.base,c.length),jsEncode:()=>jsCodec('encode',words,c.base),
   wasmEncodeWithCopies:()=>wasmCodec('encode',words,c.base),pagedWriteVerifyWithGuards:()=>{write(writer,c.base,words);return null;}},
   times=Object.fromEntries(Object.keys(methods).map(k=>[k,[]]));let checksum=0;
  for(let warm=0;warm<4;warm++)for(const fn of Object.values(methods))fn();
  for(let round=0;round<rounds;round++)for(const label of (round%2?Object.keys(methods).reverse():Object.keys(methods))){
   const began=performance.now();for(let i=0;i<iterations;i++){const result=methods[label]();if(result?.length)checksum^=result[(i*997)%result.length];}
   times[label].push((performance.now()-began)/iterations);
  }
  assert.deepEqual(read(writer,c.base,c.length),words);assert.deepEqual(gather(shadow,c.base,c.length),cells);
  results.push({label:c.label,words:c.length,bytes:c.length*4,rounds,iterationsPerRound:iterations,
   perCallMs:Object.fromEntries(Object.entries(times).map(([label,values])=>[label,{samples:values,median:median(values)}])),checksum:checksum>>>0,
   pureCodecDecodeSpeedup:median(times.jsDecode)/median(times.wasmDecodeWithCopies),
   pureCodecEncodeSpeedup:median(times.jsEncode)/median(times.wasmEncodeWithCopies)});
 }finally{P.releaseMemory(writer);P.releaseMemory(handle);}
}
assert.deepEqual(source,original);
process.stdout.write(JSON.stringify({status:'PASS',sourceBytes:raw.byteLength,sourceUnchanged:true,parameters:count,
 wasmBytes:binary.byteLength,wasmMemoryBytes:e.memory.buffer.byteLength,imports:0,exactCellAndBitParity:true,
 signedZeroSubnormalOddHalfwordTests:true,actualDerivativeGroup:derivative.group,results,
 scope:'Feasibility only: pure integer packed11/11/10 coordinate codec over actual checkpoint/derivative cells. Wasm times include inputcopy+call+ownedoutputcopy, but EXCLUDE ownership/pose/page/margin proof and transactional publication. Paged times INCLUDE existing guards and independent geometric admission; do not compare those ratios as an engine/job speedup. No f64 arithmetic, causal training, heldout validation, native checkpoint or UI is executed in Wasm. Current production guard paths remain untouched; halfword patches are assembled outside the full-word codec and their neighbors are checked.'}));
"""


def profile_causal_job(checkpoint_path, *, repeats=2, round_number=1,
                       sampling_interval_us=1000):
    """Opt-in real-worker diagnostic; returns aggregates and retains no raw data.

    The supplied checkpoint is read once into owned ArtifactBudget scratch.
    Each sample executes the complete 24-example six-domain balanced update
    and 12 held-out examples on the same frozen source. Baseline modules are
    untouched; the profiled Core adds outer timers and import-only wrappers.
    Node's real dedicated thread has an explicit browser-role/scheduler shim.
    It is not a Qt/OS scheduling measurement, a new unit test, or a throughput
    claim. V8 stack samples and all model copies are discarded before return.
    """
    if not fixture.NODE:
        raise RuntimeError('Installed Node required')
    if (type(repeats) is not int or not 1 <= repeats <= 4
            or type(round_number) is not int or not 0 <= round_number <= 65535
            or type(sampling_interval_us) is not int
            or not 500 <= sampling_interval_us <= 2000):
        raise ValueError('PROFILE_OPTIONS_INVALID')
    raw = Path(checkpoint_path).read_bytes()
    if not 0 < len(raw) <= 16 * 1024**2:
        raise ValueError('PROFILE_SOURCE_BUDGET')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        source = scratch.path / 'frozen.ggmodel'
        source.write_bytes(raw)
        scratch.check_budget()
        program = CAUSAL_JOB_PROFILE.replace('__PROFILE_PATH__', json.dumps(str(source)))
        program = program.replace('__PROFILE_REPEATS__', str(repeats))
        program = program.replace('__PROFILE_ROUND__', str(round_number))
        program = program.replace('__PROFILE_INTERVAL__', str(sampling_interval_us))
        completed = subprocess.run(
            [fixture.NODE, '--input-type=module'], input=program,
            cwd=fixture.PROJECT, capture_output=True, text=True,
            encoding='utf-8', timeout=110)
        scratch.check_budget()
        if completed.returncode:
            raise RuntimeError(completed.stderr[-4000:])
        if len(completed.stdout.encode('utf-8')) > 64 * 1024:
            raise RuntimeError('PROFILE_SUMMARY_BUDGET')
        return json.loads(completed.stdout)


def compare_causal_job_versions(checkpoint_path, *, pairs=5, round_number=1):
    """Opt-in paired warm-worker comparison of the bounded120 changes.

    Both paths import identical current Core/Paged sources. The119 reference
    disables only register alignment/coalescing, the write-derived witness,
    private reader shortcut and invariant group-count hoist. Each
    path uses one real long-lived Node worker, two discarded warm jobs, then
    alternating full24+12 jobs. Raw models remain in RAM; temporary file data
    is owned and removed by ArtifactBudget.
    """
    if not fixture.NODE:
        raise RuntimeError('Installed Node required')
    if (type(pairs) is not int or not 1 <= pairs <= 8
            or type(round_number) is not int or not 0 <= round_number <= 65535):
        raise ValueError('COMPARISON_OPTIONS_INVALID')
    raw = Path(checkpoint_path).read_bytes()
    if not 0 < len(raw) <= 16 * 1024**2:
        raise ValueError('COMPARISON_SOURCE_BUDGET')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        source = scratch.path / 'frozen.ggmodel'
        source.write_bytes(raw)
        program = CAUSAL_JOB_COMPARISON.replace('__COMPARISON_PATH__', json.dumps(str(source)))
        program = program.replace('__COMPARISON_PAIRS__', str(pairs))
        program = program.replace('__COMPARISON_ROUND__', str(round_number))
        completed = subprocess.run(
            [fixture.NODE, '--input-type=module'], input=program,
            cwd=fixture.PROJECT, capture_output=True, text=True,
            encoding='utf-8', timeout=110)
        scratch.check_budget()
        if completed.returncode:
            raise RuntimeError(completed.stderr[-4000:])
        if len(completed.stdout.encode('utf-8')) > 64 * 1024:
            raise RuntimeError('COMPARISON_SUMMARY_BUDGET')
        return json.loads(completed.stdout)


def compare_private_causal_registers(checkpoint_path, *, pairs=5, round_number=1):
    """Opt-in exact full-job comparison of private register witness reuse.

    The candidate imports production Core normally. An otherwise identical
    RAM Core module owns the reference draft, so production Registers cannot
    recognize that different module's private WeakSet. It therefore takes its
    existing full-cell checks without any public bypass or trust flag. Both
    own a retained head, reject each candidate, warm twice and alternate jobs.
    """
    if not fixture.NODE:
        raise RuntimeError('Installed Node required')
    if (type(pairs) is not int or not 1 <= pairs <= 8
            or type(round_number) is not int or not 0 <= round_number <= 65535):
        raise ValueError('PRIVATE_REGISTER_COMPARISON_OPTIONS_INVALID')
    raw=Path(checkpoint_path).read_bytes()
    if not 0 < len(raw) <= 16*1024**2:
        raise ValueError('PRIVATE_REGISTER_COMPARISON_SOURCE_BUDGET')
    program=CAUSAL_JOB_COMPARISON
    first=program.index('function moduleFor(reference){')
    last=program.index('\nconst loaded=',first)
    program=program[:first]+r"""function moduleFor(reference){
 // No timer/stat wrappers and no changed arithmetic in either path.
 return reference?asURL(absolute(coreSource)):new URL('RelationCloudGeometricComputer.js',root).href;
}
"""+program[last:]
    anchor="const C=await import(workerData.moduleURL),source=workerData.source,initial=structuredClone(source);"
    assert program.count(anchor)==1
    program=program.replace(anchor,anchor+"\nconst owned=C.createOwnedCausalExecution(source);")
    anchor="""try{const began=performance.now(),result=await C.trainCausalKnowledgeAsync(source,workerData.train,
  {learningRate:.1,gradientStrategy:'domain-minnorm',validationExamples:workerData.validation,budgetMs:15000}),elapsedMs=performance.now()-began;"""
    assert program.count(anchor)==1
    program=program.replace(anchor,"""try{const began=performance.now(),receipt=await C.runOwnedExecutionAsync(owned,'causal-train',{examples:workerData.train},
  {learningRate:.1,gradientStrategy:'domain-minnorm',validationExamples:workerData.validation,budgetMs:15000}),
  result={...receipt,model:C.snapshotOwnedExecution(owned,{candidate:true})},elapsedMs=performance.now()-began;
  C.settleOwnedExecution(owned,false);""")
    scope="One persistent Node dedicated worker per path; retained opaque heads, full24TRAIN+12heldout, two discarded warmups and alternating jobs. Candidate uses the production Core private register witness lease; otherwise identical RAM Core has a different private WeakSet, so production Registers uses its existing full-cell observer. Arithmetic, phases, data, ownership and result admission remain identical. Timings include candidate snapshot copy and exclude initial head admission, Workbench dispatch/growth/checkpoint/UI. Exact complete model and metrics are compared after every job. No wrappers, raw profiles, binaries, model dumps or retained workers."
    start=program.index("  scope:'One real persistent Node dedicated worker per version")
    end=program.index("};\n}finally",start)
    program=program[:start]+"  scope:"+json.dumps(scope)+program[end:]
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        source=scratch.path/'frozen.ggmodel';source.write_bytes(raw);scratch.check_budget()
        program=program.replace('__COMPARISON_PATH__',json.dumps(str(source)))
        program=program.replace('__COMPARISON_PAIRS__',str(pairs)).replace('__COMPARISON_ROUND__',str(round_number))
        completed=subprocess.run([fixture.NODE,'--input-type=module'],input=program,cwd=fixture.PROJECT,
            capture_output=True,text=True,encoding='utf-8',timeout=110)
        scratch.check_budget()
        if completed.returncode:raise RuntimeError(completed.stderr[-4000:])
        if len(completed.stdout.encode('utf-8'))>64*1024:
            raise RuntimeError('PRIVATE_REGISTER_COMPARISON_SUMMARY_BUDGET')
        return json.loads(completed.stdout)


CAUSAL_JOB_COMPARISON = r"""
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {Worker} from 'node:worker_threads';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
const root=new URL('./qml/components/engine/',import.meta.url),
 asURL=source=>'data:text/javascript;base64,'+Buffer.from(source).toString('base64'),
 absolute=source=>source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,root).href)),
 registerURL=new URL('RelationCloudGeometricRegisters.js',root).href,
 kernelURL=new URL('RelationCloudCausalLanguage.js',root).href,
 registerSource=await readFile(new URL(registerURL),'utf8'),kernelSource=await readFile(new URL(kernelURL),'utf8'),
 coreSource=await readFile(new URL('RelationCloudGeometricComputer.js',root),'utf8');
function moduleFor(reference){
 let registers=absolute(registerSource),kernel=absolute(kernelSource),core=absolute(coreSource);
 if(reference){
  const witness='entry=record.start%2===0?witness(record):null;',fast='if(bridge.coordinateWeights)return observed;',
   alignment='const start=words&&spec.bytes>=4?cursor+cursor%2:cursor;',
   coalescing='while(count<length-at&&count<CHUNK_WORDS){',
   group='const groupCount=groupCounts.get(example.group),fraction=1/(groupCounts.size*groupCount);',
   division='domainGradient[i]+=currentGradient[i]/groupCount;';
  for(const [text,anchor]of [[registers,witness],[registers,alignment],[registers,coalescing],[kernel,fast],[kernel,group],[kernel,division]])assert.equal(text.split(anchor).length,2);
  registers=registers.replace(witness,'entry=null;').replace(alignment,'const start=cursor;')
   .replace(coalescing,'while(false&&count<length-at&&count<CHUNK_WORDS){');
  kernel=kernel.replace(fast,'').replace(group,'const fraction=1/(groupCounts.size*groupCounts.get(example.group));')
   .replace(division,'domainGradient[i]+=currentGradient[i]/groupCounts.get(example.group);');
 }
 registers+=`\nconst trackedCreateRegisterBridge=createRegisterBridge;
createRegisterBridge=function(options){const bridge=trackedCreateRegisterBridge(options);globalThis.__pairedJob.bridges.push(bridge);return bridge;};`;
 const registerModule=asURL(registers);
 kernel=kernel.replace('from '+JSON.stringify(registerURL),'from '+JSON.stringify(registerModule));
 kernel+=`\n{const original=trainBatchAsync;trainBatchAsync=async function(...args){const p=globalThis.__pairedJob,t=performance.now();
 try{return await original(...args);}finally{p.stages.kernelTrainMs=(p.stages.kernelTrainMs??0)+performance.now()-t;}};}`;
 const kernelModule=asURL(kernel);
 core=core.replace('from '+JSON.stringify(registerURL),'from '+JSON.stringify(registerModule))
  .replace('from '+JSON.stringify(kernelURL),'from '+JSON.stringify(kernelModule));
 for(const name of ['cloneModelAsync','languageRead','languageWrite','knowledgeScore','finishCausalOwnedAsync'])
  core+='\n{const original='+name+';'+name+'=async function(...args){const p=globalThis.__pairedJob,t=performance.now();'
   +'try{return await original(...args);}finally{const value=p.stages.'+name+'??={count:0,ms:0};value.count++;value.ms+=performance.now()-t;}};}\n';
 return asURL(core);
}
const loaded=await unpackModel(new Uint8Array(await readFile(__COMPARISON_PATH__))),source=loaded.model,
 frozen=structuredClone(source),rows=O.causalKnowledgeDataset(O.initSession(),{round:__COMPARISON_ROUND__,context:source.language.context,examplesPerDomain:4}),
 bootstrap=`import assert from 'node:assert/strict';
import {parentPort,workerData} from 'node:worker_threads';
globalThis.self=globalThis;globalThis.name='gg-geometric-causal';globalThis.postMessage=value=>parentPort.postMessage(value);
globalThis.DedicatedWorkerGlobalScope=class{static [Symbol.hasInstance](value){return value===globalThis;}};
globalThis.scheduler={postTask:callback=>new Promise((resolve,reject)=>setImmediate(()=>{try{resolve(callback());}catch(error){reject(error);}})),
 yield:()=>new Promise(resolve=>setImmediate(resolve))};
const C=await import(workerData.moduleURL),source=workerData.source,initial=structuredClone(source);
let busy=false;
parentPort.on('message',async request=>{if(request.kind==='stop'){parentPort.close();return;}
 assert.equal(busy,false);busy=true;const p=globalThis.__pairedJob={bridges:[],stages:{}};
 try{const began=performance.now(),result=await C.trainCausalKnowledgeAsync(source,workerData.train,
  {learningRate:.1,gradientStrategy:'domain-minnorm',validationExamples:workerData.validation,budgetMs:15000}),elapsedMs=performance.now()-began;
  assert.equal(result.status,'PASS');assert.equal(result.examples,24);assert.equal(result.validation.examples,12);
  assert.deepEqual(source,initial);const counters={},peaks={};
  for(const bridge of p.bridges){const stats=bridge.stats();assert.ok(stats.closed);
   for(const [key,value]of Object.entries(stats))if(typeof value==='number'){
    if(/Bytes$|Limit|Depth$|borrowedPages|cacheEntries/.test(key))peaks[key]=Math.max(peaks[key]??0,value);
    else counters[key]=(counters[key]??0)+value;}}
  parentPort.postMessage({id:request.id,result,elapsedMs,workerElapsedMs:result.cpuMs,stages:p.stages,counters,peaks});
 }catch(error){parentPort.postMessage({id:request.id,error:String(error.stack??error)});}
 finally{globalThis.__pairedJob=null;busy=false;}});
parentPort.postMessage({ready:true});`;
assert.equal(rows.train.length,24);assert.equal(rows.validation.length,12);
const states=[];
async function workerFor(reference){const worker=new Worker(new URL('data:text/javascript;base64,'+Buffer.from(bootstrap).toString('base64')),
 {workerData:{moduleURL:moduleFor(reference),source,train:rows.train,validation:rows.validation}}),state={worker,sequence:0,pending:null};states.push(state);
 await new Promise((resolve,reject)=>{worker.once('error',reject);worker.once('message',message=>{assert.equal(message.ready,true);resolve();});});
 worker.on('error',error=>state.pending?.reject(error));
 worker.on('message',message=>{if(message.ready)return;const job=state.pending;if(!job)return;state.pending=null;
  if(message.error)job.reject(Error(message.error));else{assert.equal(message.id,job.id);job.resolve(message);}});
 return state;}
async function execute(state){assert.equal(state.pending,null);const id=++state.sequence;
 return new Promise((resolve,reject)=>{state.pending={id,resolve,reject};state.worker.postMessage({kind:'run',id});});}
const equal=(actual,expected)=>{const {cpuMs:actualTime,...left}=actual,{cpuMs:expectedTime,...right}=expected;assert.deepEqual(left,right);};
let output;
try{
 const reference=await workerFor(true),candidate=await workerFor(false),warmups=[],pairs=[];let expected=null;
 for(let i=0;i<2;i++)for(const [kind,state]of [['reference',reference],['candidate',candidate]]){
  const sample=await execute(state);if(expected)equal(sample.result,expected);else expected=sample.result;
  warmups.push({kind,elapsedMs:sample.elapsedMs});}
 for(let i=0;i<__COMPARISON_PAIRS__;i++){
  const order=i%2?[['candidate',candidate],['reference',reference]]:[['reference',reference],['candidate',candidate]],values={};
  for(const [kind,state]of order){const sample=await execute(state);equal(sample.result,expected);const {result,id,...summary}=sample;values[kind]=summary;}
  pairs.push({order:order.map(([kind])=>kind),...values,speedup:values.reference.elapsedMs/values.candidate.elapsedMs});
 }
 const median=values=>{const sorted=[...values].sort((a,b)=>a-b),mid=Math.floor(sorted.length/2);return sorted.length%2?sorted[mid]:(sorted[mid-1]+sorted[mid])/2;},
  referenceMedianMs=median(pairs.map(pair=>pair.reference.elapsedMs)),candidateMedianMs=median(pairs.map(pair=>pair.candidate.elapsedMs));
 assert.deepEqual(source,frozen);
 output={status:'PASS',sourceUnchanged:true,exactWholeModelAndMetrics:true,
  workload:{sourceBytes:loaded.byteLength,parameters:C.describe(source).language.parameterCount,train:24,validation:12,round:__COMPARISON_ROUND__,
   config:Object.fromEntries(['width','layers','heads','ffn','context','factorRank','steps'].map(key=>[key,source.language[key]])),
   gradientStrategy:'domain-minnorm',geometryPublication:false},warmups,pairs,
  referenceMedianMs,candidateMedianMs,ratioOfMedians:referenceMedianMs/candidateMedianMs,medianPairedSpeedup:median(pairs.map(pair=>pair.speedup)),
  scope:'One real persistent Node dedicated worker per version, actual full Core training+after-score+heldout+finish, two discarded warmups each, alternating equal full jobs. Both use identical tiny outer timers and bridge-stat collection in RAM module imports; original Paged foundation is shared unchanged. Reference restores119 by disabling register alignment, physical-page coalescing, write-witness fast return, private coordinate-reader numeric-scan shortcut and invariant Map lookup hoist. Geometry publication is disabled equally; register instruction checks/phases remain. Includes no production Workbench dispatch/growth/checkpoint/UI. Stage timers are inclusive and not pure CPU. No raw model/profile/gradient files retained.'};
}finally{for(const state of states)await state.worker.terminate();}
process.stdout.write(JSON.stringify(output));
"""


CAUSAL_JOB_PROFILE = r"""
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {Worker} from 'node:worker_threads';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
const root=new URL('./qml/components/engine/',import.meta.url),
 asURL=(source,label)=>'data:text/javascript;base64,'+Buffer.from(source+'\n//# sourceURL=gg-owned-profile/'+label+'.js\n').toString('base64'),
 absolute=source=>source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,root).href)),
 pagedURL=new URL('RelationCloudPagedGeometry.js',root).href,
 registerURL=new URL('RelationCloudGeometricRegisters.js',root).href,
 originalCoreURL=new URL('RelationCloudGeometricComputer.js',root).href;
// Every wrapper forwards the actual arguments/result. The original Paged
// module remains the unique owner registry for all imports and handles.
const pagedShim=asURL('import * as actual from '+JSON.stringify(pagedURL)+';export * from '+JSON.stringify(pagedURL)+';\n'
 +`export function createCooperativeTask(){const task=actual.createCooperativeTask();return {
 yield:async()=>{const p=globalThis.__jobProfile;if(!p)return task.yield();const t=performance.now();
  try{return await task.yield();}finally{const ms=performance.now()-t;p.waits.count++;p.waits.ms+=ms;p.waits.maxMs=Math.max(p.waits.maxMs,ms);}},
 close:()=>task.close()};}\n`
 +['read16','read16Batch','read32','read32Range','write32Range','prepareMemory','releaseMemory','sampleHandle'].map(name=>
  'export function '+name+'(...args){const p=globalThis.__jobProfile;if(p)p.pagedCalls.'+name+'=(p.pagedCalls.'+name+'??0)+1;return actual.'+name+'(...args);}')
  .join('\n'),'PagedShim');
let register=absolute(await readFile(new URL('RelationCloudGeometricRegisters.js',root),'utf8'));
register=register.replace('from '+JSON.stringify(pagedURL),'from '+JSON.stringify(pagedShim));
register+=`\nconst originalCreateRegisterBridge=createRegisterBridge;
createRegisterBridge=function(options){const bridge=originalCreateRegisterBridge(options),p=globalThis.__jobProfile;
 if(!p)return bridge;p.bridges.push(bridge);return bridge;};`;
const registerModule=asURL(register,'Registers');
let kernel=absolute(await readFile(new URL('RelationCloudCausalLanguage.js',root),'utf8'));
kernel=kernel.replace('from '+JSON.stringify(pagedURL),'from '+JSON.stringify(pagedShim));
kernel=kernel.replace('from '+JSON.stringify(registerURL),'from '+JSON.stringify(registerModule));
for(const name of ['trainBatchAsync','forwardSelectedAsync'])
 kernel+='\n{const original='+name+';'+name+'=async function(...args){const p=globalThis.__jobProfile,t=performance.now();'
  +'try{return await original(...args);}finally{if(p){const value=p.stages.kernel_'+name+'??={count:0,ms:0};value.count++;value.ms+=performance.now()-t;}}};}\n';
const kernelModule=asURL(kernel,'Kernel');
let core=absolute(await readFile(new URL('RelationCloudGeometricComputer.js',root),'utf8'));
for(const [before,after] of [[pagedURL,pagedShim],[registerURL,registerModule],
 [new URL('RelationCloudCausalLanguage.js',root).href,kernelModule]])
 core=core.replace('from '+JSON.stringify(before),'from '+JSON.stringify(after));
for(const name of ['cloneModelAsync','languageRead','languageWrite','knowledgeScore','finishCausalOwnedAsync'])
 core+='\n{const original='+name+';'+name+'=async function(...args){const p=globalThis.__jobProfile,t=performance.now();'
  +'try{return await original(...args);}finally{if(p){const end=performance.now(),value=p.stages.'+name+'??={count:0,ms:0};value.count++;value.ms+=end-t;'
  +'if(p.sequence.length<32)p.sequence.push({stage:'+JSON.stringify(name)+',startMs:t-p.began,endMs:end-p.began,examples:'+JSON.stringify(name==='knowledgeScore')+'?args[2].length:null});}}};}\n';
core+='\n{const original=validateModel;validateModel=function(...args){const p=globalThis.__jobProfile,t=performance.now();'
 +'try{return original(...args);}finally{if(p){const value=p.stages.validateModel??={count:0,ms:0};value.count++;value.ms+=performance.now()-t;}}};}\n';
const profiledCoreURL=asURL(core,'Core'),raw=new Uint8Array(await readFile(__PROFILE_PATH__)),
 loaded=await unpackModel(raw),source=loaded.model,sourceBefore=structuredClone(source),
 data=O.causalKnowledgeDataset(O.initSession(),{round:__PROFILE_ROUND__,context:source.language.context,examplesPerDomain:4,validationPerDomain:2});
assert.equal(data.train.length,24);assert.equal(data.validation.length,12);
const bootstrap=`import assert from 'node:assert/strict';
import {parentPort,workerData} from 'node:worker_threads';
import {Session} from 'node:inspector';
globalThis.self=globalThis;globalThis.name='gg-geometric-causal';globalThis.postMessage=value=>parentPort.postMessage(value);
globalThis.DedicatedWorkerGlobalScope=class{static [Symbol.hasInstance](value){return value===globalThis;}};
globalThis.scheduler={postTask:callback=>new Promise((resolve,reject)=>setImmediate(()=>{try{resolve(callback());}catch(error){reject(error);}})),
 yield:()=>new Promise(resolve=>setImmediate(resolve))};
const C=await import(workerData.moduleURL),source=workerData.source,initial=structuredClone(source),
 P=globalThis.__jobProfile=workerData.profile?{stages:{},sequence:[],began:0,waits:{count:0,ms:0,maxMs:0},pagedCalls:{},bridges:[]}:null,
 inspector=workerData.profile?new Session():null,
 post=(method,params={})=>new Promise((resolve,reject)=>inspector.post(method,params,(error,result)=>error?reject(error):resolve(result)));
let profile=null,result=null,elapsed=null,events=0;
try{
 if(inspector){inspector.connect();await post('Profiler.enable');await post('Profiler.setSamplingInterval',{interval:workerData.interval});await post('Profiler.start');}
 const began=performance.now();
 if(P)P.began=began;
 result=await C.trainCausalKnowledgeAsync(source,workerData.train,{learningRate:.1,gradientStrategy:'domain-minnorm',
  validationExamples:workerData.validation,budgetMs:15000,geometryHz:60,onGeometryPhase:()=>{events++;}});
 elapsed=performance.now()-began;
 if(inspector)profile=(await post('Profiler.stop')).profile;
 assert.equal(result.status,'PASS');assert.equal(result.examples,24);assert.equal(result.validation.examples,12);
 assert.deepEqual(source,initial);
 const counters={},memoryPeaks={};if(P)for(const bridge of P.bridges){const stats=bridge.stats();assert.ok(stats.closed);
  for(const [key,value]of Object.entries(stats))if(typeof value==='number'){
   if(/Bytes$|Limit|Depth$|borrowedPages|cacheEntries/.test(key))memoryPeaks[key]=Math.max(memoryPeaks[key]??0,value);
   else counters[key]=(counters[key]??0)+value;}}
 const sourceNames=new Map(workerData.sourceLabels),scriptNames=new Map();
 // V8 can canonicalize a module data URL in its call-frame source. Match the
 // script id through unique declaration names in our known source modules;
 // all other frames in that same script then have unambiguous attribution.
 if(profile)for(const node of profile.nodes){const frame=node.callFrame,name=frame.functionName;
  const label=['batchDerivatives','geometricWeights','checkedState'].includes(name)?'Kernel'
   :['sameCells','readArray','materialize'].includes(name)?'Registers'
   :['trainCausalKnowledgeOwnedAsync','languageRead','finishCausalOwnedAsync'].includes(name)?'Core':null;
  if(label){const old=scriptNames.get(frame.scriptId);assert.ok(!old||old===label);scriptNames.set(frame.scriptId,label);}}
 const sourceLabel=frame=>scriptNames.get(frame.scriptId)??sourceNames.get(frame.url)??frame.url??'';
 function category(frame){const url=frame.url??'',name=frame.functionName??'';
  if(name==='(idle)')return 'idle';if(name==='(garbage collector)')return 'garbage-collection';
  const label=sourceLabel(frame);
  if(label.includes('PagedGeometry')){
   if(/^(read32Range|read16|read16Batch|read32|valueAt)$/.test(name))return 'paged-coordinate-read';
   if(/^salt$/.test(name))return 'paged-address-arithmetic';
   if(/observe|decode|project|packed|preparePose|proof|envelope/i.test(name))return 'paged-geometric-decode-proof';
   if(/write|propos|encode|commit/i.test(name))return 'paged-geometric-write';
   if(/owned|table|shape|check|valid|pageAt|find|directory|assert/i.test(name))return 'paged-ownership-validation';
   return 'paged-other';}
  if(label.includes('Registers')){
   if(/cached|sameCells|sameValues|captureCells|witness|retain|discardCache|evictFor|pageAt|validCells/.test(name))return 'register-witness-cache';
   if(/sample|currentBytes/.test(name))return 'register-visual-sample';
   if(/read|write|commitCells|ranges|physical|rawWords|wordBytes/.test(name))return 'register-coordinate-io';
   if(/capture|materialize|finiteArray|arrayType/.test(name))return 'register-tree-copy';
   if(/weights/.test(name))return 'register-weight-observation';
   return 'register-other';}
  if(label.includes('Kernel')||label.includes('CausalLanguage')){
   if(/checkedState|geometricWeights|stateSignature|ownedWeights|ownedTokens|geometryBridge|trainingOptions|prepare/.test(name))return 'kernel-boundary-validation';
   if(/linear|rms|attention|rotate|derivatives|evaluate|domainDirection|batchDerivatives|update/.test(name))return 'kernel-learning-math';
   return 'kernel-other';}
  if(label.includes('Core')||label.includes('GeometricComputer')){
   if(/clone|admit|validate|shape|check|read|binding|languageShape|files/i.test(name))return 'core-copy-admission';
   return 'core-other';}
  if(/PagedShim/.test(label))return 'diagnostic-wrappers';
  if(/Math|Geometry|Tensor/.test(url))return 'other-geometric-model';
  if(url.startsWith('node:')||url==='')return 'runtime-native-unclassified';
  return 'other';}
 let cpu=null;
 if(profile){const nodes=new Map(profile.nodes.map(node=>[node.id,node])),categories={},frames=new Map();let sampledMs=0,unattributedMs=0;
  for(let i=0;i<profile.samples.length;i++){
   const node=nodes.get(profile.samples[i]),delta=(profile.timeDeltas[i]??0)/1000,
    ms=Math.min(delta,workerData.interval*2/1000);sampledMs+=ms;unattributedMs+=delta-ms;
   if(!node){unattributedMs+=ms;continue;}const frame=node.callFrame,name=frame.functionName||'(anonymous)',kind=category(frame);
   categories[kind]=(categories[kind]??0)+ms;
   // Only the function name and a curated source label leave the process.
   // Neither data-URL source text nor a raw V8 profile is persisted/returned.
   let module='runtime';for(const label of ['PagedGeometry','Registers','CausalLanguage','GeometricComputer','Kernel','Core','VolumeGeometry','Tensor'])
    if(sourceLabel(frame).includes(label)){module=label;break;}
   const key=module+':'+name,value=frames.get(key)??{module,function:name,line:frame.lineNumber+1,selfMs:0,samples:0};
   value.selfMs+=ms;value.samples++;frames.set(key,value);
  }
  cpu={intervalUs:workerData.interval,samples:profile.samples.length,sampledMs,unattributedMs,
   profileElapsedMs:(profile.endTime-profile.startTime)/1000,categories,
   topSelf:[...frames.values()].sort((a,b)=>b.selfMs-a.selfMs).slice(0,30),
   scope:'V8 self stack samples in one real Node worker; elapsed sample deltas capped at twice requested interval; excess gaps unattributed. Idle is sampled, not proof of OS scheduling. Native/JIT attribution incomplete. No raw stacks retained.'};
 }
 profile=null;parentPort.postMessage({elapsedMs:elapsed,reportedWorkerElapsedMs:result.cpuMs,events,
  counters:P?counters:null,memoryPeaks:P?{...memoryPeaks,bridges:P.bridges.length}:null,
  stages:P?.stages??null,sequence:P?.sequence??null,taskWaits:P?.waits??null,pagedCalls:P?.pagedCalls??null,cpu,result});
}finally{profile=null;globalThis.__jobProfile=null;inspector?.disconnect();parentPort.close();}`;
async function sample(profile){const worker=new Worker(new URL('data:text/javascript;base64,'+Buffer.from(bootstrap).toString('base64')),
 {workerData:{profile,moduleURL:profile?profiledCoreURL:originalCoreURL,source,train:data.train,validation:data.validation,interval:__PROFILE_INTERVAL__,
  sourceLabels:[[profiledCoreURL,'Core'],[kernelModule,'Kernel'],[registerModule,'Registers'],[pagedShim,'PagedShim']]}});
 try{return await new Promise((resolve,reject)=>{worker.once('message',resolve);worker.once('error',reject);worker.once('exit',code=>{if(code)reject(Error('PROFILE_WORKER_EXIT_'+code));});});}
 finally{await worker.terminate();}}
// Establish the exact receipt reference before paired samples. Every worker
// is intentionally fresh; imports are outside timing, but JIT is not warm.
const sameReceipt=(actual,expected)=>{const {cpuMs:actualTime,...left}=actual,{cpuMs:expectedTime,...right}=expected;assert.deepEqual(left,right);};
const warm=await sample(false),pairs=[];let expected=warm.result;
for(let pair=0;pair<__PROFILE_REPEATS__;pair++){
 const modes=pair%2?[true,false]:[false,true],values={};
 for(const profile of modes){const value=await sample(profile);sameReceipt(value.result,expected);
  const {result,...summary}=value;values[profile?'profiled':'baseline']=summary;}
 pairs.push({order:modes.map(value=>value?'profiled':'baseline'),...values,
  profiledToBaselineRatio:values.profiled.elapsedMs/values.baseline.elapsedMs});
}
assert.deepEqual(source,sourceBefore);
const admissionBegan=performance.now(),admitted=await C.admitModelAsync(expected.model),admissionMs=performance.now()-admissionBegan,
 deltaBegan=performance.now();assert.equal(await C.assertCausalWorkDeltaAsync(source,admitted.model),true);const deltaMs=performance.now()-deltaBegan;
assert.deepEqual(admitted.model,expected.model);
process.stdout.write(JSON.stringify({status:'PASS',sourceBytes:raw.byteLength,sourceUnchanged:true,exactModelAndMetrics:true,
 workload:{parameters:C.describe(source).language.parameterCount,train:24,validation:12,groups:data.groups,
  config:Object.fromEntries(['width','layers','heads','ffn','context','steps'].map(key=>[key,source.language[key]])),
  round:__PROFILE_ROUND__,gradientStrategy:'domain-minnorm',geometryHz:60},
 discardedReferenceMs:warm.elapsedMs,pairs,parentTerminal:{resultAdmissionMs:admissionMs,deltaVerificationMs:deltaMs},
 stageScope:'Outer Core stage wall times include their descendants and cooperative waits; finish includes its validateModel and must not be added twice. PagedShim cooperative wait excludes yields internal to actual Paged clone helpers; their wall remains in clone/admission. All wrappers/counter time is included in profiled overhead ratio. Node scheduler shim uses real setImmediate/MessageChannel turns, not Qt priority or physical CPU utilization.',
 metrics:{before:expected.before,after:expected.after,validation:expected.validation,gradNorm:expected.gradNorm,
  updates:expected.updates,virtualTransitions:expected.virtualTransitions},
 scope:'Opt-in controlled real Core worker update on frozen source in fresh Node threads; imports precede timing, JIT is not warm. Followed by actual parent result admission/delta verification. Excludes production Workbench dispatch/before-score/growth/native checkpoint/UI, which require the separate full Qt probe. No user source write, raw profile/model/gradient dump, or retained worker.'}));
"""


SETUP = r"""
const L=await import('./qml/components/engine/RelationCloudCausalLanguage.js'),
 O=await import('./qml/components/engine/RelationCloudOmni.js'),
 config={width:8,layers:1,heads:2,ffn:8,context:8},
 rows=[{group:'language',input:'a',target:'bc'},{group:'arithmetic',input:'1',target:'2'}];
async function tiny({factor=false,factorRank}={}){let source=C.createModel(installation(128),vocab,{hidden:5,seed:42});
 if(factor)source=C.enableFactorLearning(source);
 return (await C.enableCausalLanguageAsync(source,{...config,...(factorRank===undefined?{}:{factorRank}),seed:42})).model;}
function half(model,address,value){const pose=G.observeGeometry(model.scene.geometry,model.scene.time).pose,
 handle=Paged.prepareMemory(model.tensor.memory,pose,{admitted:true});
 try{Paged.write16(handle,address,value);}finally{Paged.releaseMemory(handle);}return model;}
function weightLayout(model){return L.layout(Object.fromEntries(['width','layers','heads','ffn','context',...(Object.hasOwn(model.language,'factorRank')?['factorRank']:[])]
 .map(key=>[key,model.language[key]])));}
function count(model){return weightLayout(model).parameterCount;}
function coefficients(model){const handle=Paged.prepareMemory(model.tensor.memory,G.observeGeometry(model.scene.geometry,model.scene.time).pose,{admitted:true});
 try{return Int16Array.from(Paged.read16Batch(handle,Uint32Array.from({length:count(model)},(_,i)=>2*(model.language.offset+i))));}
 finally{Paged.releaseMemory(handle);}}
async function trackedCore(kind){
 const coreURL=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
  pagedURL=new URL('./RelationCloudPagedGeometry.js',coreURL).href,
  registerURL=new URL('./RelationCloudGeometricRegisters.js',coreURL).href,
  asURL=source=>'data:text/javascript;base64,'+Buffer.from(source).toString('base64');
 let source=await readFile(coreURL,'utf8');
 if(kind==='leases'){
  const shim='import * as actual from '+JSON.stringify(pagedURL)+';export * from '+JSON.stringify(pagedURL)+';'
   +'export function prepareMemory(...args){const handle=actual.prepareMemory(...args);globalThis.__deltaLeases.add(handle);return handle;}'
   +'export function releaseMemory(handle){globalThis.__deltaLeases.delete(handle);return actual.releaseMemory(handle);}';
  source=source.replace("import * as Paged from './RelationCloudPagedGeometry.js';",'import * as Paged from '+JSON.stringify(asURL(shim))+';');
 }else{
  const shim='import {createRegisterBridge as actual} from '+JSON.stringify(registerURL)+';'
   +'export function createRegisterBridge(options){globalThis.__deltaBridges.requested.push(options.maxCacheBytes);'
   +'const bridge=actual({...options,...(globalThis.__deltaBridges.full?{maxCacheBytes:options.maxBytes}:{})});'
   +'globalThis.__deltaBridges.bridges.push(bridge);return bridge;}';
  source=source.replace("import {createRegisterBridge} from './RelationCloudGeometricRegisters.js';",'import {createRegisterBridge} from '+JSON.stringify(asURL(shim))+';');
 }
 source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,coreURL).href));
 return import(asURL(source));
}
"""


WORKER_FINISH = r"""
const {Worker:NativeWorker}=await import('node:worker_threads');
async function finishWorker(model,{role='gg-geometric-causal',scope=true,document=false,mode='normal',operation='train'}={}){
 const coreURL=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url);
 let source=await readFile(coreURL,'utf8');
 for(const [anchor,replacement] of [
  ['export async function cloneModelAsync(m,{shouldCancel}={}){','export async function cloneModelAsync(m,{shouldCancel}={}){globalThis.__finishProbe.clones++;'],
  ['export function validateModel(m){','export function validateModel(m){globalThis.__finishProbe.validations++;if(globalThis.__finishProbe.mode==="budget")globalThis.__finishJump=1000000;'],
  ['async function finishCausalOwnedAsync(m,op,owner=null){','async function finishCausalOwnedAsync(m,op,owner=null){if(globalThis.__finishProbe.mode==="corrupt")m.tensor.memory.pages[0].cells=new Uint32Array(1);']]){
  assert.ok(source.includes(anchor));source=source.replace(anchor,replacement);
 }
 source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,coreURL).href));
 const moduleURL='data:text/javascript;base64,'+Buffer.from(source).toString('base64'),bootstrap=`
import assert from 'node:assert/strict';
import {parentPort,workerData,isMainThread} from 'node:worker_threads';
assert.equal(isMainThread,false);
globalThis.self=globalThis;globalThis.name=workerData.role;globalThis.postMessage=value=>parentPort.postMessage(value);
// Node provides a real dedicated thread; this explicit realm shim supplies
// only the browser identity required by production's private role check.
if(workerData.scope)globalThis.DedicatedWorkerGlobalScope=class{static [Symbol.hasInstance](value){return value===globalThis;}};
if(workerData.document)globalThis.document={};
globalThis.__finishProbe={clones:0,validations:0,mode:workerData.mode};globalThis.__finishJump=0;
const actualPerformance=globalThis.performance;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>actualPerformance.now()+globalThis.__finishJump}});
const C=await import(workerData.moduleURL),original=workerData.model,
 canonical=value=>JSON.stringify(value,(_,v)=>ArrayBuffer.isView(v)?Array.from(v):v),before=canonical(original);
let events=0,result=null,error=null;
try{
 const options={budgetMs:15000,shouldCancel:()=>workerData.mode==='cancel'&&globalThis.__finishProbe.validations>0,
  onGeometryPhase:event=>{events++;event.scene.geometry.localPositions.fill(NaN);event.registerSample.positions.fill(NaN);}};
 let input=original;
 if(workerData.operation==='grow-train'){
  const grown=await C.growCausalLanguageAsync(input,{kind:'ffn',add:1,seed:7},options);input=grown.model;
 }
 result=await C.trainCausalKnowledgeAsync(input,workerData.rows,options);
}catch(caught){error=caught.message;}
const cloneCounts={...globalThis.__finishProbe},sameSource=canonical(original)===before;
let model=null,metadata=null;
if(result?.model){model=structuredClone(result.model);const {model:discard,...rest}=result;metadata=rest;
 result.model.scene.geometry.localPositions.fill(NaN);result.model.tensor.memory.pages[0].cells.fill(0);
 assert.equal(canonical(original),before,'Returned worker result owns its source-independent geometry');
}else if(result){const {model:discard,...rest}=result;metadata=rest;}
parentPort.postMessage({cloneCounts,sameSource,events,model,metadata,error});parentPort.close();`,
 worker=new NativeWorker(new URL('data:text/javascript;base64,'+Buffer.from(bootstrap).toString('base64')),
  {workerData:{model,rows,role,scope,document,mode,operation,moduleURL}});
 try{return await new Promise((resolve,reject)=>{
  worker.once('message',resolve);worker.once('error',reject);worker.once('exit',code=>{if(code)reject(Error('FINISH_WORKER_EXIT_'+code));});
 });}finally{await worker.terminate();}
}
"""


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudCausalBindingTests(unittest.TestCase):
    def run_js(self, source):
        return fixture.RelationCloudGeometricComputerTests.run_js(
            self, SETUP+source, timeout=50)

    def test_growth_preflight_matches_real_ffn_and_layer_layouts_pages_and_retains_source_geometry(self):
        self.run_js(r"""
for(const factorRank of [undefined,2]){
 let source=await tiny({factorRank});
 if(factorRank)source=(await C.upgradeCausalTensorAsync(source)).model;
 const initial=C.cloneModel(source),before=C.describe(source);
 for(const growth of [{kind:'ffn',add:1,seed:7,featureRow:0},{kind:'ffn',add:128,seed:7},{kind:'layer',add:1,seed:9}]){
  const plan=C.planCausalGrowth(source,growth),actual=await C.growCausalLanguageAsync(source,growth),after=C.describe(actual.model);
  assert.equal(plan.status,'PASS');assert.equal(plan.reason,null);assert.equal(plan.beforeParameters,before.language.parameterCount);
  assert.equal(plan.afterParameters,actual.afterParameters);assert.equal(plan.afterParameters,after.language.parameterCount);
  assert.equal(plan.beforeFfnUnits,source.language.layers*source.language.ffn);
  assert.equal(plan.afterFfnUnits,actual.model.language.layers*actual.model.language.ffn);
  assert.equal(plan.packedCoefficientBytes,2*actual.afterParameters);
  assert.equal(plan.sourceGeometryBytes,before.geometryBytes);
  assert.ok(after.geometryBytes<=plan.candidateGeometryBytesUpper);
  assert.equal(plan.candidateGeometryBytesUpper-plan.sourceGeometryBytes,plan.addedCoordinatePageBytesUpper);
  assert.equal(plan.addedCoordinatePageBytesUpper%4096,0);
  assert.equal(plan.estimatedArrayBytes,Object.values(plan.estimate).reduce((a,b)=>a+b,0));
  assert.ok(plan.estimatedArrayBytes<=plan.limits.maxEstimatedArrayBytes);
  assert.equal(actual.model.hidden,source.hidden,'Planning/growth never adds unused primary neurons');
  assert.deepEqual(actual.model.scene,source.scene);assert.equal(actual.model.language.steps,source.language.steps);
  assert.deepEqual(source,initial);
 }
 assert.ok(source.tensor.memory.byteLength>16*1024**2,'The address reservation is larger than its actual allocated coordinate pages');
 assert.equal(C.planCausalGrowth(source).status,'PASS','Reserved empty addresses never count as allocated geometry');
}
""")

    def test_growth_preflight_rejects_coordinate_working_parameter_context_and_address_limits_without_candidate_allocation(self):
        self.run_js(r"""
const source=await tiny(),initial=C.cloneModel(source),growth={kind:'ffn',add:128,seed:7},
 baseline=C.planCausalGrowth(source,growth),Float=globalThis.Float64Array,Half=globalThis.Int16Array;
assert.ok(baseline.addedCoordinatePageBytesUpper>0);
let allocations=0;
try{
 globalThis.Float64Array=new Proxy(Float,{construct(){allocations++;throw Error('UNEXPECTED_PLAN_OPERAND');}});
 globalThis.Int16Array=new Proxy(Half,{construct(){allocations++;throw Error('UNEXPECTED_PLAN_CANDIDATE');}});
 const plan=C.planCausalGrowth(source,growth);assert.deepEqual(plan,baseline);
 assert.equal(C.planCausalGrowth(source,growth,{maxGeometryBytes:plan.sourceGeometryBytes-1}).status,'NO_CAPACITY');
 const coordinate=C.planCausalGrowth(source,growth,{maxGeometryBytes:plan.candidateGeometryBytesUpper-1});
 assert.equal(coordinate.status,'NO_CAPACITY');assert.equal(coordinate.reason,'GEOMETRIC_LANGUAGE_COORDINATE_BUDGET');
 const working=C.planCausalGrowth(source,growth,{maxEstimatedArrayBytes:plan.estimatedArrayBytes-1});
 assert.equal(working.status,'WORKING_BUDGET');assert.equal(working.reason,'GEOMETRIC_LANGUAGE_ESTIMATED_ARRAY_BUDGET');
 assert.equal(working.estimatedArrayBytes,plan.estimatedArrayBytes);
 const parameter={...source,language:{...source.language,width:512,layers:1,heads:8,ffn:512,factorRank:512}};
 assert.equal(C.planCausalGrowth(parameter,{kind:'layer',add:1}).reason,'CAUSAL_EXECUTION_PARAMETER_LIMIT');
 const context={...source,language:{...source.language,width:8,layers:24,heads:2,ffn:4095,context:256,factorRank:2}};
 assert.equal(C.planCausalGrowth(context).reason,'CAUSAL_EXECUTION_MEMORY_LIMIT');
 assert.equal(C.planCausalGrowth({...source,language:{...source.language,layers:24}},{kind:'layer',add:1}).status,'NO_CAPACITY');
 assert.equal(C.planCausalGrowth({...source,language:{...source.language,ffn:4096}}).reason,'CAUSAL_FFN_INVALID');
 const short={...source,tensor:{...source.tensor,rows:1,columns:count(source),memory:{...source.tensor.memory,
  byteLength:Math.ceil(count(source)*2/4)*4}}};
 // Keep a valid descriptor and source pages; only the new active extent is unavailable.
 short.tensor.memory.pages=short.tensor.memory.pages.filter(page=>page.index*4096<short.tensor.memory.byteLength);
 assert.equal(C.planCausalGrowth(short).reason,'GEOMETRIC_LANGUAGE_OVERLAP');
 assert.equal(allocations,0);
}finally{globalThis.Float64Array=Float;globalThis.Int16Array=Half;}
assert.deepEqual(source,initial);
""")

    def test_growth_preflight_has_tighter_only_options_strict_shapes_and_never_admits_occupied_coordinates(self):
        self.run_js(r"""
const source=await tiny({factorRank:2}),initial=C.cloneModel(source);
for(const opts of [null,[],{unknown:1},{maxGeometryBytes:0},{maxGeometryBytes:16*1024**2+1},
 {maxEstimatedArrayBytes:64*1024**2+1},{maxEstimatedArrayBytes:NaN},{maxEstimatedArrayBytes:'1024'},
 {maxGeometryBytes:undefined},{maxEstimatedArrayBytes:null}])
 assert.throws(()=>C.planCausalGrowth(source,{},opts),/CAPACITY_OPTIONS_INVALID/);
for(const growth of [null,[],{unknown:1},{kind:'rank'},{add:0},{add:129},{seed:-1},{kind:'layer',featureRow:0},{featureRow:8}])
 assert.throws(()=>C.planCausalGrowth(source,growth),/GROW|SEED/);
assert.throws(()=>C.planCausalGrowth({}),/GEOMETRIC_/);
const noLanguage=C.cloneModel(source);delete noLanguage.language;
assert.throws(()=>C.planCausalGrowth(noLanguage),/LANGUAGE_REQUIRED/);
const aliased=C.cloneModel(source);aliased.scene.geometry.pointSpin=aliased.scene.geometry.localPositions;
assert.throws(()=>C.planCausalGrowth(aliased),/ALIAS/);
const occupied=half(C.cloneModel(source),2*(source.language.offset+count(source)),123);
assert.equal(C.planCausalGrowth(occupied).status,'PASS','A metadata plan is never a certificate for unobserved values');
await assert.rejects(C.growCausalLanguageAsync(occupied),/GROWTH_OCCUPIED/);
assert.deepEqual(source,initial);
""")

    def test_private_trial_steps_match_sequential_real_updates_and_score_only_the_final_head(self):
        self.run_js(r"""
for(const factorRank of [undefined,2]){
 const source=await tiny({factorRank}),initial=C.cloneModel(source);
 for(const trialSteps of [1,2,4]){
  const settings={learningRate:.25,gradientStrategy:'domain-minnorm',gradientMask:'norm',validationExamples:rows},
   events=[],actual=await C.trainCausalKnowledgeAsync(source,rows,{...settings,trialSteps,
    onGeometryPhase:event=>events.push(structuredClone(event))});
  let head=source,first,last;for(let i=0;i<trialSteps;i++){
   last=await C.trainCausalKnowledgeAsync(head,rows,settings);first??=last;head=last.model;
  }
  assert.equal(actual.status,'PASS');assert.equal(actual.updates,trialSteps);
  assert.equal(actual.model.language.steps,source.language.steps+trialSteps);
  assert.deepEqual(actual.model,head);assert.deepEqual(actual.before,first.before);assert.deepEqual(actual.after,last.after);
  assert.deepEqual(actual.validation,last.validation);assert.equal(actual.gradNorm,last.gradNorm);
  assert.ok(events.filter(event=>event.scoring).every(event=>event.aiSteps===source.language.steps+trialSteps),
   'Held-out and post-training observation happen only after the final private update');
  assert.equal(await C.assertCausalWorkDeltaAsync(source,actual.model,{trialSteps}),true);
  if(trialSteps!==1)await assert.rejects(C.assertCausalWorkDeltaAsync(source,actual.model),/CAUSAL_WORK_CHANGED/);
  await assert.rejects(C.assertCausalWorkDeltaAsync(source,actual.model,{trialSteps:trialSteps===4?2:4}),/CAUSAL_WORK_CHANGED/);
 }
 assert.deepEqual(source,initial);
}
""")

    def test_owned_multi_step_growth_binds_the_requested_count_and_final_effective_outputs(self):
        self.run_js(r"""
const source=await tiny({factorRank:2}),initial=C.cloneModel(source),owner=C.createOwnedCausalExecution(source),
 growth={kind:'ffn',add:1,seed:7,featureRow:0},trialSteps=4,
 settings={learningRate:1,gradientStrategy:'domain-minnorm',gradientMask:'norm-growth',trialSteps,growth};
try{
 const metadata=await C.runOwnedExecutionAsync(owner,'causal-grow-train',{examples:rows,validationExamples:rows},settings),
  model=C.snapshotOwnedExecution(owner,{candidate:true}),grown=(await C.growCausalLanguageAsync(initial,growth)).model,
  expected=await C.trainCausalKnowledgeAsync(grown,rows,{...settings,growthBase:{ffn:source.language.ffn,layers:source.language.layers},
   validationExamples:rows});
 assert.equal(metadata.updates,trialSteps);assert.deepEqual(model,expected.model);
 assert.equal(metadata.activatedGrowthOutputs,expected.activatedGrowthOutputs);
 assert.ok(metadata.activatedGrowthOutputs>0);assert.equal(model.language.ffn,source.language.ffn+1,'Growth occurs once');
 assert.deepEqual(C.snapshotOwnedExecution(owner),initial);C.settleOwnedExecution(owner,false);
 const admissionOptions={growth:{...growth},trialSteps,activatedGrowthOutputs:metadata.activatedGrowthOutputs};
 admissionOptions.shouldCancel=()=>{admissionOptions.trialSteps=1;admissionOptions.growth.add=3;return false;};
 const admitted=await C.admitOwnedSnapshotAsync(owner,model,admissionOptions);
 assert.deepEqual(admitted.model,model);
 await assert.rejects(C.admitOwnedSnapshotAsync(owner,model,{growth,trialSteps:2,
  activatedGrowthOutputs:metadata.activatedGrowthOutputs}),/CAUSAL_WORK_CHANGED/);
 await assert.rejects(C.admitOwnedSnapshotAsync(owner,model,{growth,trialSteps,
  activatedGrowthOutputs:metadata.activatedGrowthOutputs+1}),/GROWTH_OUTPUT|CAUSAL_WORK_CHANGED/);
 assert.throws(()=>C.snapshotOwnedExecution(owner,{candidate:true}),/CANDIDATE_MISSING/);
 assert.deepEqual(C.snapshotOwnedExecution(owner),initial);
}finally{C.releaseOwnedExecution(owner);}
assert.deepEqual(source,initial);
""")

    def test_trial_step_bounds_capture_cancel_and_budget_never_publish_partial_work(self):
        self.run_js(r"""
const source=await tiny({factorRank:2}),initial=C.cloneModel(source);let callbacks=0;
for(const trialSteps of [0,5,-1,1.5,null,NaN,Infinity,'2',undefined]){
 await assert.rejects(C.trainCausalKnowledgeAsync(source,rows,{trialSteps,shouldCancel:()=>{callbacks++;return false;}}),/TRIAL_STEPS_INVALID/);
}
assert.equal(callbacks,0);
const full=C.cloneModel(source);full.language.steps=2**48-2;
await assert.rejects(C.trainCausalKnowledgeAsync(full,rows,{trialSteps:2,shouldCancel:()=>{callbacks++;return false;}}),/COUNTER_OVERFLOW/);
assert.equal(callbacks,0,'The complete successful-trial counter extent is checked before work');
const owner=C.createOwnedCausalExecution(source);
try{
 for(const kind of ['causal-score','causal-gradient','causal-generate','causal-apply'])
  await assert.rejects(C.runOwnedExecutionAsync(owner,kind,{examples:rows},{trialSteps:2,
   shouldCancel:()=>{callbacks++;return false;}}),/TRIAL_STEPS_INVALID/);
 let calls=0,aborted=false;
 await assert.rejects(C.runOwnedExecutionAsync(owner,'causal-train',{examples:rows,validationExamples:rows},
  {trialSteps:4,learningRate:1,geometryHz:120,shouldCancel:()=>aborted,onGeometryPhase:event=>{
    if(event.aiSteps>source.language.steps){aborted=true;calls++;}
  }}),/GEOMETRIC_CANCELLED/);
 assert.ok(calls>0,'Cancellation follows a real completed private update');
 assert.deepEqual(C.snapshotOwnedExecution(owner),initial);
 assert.throws(()=>C.snapshotOwnedExecution(owner,{candidate:true}),/CANDIDATE_MISSING/);
 let expired=false;
 const budget=await C.runOwnedExecutionAsync(owner,'causal-train',{examples:rows,validationExamples:rows},
  {trialSteps:4,budgetMs:1000,geometryHz:120,onGeometryPhase:event=>{
   if(!expired&&event.aiSteps>source.language.steps){expired=true;const until=performance.now()+1050;while(performance.now()<until){}}
  }});
 assert.equal(expired,true);assert.equal(budget.status,'BUDGET');assert.equal(budget.updates,0);
 assert.deepEqual(C.snapshotOwnedExecution(owner),initial);
 assert.throws(()=>C.snapshotOwnedExecution(owner,{candidate:true}),/CANDIDATE_MISSING/);
 const settings={trialSteps:2,learningRate:.25},expected=await C.trainCausalKnowledgeAsync(initial,rows,settings);
 settings.shouldCancel=()=>{settings.trialSteps=4;return false;};
 const captured=await C.trainCausalKnowledgeAsync(initial,rows,settings);
 assert.deepEqual(captured.model,expected.model);assert.equal(captured.updates,2);
}finally{C.releaseOwnedExecution(owner);}
assert.deepEqual(source,initial);
""")

    def test_owned_growth_snapshot_matches_public_growth_and_exports_no_pending_authority(self):
        self.run_js(r"""
const receipt=value=>{const {cpuMs,...rest}=value;return rest;};
for(const factor of [false,true]){
 let source=await tiny({factor,factorRank:2});
 if(!factor){const weights=C.readTensorTile(source,{row:0,column:0,rows:1,columns:count(source)}),payload=new Int16Array(weights.length+1);
  payload[0]=17;payload.set(weights,1);source.language.offset=1;source=C.writeTensorTile(source,{row:0,column:0,rows:1,columns:payload.length},payload);}
 const guest=C.attachGuest(source,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
  memory=Paged.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
 try{Paged.write32(memory,C.FILE_MEMORY_START,0x31534647);Paged.write32(memory,C.FILE_MEMORY_START+4,1);}finally{Paged.releaseMemory(memory);}
 source=C.detachGuest(guest);source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(group=>[group,10]));
 const initial=C.cloneModel(source),owner=C.createOwnedCausalExecution(source),size=C.ownedExecutionArrayBytes(owner);
 try{
  for(const growth of [{},{kind:'ffn',add:1,seed:7,featureRow:0},{kind:'layer',add:1,seed:9}]){
   const expected=await C.growCausalLanguageAsync(initial,growth),actual=await C.growOwnedCausalSnapshotAsync(owner,growth);
   assert.deepEqual(receipt(actual),receipt(expected));assert.deepEqual(actual.model,expected.model);
   assert.equal(actual.model.language.steps,initial.language.steps,'Untrained growth does not claim an AI update');
   assert.deepEqual(C.snapshotOwnedExecution(owner),initial);assert.equal(C.ownedExecutionArrayBytes(owner),size);
   assert.throws(()=>C.snapshotOwnedExecution(owner,{candidate:true}),/CANDIDATE_MISSING/);
   for(const accept of [false,true])assert.throws(()=>C.settleOwnedExecution(owner,accept),/CANDIDATE_MISSING/);
   assert.equal(C.isOwnedCausalRegisterMemory(actual.model.tensor.memory),false);
   actual.model.scene.geometry.localPositions.fill(NaN);actual.model.tensor.memory.pages[0].cells.fill(0);
   actual.model.language.knowledgeAnchors.language=0;actual.model.files.pages[0].positions.fill(NaN);
   assert.deepEqual(C.snapshotOwnedExecution(owner),initial,'Every exported page/scene/anchor is independently owned');
   const fresh=await C.growOwnedCausalSnapshotAsync(owner,growth);assert.deepEqual(fresh.model,expected.model);
   fresh.model.files.pages[0].positions.fill(NaN);
   assert.throws(()=>C.validateModel(fresh.model),/PAGED_|FILES_/,'No private archive admission marker escapes');
  }
 }finally{C.releaseOwnedExecution(owner);}
 assert.deepEqual(source,initial);
}
""")

    def test_async_causal_owner_factory_captures_before_callbacks_and_preserves_every_adoption_rule(self):
        self.run_js(r"""
const source=await tiny({factor:true,factorRank:2}),initial=C.cloneModel(source),sync=C.createOwnedCausalExecution(initial),
 expected=await C.trainCausalKnowledgeAsync(initial,rows);let calls=0;
const pending=C.createOwnedCausalExecutionAsync(source,{shouldCancel:()=>{
 calls++;source.scene.geometry.localPositions.fill(NaN);source.tensor.memory.pages[0].cells.fill(0);source.language.ffn=64;return false;
}});source.vocab[1]='x';const owner=await pending;
try{
 assert.ok(calls>0);assert.deepEqual(Object.keys(owner),[]);assert.deepEqual(C.snapshotOwnedExecution(owner),initial);
 assert.equal(C.ownedExecutionArrayBytes(owner),C.ownedExecutionArrayBytes(sync));
 const exported=C.snapshotOwnedExecution(owner);exported.scene.geometry.localPositions.fill(NaN);exported.tensor.memory.pages[0].cells.fill(0);
 assert.deepEqual(C.snapshotOwnedExecution(owner),initial);assert.throws(()=>C.snapshotOwnedExecution(owner,{candidate:true}),/CANDIDATE_MISSING/);
 for(const accept of [false,true])assert.throws(()=>C.settleOwnedExecution(owner,accept),/CANDIDATE_MISSING/);
 await C.runOwnedExecutionAsync(owner,'causal-train',{examples:rows});assert.deepEqual(C.snapshotOwnedExecution(owner,{candidate:true}),expected.model);
 C.settleOwnedExecution(owner,false);assert.deepEqual(C.snapshotOwnedExecution(owner),initial);
 await C.runOwnedExecutionAsync(owner,'causal-train',{examples:rows});C.settleOwnedExecution(owner,true);
 assert.deepEqual(C.snapshotOwnedExecution(owner),expected.model);
}finally{C.releaseOwnedExecution(owner);C.releaseOwnedExecution(sync);}
await assert.rejects(C.runOwnedExecutionAsync(owner,'causal-train',{examples:rows}),/EXECUTION_INVALID/);
""")

    def test_async_causal_owner_factory_rejects_original_aliases_and_cancel_without_creating_a_lease(self):
        self.run_js(r"""
const source=await tiny({factor:true,factorRank:2}),initial=C.cloneModel(source);
for(const alias of [model=>{model.scene.geometry.pointSpin=model.scene.geometry.localPositions;},
 model=>{assert.ok(model.tensor.memory.pages.length>1);model.tensor.memory.pages[1].cells=model.tensor.memory.pages[0].cells;}]){
 const bad=C.cloneModel(initial);alias(bad);let callbacks=0;
 assert.throws(()=>C.createOwnedCausalExecution(bad),/ALIAS/);
 await assert.rejects(C.createOwnedCausalExecutionAsync(bad,{shouldCancel:()=>{callbacks++;return false;}}),/ALIAS/);
 assert.equal(callbacks,0,'Original aliases are checked before capture or callbacks');
}
for(const at of [1,3]){let checks=0;
 await assert.rejects(C.createOwnedCausalExecutionAsync(source,{shouldCancel:()=>++checks>=at}),/GEOMETRIC_CANCELLED/);
 assert.deepEqual(source,initial);
}
await assert.rejects(C.createOwnedCausalExecutionAsync(source,{shouldCancel:true}),/CALLBACK_INVALID/);
const owner=await C.createOwnedCausalExecutionAsync(source);
try{assert.deepEqual(C.snapshotOwnedExecution(owner),initial);const running=C.growOwnedCausalSnapshotAsync(owner,{kind:'ffn',add:1});
 assert.throws(()=>C.snapshotOwnedExecution(owner),/EXECUTION_BUSY/);C.releaseOwnedExecution(owner);await assert.rejects(running,/GEOMETRIC_CANCELLED/);
}finally{C.releaseOwnedExecution(owner);}
assert.deepEqual(source,initial);
""")

    def test_owned_growth_snapshot_captures_settings_and_preserves_source_on_budget_occupied_and_closed(self):
        self.run_js(r"""
const source=await tiny({factor:true,factorRank:2}),initial=C.cloneModel(source),owner=C.createOwnedCausalExecution(source),
 growth={kind:'ffn',add:1,seed:7,featureRow:0},expected=await C.growCausalLanguageAsync(initial,growth),size=C.ownedExecutionArrayBytes(owner);
try{
 const requested={...growth};let callback=0,nested=null;
 const running=C.growOwnedCausalSnapshotAsync(owner,requested,{shouldCancel:()=>{
  callback++;requested.add=8;requested.seed=99;requested.featureRow=initial.language.ffn-1;
  if(!nested){nested=C.growOwnedCausalSnapshotAsync(owner,growth);nested.catch(()=>{});}return false;
 }});
 requested.kind='layer';assert.throws(()=>C.snapshotOwnedExecution(owner),/EXECUTION_BUSY/);
 const actual=await running;await assert.rejects(nested,/EXECUTION_BUSY/);assert.ok(callback>0);assert.deepEqual(actual.model,expected.model);
 assert.equal(C.ownedExecutionArrayBytes(owner),size);assert.deepEqual(C.snapshotOwnedExecution(owner),initial);
 const budget=await C.growOwnedCausalSnapshotAsync(owner,growth,{budgetMs:Number.MIN_VALUE});assert.deepEqual(budget,{status:'BUDGET',model:null});
 assert.deepEqual(C.snapshotOwnedExecution(owner),initial);assert.equal(C.ownedExecutionArrayBytes(owner),size);
 await assert.rejects(C.growOwnedCausalSnapshotAsync(owner,growth,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
 await C.runOwnedExecutionAsync(owner,'causal-train',{examples:rows});
 await assert.rejects(C.growOwnedCausalSnapshotAsync(owner,growth),/EXECUTION_BUSY/);C.settleOwnedExecution(owner,false);
 assert.deepEqual(C.snapshotOwnedExecution(owner),initial);
}finally{C.releaseOwnedExecution(owner);}
const occupied=C.cloneModel(initial);half(occupied,2*(occupied.language.offset+count(occupied)),1);
const blocked=C.createOwnedCausalExecution(occupied),before=C.cloneModel(occupied);
try{await assert.rejects(C.growOwnedCausalSnapshotAsync(blocked,growth),/GROWTH_OCCUPIED/);
 assert.deepEqual(C.snapshotOwnedExecution(blocked),before);assert.throws(()=>C.snapshotOwnedExecution(blocked,{candidate:true}),/CANDIDATE_MISSING/);
}finally{C.releaseOwnedExecution(blocked);}
const closing=C.createOwnedCausalExecution(initial),work=C.growOwnedCausalSnapshotAsync(closing,growth);C.releaseOwnedExecution(closing);
await assert.rejects(work,/GEOMETRIC_CANCELLED/);await assert.rejects(C.growOwnedCausalSnapshotAsync(closing,growth),/EXECUTION_INVALID/);
await assert.rejects(C.growOwnedCausalSnapshotAsync({},growth),/EXECUTION_INVALID/);
const other=C.createOwnedExecution(initial);try{await assert.rejects(C.growOwnedCausalSnapshotAsync(other,growth),/EXECUTION_INVALID/);}
finally{C.releaseOwnedExecution(other);}
assert.deepEqual(source,initial);
""")

    def test_owned_growth_snapshot_cancel_after_committed_weight_copy_preserves_every_source_page(self):
        self.run_js(r"""
const initial=await tiny({factor:true,factorRank:2}),url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
 anchor='await languageWrite(m,grown.weights,op);const admitted=await finishCausalOwnedAsync(m,op,owner);';
let text=await readFile(url,'utf8');assert.equal(text.split(anchor).length,2);
text=text.replace(anchor,'await languageWrite(m,grown.weights,op);globalThis.__ownedGrowthCommitted=true;op.check();const admitted=await finishCausalOwnedAsync(m,op,owner);')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const actual=await import('data:text/javascript;base64,'+Buffer.from(text).toString('base64')),owner=actual.createOwnedCausalExecution(initial),
 size=actual.ownedExecutionArrayBytes(owner);globalThis.__ownedGrowthCommitted=false;
try{
 await assert.rejects(actual.growOwnedCausalSnapshotAsync(owner,{kind:'ffn',add:1,seed:7},
  {shouldCancel:()=>globalThis.__ownedGrowthCommitted}),/GEOMETRIC_CANCELLED/);
 assert.equal(globalThis.__ownedGrowthCommitted,true);assert.deepEqual(actual.snapshotOwnedExecution(owner),initial);
 assert.equal(actual.ownedExecutionArrayBytes(owner),size);assert.throws(()=>actual.snapshotOwnedExecution(owner,{candidate:true}),/CANDIDATE_MISSING/);
 globalThis.__ownedGrowthCommitted=false;const recovered=await actual.growOwnedCausalSnapshotAsync(owner,{kind:'ffn',add:1,seed:7});
 assert.equal(recovered.status,'PASS');assert.deepEqual(actual.snapshotOwnedExecution(owner),initial);
}finally{actual.releaseOwnedExecution(owner);delete globalThis.__ownedGrowthCommitted;}
""")

    def test_owned_causal_rejected_full_six_domain_jobs_match_public_core_and_own_every_snapshot(self):
        self.run_js(r"""
let source=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),
 {width:16,layers:2,heads:2,ffn:42,context:32,factorRank:16,seed:42})).model,
 domains=O.CAUSAL_KNOWLEDGE_DOMAINS;
source=(await C.upgradeCausalTensorAsync(source)).model;
source.language.knowledgeAnchors=Object.fromEntries(domains.map(name=>[name,10]));
const initial=C.cloneModel(source),packet=O.causalKnowledgeDataset(O.initSession(),{round:1,context:32,examplesPerDomain:4}),
 opts={learningRate:.1,gradientStrategy:'domain-minnorm',budgetMs:15000},
 expected=await C.trainCausalKnowledgeAsync(initial,packet.train,{...opts,validationExamples:packet.validation}),
 owner=C.createOwnedCausalExecution(source),bytes=C.ownedExecutionArrayBytes(owner),
 receipt=value=>{const {model,cpuMs,...rest}=value;return rest;};
assert.equal(packet.train.length,24);assert.equal(packet.validation.length,12);assert.equal(expected.status,'PASS');
assert.deepEqual(Object.keys(owner),[]);assert.ok(bytes>0);
try{
 // The caller can change every formerly supplied buffer after seeding. The
 // retained lease and the public/private comparison still use that exact head.
 source.scene.geometry.localPositions.fill(NaN);source.tensor.memory.pages[0].cells.fill(0);
 source.language.knowledgeAnchors.language=0;
 for(let attempt=0;attempt<3;attempt++){
  const result=await C.runOwnedExecutionAsync(owner,'causal-train',{examples:packet.train,validationExamples:packet.validation},opts),candidate=C.snapshotOwnedExecution(owner,{candidate:true});
  assert.deepEqual(receipt(result),receipt(expected));assert.deepEqual(candidate,expected.model);
  assert.deepEqual(C.snapshotOwnedExecution(owner),initial,'A pending candidate never mutates its retained source');
  assert.equal(await C.assertCausalWorkDeltaAsync(initial,candidate),true);
  candidate.scene.geometry.localPositions.fill(NaN);candidate.tensor.memory.pages[0].cells.fill(0);
  candidate.language.knowledgeAnchors.language=0;result.before.groups.language.loss=0;
  assert.deepEqual(C.snapshotOwnedExecution(owner,{candidate:true}),expected.model,'Every candidate export owns all pages and anchors');
  C.settleOwnedExecution(owner,false);assert.deepEqual(C.snapshotOwnedExecution(owner),initial);
  assert.equal(C.ownedExecutionArrayBytes(owner),bytes,'Rejected drafts and their pages do not accumulate');
 }
 await C.runOwnedExecutionAsync(owner,'causal-train',{examples:packet.train,validationExamples:packet.validation},opts);C.settleOwnedExecution(owner,true);
 assert.deepEqual(C.snapshotOwnedExecution(owner),expected.model,'Only explicit core acceptance promotes the private candidate');
 const next=await C.trainCausalKnowledgeAsync(expected.model,packet.train,{...opts,validationExamples:packet.validation}),
  actual=await C.runOwnedExecutionAsync(owner,'causal-train',{examples:packet.train,validationExamples:packet.validation},opts);
 assert.deepEqual(receipt(actual),receipt(next));assert.deepEqual(C.snapshotOwnedExecution(owner,{candidate:true}),next.model);
 C.settleOwnedExecution(owner,false);assert.deepEqual(C.snapshotOwnedExecution(owner),expected.model);
}finally{C.releaseOwnedExecution(owner);}
""")

    def test_owned_causal_growth_preserves_partial_words_files_anchors_and_occupied_tail(self):
        self.run_js(r"""
for(const factor of [false,true]){
 let source=await tiny({factor,factorRank:2});
 if(!factor){const weights=C.readTensorTile(source,{row:0,column:0,rows:1,columns:count(source)}),
  payload=new Int16Array(weights.length+1);payload[0]=17;payload.set(weights,1);source.language.offset=1;
  source=C.writeTensorTile(source,{row:0,column:0,rows:1,columns:payload.length},payload);}
 const guest=C.attachGuest(source,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
  fileHandle=Paged.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
 try{Paged.write32(fileHandle,C.FILE_MEMORY_START,0x31534647);Paged.write32(fileHandle,C.FILE_MEMORY_START+4,1);}
 finally{Paged.releaseMemory(fileHandle);}
 source=C.detachGuest(guest);source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,10]));
 half(source,10*Paged.PAGE_BYTES+20,77);
 const initial=C.cloneModel(source),owner=C.createOwnedCausalExecution(source),size=C.ownedExecutionArrayBytes(owner);
 try{
  for(const growth of [{kind:'ffn',add:1,seed:7},{kind:'layer',add:1,seed:9}]){
   const grown=await C.growCausalLanguageAsync(initial,growth),expected=await C.trainCausalKnowledgeAsync(grown.model,rows),
    result=await C.runOwnedExecutionAsync(owner,'causal-grow-train',{examples:rows},{growth}),candidate=C.snapshotOwnedExecution(owner,{candidate:true});
   assert.deepEqual(candidate,expected.model);assert.deepEqual(result.before,expected.before);assert.deepEqual(result.after,expected.after);
   assert.deepEqual(result.growth,{...growth,beforeParameters:count(initial),afterParameters:count(grown.model)});
   assert.equal(await C.assertCausalWorkDeltaAsync(initial,candidate,{growth}),true);
   assert.deepEqual(C.snapshotOwnedExecution(owner),initial);assert.deepEqual(candidate.files,initial.files);
   candidate.files.pages[0].positions.fill(NaN);candidate.language.knowledgeAnchors.language=0;
   assert.deepEqual(C.snapshotOwnedExecution(owner,{candidate:true}),expected.model);
   C.settleOwnedExecution(owner,false);assert.equal(C.ownedExecutionArrayBytes(owner),size);
  }
 }finally{C.releaseOwnedExecution(owner);}
 const occupied=C.cloneModel(initial);half(occupied,2*(occupied.language.offset+count(occupied)),1);
 const blocked=C.createOwnedCausalExecution(occupied),before=plain(occupied);
 try{
  await assert.rejects(C.runOwnedExecutionAsync(blocked,'causal-grow-train',{examples:rows},{growth:{kind:'ffn',add:1}}),/GROWTH_OCCUPIED/);
  assert.equal(plain(C.snapshotOwnedExecution(blocked)),before);assert.equal(plain(occupied),before);
  assert.throws(()=>C.snapshotOwnedExecution(blocked,{candidate:true}),/CANDIDATE_MISSING/);
  const trained=await C.trainCausalKnowledgeAsync(occupied,rows);
  await C.runOwnedExecutionAsync(blocked,'causal-train',{examples:rows});
  assert.deepEqual(C.snapshotOwnedExecution(blocked,{candidate:true}),trained.model);C.settleOwnedExecution(blocked,false);
 }finally{C.releaseOwnedExecution(blocked);}
 assert.deepEqual(source,initial);
}
""")

    def test_owned_causal_cancel_busy_closed_and_read_only_roles_preserve_the_retained_head(self):
        self.run_js(r"""
const source=await tiny(),initial=C.cloneModel(source),owner=C.createOwnedCausalExecution(source),bytes=C.ownedExecutionArrayBytes(owner);
try{
 const input={examples:structuredClone(rows),validationExamples:structuredClone(rows)},expected=await C.trainCausalKnowledgeAsync(initial,rows,{validationExamples:rows});
 let phases=0;
 const running=C.runOwnedExecutionAsync(owner,'causal-train',input,{onGeometryPhase:event=>{
  phases++;event.scene.geometry.localPositions.fill(NaN);event.registerSample.positions.fill(NaN);
 }});
 input.examples[0].target='z';input.validationExamples[0].target='z';
 assert.throws(()=>C.snapshotOwnedExecution(owner),/EXECUTION_BUSY/);
 await assert.rejects(C.runOwnedExecutionAsync(owner,'causal-score',{examples:rows}),/EXECUTION_BUSY/);
 assert.throws(()=>C.settleOwnedExecution(owner,false),/CANDIDATE_MISSING/);
 await running;assert.ok(phases>0);assert.deepEqual(C.snapshotOwnedExecution(owner,{candidate:true}),expected.model);
 await assert.rejects(C.runOwnedExecutionAsync(owner,'causal-train',{examples:rows}),/EXECUTION_BUSY/);
 C.settleOwnedExecution(owner,false);
 let cancelAfterCommit=false;
 // Enter the real write path and cancel at its first post-commit tick. This
 // catches shallow tensor page sharing even after all register leases closed.
 const actualURL=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url);
 let instrumented=await readFile(actualURL,'utf8');
 const anchor='await languageWrite(m,trained.weights,op);m.language.steps++;';assert.ok(instrumented.includes(anchor));
 instrumented=instrumented.replace(anchor,'await languageWrite(m,trained.weights,op);globalThis.__ownedCausalCommitted=true;op.check();m.language.steps++;')
  .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,actualURL).href));
 const actual=await import('data:text/javascript;base64,'+Buffer.from(instrumented).toString('base64')),cancelled=actual.createOwnedCausalExecution(initial);
 try{
  globalThis.__ownedCausalCommitted=false;
  await assert.rejects(actual.runOwnedExecutionAsync(cancelled,'causal-train',{examples:rows},{shouldCancel:()=>{
   cancelAfterCommit=globalThis.__ownedCausalCommitted;return cancelAfterCommit;
  }}),/GEOMETRIC_CANCELLED/);
  assert.ok(cancelAfterCommit);assert.deepEqual(actual.snapshotOwnedExecution(cancelled),initial);
  assert.throws(()=>actual.snapshotOwnedExecution(cancelled,{candidate:true}),/CANDIDATE_MISSING/);
  await actual.runOwnedExecutionAsync(cancelled,'causal-train',{examples:rows});
  assert.deepEqual(actual.snapshotOwnedExecution(cancelled,{candidate:true}),expected.model);
  actual.settleOwnedExecution(cancelled,false);
 }finally{actual.releaseOwnedExecution(cancelled);delete globalThis.__ownedCausalCommitted;}
 const score=await C.scoreCausalKnowledgeAsync(initial,rows),scored=await C.runOwnedExecutionAsync(owner,'causal-score',{examples:rows}),
  derivative=await C.gradientCausalKnowledgeAsync(initial,rows[0]),derived=await C.runOwnedExecutionAsync(owner,'causal-gradient',{example:rows[0]});
 for(const [a,b] of [[score,scored],[derivative,derived]]){const {cpuMs:left,...x}=a,{cpuMs:right,...y}=b;assert.deepEqual(y,x);}
 const options={maxTokens:2,temperature:0,seed:7},generated=await C.generateCausalLanguageAsync(initial,'a',options),
  output=await C.runOwnedExecutionAsync(owner,'causal-generate',{prompt:'a'},options);
 assert.deepEqual(output.tokens,generated.tokens);assert.equal(output.text,generated.text);
 assert.throws(()=>C.snapshotOwnedExecution(owner,{candidate:true}),/CANDIDATE_MISSING/);
 await assert.rejects(C.runOwnedExecutionAsync(owner,'causal-apply',{examples:rows}),/GRADIENTS_INVALID/);
 assert.deepEqual(C.snapshotOwnedExecution(owner),initial);assert.equal(C.ownedExecutionArrayBytes(owner),bytes);
 const closeDuring=C.runOwnedExecutionAsync(owner,'causal-train',{examples:rows});C.releaseOwnedExecution(owner);
 await assert.rejects(closeDuring,/GEOMETRIC_CANCELLED|OWNED_EXECUTION_INVALID/);
 assert.throws(()=>C.snapshotOwnedExecution(owner),/OWNED_EXECUTION_INVALID/);
 await assert.rejects(C.runOwnedExecutionAsync({},'causal-score',{examples:rows}),/OWNED_EXECUTION_INVALID/);
 assert.equal(C.releaseOwnedExecution(owner),false);assert.deepEqual(source,initial);
}finally{C.releaseOwnedExecution(owner);}
""")

    def test_owned_causal_private_copy_skips_duplicate_admission_without_any_public_bypass(self):
        self.run_js(r"""
const source=await tiny(),url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url);
let core=await readFile(url,'utf8');
for(const [before,after] of [
 ['export async function cloneModelAsync(m,{shouldCancel}={}){','export async function cloneModelAsync(m,{shouldCancel}={}){globalThis.__causalAdmission.clones++;'],
 ['export function validateModel(m){','export function validateModel(m){globalThis.__causalAdmission.full++;']]){
 assert.ok(core.includes(before));core=core.replace(before,after);
}
core=core.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
globalThis.__causalAdmission={clones:0,full:0};
const actual=await import('data:text/javascript;base64,'+Buffer.from(core).toString('base64')),owner=actual.createOwnedCausalExecution(source);
try{
 globalThis.__causalAdmission={clones:0,full:0};
 await actual.runOwnedExecutionAsync(owner,'causal-train',{examples:rows});
 assert.deepEqual(globalThis.__causalAdmission,{clones:0,full:1},'Changed weights still receive a complete geometric admission');
 const first=actual.snapshotOwnedExecution(owner,{candidate:true}),second=actual.snapshotOwnedExecution(owner,{candidate:true});
 assert.deepEqual(first,second);assert.deepEqual(globalThis.__causalAdmission,{clones:0,full:1},'Cloning a private validated candidate does not decode it again');
 actual.settleOwnedExecution(owner,false);actual.snapshotOwnedExecution(owner);
 assert.deepEqual(globalThis.__causalAdmission,{clones:0,full:1});
 await actual.runOwnedExecutionAsync(owner,'causal-score',{examples:rows});
 assert.deepEqual(globalThis.__causalAdmission,{clones:0,full:1},'The unchanged private source admission is retained');
 await actual.trainCausalKnowledgeAsync(source,rows,{ownedExecution:owner,admitted:true});
 assert.equal(globalThis.__causalAdmission.clones,2,'Public calls keep both cooperative admission boundaries despite caller flags');
 const corrupt=C.cloneModel(source);corrupt.tensor.memory.pages[0].cells=new Uint32Array(1);
 await assert.rejects(actual.trainCausalKnowledgeAsync(corrupt,rows,{ownedExecution:owner,admitted:true}),/PAGED_PAGE_CELLS_INVALID/);
 assert.throws(()=>actual.createOwnedCausalExecution(corrupt),/PAGED_PAGE_CELLS_INVALID/);
 assert.equal(globalThis.__causalAdmission.clones,2,'Malformed public entries never gain a private owner proof');
 const exported=actual.snapshotOwnedExecution(owner);exported.tensor.memory.pages[0].cells.fill(0);
 assert.deepEqual(actual.snapshotOwnedExecution(owner),source);
}finally{actual.releaseOwnedExecution(owner);delete globalThis.__causalAdmission;}
""")

    def test_causal_norm_mask_changes_only_owned_norm_coordinates_and_matches_applied_gradients(self):
        self.run_js(r"""
for(const factorRank of [undefined,2]){
 let source=await tiny({factorRank});source=(await C.upgradeCausalTensorAsync(source)).model;
 const initial=C.cloneModel(source),weights=coefficients(source),map=weightLayout(source),norms=new Set();
 for(const part of [...map.blocks.flatMap(block=>[block.attentionNorm,block.ffnNorm]),map.finalNorm])
  for(let i=part.offset;i<part.offset+part.length;i++)norms.add(i);
 const options={gradientMask:'norm',learningRate:1},trained=await C.trainCausalKnowledgeAsync(source,rows,options),after=coefficients(trained.model);
 let changed=0;for(let i=0;i<weights.length;i++)if(weights[i]!==after[i]){changed++;assert.ok(norms.has(i),'Only norm cells may change under norm mask');}
 assert.ok(changed>0,'The norm path must perform a real learned coordinate update');
 assert.equal(await C.assertCausalWorkDeltaAsync(source,trained.model),true);
 const leaves=await Promise.all(rows.map(row=>C.gradientCausalKnowledgeAsync(source,row))),
  shards=leaves.map(({example,gradients,loss,answerLoss,accuracy,group})=>({example,gradients,loss,answerLoss,accuracy,group})),
  applied=await C.applyCausalKnowledgeGradientsAsync(source,rows,shards,options);
 assert.deepEqual(applied.model,trained.model);assert.deepEqual(applied.before,trained.before);assert.deepEqual(applied.after,trained.after);
 const ownedOptions={gradientMask:'norm',learningRate:1,shouldCancel:()=>{ownedOptions.gradientMask='all';return false;}},
  captured=await C.trainCausalKnowledgeAsync(source,rows,ownedOptions);
 assert.deepEqual(captured.model,trained.model,'The entry mask is captured before a caller callback');
 const all=await C.trainCausalKnowledgeAsync(source,rows,{gradientMask:'all'}),ordinary=await C.trainCausalKnowledgeAsync(source,rows);
 assert.deepEqual(all.model,ordinary.model);assert.deepEqual(all.before,ordinary.before);assert.deepEqual(all.after,ordinary.after);
 assert.equal(all.virtualTransitions,ordinary.virtualTransitions,'Default all retains the existing numerical and geometric path');
 assert.deepEqual(source,initial);
}
""")

    def test_causal_feature_growth_starts_function_preserving_then_learns_only_norm_and_new_outputs(self):
        self.run_js(r"""
for(const factorRank of [undefined,2]){
 const source=await tiny({factorRank}),initial=C.cloneModel(source),base={ffn:source.language.ffn,layers:source.language.layers},
  before=await C.scoreCausalKnowledgeAsync(source,rows);
 for(const growth of [{kind:'ffn',add:1,seed:7,featureRow:0},{kind:'layer',add:1,seed:9}]){
  const grown=await C.growCausalLanguageAsync(source,growth),score=await C.scoreCausalKnowledgeAsync(grown.model,rows),
   old=coefficients(grown.model),map=weightLayout(grown.model),allowed=new Set(),outputs=new Set();
  assert.equal(score.loss,before.loss,'Seeding a useful feature must preserve the initial function');
  assert.deepEqual(score.groups,before.groups);assert.equal(grown.featureRow,growth.featureRow);
  assert.equal(Object.hasOwn(grown,'featureRow'),Object.hasOwn(growth,'featureRow'));
  const mark=(set,first,length)=>{for(let i=first;i<first+length;i++)set.add(i);};
  for(const part of [...map.blocks.flatMap(block=>[block.attentionNorm,block.ffnNorm]),map.finalNorm])mark(allowed,part.offset,part.length);
  for(let b=0;b<map.blocks.length;b++){
   const block=map.blocks[b];
   if(growth.kind==='ffn'){
    const part=block.down;
    if(part.rank!==undefined)mark(outputs,part.rightOffset+base.ffn*part.rank,(part.columns-base.ffn)*part.rank);
    else for(let row=0;row<part.rows;row++)mark(outputs,part.offset+row*part.columns+base.ffn,part.columns-base.ffn);
   }else if(b>=base.layers)for(const part of [block.o,block.down])
    mark(outputs,part.rank===undefined?part.offset:part.leftOffset,part.rank===undefined?part.length:part.rows*part.rank);
  }
  for(const i of outputs){allowed.add(i);assert.equal(old[i],0,'New output coefficients start at zero');}
  const options={gradientMask:'norm-growth',growthBase:base,learningRate:1},trained=await C.trainCausalKnowledgeAsync(grown.model,rows,options),
   next=coefficients(trained.model);let changes=0,newActive=0;
  for(let i=0;i<old.length;i++)if(old[i]!==next[i]){changes++;assert.ok(allowed.has(i),'Every old non-norm coefficient remains exact');if(outputs.has(i))newActive++;}
  assert.ok(changes>0);assert.ok(newActive>0,'The added parameter capacity must learn actual nonzero output coordinates');
  assert.ok(trained.activatedGrowthOutputs>0,'The quantized new output must have a nonzero effective projection');
  assert.equal(await C.assertCausalWorkDeltaAsync(source,trained.model,{growth,activatedGrowthOutputs:trained.activatedGrowthOutputs}),true);
  await assert.rejects(C.assertCausalWorkDeltaAsync(source,trained.model,{growth,activatedGrowthOutputs:trained.activatedGrowthOutputs+1}),/CAUSAL_WORK_CHANGED/);
  if(factorRank!==undefined){
   const hollow=C.cloneModel(trained.model);
   for(let b=0;b<map.blocks.length;b++){
    if(growth.kind==='layer'&&b<base.layers)continue;
    for(const part of growth.kind==='ffn'?[map.blocks[b].down]:[map.blocks[b].o,map.blocks[b].down])
     for(let i=0;i<part.rows*part.rank;i++)half(hollow,2*(hollow.language.offset+part.leftOffset+i),0);
   }
   assert.equal(await C.assertCausalWorkDeltaAsync(source,hollow,{growth,activatedGrowthOutputs:0}),true,
    'Nonzero right factors with zero left dots are not active generated outputs');
   await assert.rejects(C.assertCausalWorkDeltaAsync(source,hollow,{growth,activatedGrowthOutputs:trained.activatedGrowthOutputs}),/CAUSAL_WORK_CHANGED/);
  }
  const owner=C.createOwnedCausalExecution(source);
  try{
   const result=await C.runOwnedExecutionAsync(owner,'causal-grow-train',{examples:rows},{growth,gradientMask:'norm-growth',learningRate:1});
   assert.deepEqual(C.snapshotOwnedExecution(owner,{candidate:true}),trained.model);
   assert.equal(result.activatedGrowthOutputs,trained.activatedGrowthOutputs);
   assert.deepEqual(result.after,trained.after);assert.deepEqual(result.growth,{...growth,beforeParameters:count(source),afterParameters:count(grown.model)});
   C.settleOwnedExecution(owner,false);assert.deepEqual(C.snapshotOwnedExecution(owner),source);
  }finally{C.releaseOwnedExecution(owner);}
 }
 assert.deepEqual(source,initial);
}
""")

    def test_exported_growth_output_counter_matches_independent_effective_matrix_products(self):
        self.run_js(r"""
const drain=iterator=>{let next;do{next=iterator.next();}while(!next.done);return next.value;};
for(const shape of [{width:8,ffn:10},{width:8,ffn:10,factorRank:2},{width:16,ffn:9,factorRank:16}])
 for(const kind of ['ffn','layer']){
 const c=L.config({layers:kind==='layer'?2:1,heads:2,context:8,...shape}),base={ffn:kind==='ffn'?c.ffn-1:c.ffn,layers:kind==='layer'?1:c.layers},
  map=L.layout(c),weights=new Int16Array(map.parameterCount),allowed=new Set(),parts=[];
 for(let b=0;b<map.blocks.length;b++){
  if(kind==='layer'&&b<base.layers)continue;
  for(const p of kind==='ffn'?[map.blocks[b].down]:[map.blocks[b].o,map.blocks[b].down]){
   const first=kind==='ffn'?base.ffn:0;parts.push({p,first});
   if(p.rank===undefined)for(let r=0;r<p.rows;r++)for(let col=first;col<p.columns;col++){
    const at=p.offset+r*p.columns+col;weights[at]=(r+col)%3?32767:0;allowed.add(at);
   }else{
    for(let r=0;r<p.rows;r++)for(let k=0;k<p.rank;k++){
     const at=p.leftOffset+r*p.rank+k;weights[at]=r%3===0?0:k%2?-32768:32767;allowed.add(at);
    }
    for(let col=first;col<p.columns;col++)for(let k=0;k<p.rank;k++){
     const at=p.rightOffset+col*p.rank+k;weights[at]=col%3===0?0:k%2?32767:-32768;allowed.add(at);
    }
   }
  }
 }
 const before=weights.slice(),reads=[];let expected=0;
 for(const {p,first} of parts)for(let r=0;r<p.rows;r++)for(let col=first;col<p.columns;col++){
  let value=p.rank===undefined?BigInt(weights[p.offset+r*p.columns+col]):0n;
  if(p.rank!==undefined)for(let k=0;k<p.rank;k++)value+=BigInt(weights[p.leftOffset+r*p.rank+k])*BigInt(weights[p.rightOffset+col*p.rank+k]);
  expected+=Number(value!==0n);
 }
 const actual=drain(C.causalGrowthOutputCount(c,base,index=>{assert.ok(allowed.has(index));reads.push(index);return weights[index];}));
 assert.equal(actual,expected,'Count effective signed16 matrix outputs, not nonzero factors');
 assert.equal(reads.length,allowed.size);assert.equal(new Set(reads).size,reads.length,'Each required geometric coefficient is observed once');
 assert.deepEqual(weights,before);
 if(c.factorRank!==undefined){
  weights.fill(0);
  for(const {p,first}of parts){weights[p.leftOffset]=1;weights[p.leftOffset+1]=1;
   weights[p.rightOffset+first*p.rank]=1;weights[p.rightOffset+first*p.rank+1]=-1;}
  assert.equal(drain(C.causalGrowthOutputCount(c,base,index=>weights[index])),0,'Nonzero factor halves can cancel to an exactly zero output');
  for(const {p,first}of parts)weights[p.rightOffset+first*p.rank+1]=1;
  assert.equal(drain(C.causalGrowthOutputCount(c,base,index=>weights[index])),parts.length);
  for(const {p}of parts)weights.fill(0,p.leftOffset,p.rightOffset);
  assert.equal(drain(C.causalGrowthOutputCount(c,base,index=>weights[index])),0,'Nonzero right factors with zero left factors provide no active output');
 }
}
""")

    def test_growth_output_counter_captures_config_and_base_before_iteration_and_rejects_bad_readers(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:10,context:8,factorRank:2}),base={ffn:9,layers:1},map=L.layout(c),weights=new Int16Array(map.parameterCount),
 p=map.blocks[0].down,drain=iterator=>{let next;do{next=iterator.next();}while(!next.done);return next.value;};
weights[p.leftOffset]=2;weights[p.rightOffset+base.ffn*p.rank]=3;
const original=weights.slice(),iterator=C.causalGrowthOutputCount(c,base,index=>weights[index]);
c.ffn=4096;base.ffn=4096;
assert.equal(drain(iterator),1);assert.deepEqual(weights,original);
const valid=L.config({width:8,layers:1,heads:2,ffn:10,context:8,factorRank:2});let reads=0;
for(const malformed of [null,{}, {ffn:10,layers:1},{ffn:11,layers:1},{ffn:9,layers:0},{ffn:9,layers:1,foreign:1}])
 assert.throws(()=>C.causalGrowthOutputCount(valid,malformed,()=>{reads++;return 0;}),/GROWTH_BASE_INVALID/);
for(const reader of [null,{},0,'read'])assert.throws(()=>C.causalGrowthOutputCount(valid,{ffn:9,layers:1},reader),/GEOMETRIC_CALLBACK_INVALID/);
assert.equal(reads,0);
for(const value of [NaN,Infinity,-32769,32768,.5,undefined])
 assert.throws(()=>drain(C.causalGrowthOutputCount(valid,{ffn:9,layers:1},()=>value)),/GEOMETRIC_LANGUAGE_COEFFICIENT_INVALID/);
assert.throws(()=>drain(C.causalGrowthOutputCount(valid,{ffn:9,layers:1},()=>{throw Error('READ_FAULT');})),/READ_FAULT/);
""")

    def test_growth_output_counter_yields_before_a_large_factor_observation_completes(self):
        self.run_js(r"""
const c=L.config({width:64,layers:2,heads:8,ffn:128,context:8,factorRank:8}),base={ffn:127,layers:2};let reads=0;
const iterator=C.causalGrowthOutputCount(c,base,()=>{reads++;return 1;}),first=iterator.next();
assert.equal(first.done,false);assert.ok(reads>0&&reads<=256,'Large observations retain bounded cancellation turns');
const before=reads;iterator.return();assert.equal(iterator.next().done,true);assert.equal(reads,before);
""")

    def test_causal_mask_and_feature_options_reject_unbound_growth_without_callbacks_or_source_changes(self):
        self.run_js(r"""
const source=await tiny(),initial=C.cloneModel(source),owner=C.createOwnedCausalExecution(source),base={ffn:source.language.ffn,layers:source.language.layers};
let callbacks=0;const shouldCancel=()=>{callbacks++;return false;};
try{
 for(const options of [{gradientMask:'bad'},{gradientMask:'norm-growth'},
  {gradientMask:'norm',growthBase:base},{gradientMask:'norm-growth',growthBase:base},
  {gradientMask:'norm-growth',growthBase:{ffn:7,layers:1}},
  {gradientMask:'norm-growth',growthBase:{...base,foreign:1}}])
  await assert.rejects(C.trainCausalKnowledgeAsync(source,rows,{...options,shouldCancel}),/GRADIENT_MASK_INVALID|GROWTH_BASE_INVALID/);
 await assert.rejects(C.runOwnedExecutionAsync(owner,'causal-train',{examples:rows},{gradientMask:'norm-growth',shouldCancel}),/GROWTH_BASE_INVALID/);
 await assert.rejects(C.runOwnedExecutionAsync(owner,'causal-grow-train',{examples:rows},
  {gradientMask:'norm-growth',growthBase:base,growth:{kind:'ffn',add:1},shouldCancel}),/GROWTH_BASE_INVALID/);
 for(const featureRow of [-1,source.language.ffn,1.5,undefined])
  await assert.rejects(C.growCausalLanguageAsync(source,{kind:'ffn',add:1,featureRow},{shouldCancel}),/GROWTH_FEATURE_INVALID/);
 await assert.rejects(C.growCausalLanguageAsync(source,{kind:'layer',add:1,featureRow:0},{shouldCancel}),/GROWTH_FEATURE_INVALID/);
 await assert.rejects(C.assertCausalWorkDeltaAsync(source,source,{activatedGrowthOutputs:0}),/CAUSAL_WORK_CHANGED/);
 assert.equal(callbacks,0,'Malformed masks/base/feature bounds fail before work or callbacks');
 assert.deepEqual(C.snapshotOwnedExecution(owner),source);assert.deepEqual(source,initial);
}finally{C.releaseOwnedExecution(owner);}
""")

    def test_private_register_page_generations_preserve_shared_halfwords_and_revocation(self):
        self.run_js(r"""
const url=new URL('./qml/components/engine/RelationCloudGeometricRegisters.js',import.meta.url),
 owned=new WeakSet(),memory=Paged.createMemory({byteLength:16*Paged.PAGE_BYTES,fixedCloud:0}),
 pose={centers:new Float32Array(27),frames:new Float32Array(81)};
for(let cloud=0;cloud<9;cloud++)for(let axis=0;axis<3;axis++)pose.frames[cloud*9+axis*4]=1;
// Test-owned memory exercises the private generation mechanism separately
// from Core's real opaque-owner lease/lifecycle test below. No production
// option can provide or replace this read-only predicate.
globalThis.__privateRegisterTest={owned};owned.add(memory);
let text=await readFile(url,'utf8');const anchor="import {isOwnedCausalRegisterMemory} from './RelationCloudGeometricComputer.js';";
assert.equal(text.split(anchor).length,2);
text=text.replace(anchor,'const isOwnedCausalRegisterMemory=memory=>globalThis.__privateRegisterTest.owned.has(memory);')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const R=await import('data:text/javascript;base64,'+Buffer.from(text).toString('base64')),
 bridge=R.createRegisterBridge({memory,pose,weightOffset:0,weightCount:4,maxBytes:8*Paged.PAGE_BYTES,maxCacheBytes:4*Paged.PAGE_BYTES}),
 drain=generator=>{let step;do{step=generator.next();}while(!step.done);return step.value;};
try{
 let {a}=drain(bridge.transition('A','leave',{a:Uint16Array.of(11)}));
 ({a}=drain(bridge.transition('A','enter',{a})));assert.equal(a[0],11);
 assert.ok(bridge.stats().privateWitnessCells>0);assert.equal(bridge.stats().cacheCellsRead,0);
 const {b}=drain(bridge.transition('B','leave',{b:Uint16Array.of(22)}));
 ({a}=drain(bridge.transition('A','enter',{a})));assert.equal(a[0],11);
 assert.ok(bridge.stats().cacheMisses>0,'A shared-cell neighbour store invalidates its old witness');
 assert.equal(drain(bridge.transition('B','enter',{b})).b[0],22);
 drain(bridge.transition('C','leave',{c:Float64Array.of(-.5)}));
 const before=bridge.stats();({a}=drain(bridge.transition('A','enter',{a})));const checked=bridge.stats();
 assert.equal(a[0],11);assert.ok(checked.cacheCellsRead>before.cacheCellsRead);
 assert.equal(checked.cacheMisses,before.cacheMisses,'A disjoint store in the same page can refresh an unchanged exact witness');
 ({a}=drain(bridge.transition('A','enter',{a})));assert.equal(bridge.stats().cacheCellsRead,checked.cacheCellsRead);
 owned.delete(memory);memory.pages[0].cells[0]^=1;
 ({a}=drain(bridge.transition('A','enter',{a})));assert.notEqual(a[0],11,'Revocation restores current cell observation');
}finally{bridge.close();delete globalThis.__privateRegisterTest;}
assert.equal(memory.pages.length,0);assert.equal(bridge.stats().closed,true);
""")

    def test_private_causal_register_lease_is_revoked_before_close_failure_cancel_and_export(self):
        self.run_js(r"""
const source=await tiny(),initial=C.cloneModel(source),url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
 registerURL=new URL('./RelationCloudGeometricRegisters.js',url).href,
 asURL=value=>'data:text/javascript;base64,'+Buffer.from(value).toString('base64');
let core=await readFile(url,'utf8');
const shim='import {createRegisterBridge as actual} from '+JSON.stringify(registerURL)+';export function createRegisterBridge(options){'
 +'const p=globalThis.__causalLeaseProbe,m=options.memory;p.memories.push(m);p.entries.push(p.has(m));'
 +'if(p.failConstruction)throw Error("LEASE_CONSTRUCTION_TEST");const bridge=actual(options);'
 +'return {...bridge,close(){p.beforeClose.push(p.has(m));const result=bridge.close();if(p.failClose)throw Error("LEASE_CLOSE_TEST");return result;}};}';
core=core.replace("import {createRegisterBridge} from './RelationCloudGeometricRegisters.js';",'import {createRegisterBridge} from '+JSON.stringify(asURL(shim))+';')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const actual=await import(asURL(core)),probe=globalThis.__causalLeaseProbe={has:actual.isOwnedCausalRegisterMemory,
 memories:[],entries:[],beforeClose:[],failConstruction:false,failClose:false},owner=actual.createOwnedCausalExecution(source);
try{
 assert.equal(probe.has(source.tensor.memory),false);assert.equal(probe.has(actual.snapshotOwnedExecution(owner).tensor.memory),false);
 await actual.runOwnedExecutionAsync(owner,'causal-train',{examples:rows},{onGeometryPhase:event=>{
  assert.ok(probe.has(probe.memories.at(-1)));assert.equal(probe.has(event.scene.geometry),false);
 }});
 assert.ok(probe.entries.length>0&&probe.entries.every(Boolean));assert.ok(probe.beforeClose.every(value=>value===false));
 assert.ok(probe.memories.every(memory=>!probe.has(memory)));
 const candidate=actual.snapshotOwnedExecution(owner,{candidate:true});assert.equal(probe.has(candidate.tensor.memory),false);
 actual.settleOwnedExecution(owner,false);assert.deepEqual(actual.snapshotOwnedExecution(owner),initial);
 probe.failConstruction=true;
 await assert.rejects(actual.runOwnedExecutionAsync(owner,'causal-train',{examples:rows}),/LEASE_CONSTRUCTION_TEST/);
 assert.ok(probe.memories.every(memory=>!probe.has(memory)));assert.deepEqual(actual.snapshotOwnedExecution(owner),initial);
 probe.failConstruction=false;probe.failClose=true;
 await assert.rejects(actual.runOwnedExecutionAsync(owner,'causal-train',{examples:rows}),/LEASE_CLOSE_TEST/);
 assert.ok(probe.memories.every(memory=>!probe.has(memory)));assert.deepEqual(actual.snapshotOwnedExecution(owner),initial);
 probe.failClose=false;probe.entries=[];
 await actual.scoreCausalKnowledgeAsync(source,rows);
 assert.ok(probe.entries.length>0&&probe.entries.every(value=>value===false),'A generic public operation cannot acquire the private register lease');
 const cancelled=actual.runOwnedExecutionAsync(owner,'causal-train',{examples:rows},{onGeometryPhase:()=>{
  const memory=probe.memories.at(-1);assert.equal(probe.has(memory),true);
  actual.releaseOwnedExecution(owner);assert.equal(probe.has(memory),false,'Release revokes before the suspended operation resumes');
 }});
 await assert.rejects(cancelled,/GEOMETRIC_CANCELLED|OWNED_EXECUTION_INVALID/);
 assert.ok(probe.memories.every(memory=>!probe.has(memory)));assert.deepEqual(source,initial);
}finally{actual.releaseOwnedExecution(owner);delete globalThis.__causalLeaseProbe;}
""")

    def test_owned_causal_admission_matches_full_models_and_descriptions_across_real_growth_and_archives(self):
        self.run_js(r"""
let partial=(await C.enableCausalLanguageAsync(C.attachTensor(C.createModel(installation(128),vocab,{hidden:5,seed:42}),
 {rows:1025,columns:512}),{...config,ffn:73,seed:42})).model;
const partialWeights=coefficients(partial);partial.language.offset=520192;
partial=C.writeTensorTile(partial,{row:1016,column:0,rows:8,columns:512},partialWeights);
let odd=await tiny();const oddWeights=coefficients(odd),oddPayload=new Int16Array(oddWeights.length+26);
oddPayload[0]=17;oddPayload.set(oddWeights,1);oddPayload[oddPayload.length-1]=31;odd.language.offset=1;
odd=C.writeTensorTile(odd,{row:0,column:0,rows:1,columns:oddPayload.length},oddPayload);
const sources=[await tiny(),await tiny({factor:true,factorRank:2}),C.attachProgram(await tiny(),Uint32Array.of(0x00100073),{ramBytes:256}),partial,odd];
for(let source of sources){
 const guest=C.attachGuest(source,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
  files=Paged.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
 try{Paged.write32(files,C.FILE_MEMORY_START,0x31534647);Paged.write32(files,C.FILE_MEMORY_START+4,1);}finally{Paged.releaseMemory(files);}
 source=C.detachGuest(guest);source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,10]));
 const original=C.cloneModel(source),owner=C.createOwnedCausalExecution(source),size=C.ownedExecutionArrayBytes(owner),
  trained=await C.trainCausalKnowledgeAsync(source,rows),reference=await C.admitModelAsync(trained.model);
 try{
  assert.equal(await C.assertCausalWorkDeltaAsync(source,reference.model),true);
  const actual=await C.admitOwnedSnapshotAsync(owner,trained.model);
  assert.deepEqual(actual.model,reference.model);assert.deepEqual(actual.description,reference.description);
  actual.model.scene.geometry.localPositions.fill(NaN);actual.model.tensor.memory.pages[0].cells.fill(0);
  actual.model.language.knowledgeAnchors.language=0;actual.description.language.parameterCount=0;
  assert.deepEqual((await C.admitOwnedSnapshotAsync(owner,trained.model)).description,reference.description);
  assert.deepEqual(C.snapshotOwnedExecution(owner),original);assert.equal(C.ownedExecutionArrayBytes(owner),size);
  const growth={kind:'ffn',add:1,seed:7,featureRow:0},grown=await C.growCausalLanguageAsync(source,growth),
   candidate=await C.trainCausalKnowledgeAsync(grown.model,rows,{gradientMask:'norm-growth',growthBase:{ffn:source.language.ffn,layers:source.language.layers},learningRate:1}),
   full=await C.admitModelAsync(candidate.model),options={growth,activatedGrowthOutputs:candidate.activatedGrowthOutputs};
  assert.equal(await C.assertCausalWorkDeltaAsync(source,full.model,options),true);
  const admitted=await C.admitOwnedSnapshotAsync(owner,candidate.model,options);
  assert.deepEqual(admitted.model,full.model);assert.deepEqual(admitted.description,full.description);
  assert.deepEqual(admitted.description,C.describe(admitted.model));
  if(source.language.offset%2){
   for(const address of [0,2*(source.language.offset+count(candidate.model))]){
    const corrupt=C.cloneModel(candidate.model);half(corrupt,address,99);
    await assert.rejects((async()=>{const value=await C.admitModelAsync(corrupt);await C.assertCausalWorkDeltaAsync(source,value.model,options);})(),/CAUSAL_WORK_CHANGED/);
    await assert.rejects(C.admitOwnedSnapshotAsync(owner,corrupt,options),/CAUSAL_WORK_CHANGED/);
   }
  }
  if(source.tensor.rows===1025){assert.equal(count(source),4096);assert.equal(count(candidate.model),4120);
   assert.equal(candidate.model.tensor.memory.pages.length,source.tensor.memory.pages.length+1);
   assert.equal(admitted.description.geometryBytes,C.describe(source).geometryBytes+Paged.PAGE_BYTES);
   const corrupt=C.cloneModel(candidate.model);corrupt.tensor.memory.pages.at(-1).cells[1023]^=1;
   await assert.rejects(C.admitModelAsync(corrupt),/PAGED_PADDING_INVALID/);
   await assert.rejects(C.admitOwnedSnapshotAsync(owner,corrupt,options),/PAGED_PADDING_INVALID/);
  }
  assert.deepEqual(C.snapshotOwnedExecution(owner),original);assert.equal(C.ownedExecutionArrayBytes(owner),size);
 }finally{C.releaseOwnedExecution(owner);}
 assert.deepEqual(source,original);
}
""")

    def test_owned_causal_admission_rejects_the_same_primary_archive_tensor_anchor_and_growth_forgeries(self):
        self.run_js(r"""
let source=await tiny({factorRank:2});source=(await C.upgradeCausalTensorAsync(source)).model;
const guest=C.attachGuest(source,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
 file=Paged.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
try{Paged.write32(file,C.FILE_MEMORY_START,0x31534647);Paged.write32(file,C.FILE_MEMORY_START+4,1);}finally{Paged.releaseMemory(file);}
source=C.detachGuest(guest);source.scene.geometry.cloudSpin.fill(0);source.scene.geometry.cloudOrbit.fill(0);
source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,10]));C.validateModel(source);
const initial=C.cloneModel(source),trained=(await C.trainCausalKnowledgeAsync(source,rows)).model,owner=C.createOwnedCausalExecution(source),
 changes=[m=>{m.scene.geometry.localPositions[0]+=.001;},m=>{m.scene.time+=.1;},
  m=>{m.scene.geometry.cloudOrbit=m.scene.geometry.cloudSpin;},m=>{m.files.pages[0].positions[0]+=.001;},
  m=>{m.language.knowledgeAnchors.language=.5;},m=>{m.language.seed++;},m=>{m.language.steps++;},m=>{m.language.offset++;},
  m=>{m.vocab[1]='x';},m=>{m.tensor.memory.fixedCloud=(m.tensor.memory.fixedCloud+1)%9;},
  m=>half(m,2*(m.language.offset+count(m)),77),m=>{half(m,10*Paged.PAGE_BYTES,77);half(m,10*Paged.PAGE_BYTES,0);},
  m=>{m.tensor.memory.pages[0].cells=new Uint32Array(1);},m=>{m.tensor.memory.pages.reverse();},
  m=>{m.language.foreign=true;},m=>{m.foreign=true;}];
try{
 for(const change of changes){const corrupt=C.cloneModel(trained);change(corrupt);
  await assert.rejects((async()=>{const full=await C.admitModelAsync(corrupt);await C.assertCausalWorkDeltaAsync(source,full.model);})());
  await assert.rejects(C.admitOwnedSnapshotAsync(owner,corrupt));
  assert.deepEqual(C.snapshotOwnedExecution(owner),initial);
 }
 const growth={kind:'ffn',add:1,seed:7,featureRow:0},grown=await C.growCausalLanguageAsync(source,growth),
  candidate=await C.trainCausalKnowledgeAsync(grown.model,rows,{gradientMask:'norm-growth',growthBase:{ffn:source.language.ffn,layers:source.language.layers},learningRate:1});
 for(const options of [{},{growth:{...growth,add:2}},{growth:{...growth,featureRow:source.language.ffn}},
  {growth,activatedGrowthOutputs:candidate.activatedGrowthOutputs+1}]){
  await assert.rejects((async()=>{const full=await C.admitModelAsync(candidate.model);await C.assertCausalWorkDeltaAsync(source,full.model,options);})());
  await assert.rejects(C.admitOwnedSnapshotAsync(owner,candidate.model,options));
 }
 const occupied=C.cloneModel(source);half(occupied,2*(source.language.offset+count(source)),1);
 const blocked=C.createOwnedCausalExecution(occupied);
 try{await assert.rejects(C.admitOwnedSnapshotAsync(blocked,candidate.model,{growth}),/CAUSAL_WORK_CHANGED/);
  assert.deepEqual(C.snapshotOwnedExecution(blocked),occupied);}finally{C.releaseOwnedExecution(blocked);}
 assert.deepEqual((await C.admitOwnedSnapshotAsync(owner,trained)).model,trained);assert.deepEqual(source,initial);
}finally{C.releaseOwnedExecution(owner);}
""")

    def test_owned_causal_admission_owns_inputs_before_callbacks_and_releases_budget_cancel_and_closed_handles(self):
        self.run_js(r"""
const source=await tiny(),initial=C.cloneModel(source),candidate=(await C.trainCausalKnowledgeAsync(source,rows)).model,
 owner=C.createOwnedCausalExecution(source),wire=C.cloneModel(candidate);let callbacks=0;
try{
 const actual=await C.admitOwnedSnapshotAsync(owner,wire,{shouldCancel:()=>{callbacks++;wire.scene.geometry.localPositions.fill(NaN);wire.tensor.memory.pages[0].cells.fill(0);return false;}});
 assert.ok(callbacks>0);assert.deepEqual(actual.model,candidate);assert.deepEqual(actual.description,C.describe(candidate));
 let tick=0;await assert.rejects(C.admitOwnedSnapshotAsync(owner,candidate,{budgetMs:1,now:()=>++tick}),/GEOMETRIC_BUDGET_EXCEEDED/);
 assert.deepEqual(C.snapshotOwnedExecution(owner),initial);
 const pending=C.admitOwnedSnapshotAsync(owner,candidate);
 assert.throws(()=>C.snapshotOwnedExecution(owner),/EXECUTION_BUSY/);
 await assert.rejects(C.admitOwnedSnapshotAsync(owner,candidate),/EXECUTION_BUSY/);
 await pending;assert.deepEqual(C.snapshotOwnedExecution(owner),initial);
}finally{C.releaseOwnedExecution(owner);}
globalThis.__deltaLeases=new Set();
try{
 const core=await trackedCore('leases'),owned=core.createOwnedCausalExecution(initial);let sawLeases=false;
 try{
  await assert.rejects(core.admitOwnedSnapshotAsync(owned,candidate,{shouldCancel:()=>{
   if(globalThis.__deltaLeases.size>=2){sawLeases=true;return true;}return false;
  }}),/GEOMETRIC_CANCELLED/);
  assert.ok(sawLeases);assert.equal(globalThis.__deltaLeases.size,0);assert.deepEqual(core.snapshotOwnedExecution(owned),initial);
  assert.deepEqual((await core.admitOwnedSnapshotAsync(owned,candidate)).model,candidate);assert.equal(globalThis.__deltaLeases.size,0);
  const pending=core.admitOwnedSnapshotAsync(owned,candidate);core.releaseOwnedExecution(owned);
  await assert.rejects(pending,/GEOMETRIC_CANCELLED|OWNED_STATE_INVALID/);assert.equal(globalThis.__deltaLeases.size,0);
  await assert.rejects(core.admitOwnedSnapshotAsync(owned,candidate),/OWNED_EXECUTION_INVALID/);
  await assert.rejects(core.admitOwnedSnapshotAsync({},candidate),/OWNED_EXECUTION_INVALID/);
 }finally{core.releaseOwnedExecution(owned);}
}finally{delete globalThis.__deltaLeases;}
assert.deepEqual(source,initial);
""")

    def test_gradient_transport_capacity_accepts_real_small_dense_and_factor_packets_without_cloning(self):
        self.run_js(r"""
const {causalGradientTransportFits,checkCausalComputeRequest}=await import('./qml/components/engine/RelationCloudValidationClient.js'),
 options={learningRate:.1,budgetMs:15000,geometryHz:60};
for(const factorRank of [undefined,2]){
 const source=await tiny({factorRank}),before=plain(source),
  leaves=await Promise.all(rows.map(row=>C.gradientCausalKnowledgeAsync(source,row))),
  shards=leaves.map(({example,gradients,loss,answerLoss,accuracy,group})=>({example,gradients,loss,answerLoss,accuracy,group})),
  actualClone=globalThis.structuredClone,actualFloat64=globalThis.Float64Array;let clones=0,allocatedElements=0;
 try{
  globalThis.structuredClone=(...args)=>{clones++;return actualClone(...args);};
  globalThis.Float64Array=new Proxy(actualFloat64,{construct(target,args){
   allocatedElements+=typeof args[0]==='number'?args[0]:args[0]?.length??0;return Reflect.construct(target,args);
  }});
  assert.equal(causalGradientTransportFits(source,rows,rows,options),true);
  assert.equal(causalGradientTransportFits(source,rows,rows,{...options,gradientStrategy:'domain-minnorm',gradientMask:'norm'}),true,
   'raw derivative leaves stay unmasked; the one reducer owns the constrained update');
  assert.equal(clones,0);assert.equal(allocatedElements,0,'capacity planning must not allocate a real gradient batch');
 }finally{globalThis.structuredClone=actualClone;globalThis.Float64Array=actualFloat64;}
 assert.equal(checkCausalComputeRequest('causal-apply',source,{examples:rows,shards,validationExamples:rows},options),true);
 assert.equal(plain(source),before);C.validateModel(source);
}
""")

    def test_gradient_transport_capacity_includes_near_full_source_and_owned_row_envelope(self):
        self.run_js(r"""
const {causalGradientTransportFits,checkCausalComputeRequest}=await import('./qml/components/engine/RelationCloudValidationClient.js'),
 source=await tiny(),options={learningRate:.1,budgetMs:15000,geometryHz:60},
 examples=Array.from({length:32},(_,i)=>({group:'language',input:'r'+i,target:'bc'})),
 shards=examples.map(example=>({example:{...example},gradients:new Float64Array(count(source)),loss:0,answerLoss:0,accuracy:0,group:example.group})),
 retained=source.tensor.memory.pages.slice(),first=retained.at(-1).index+1,
 extra=Array.from({length:4100},(_,i)=>({index:first+i,cells:new Uint32Array(Paged.WORDS_PER_PAGE)})),
 select=n=>{source.tensor.memory.pages=retained.concat(extra.slice(0,n));},
 applyFits=n=>{select(n);try{return checkCausalComputeRequest('causal-apply',source,
  {examples,shards,validationExamples:examples},options);}catch(error){if(error.code==='GEOMETRIC_COMPUTE_QUEUE_OVERFLOW')return false;throw error;}};
// Every packed coordinate cell is a valid geometric address. These pages are
// unrelated general tensor state, retained beside the actual tiny decoder.
select(extra.length);C.validateModel(source);
assert.equal(applyFits(0),true);assert.equal(applyFits(extra.length),false);
let low=0,high=extra.length;
while(high-low>1){const middle=Math.floor((low+high)/2);if(applyFits(middle))low=middle;else high=middle;}
const gradientBytes=shards.reduce((sum,shard)=>sum+shard.gradients.byteLength,0);
assert.ok(gradientBytes<C.MAX_CAUSAL_GRADIENT_BYTES);assert.ok(low*Paged.PAGE_BYTES>12*1024*1024);
for(const [pages,expected] of [[low,true],[high,false]]){
 select(pages);const beforePages=source.tensor.memory.pages.length;
 assert.equal(checkCausalComputeRequest('causal-gradient',source,{example:examples[0]},options),true,
  'an individual leaf still fits on both sides of the complete apply boundary');
 assert.equal(causalGradientTransportFits(source,examples,examples,options),expected,
  'the planner must agree with the real apply envelope containing separately owned receipt rows');
 assert.equal(applyFits(pages),expected);assert.equal(source.tensor.memory.pages.length,beforePages);
}
assert.equal(high,low+1,'one actual retained coordinate page crosses the complete wire budget');
C.validateModel(source);
""")

    def test_gradient_transport_oversize_falls_back_before_clone_callback_or_worker_boot(self):
        self.run_js(r"""
const {causalGradientTransportFits,createCausalComputeLane}=await import('./qml/components/engine/RelationCloudValidationClient.js'),
 source=await tiny(),wide=C.cloneModel(source),combined=C.cloneModel(source),
 options={learningRate:.1,budgetMs:15000,geometryHz:60};
Object.assign(wide.language,{width:256,heads:8,ffn:512});C.validateModel(wide);
Object.assign(combined.language,{width:80,heads:2,ffn:160});C.validateModel(combined);
assert.ok(count(wide)*8>4*1024*1024);assert.ok(count(combined)*8<4*1024*1024);
const combinedRows=Array.from({length:32},()=>({...rows[0]}));assert.ok(count(combined)*8*32>C.MAX_CAUSAL_GRADIENT_BYTES);
const first=source.tensor.memory.pages.at(-1).index+1;
for(let i=0;i<4100;i++)source.tensor.memory.pages.push({index:first+i,cells:new Uint32Array(Paged.WORDS_PER_PAGE)});
C.validateModel(source);
const actualClone=globalThis.structuredClone;let clones=0,callbacks=0,factories=0,
 lane=createCausalComputeLane({workerFactory:()=>{factories++;throw Error('must not boot');}});
try{
 globalThis.structuredClone=(...args)=>{clones++;return actualClone(...args);};
 assert.equal(causalGradientTransportFits(combined,combinedRows,rows,options),false,'aggregate gradient budget is bounded before fan-out');
 for(const oversized of [wide,source]){
  assert.equal(causalGradientTransportFits(oversized,rows,rows,options),false);
  assert.throws(()=>lane.start('causal-gradient',oversized,{example:rows[0]},
   {...options,shouldCancel:()=>{callbacks++;return false;}}),
   error=>error.code==='GEOMETRIC_COMPUTE_QUEUE_OVERFLOW'&&error.computeBeforeWork===true,
   'the actual transport must signal a safe pre-dispatch fallback');
 }
 assert.equal(clones,0);assert.equal(callbacks,0);assert.equal(factories,0);assert.equal(lane.retainedInputArrayBytes,0);
}finally{globalThis.structuredClone=actualClone;lane.dispose();}
""")

    def test_factor_projection_deltas_keep_rank_and_reject_unrelated_factor_or_tail_writes(self):
        self.run_js(r"""
let source=await tiny({factorRank:2});half(source,6*Paged.PAGE_BYTES+20,77);
const before=plain(source),trained=await C.trainCausalKnowledgeAsync(source,rows),end=2*(source.language.offset+count(source));
assert.equal(trained.model.language.factorRank,2);
assert.equal(await C.assertCausalWorkDeltaAsync(source,trained.model),true);
for(const change of [candidate=>half(candidate,6*Paged.PAGE_BYTES+20,78),candidate=>half(candidate,end,1),
 candidate=>{candidate.language.factorRank=3;}]){
 const candidate=C.cloneModel(trained.model);change(candidate);
 await assert.rejects(C.assertCausalWorkDeltaAsync(source,candidate),/CAUSAL_WORK_CHANGED/);
}
for(const growth of [{kind:'ffn',add:1,seed:7},{kind:'layer',add:1,seed:9}]){
 const grown=await C.growCausalLanguageAsync(source,growth),candidate=await C.trainCausalKnowledgeAsync(grown.model,rows),occupied=C.cloneModel(source);
 assert.equal(candidate.model.language.factorRank,2);
 assert.equal(await C.assertCausalWorkDeltaAsync(source,candidate.model,{growth}),true);
 half(occupied,end,1);
 await assert.rejects(C.assertCausalWorkDeltaAsync(occupied,candidate.model,{growth}),/CAUSAL_WORK_CHANGED/);
}
assert.equal(plain(source),before);
""")

    def test_exact_train_ffn_and_layer_growth_deltas_keep_unrelated_dense_and_factor_state(self):
        self.run_js(r"""
for(const factor of [false,true]){
 const source=await tiny({factor}),before=plain(source),trained=await C.trainCausalKnowledgeAsync(source,rows);
 assert.equal(await C.assertCausalWorkDeltaAsync(source,trained.model),true);
 for(const growth of [{kind:'ffn',add:1,seed:7},{kind:'layer',add:1,seed:9}]){
  const grown=await C.growCausalLanguageAsync(source,growth),candidate=await C.trainCausalKnowledgeAsync(grown.model,rows);
  assert.equal(await C.assertCausalWorkDeltaAsync(source,candidate.model,{growth}),true);
  assert.equal(candidate.model.language.seed,source.language.seed);
  await assert.rejects(C.assertCausalWorkDeltaAsync(source,candidate.model),/CAUSAL_WORK_CHANGED/);
 }
 assert.equal(plain(source),before);
}
""")

    def test_changes_to_generic_tensor_primary_pose_files_anchors_and_metadata_are_rejected(self):
        self.run_js(r"""
let source=await tiny();half(source,6*Paged.PAGE_BYTES+20,77);
const guest=C.attachGuest(source,Uint8Array.of(0x73,0,0x10,0),{entry:0}),
 fileHandle=Paged.prepareMemory(guest.memory,G.observeGeometry(guest.scene.geometry,guest.scene.time).pose,{admitted:true});
try{Paged.write32(fileHandle,C.FILE_MEMORY_START,0x31534647);Paged.write32(fileHandle,C.FILE_MEMORY_START+4,1);}
finally{Paged.releaseMemory(fileHandle);}
source=C.detachGuest(guest);source.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,1]));
const trained=(await C.trainCausalKnowledgeAsync(source,rows)).model,before=plain(source);
assert.equal(await C.assertCausalWorkDeltaAsync(source,trained),true);
const changes=[
 candidate=>half(candidate,6*Paged.PAGE_BYTES+20,78),
 candidate=>{candidate.scene.geometry.localPositions[0]+=.001;},
 candidate=>{candidate.scene.time+=.1;},
 candidate=>{candidate.files.pages[0].positions[0]+=.001;},
 candidate=>{candidate.language.knowledgeAnchors.language=.5;},
 candidate=>{candidate.language.seed++;},
 candidate=>{candidate.language.steps++;},
 candidate=>{candidate.tensor.memory.fixedCloud=(candidate.tensor.memory.fixedCloud+1)%9;},
 candidate=>{candidate.vocab[1]='x';},
 candidate=>{candidate.scene.geometry.cloudSpin[0]+=.01;},
];
for(const change of changes){const candidate=C.cloneModel(trained);change(candidate);
 await assert.rejects(C.assertCausalWorkDeltaAsync(source,candidate));}
assert.equal(plain(source),before);
""")

    def test_partial_coordinate_words_occupied_growth_tail_and_leaked_work_pages_are_preserved(self):
        self.run_js(r"""
const original=await tiny(),weights=C.readTensorTile(original,{row:0,column:0,rows:1,columns:count(original)}),
 payload=new Int16Array(weights.length+2);payload[0]=17;payload.set(weights,1);payload[payload.length-1]=31;
let source=C.cloneModel(original);source.language.offset=1;
source=C.writeTensorTile(source,{row:0,column:0,rows:1,columns:payload.length},payload);
const trained=(await C.trainCausalKnowledgeAsync(source,rows)).model,end=2*(1+count(source));
assert.equal(await C.assertCausalWorkDeltaAsync(source,trained),true);
for(const address of [0,end]){const corrupt=C.cloneModel(trained);half(corrupt,address,123);
 await assert.rejects(C.assertCausalWorkDeltaAsync(source,corrupt),/CAUSAL_WORK_CHANGED/);}
const normal=await tiny(),growth={kind:'ffn',add:1,seed:42},grown=await C.growCausalLanguageAsync(normal,growth),
 candidate=(await C.trainCausalKnowledgeAsync(grown.model,rows)).model,occupied=C.cloneModel(normal);
half(occupied,2*count(normal),1);
await assert.rejects(C.assertCausalWorkDeltaAsync(occupied,candidate,{growth}),/CAUSAL_WORK_CHANGED/);
const work=C.cloneModel(trained);half(work,10*Paged.PAGE_BYTES,99);
await assert.rejects(C.assertCausalWorkDeltaAsync(source,work),/CAUSAL_WORK_CHANGED/);
// Even canonical all-zero coordinates in an unrelated added page have no
// retained purpose. Temporary register pages must be closed, not exported.
half(work,10*Paged.PAGE_BYTES,0);
await assert.rejects(C.assertCausalWorkDeltaAsync(source,work),/CAUSAL_WORK_CHANGED/);
// A legitimately added decoder page may contain immutable zero words: those
// are observed against architectural absent zeros instead of compared as raw0.
const empty=C.cloneModel(normal),emptyCount=count(empty);
empty.tensor.memory.pages=[];const zeroCandidate=C.cloneModel(empty);zeroCandidate.language.steps++;
half(zeroCandidate,0,7);assert.equal(await C.assertCausalWorkDeltaAsync(empty,zeroCandidate),true);
assert.equal(count(zeroCandidate),emptyCount);
""")

    def test_cancel_after_real_coordinate_leases_releases_handles_and_changes_neither_model(self):
        self.run_js(r"""
globalThis.__deltaLeases=new Set();
try{
 const actual=await trackedCore('leases'),source=await tiny(),candidate=(await C.trainCausalKnowledgeAsync(source,rows)).model,
  before=plain(source),after=plain(candidate);let sawOwnedLeases=false;
 await assert.rejects(actual.assertCausalWorkDeltaAsync(source,candidate,{shouldCancel:()=>{
  if(globalThis.__deltaLeases.size){sawOwnedLeases=true;return true;}return false;
 }}),/GEOMETRIC_CANCELLED/);
 assert.ok(sawOwnedLeases);assert.equal(globalThis.__deltaLeases.size,0);
 assert.equal(plain(source),before);assert.equal(plain(candidate),after);
 assert.equal(await actual.assertCausalWorkDeltaAsync(source,candidate),true);assert.equal(globalThis.__deltaLeases.size,0);
}finally{delete globalThis.__deltaLeases;}
""")

    def test_one_mib_register_cache_cap_keeps_exact_training_metrics_weights_and_transition_counts(self):
        self.run_js(r"""
globalThis.__deltaBridges={full:false,requested:[],bridges:[]};
try{
 const actual=await trackedCore('cache'),source=(await C.enableCausalLanguageAsync(
  C.createModel(installation(128),vocab,{hidden:5,seed:42}),{width:16,layers:2,heads:2,ffn:42,context:32,factorRank:16})).model,
  examples=O.causalKnowledgeDataset(O.initSession(),{examplesPerDomain:4}).train,opts={gradientStrategy:'domain-minnorm'},
  bounded=await actual.trainCausalKnowledgeAsync(source,examples,opts),boundedBridges=globalThis.__deltaBridges.bridges;
 assert.ok(globalThis.__deltaBridges.requested.every(bytes=>bytes===1024*1024));
 assert.ok(boundedBridges.every(bridge=>bridge.stats().closed&&bridge.stats().peakCacheBytes<=1024*1024));
 globalThis.__deltaBridges={full:true,requested:[],bridges:[]};
 const full=await actual.trainCausalKnowledgeAsync(source,examples,opts);
 assert.deepEqual(bounded.model,full.model);assert.deepEqual(bounded.before,full.before);assert.deepEqual(bounded.after,full.after);
 assert.equal(bounded.virtualTransitions,full.virtualTransitions);assert.equal(bounded.updates,full.updates);
 const sum=(bridges,key)=>bridges.reduce((total,bridge)=>total+bridge.stats()[key],0);
 assert.equal(sum(boundedBridges,'writtenHalfwords'),sum(globalThis.__deltaBridges.bridges,'writtenHalfwords'));
 assert.ok(globalThis.__deltaBridges.bridges.some(bridge=>bridge.stats().peakCacheBytes>1024*1024),
  'The matched fixture must exercise the capped cache extent');
}finally{delete globalThis.__deltaBridges;}
""")

    def test_native_causal_worker_finish_avoids_only_the_private_final_copy_and_preserves_owned_results(self):
        self.run_js(WORKER_FINISH+r"""
const source=await tiny(),before=plain(source),expected=await C.trainCausalKnowledgeAsync(source,rows),
 worker=await finishWorker(source);
assert.equal(worker.error,null);assert.ok(worker.sameSource&&worker.events>0);
assert.equal(worker.cloneCounts.clones,1);assert.equal(worker.cloneCounts.validations,1);
assert.deepEqual(worker.model,expected.model);
for(const key of ['before','after','beforeLoss','afterLoss','updates','virtualTransitions','gradNorm'])assert.deepEqual(worker.metadata[key],expected[key]);
const grown=await C.growCausalLanguageAsync(source,{kind:'ffn',add:1,seed:7}),
 expectedGrowth=await C.trainCausalKnowledgeAsync(grown.model,rows),growthWorker=await finishWorker(source,{operation:'grow-train'});
assert.equal(growthWorker.error,null);assert.ok(growthWorker.sameSource);
assert.equal(growthWorker.cloneCounts.clones,2);assert.equal(growthWorker.cloneCounts.validations,2);
assert.deepEqual(growthWorker.model,expectedGrowth.model);
assert.equal(await C.assertCausalWorkDeltaAsync(source,growthWorker.model,{growth:{kind:'ffn',add:1,seed:7}}),true);
assert.equal(plain(source),before);
""")

    def test_other_actual_worker_realms_keep_cooperative_final_clone_contract(self):
        self.run_js(WORKER_FINISH+r"""
const source=await tiny(),expected=await C.trainCausalKnowledgeAsync(source,rows);
for(const role of [{role:'gg-geometric-compute'},{scope:false},{document:true}]){
 const worker=await finishWorker(source,role);assert.equal(worker.error,null);assert.ok(worker.sameSource);
 assert.equal(worker.cloneCounts.clones,2,'Only the dedicated causal role can finish its private model in place');
 assert.equal(worker.cloneCounts.validations,0);assert.deepEqual(worker.model,expected.model);
}
""")

    def test_worker_finish_still_fully_admits_and_honors_cancel_and_budget_after_validation(self):
        self.run_js(WORKER_FINISH+r"""
const source=await tiny(),before=plain(source),corrupt=await finishWorker(source,{mode:'corrupt'});
assert.ok(corrupt.sameSource);assert.equal(corrupt.cloneCounts.validations,1);assert.equal(corrupt.model,null);
assert.match(corrupt.error,/PAGED_PAGE_CELLS_INVALID/);
const cancelled=await finishWorker(source,{mode:'cancel'});
assert.ok(cancelled.sameSource);assert.equal(cancelled.cloneCounts.validations,1);assert.equal(cancelled.model,null);
assert.equal(cancelled.error,'GEOMETRIC_CANCELLED');
const budget=await finishWorker(source,{mode:'budget'});
assert.ok(budget.sameSource);assert.equal(budget.cloneCounts.validations,1);assert.equal(budget.error,null);
assert.equal(budget.metadata.status,'BUDGET');assert.equal(budget.metadata.updates,0);assert.equal(budget.model,null);
assert.equal(plain(source),before);
""")
