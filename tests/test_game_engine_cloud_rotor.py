"""Independent exact-word oracles for the programmable motion primitive.

No renderer, GPU, screenshots or trained-model files are involved. Installed
Node runs the real module in RAM; owned scratch is checked and cleaned.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

ROOT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudRotorTests(unittest.TestCase):
    def run_js(self,body):
        script=r"""
import assert from 'node:assert/strict';
import * as R from './qml/components/engine/RelationCloudRotor.js';
function request(program,options={}){
 const defaults={schema:R.ROTOR_SCHEMA,clouds:3,pointsPerCloud:4,bits:8,ticks:'1',mode:'contracted',program,words:null,resume:false};
 const q={...defaults,...options};if(q.words===null)q.words=R.encodeWords(Uint32Array.from({length:q.clouds*q.pointsPerCloud},(_,i)=>(i*31+7)%(2**q.bits)));return q;
}
function oracle(q,source=null){
 // Independent literal BigInt transitions, with no compiler or modulo helpers.
 const bytes=Buffer.from(q.words,'base64'),initial=source||Uint32Array.from({length:q.clouds*q.pointsPerCloud},(_,i)=>bytes.readUInt32LE(i*4));
 const s=Array.from(initial,x=>BigInt(x)),M=1n<<BigInt(q.bits),high=M/2n,P=q.pointsPerCloud,observations=[];
 const mod=v=>{let r=v%M;if(r<0n)r+=M;return r;};
 for(let tick=0;tick<Number(q.ticks);tick++)for(const op of q.program){
  if(op.op==='OBSERVE'){observations.push(Uint32Array.from(s,Number));continue;}
  for(let j=0;j<P;j++){
   if(op.op==='SHIFT')s[op.target*P+j]=mod(s[op.target*P+j]+BigInt(op.delta));
   else if(op.op==='ADD')s[op.target*P+j]=mod(s[op.target*P+j]+BigInt(op.coefficient)*s[op.source*P+j]);
   else if(s[op.control*P+j]>=high){const a=op.left*P+j,b=op.right*P+j,held=s[a];s[a]=s[b];s[b]=held;}
  }
 }
 return {words:Uint32Array.from(s,Number),observations};
}
function same(actual,expected){assert.deepEqual(actual.words,expected.words);assert.deepEqual(actual.observations,expected.observations);}
"""+body
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,'--input-type=module','-e',script],cwd=ROOT,
                capture_output=True,text=True,encoding='utf-8',timeout=40,check=False)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    def test_explicit_little_endian_word_encoding_and_strict_shape(self):
        self.run_js(r"""
const words=Uint32Array.of(0x01020304,0xffffffff,0),binary=Buffer.alloc(12);words.forEach((v,i)=>binary.writeUInt32LE(v,i*4));
assert.equal(R.encodeWords(words),binary.toString('base64'));assert.deepEqual(R.decodeWords(binary.toString('base64'),3),words);
assert.equal(R.encodeWords(Uint32Array.of(1)),'AQAAAA==');
for(const bad of ['AQAAAB==','AQAAAA','AQAAAA===','AQAAAA==\n','____/w=='])assert.throws(()=>R.decodeWords(bad,1));
assert.throws(()=>R.decodeWords(R.encodeWords(Uint32Array.of(16)),1,4),/OUT_OF_RANGE/);
assert.throws(()=>R.encodeWords(new Uint32Array(0)),/COUNT/);assert.throws(()=>R.encodeWords(new Uint32Array(8193)),/COUNT/);
assert.throws(()=>R.decodeWords('AQAAAA==',2),/ENCODING/);
""")

    def test_literal_cswap_controls_inverse_and_snapshot_independence(self):
        self.run_js(r"""
