"""RV32I programs in the existing coordinate-authoritative learned model.

The small packed reference below is independent of the production decoder and
supports only the arithmetic/RAM/loop benchmark. Other instruction families
use explicit expected results. All fixtures and benchmark models live in RAM.
"""
from pathlib import Path
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')
HARNESS = r"""
import assert from 'node:assert/strict';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
import * as Geo from './qml/components/engine/RelationCloudGeometry.js';
import * as V from './qml/components/engine/RelationCloudVolumeGeometry.js';
import {createModel as cloud} from './qml/components/engine/RelationCloudMath.js';
import {packModel,unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
const canonical=x=>ArrayBuffer.isView(x)?Array.from(x):Array.isArray(x)?x.map(canonical):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):x;
const plain=x=>JSON.stringify(canonical(x));
const I=(rd,rs,imm,f=0,op=0x13)=>(((imm&4095)<<20)|(rs<<15)|(f<<12)|(rd<<7)|op)>>>0;
const R=(rd,a,b,f=0,hi=0)=>((hi<<25)|(b<<20)|(a<<15)|(f<<12)|(rd<<7)|0x33)>>>0;
const ST=(a,b,off=0,f=2)=>(((off&0xfe0)<<20)|(b<<20)|(a<<15)|(f<<12)|((off&31)<<7)|0x23)>>>0;
const B=(a,b,off,f=4)=>((((off>>>12)&1)<<31)|(((off>>>5)&63)<<25)|(b<<20)|(a<<15)|(f<<12)|(((off>>>1)&15)<<8)|(((off>>>11)&1)<<7)|0x63)>>>0;
const U=(rd,imm,op=0x37)=>((imm&0xfffff000)|(rd<<7)|op)>>>0;
const J=(rd,off)=>((((off>>>20)&1)<<31)|(((off>>>1)&1023)<<21)|(((off>>>11)&1)<<20)|(((off>>>12)&255)<<12)|(rd<<7)|0x6f)>>>0;
const HALT=0x00100073;
function installation(ppc=256){return S.captureScene(Geo.createGeometry(cloud({clouds:9,pointsPerCloud:ppc,layout:'central',distribution:'volume'}),{normalize:true}),.2);}
function model(){return C.createModel(installation(),Array.from({length:64},(_,i)=>String.fromCodePoint(0x100+i)),{hidden:16,seed:42});}
function sumProgram(n=12){return Uint32Array.of(I(1,0,1),I(2,0,n+1),I(10,0,0),I(3,0,256),R(10,10,1),ST(3,10),I(4,3,0,2,3),I(1,1,1),B(1,2,-16),HALT);}
// Test-only numeric CPU: its memory is ordinary byte RAM, without geometry,
// rendering, model validation, checkpointing or a production decoder import.
function reference(program,ramBytes=1024){const ram=new Uint8Array(ramBytes),mem=new DataView(ram.buffer),regs=new Uint32Array(32);
 program.forEach((v,i)=>mem.setUint32(i*4,v,true));return {ram,mem,regs,pc:0,retired:0,trapCode:0};}
function refStep(s){if(s.trapCode)return;
 const ins=s.mem.getUint32(s.pc,true),opcode=ins%128,rd=Math.floor(ins/128)%32,funct=Math.floor(ins/4096)%8,
  a=Math.floor(ins/32768)%32,b=Math.floor(ins/1048576)%32,imm=ins>>20;let next=s.pc+4;
 if(ins===HALT){s.trapCode=1;return;}
 if(opcode===19&&funct===0)s.regs[rd]=(s.regs[a]+imm)>>>0;
 else if(opcode===51&&funct===0&&ins>>>25===0)s.regs[rd]=(s.regs[a]+s.regs[b])>>>0;
 else if(opcode===35&&funct===2){let o=((ins>>>25)*32)+(Math.floor(ins/128)%32);if(o>=2048)o-=4096;s.mem.setUint32((s.regs[a]+o)>>>0,s.regs[b],true);}
 else if(opcode===3&&funct===2)s.regs[rd]=s.mem.getUint32((s.regs[a]+imm)>>>0,true);
 else if(opcode===99&&funct===4){let o=(ins>>>31)*4096+((ins>>>7)&1)*2048+((ins>>>25)&63)*32+((ins>>>8)&15)*2;if(o>=4096)o-=8192;
  if((s.regs[a]|0)<(s.regs[b]|0))next=s.pc+o;}
 else throw Error('Unsupported independent benchmark instruction');
 s.regs[0]=0;s.pc=next>>>0;s.retired++;
}
function numericParameters(m){const x=C.inspect(m);return Object.fromEntries(['inputW','hiddenBias','outputW','outputBias'].map(k=>[k,Array.from(x[k])]));}
function rows(){return {count:2,context:4,contexts:Uint16Array.of(0,0,0,1,0,0,0,2),targets:Uint16Array.of(1,2)};}
function data(m){return {vocab:m.vocab,context:4,train:rows(),validation:rows(),test:rows()};}
"""


@unittest.skipUnless(NODE, 'Installed Node required')
class RelationCloudProcessorTests(unittest.TestCase):
    def run_js(self, source, timeout=90):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env = dict(os.environ, TEMP=str(scratch.path), TMP=str(scratch.path))
            result = subprocess.run([NODE, '--input-type=module', '-e', HARNESS+source],
                                    cwd=PROJECT, env=env, capture_output=True,
                                    text=True, encoding='utf-8', timeout=timeout)
            scratch.check_budget()
            self.assertEqual(result.returncode, 0, result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())
        return result.stdout

    def test_program_state_is_only_coordinates_and_preserves_learned_network(self):
        self.run_js(r"""
const original=model(),before=plain(original),params=numericParameters(original),p=C.attachProgram(original,sumProgram());
assert.equal(plain(original),before);assert.equal(p.schema,C.MACHINE_MODEL_SCHEMA);
assert.deepEqual(Object.keys(p).sort(),['axisBits','bits','context','hidden','machine','scale','scene','schema','vocab']);
assert.deepEqual(numericParameters(p),params);assert.equal(p.scene.geometry.clouds,9);
const first=C.inspectProcessor(p);assert.equal(first.pc,0);assert.equal(first.retired,0);assert.equal(first.trapCode,0);
first.registers.fill(99);first.ram.fill(255);assert.equal(C.inspectProcessor(p).registers[10],0);
const result=await C.runProcessorAsync(p,{instructions:1000,yieldEvery:8});
const s=C.inspectProcessor(result.model);assert.equal(s.registers[10],78);assert.equal(s.registers[4],78);
assert.equal(new DataView(s.ram.buffer).getUint32(256,true),78);assert.equal(s.retired,64);assert.equal(s.pc,36);assert.equal(s.trapCode,1);
assert.deepEqual(numericParameters(result.model),params);assert.equal(C.inspect(result.model).steps,0);
assert.equal(plain(original),before);assert.equal(C.inspectProcessor(p).retired,0);
assert.notDeepEqual(p.scene.geometry.localPositions,result.model.scene.geometry.localPositions);
""")

    def test_every_instruction_matches_independent_packed_reference(self):
        self.run_js(r"""
let m=C.attachProgram(model(),sumProgram()),ref=reference(sumProgram());
for(let n=0;n<65;n++){
 refStep(ref);m=(await C.stepProcessor(m)).model;const s=C.inspectProcessor(m);
 assert.deepEqual(s.registers,ref.regs,'registers at step '+n);assert.deepEqual(s.ram,ref.ram,'RAM at step '+n);
 assert.equal(s.pc,ref.pc,'PC at step '+n);assert.equal(s.retired,ref.retired);assert.equal(s.trapCode,ref.trapCode);
}
const before=plain(m);assert.equal(plain((await C.stepProcessor(m)).model),before,'halted program changed');
""")

    def test_alu_signedness_shifts_and_wraparound(self):
        self.run_js(r"""
const instructions=Uint32Array.of(
 I(1,0,-1),I(2,0,1),R(3,1,2),R(4,2,1,0,32),R(5,1,2,2),R(6,1,2,3),
 R(7,1,2,4),R(8,1,2,6),R(9,1,2,7),I(11,2,31,1),I(12,11,31,5),I(13,11,0x41f,5),
 R(14,11,1,5),R(15,11,1,5,32),I(16,1,0,2),I(17,1,1,3),I(18,1,0x123,4),
 I(19,1,0x123,6),I(20,1,0x123,7),U(21,0x12345000),U(22,0x1000,0x17),I(0,0,5),HALT);
const r=await C.runProcessorAsync(C.attachProgram(model(),instructions),{instructions:128}),s=C.inspectProcessor(r.model);
const expected={0:0,1:0xffffffff,2:1,3:0,4:2,5:1,6:0,7:0xfffffffe,8:0xffffffff,9:1,
 11:0x80000000,12:1,13:0xffffffff,14:1,15:0xffffffff,16:1,17:0,18:0xfffffedc,19:0xffffffff,20:0x123,21:0x12345000,22:0x1050};
for(const [reg,value]of Object.entries(expected))assert.equal(s.registers[reg],value,'x'+reg);
assert.equal(s.trapCode,1);assert.equal(s.retired,instructions.length-1);
""")

    def test_byte_halfword_sign_extension_and_self_modifying_fetch(self):
        self.run_js(r"""
let p=Uint32Array.of(I(1,0,256),I(2,0,-128),ST(1,2,0,0),I(3,1,0,0,3),I(4,1,0,4,3),
 I(2,0,-1),ST(1,2,2,1),I(5,1,2,1,3),I(6,1,2,5,3),HALT);
let s=C.inspectProcessor((await C.runProcessorAsync(C.attachProgram(model(),p),{instructions:64})).model);
assert.equal(s.registers[3],0xffffff80);assert.equal(s.registers[4],128);assert.equal(s.registers[5],0xffffffff);assert.equal(s.registers[6],65535);
// An instruction placed into RAM by SW is fetched from the new coordinates.
p=Uint32Array.of(U(1,0x100000),I(1,1,0x73),ST(0,1,16),J(0,4),I(10,0,7),HALT);
s=C.inspectProcessor((await C.runProcessorAsync(C.attachProgram(model(),p),{instructions:64})).model);
assert.equal(s.trapCode,1);assert.equal(s.pc,16);assert.equal(s.registers[10],0);assert.equal(s.retired,4);
""")

    def test_jumps_branch_alignment_access_faults_and_illegal_encodings(self):
        self.run_js(r"""
async function run(program){return C.inspectProcessor((await C.runProcessorAsync(C.attachProgram(model(),Uint32Array.from(program)),{instructions:64})).model);}
let s=await run([J(5,8),I(10,0,9),I(1,0,20),I(6,1,1,0,0x67),I(10,0,9),HALT]);
assert.equal(s.registers[5],4);assert.equal(s.registers[6],16);assert.equal(s.pc,20);assert.equal(s.registers[10],0);
s=await run([I(1,0,12),I(1,1,0,0,0x67),I(10,0,9),HALT]);
assert.equal(s.registers[1],8);assert.equal(s.pc,12);assert.equal(s.registers[10],0,'JALR must read rs1 before writing aliased rd');
s=await run([I(1,0,-1),I(2,0,1),B(1,2,8,6),I(10,0,7),B(1,2,8,7),I(10,0,9),HALT]);
assert.equal(s.registers[10],7);assert.equal(s.trapCode,1);
s=await run([B(0,0,2,0),HALT]);assert.equal(s.trapCode,3);assert.equal(s.pc,0);assert.equal(s.retired,0);
s=await run([B(0,0,2,1),HALT]);assert.equal(s.trapCode,1);assert.equal(s.retired,1);
s=await run([I(1,0,2,2,3),HALT]);assert.equal(s.trapCode,5);assert.equal(s.retired,0);
s=await run([I(1,0,1024,2,3),HALT]);assert.equal(s.trapCode,6);
s=await run([I(0,0,1024,2,3),HALT]);assert.equal(s.trapCode,6,'load to x0 must still check its address');
s=await run([ST(0,0,2),HALT]);assert.equal(s.trapCode,7);
s=await run([ST(0,0,1024),HALT]);assert.equal(s.trapCode,8);
s=await run([J(0,1024),HALT]);assert.equal(s.trapCode,4);assert.equal(s.retired,1);
s=await run([0xffffffff]);assert.equal(s.trapCode,2);assert.equal(s.trapValue,0xffffffff);
s=await run([0x00000073]);assert.equal(s.trapCode,9);
s=await run([R(1,0,0,0,1)]);assert.equal(s.trapCode,2,'M extension must not silently execute');
s=await run([I(1,0,0x21,1)]);assert.equal(s.trapCode,2,'reserved SLLI funct7');
s=await run([0x0000000f,HALT]);assert.equal(s.trapCode,1);assert.equal(s.retired,1,'FENCE may complete as a NOP in this single-hart machine');
""")

    def test_budget_pause_reload_training_and_growth_preserve_shared_memory(self):
        self.run_js(r"""
const original=model(),p=C.attachProgram(original,sumProgram()),part=await C.runProcessorAsync(p,{instructions:13,yieldEvery:2});
assert.equal(C.inspectProcessor(part.model).retired,13);assert.equal(C.inspectProcessor(p).retired,0);
const packed=await packModel(part.model),loaded=(await unpackModel(packed.bytes)).model;
assert.deepEqual(C.inspectProcessor(loaded),C.inspectProcessor(part.model));
const a=await C.runProcessorAsync(loaded,{instructions:1000}),b=await C.runProcessorAsync(p,{instructions:1000});
assert.ok(plain(a.model)===plain(b.model),'reload did not continue from the same exact coordinate state');
const cpu=C.inspectProcessor(loaded),trained=await C.trainAsync(loaded,data(loaded),{steps:2});
assert.deepEqual(C.inspectProcessor(trained.model),cpu);assert.equal(C.inspect(trained.model).steps,2);
const grown=await C.growCandidateAsync(trained.model,data(loaded),{add:4,steps:0});
assert.deepEqual(C.inspectProcessor(grown.model),cpu);
const resized=C.resizeScene(loaded,installation(288));assert.deepEqual(C.inspectProcessor(resized),cpu);
resized.machine.ramBytes=512;assert.equal(loaded.machine.ramBytes,1024,'resize shared descriptor authority');
let cancel=false;await assert.rejects(C.runProcessorAsync(p,{instructions:64,yieldEvery:1,onProgress:()=>{cancel=true;},shouldCancel:()=>cancel}),/CANCELLED/);
assert.equal(C.inspectProcessor(p).retired,0);
let time=0;const stopped=await C.runProcessorAsync(p,{instructions:64,yieldEvery:1,budgetMs:1,now:()=>time,onProgress:()=>{time=2;}});
assert.equal(stopped.status,'BUDGET');assert.equal(C.inspectProcessor(stopped.model).retired,1);assert.equal(C.inspectProcessor(stopped.model).pc,4);
const usage=C.describe(p).memoryUsage;assert.equal(usage.usedBits,usage.usedWords*16);
assert.equal(usage.freeBits+usage.usedBits,usage.capacityBits);
assert.equal(usage.weightsBytes+usage.workBytes+usage.controlBytes+usage.processorBytes,usage.usedBytes);
assert.equal(C.describe(p).requiredWords,C.requiredWords(16,64)+72+512);
""")

    def test_sparse_instruction_phases_match_full_coordinates_padding_reload_and_interrupts(self):
        self.run_js(r"""
const programs=[sumProgram(),
 Uint32Array.of(U(1,0x100000),I(1,1,0x73),ST(0,1,16),J(0,4),I(10,0,7),HALT),
 Uint32Array.of(I(1,0,256),I(2,0,-128),ST(1,2,1,0),I(3,1,1,0,3),I(4,1,1,4,3),
  I(2,0,-1),ST(1,2,2,1),I(5,1,2,1,3),I(6,1,2,5,3),HALT),
 Uint32Array.of(I(1,0,12),I(1,1,0,0,0x67),I(10,0,9),HALT),
 Uint32Array.of(I(0,0,1024,2,3)),Uint32Array.of(ST(0,0,2)),Uint32Array.of(J(0,1024)),
 Uint32Array.of(0xffffffff),Uint32Array.of(HALT)];
function paddingAndUnused(m){
 const words=C.inspect(m).words,observation=V.read(Geo.observeGeometry(m.scene.geometry,m.scene.time),{wordCount:words.length}),
  used=words.length*16,axis=Math.ceil(used/12),last=Math.floor(used/12);
 // This fixture's last logical word ends at an axis boundary, leaving one
 // entire axis of the last used point as padding. It must survive all writes.
 assert.equal(used%12,0);assert.equal(axis,last);observation.layout.axisWords[last]=173;
 m.scene.geometry.localPositions=V.projectLocal(words,observation.layout,m.scene.geometry.localPositions);
 const positions=m.scene.geometry.localPositions;positions[positions.length-1]+=1e-6;
 C.validateModel(m);return m;
}
const initial=paddingAndUnused(C.attachProgram(model(),programs[0])),original=plain(initial);
for(const program of programs){
 const source=program===programs[0]?initial:C.attachProgram(initial,program),sourceBefore=plain(source),results=[];
 for(const execution of ['reference','prepared']){
  const phases=[],result=await C.runProcessorAsync(source,{instructions:1000,execution,yieldEvery:1,onPhase:r=>{
   phases.push({phase:r.phase,words:r.state.words.slice(),world:r.state.worldPositions.slice()});
  }});
  results.push({result,phases});assert.equal(plain(source),sourceBefore);
 }
 assert.deepEqual(results[1].result.model,results[0].result.model,'complete coordinates differ');
 assert.deepEqual(results[1].phases,results[0].phases,'an architectural transition differs');
 assert.deepEqual(results[1].result.processor,results[0].result.processor);
 for(const key of ['status','stopReason','retiredInstructions','attemptedInstructions','transitions','pc','trapCode','trapValue'])
  assert.equal(results[1].result[key],results[0].result[key],key);
 const repeated=await C.stepProcessor(results[1].result.model);assert.deepEqual(repeated.model,results[1].result.model,'halted state changed');
}
const partial=await C.runProcessorAsync(initial,{instructions:13}),loaded=(await unpackModel((await packModel(partial.model)).bytes)).model,
 resumed=await C.runProcessorAsync(loaded,{instructions:1000}),full=await C.runProcessorAsync(initial,{instructions:1000,execution:'reference'});
assert.deepEqual(resumed.model,full.model);assert.equal(plain(initial),original);
for(const execution of ['prepared','reference']){
 let time=0;const stopped=await C.runProcessorAsync(initial,{instructions:64,execution,budgetMs:1,now:()=>time,
  onProgress:()=>{time=2;}}),first=C.stepProcessor(initial,{execution:'reference'});
 assert.equal(stopped.status,'BUDGET');assert.equal(stopped.retiredInstructions,1);assert.deepEqual(stopped.model,first.model);
 let cancel=false;await assert.rejects(C.runProcessorAsync(initial,{instructions:64,execution,shouldCancel:()=>cancel,
  onProgress:()=>{cancel=true;}}),/CANCELLED/);assert.equal(plain(initial),original);
 // Retiring after the exact 48-bit limit must fail before applying register,
 // store, PC or counter updates. The caller-owned model remains untouched.
 const limit=C.cloneModel(initial),inspected=C.inspect(limit),retired=inspected.layout.segments.cpuRetired;
 inspected.words.fill(65535,retired.offset,retired.offset+retired.length);
 const observation=V.read(Geo.observeGeometry(limit.scene.geometry,limit.scene.time),{wordCount:inspected.words.length});
 limit.scene.geometry.localPositions=V.projectLocal(inspected.words,observation.layout,limit.scene.geometry.localPositions);
 const before=plain(limit);await assert.rejects(C.runProcessorAsync(limit,{instructions:1,execution}),/COUNTER_OVERFLOW/);assert.equal(plain(limit),before);
}
""")

    def test_sparse_program_benchmark_matches_current_full_path_and_steady_loop(self):
        output=self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url);