const initial=Uint32Array.from([0,7,8,15,1,2,3,4,9,10,11,12]);
const q=request([{op:'CSWAP',control:0,left:1,right:2},{op:'OBSERVE'}],{bits:4,words:R.encodeWords(initial)}),a=R.execute(q);
assert.deepEqual(a.words,Uint32Array.from([0,7,8,15,1,2,11,12,9,10,3,4]));same(a,oracle(q));
const inverse=R.invertProgram(q.program,3,4),back=R.execute({...q,program:inverse,words:R.encodeWords(a.words)});assert.deepEqual(back.words,initial);
const p=request([{op:'SHIFT',target:0,delta:1},{op:'OBSERVE'},{op:'ADD',source:0,target:1,coefficient:-8},{op:'OBSERVE'},{op:'CSWAP',control:0,left:1,right:2}],{bits:4,words:R.encodeWords(initial)});
const output=R.execute(p);same(output,oracle(p));assert.equal(output.observations.length,2);
assert.notEqual(output.words.buffer,output.observations[0].buffer);assert.notEqual(output.observations[0].buffer,output.observations[1].buffer);
const held=output.observations[1].slice();output.words[0]^=1;output.observations[0][0]^=1;assert.deepEqual(output.observations[1],held);
const min=request([{op:'SHIFT',target:0,delta:-2147483648}],{bits:16});
const shifted=R.execute(min);assert.deepEqual(R.execute({...min,program:R.invertProgram(min.program,3,16),words:R.encodeWords(shifted.words)}).words,R.decodeWords(min.words,12,16));
""")

    def test_shift_runs_stop_at_real_dependencies_and_observation_barriers(self):
        self.run_js(r"""
const p=[{op:'SHIFT',target:0,delta:7},{op:'SHIFT',target:0,delta:-7},{op:'SHIFT',target:1,delta:-1},
 {op:'ADD',source:1,target:2,coefficient:-2},{op:'SHIFT',target:2,delta:4},{op:'OBSERVE'},
 {op:'SHIFT',target:2,delta:-3},{op:'SHIFT',target:2,delta:2},{op:'CSWAP',control:0,left:1,right:2},{op:'OBSERVE'}];
const q=request(p,{ticks:'3'}),plan=R.compile(q),result=R.execute(q),literal=R.executeLiteral(q);same(result,oracle(q));same(literal,oracle(q));
assert.deepEqual(plan.program,[{op:'SHIFT',target:1,delta:255},{op:'ADD',source:1,target:2,coefficient:-2},{op:'SHIFT',target:2,delta:4},
 {op:'OBSERVE'},{op:'SHIFT',target:2,delta:255},{op:'CSWAP',control:0,left:1,right:2},{op:'OBSERVE'}]);
assert.equal(result.stats.sourceInstructionCount,10);assert.equal(result.stats.compiledInstructionCount,7);assert.equal(result.stats.instructionCount,21);
assert.equal(result.stats.executedSweeps,15);assert.equal(result.stats.logicalPointUpdates,'108');assert.equal(result.stats.executedPointUpdates,72);
assert.equal(result.stats.materializedSnapshots,6);assert.equal(result.stats.observationWordCopies,72);assert.equal(result.stats.totalWork,144);
assert.equal(literal.stats.mode,'literal');assert.equal(literal.stats.executedSweeps,24);assert.equal(literal.stats.totalWork,180);
assert.ok(Number.isFinite(result.cpuMs)&&result.cpuMs>=0);
const barrier=request([{op:'SHIFT',target:0,delta:1},{op:'OBSERVE'},{op:'SHIFT',target:0,delta:-1}]);
const b=R.execute(barrier),input=R.decodeWords(barrier.words,12,8);assert.deepEqual(b.words,input);assert.equal(b.observations[0][0],(input[0]+1)&255);
""")

    def test_random_programs_match_independent_oracle_and_restore_all_state(self):
        self.run_js(r"""
let seed=20261204;const random=n=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed%n;};
for(let trial=0;trial<160;trial++){
 const clouds=3+random(4),pointsPerCloud=1+random(8),bits=4+random(13),ticks=String(1+random(7)),p=[];
 let observed=false;
 for(let i=0,n=1+random(20);i<n;i++){
  const kind=random(5),target=random(clouds);
  if(kind<2)p.push({op:'SHIFT',target,delta:[-2147483648,2147483647,-65537,-1,0,1,65536][random(7)]});
  else if(kind===2){let source=random(clouds-1);if(source>=target)source++;p.push({op:'ADD',source,target,coefficient:random(17)-8});}
  else if(kind===3){const ids=Array.from({length:clouds},(_,i)=>i);for(let j=ids.length-1;j>0;j--){const k=random(j+1),x=ids[j];ids[j]=ids[k];ids[k]=x;}p.push({op:'CSWAP',control:ids[0],left:ids[1],right:ids[2]});}
  else if(!observed){p.push({op:'OBSERVE'});observed=true;}else p.push({op:'SHIFT',target,delta:1});
 }
 const q=request(p,{clouds,pointsPerCloud,bits,ticks}),expected=oracle(q),a=R.execute(q),b=R.executeLiteral(q);same(a,expected);same(b,expected);
 const reverse=R.invertProgram(p,clouds,bits),back=R.execute({...q,program:reverse,words:R.encodeWords(a.words)});assert.deepEqual(back.words,R.decodeWords(q.words,clouds*pointsPerCloud,bits));
}
""")

    def test_huge_shift_endpoint_has_an_independent_ordinary_algebra_oracle(self):
        self.run_js(r"""
const p=[{op:'SHIFT',target:0,delta:-2147483648},{op:'SHIFT',target:0,delta:2147483647},
 {op:'SHIFT',target:1,delta:-8},{op:'SHIFT',target:2,delta:65535},{op:'SHIFT',target:3,delta:65536}],q=request(p,{clouds:4,pointsPerCloud:2,bits:16,ticks:'1000000000000000'});
const before=R.decodeWords(q.words,8,16),expected=before.slice(),M=65536n;
// Ordinary per-cloud modular endpoint control, not a geometric speed claim.
for(let cloud=0;cloud<4;cloud++){
 let sum=0n;for(const op of p)if(op.target===cloud)sum+=BigInt(op.delta);
 for(let j=0;j<2;j++){let v=(BigInt(before[cloud*2+j])+sum*BigInt(q.ticks))%M;if(v<0)v+=M;expected[cloud*2+j]=Number(v);}
}
const result=R.execute(q);assert.deepEqual(result.words,expected);assert.equal(result.stats.representedTicks,q.ticks);assert.equal(result.stats.logicalPointUpdates,'10000000000000000');
assert.equal(result.stats.executedSweeps,1);assert.equal(result.stats.repetitions,1);assert.equal(result.stats.executedPointUpdates,4);assert.equal(result.stats.instructionCount,2);
assert.equal(result.observations.length,0);assert.throws(()=>R.executeLiteral(q),/LITERAL_WORK_LIMIT/);
const noop=request([{op:'SHIFT',target:0,delta:1},{op:'SHIFT',target:0,delta:-1}],{ticks:q.ticks}),n=R.execute(noop);
assert.deepEqual(n.words,R.decodeWords(noop.words,12,8));assert.equal(n.stats.executedSweeps,0);assert.equal(n.stats.repetitions,0);assert.equal(n.stats.totalWork,0);
assert.equal(n.stats.logicalPointUpdates,'8000000000000000');
""")

    def test_fail_closed_work_cancellation_and_no_mutable_input_writes(self):
        self.run_js(r"""