let source=await readFile(url,'utf8');const needle='run.release=prepareRun(run.m,run.o)';
assert.equal(source.split(needle).length,2,'CPU-only baseline transform must have one exact target');
source=source.replace(needle,'run.release=()=>{}').replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const full=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')),
 base=model(),measurements=[],median=a=>[...a].sort((a,b)=>a-b)[Math.floor(a.length/2)];
for(const [n,pairCount]of [[12,5],[1000,3]]){
 const program=sumProgram(n),source=C.attachProgram(base,program),original=plain(source),pairs=[];
 const options={instructions:10000,yieldEvery:8};
 await full.runProcessorAsync(source,options);await C.runProcessorAsync(source,options);
 let expected;
 for(let pair=0;pair<pairCount;pair++){
  const row={};for(const name of pair%2?['prepared','full']:['full','prepared']){
   const core=name==='full'?full:C,began=performance.now(),r=await core.runProcessorAsync(source,options),ms=performance.now()-began;
   assert.equal(r.status,'PASS');assert.equal(r.stopReason,'HALTED');assert.equal(r.retiredInstructions,5*n+4);
   assert.equal(r.attemptedInstructions,5*n+5);assert.equal(r.processor.x10,n*(n+1)/2);
   if(expected)assert.deepEqual(r.model,expected.model,'all coordinates/words/counters must match');else expected=r;
   row[name]={invocationMs:ms,retiredInstructions:r.retiredInstructions,
    instructionsPerSecond:r.retiredInstructions*1000/ms};
  }row.speedup=row.full.invocationMs/row.prepared.invocationMs;pairs.push(row);
 }
 assert.equal(plain(source),original);measurements.push({n,retired:5*n+4,pairedMedianSpeedup:median(pairs.map(p=>p.speedup)),
  fullMedianMs:median(pairs.map(p=>p.full.invocationMs)),preparedMedianMs:median(pairs.map(p=>p.prepared.invocationMs)),pairs});
}
console.log(JSON.stringify({scope:'Node; current same fair scheduler in both variants; CPU prepare disabled only in RAM baseline; all coordinates and architectural state identical; no renderer/storage/attachment',measurements}));
""",timeout=90)
        measurement=json.loads(output.strip().splitlines()[-1])
        for result in measurement['measurements']:
            self.assertGreater(result['fullMedianMs'],0)
            self.assertGreater(result['preparedMedianMs'],0)
        print(json.dumps(measurement,ensure_ascii=False))

    def test_matched_program_benchmark_reports_actual_work_and_full_cost(self):
        output = self.run_js(r"""