const good=request([{op:'SHIFT',target:0,delta:1}]);assert.equal(R.validateRequest(good),good);
for(const patch of [{extra:1},{schema:'other'},{bits:3},{bits:17},{clouds:0},{pointsPerCloud:2049},{resume:0},{mode:'other'},
 {ticks:1},{ticks:'0'},{ticks:'01'},{ticks:'-1'},{ticks:'1e9'},{ticks:'1000000000000001'},{program:[]},
 {program:[{operation:'SHIFT',target:0,delta:1}]},{program:[{op:'SHIFT',target:0,delta:1,extra:1}]},
 {program:[{op:'SHIFT',target:3,delta:1}]},{program:[{op:'SHIFT',target:0,delta:2147483648}]},
 {program:[{op:'ADD',source:0,target:0,coefficient:1}]},{program:[{op:'ADD',source:0,target:1,coefficient:9}]},
 {program:[{op:'CSWAP',control:0,left:0,right:1}]}])assert.throws(()=>R.execute({...good,...patch}));
assert.throws(()=>R.compile(request([{op:'SHIFT',target:0,delta:1}],{clouds:16,pointsPerCloud:2048})),/COUNT/);
assert.throws(()=>R.compile(request(Array.from({length:65},()=>({op:'SHIFT',target:0,delta:1})))),/PROGRAM_LENGTH/);
assert.equal(R.compile(request([{op:'SHIFT',target:0,delta:1}],{clouds:1,pointsPerCloud:1,ticks:'20000000',mode:'literal'})).stats.totalWork,20000000);
assert.throws(()=>R.compile(request([{op:'SHIFT',target:0,delta:1}],{clouds:1,pointsPerCloud:1,ticks:'20000001',mode:'literal'})),/LITERAL_WORK_LIMIT/);
const add=[{op:'ADD',source:0,target:1,coefficient:1}];assert.throws(()=>R.compile(request(add,{ticks:'4097'})),/GENERAL_TICKS_LIMIT/);
assert.throws(()=>R.compile(request([...add,...add,...add],{clouds:2,pointsPerCloud:2048,ticks:'4096'})),/COMPILED_WORK_LIMIT/);
assert.throws(()=>R.compile(request(Array.from({length:9},()=>({op:'OBSERVE'})))),/OBSERVATION_LIMIT/);
const input=Uint32Array.from({length:12},(_,i)=>i),held=input.slice(),q=request([{op:'SHIFT',target:0,delta:1},{op:'ADD',source:0,target:1,coefficient:2}],{ticks:'20'});
let calls=0;assert.throws(()=>R.execute(q,{words:input,shouldCancel:()=>++calls>8}),/ROTOR_CANCELLED/);assert.deepEqual(input,held);
const out=R.execute(q,{words:input});assert.deepEqual(input,held);assert.notEqual(out.words.buffer,input.buffer);same(out,oracle(q,input));
assert.throws(()=>R.execute(q,{words:new Uint32Array(1)}),/WORD_ARRAY/);assert.throws(()=>R.execute(q,{shouldCancel:true}),/CANCEL_CALLBACK/);
const resumed=R.execute({...good,resume:true},{words:input});same(resumed,oracle(good,input));
""")

    def test_text_parser_canonical_format_and_rejection(self):
        self.run_js(r"""
const text=' # documented zero-based clouds\nshift 0 -7\nADD 0 1 +2 // aligned local point\nCSWAP 2 0 1\nOBSERVE\n';
const p=R.parseProgram(text,3);assert.equal(R.formatProgram(p),'SHIFT 0 -7\nADD 0 1 2\nCSWAP 2 0 1\nOBSERVE');assert.deepEqual(R.parseProgram(R.formatProgram(p),3),p);
assert.deepEqual(R.parseProgram(R.formatProgram(R.invertProgram(p,3,8)),3),R.invertProgram(p,3,8));
for(const bad of ['', 'SHIFT 0', 'SHIFT 0 1 2', 'ADD 0 1', 'OBSERVE 1', 'RUN 0', 'SHIFT 0 1e2','SHIFT 0 0x10','SHIFT 3 1','SHIFT 0 1; OBSERVE'])assert.throws(()=>R.parseProgram(bad,3));
""")


if __name__=='__main__':
    unittest.main()