const program=sumProgram(),base=model(),geometric=[],packed=[];
// Warm both implementations on the same program; no geometric throughput is
// inferred from the ordinary reference's very different inner-loop cost.
await C.runProcessorAsync(C.attachProgram(base,program),{instructions:1000});
for(let round=0;round<5;round++){
 const source=C.attachProgram(base,program),start=performance.now(),r=await C.runProcessorAsync(source,{instructions:1000}),wall=performance.now()-start,
  s=C.inspectProcessor(r.model);assert.equal(s.retired,64);assert.equal(s.registers[10],78);assert.equal(s.trapCode,1);
 geometric.push({wallMs:wall,receipt:r.receipt??null,retired:64,encodedBytes:C.describe(r.model).encodedBytes,sceneBytes:C.describe(r.model).geometryBytes});
 const ref=reference(program),t=performance.now();while(!ref.trapCode)refStep(ref);packed.push(performance.now()-t);
 assert.deepEqual(s.registers,ref.regs);assert.deepEqual(s.ram,ref.ram);
}
const median=values=>[...values].sort((a,b)=>a-b)[Math.floor(values.length/2)],g=median(geometric.map(r=>r.wallMs)),p=median(packed);
console.log(JSON.stringify({scope:'Node, CPU only, five warm 64-retired-instruction runs; rendering/storage/attachment excluded',
 geometricMedianMs:g,packedMedianMs:p,geometricInstructionsPerSecond:64000/g,packedInstructionsPerSecond:64000/p,
 slowdown:g/p,sceneBytes:geometric[0].sceneBytes,encodedBytes:geometric[0].encodedBytes,receipt:geometric[2].receipt}));
""")
        measurement = json.loads(output.strip().splitlines()[-1])
        self.assertGreater(measurement['geometricMedianMs'], 0)
        self.assertGreater(measurement['packedMedianMs'], 0)
        print(json.dumps(measurement, ensure_ascii=False))
