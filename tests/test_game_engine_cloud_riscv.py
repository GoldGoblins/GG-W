"""Stateless RV32I/M intents, independent arithmetic oracle and guest faults."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
HARNESS=r"""
import assert from 'node:assert/strict';
import {step} from './qml/components/engine/RelationCloudRiscV.js';
const I=(rd,rs,imm,f=0,op=0x13)=>(((imm&4095)<<20)|(rs<<15)|(f<<12)|(rd<<7)|op)>>>0;
const R=(rd,a,b,f=0,hi=0)=>((hi<<25)|(b<<20)|(a<<15)|(f<<12)|(rd<<7)|0x33)>>>0;
const ST=(a,b,off=0,f=2)=>(((off&0xfe0)<<20)|(b<<20)|(a<<15)|(f<<12)|((off&31)<<7)|0x23)>>>0;
const B=(a,b,off,f=4)=>((((off>>>12)&1)<<31)|(((off>>>5)&63)<<25)|(b<<20)|(a<<15)|(f<<12)|(((off>>>1)&15)<<8)|(((off>>>11)&1)<<7)|0x63)>>>0;
const J=(rd,off)=>((((off>>>20)&1)<<31)|(((off>>>1)&1023)<<21)|(((off>>>11)&1)<<20)|(((off>>>12)&255)<<12)|(rd<<7)|0x6f)>>>0;
function fixture(instruction,{pc=0,ramBytes=512,a=0,b=0}={}){
 const ram=new Uint8Array(ramBytes),registers=new Uint32Array(32),reads=[];
 if(pc+4<=ramBytes)new DataView(ram.buffer).setUint32(pc,instruction,true);
 registers[1]=a;registers[2]=b;
 const state={pc,registers,ramBytes,read8:address=>{assert.ok(address>=0&&address<ramBytes);reads.push(address);return ram[address];}};
 return {state,ram,reads,run:isa=>step(state,isa?{isa}:{})};
}
function trap(result,code,value){assert.equal(result.retired,false);assert.equal(result.trapCode,code);if(value!==undefined)assert.equal(result.trapValue,value>>>0);
 assert.equal(result.destination,-1);assert.equal(result.result,0);assert.equal(result.store,null);}
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudRiscVTests(unittest.TestCase):
    def run_js(self,source):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
            result=subprocess.run([NODE,'--input-type=module','-e',HARNESS+source],cwd=PROJECT,env=env,
                capture_output=True,text=True,encoding='utf-8',timeout=30)
            scratch.check_budget()
            self.assertEqual(result.returncode,0,result.stderr[-7000:])
        self.assertFalse(scratch.path.exists())

    def test_integer_alu_wrap_signedness_shifts_and_x0_are_pure(self):
        self.run_js(r"""
for(const [instruction,a,b,expected]of [
 [I(3,1,-1),0,0,0xffffffff],[I(3,1,1),0xffffffff,0,0],
 [I(3,1,0,2),0xffffffff,0,1],[I(3,1,-1,3),0xfffffffe,0,1],
 [I(3,1,0x123,4),0xffffffff,0,0xfffffedc],[I(3,1,0x123,6),0,0,0x123],
 [I(3,1,0x123,7),0xffffffff,0,0x123],[I(3,1,31,1),1,0,0x80000000],
 [I(3,1,31,5),0x80000000,0,1],[I(3,1,0x41f,5),0x80000000,0,0xffffffff],
 [R(3,1,2),0xffffffff,1,0],[R(3,1,2,0,32),1,0xffffffff,2],
 [R(3,1,2,1),1,63,0x80000000],[R(3,1,2,2),0xffffffff,1,1],
 [R(3,1,2,3),0xffffffff,1,0],[R(3,1,2,4),0xffffffff,1,0xfffffffe],
 [R(3,1,2,5),0x80000000,63,1],[R(3,1,2,5,32),0x80000000,63,0xffffffff],
 [R(3,1,2,6),0x100,1,0x101],[R(3,1,2,7),0x101,1,1]]){
 const f=fixture(instruction,{a,b}),before=f.state.registers.slice(),ram=f.ram.slice(),r=f.run();
 assert.equal(r.retired,true);assert.equal(r.destination,3);assert.equal(r.result,expected);assert.equal(r.nextPC,4);
 assert.deepEqual(f.state.registers,before);assert.deepEqual(f.ram,ram);assert.equal(f.state.pc,0);assert.equal(r.store,null);
}
const f=fixture(I(0,0,7));f.state.registers[0]=99;
assert.equal(f.run().result,7);assert.equal(f.run().destination,0);assert.equal(f.state.registers[0],99);
""")

    def test_upper_immediates_jumps_aliasing_and_all_branches(self):
        self.run_js(r"""
let f=fixture(0x812340b7,{pc:8});assert.equal(f.run().destination,1);assert.equal(f.run().result,0x81234000);
f=fixture(0x81234097,{pc:8});assert.equal(f.run().result,0x81234008);
f=fixture(J(1,-8),{pc:8});let r=f.run();assert.equal(r.nextPC,0);assert.equal(r.result,12);
f=fixture(I(1,1,1,0,0x67),{pc:8,a:20});r=f.run();assert.equal(r.nextPC,20);assert.equal(r.result,12);assert.equal(f.state.registers[1],20);
for(const [funct,a,b,taken]of [[0,3,3,true],[0,3,4,false],[1,3,4,true],[1,3,3,false],
 [4,0xffffffff,1,true],[4,1,0xffffffff,false],[5,1,0xffffffff,true],[5,0xffffffff,1,false],
 [6,1,0xffffffff,true],[6,0xffffffff,1,false],[7,0xffffffff,1,true],[7,1,0xffffffff,false]]){
 const result=fixture(B(1,2,-8,funct),{pc:8,a,b}).run();assert.equal(result.retired,true);assert.equal(result.nextPC,taken?0:12);
}
trap(fixture(B(1,2,2,0),{a:1,b:1}).run(),3,2);
assert.equal(fixture(B(1,2,2,1),{a:1,b:1}).run().retired,true);
trap(fixture(I(3,1,0,0,0x67),{a:2}).run(),3,2);
""")

    def test_little_endian_loads_store_intents_and_no_memory_writes(self):
        self.run_js(r"""
for(const [funct,expected]of [[0,0xffffff80],[4,128],[1,0xfffffe80],[5,65152],[2,0x7856fe80]]){
 const f=fixture(I(3,1,-4,funct,3),{a:260});f.ram.set([0x80,0xfe,0x56,0x78],256);
 const before=f.ram.slice(),r=f.run();assert.equal(r.retired,true);assert.equal(r.result,expected);
 assert.deepEqual(f.ram,before);assert.equal(r.store,null);
}
for(const [funct,width]of [[0,1],[1,2],[2,4]]){
 const f=fixture(ST(1,2,-4,funct),{a:260,b:0xfedcba98}),before=f.ram.slice(),r=f.run();
 assert.equal(r.retired,true);assert.deepEqual(r.store,{address:256,width,value:0xfedcba98});
 assert.equal(r.destination,-1);assert.deepEqual(f.ram,before);assert.deepEqual(f.reads,[0,1,2,3]);
}
const zero=fixture(I(0,1,0,2,3),{a:256});zero.ram.set([1,2,3,4],256);
assert.equal(zero.run().result,0x04030201);assert.equal(zero.run().destination,0);
""")

    def test_fetch_load_store_faults_are_atomic_and_avoid_invalid_reads(self):
        self.run_js(r"""
for(const [instruction,options,code,value]of [
 [0,{pc:2},3,2],[0,{pc:512},4,512],
 [I(3,1,0,2,3),{a:2},5,2],[I(0,1,0,2,3),{a:512},6,512],
 [I(3,1,0,1,3),{a:511},5,511],[I(3,1,0,0,3),{a:512},6,512],
 [ST(1,2,0,2),{a:2,b:5},7,2],[ST(1,2,0,2),{a:512,b:5},8,512],
 [ST(1,2,0,1),{a:511,b:5},7,511],[ST(1,2,0,0),{a:512,b:5},8,512]]){
 const f=fixture(instruction,options),before=f.ram.slice(),regs=f.state.registers.slice(),r=f.run();
 trap(r,code,value);assert.equal(r.nextPC,options.pc??0);assert.deepEqual(f.ram,before);assert.deepEqual(f.state.registers,regs);
 assert.ok(f.reads.every(address=>address<4),'fault must not read data outside bounded RAM');
}
const f=fixture(0,{ramBytes:0});trap(f.run(),4,0);assert.equal(f.reads.length,0);
const edge={pc:0xfffffffc,registers:new Uint32Array(32),ramBytes:2**32,read8:address=>[0x13,0,0,0][address-0xfffffffc]};
assert.equal(step(edge).nextPC,0,'PC addition wraps exactly at32bits');
""")

    def test_system_and_reserved_encodings_keep_legacy_trap_contract(self):
        self.run_js(r"""
let r=fixture(0x00000073).run();trap(r,9,0x73);assert.equal(r.ecall,true);
r=fixture(0x00100073).run();trap(r,1,0x100073);assert.equal(r.ecall,false);
assert.equal(fixture(0x0000000f).run().retired,true);
for(const instruction of [0xffffffff,I(3,1,0x21,1),R(3,1,2,1,32),I(3,1,0x21,5),
 B(1,2,4,2),I(3,1,0,3,3),ST(1,2,0,3),0x0000100f,0x00001073,0x00200073]){
 r=fixture(instruction).run('rv32im');trap(r,2,instruction);assert.equal(r.ecall,false);
}
for(let funct=0;funct<8;funct++)trap(fixture(R(3,1,2,funct,1),{a:9,b:2}).run(),2);
""")

    def test_multiply_divide_match_independent_bigint_edges_and_random_pairs(self):
        self.run_js(r"""
const asSigned=n=>BigInt.asIntN(32,BigInt(n)),mask=0xffffffffn;
function oracle(a,b,funct){
 const au=BigInt(a),bu=BigInt(b),sa=asSigned(a),sb=asSigned(b);let value;
 if(funct===0)value=au*bu;
 else if(funct===1)value=(sa*sb)>>32n;
 else if(funct===2)value=(sa*bu)>>32n;
 else if(funct===3)value=(au*bu)>>32n;
 else if(funct===4)value=sb===0n?-1n:sa/sb;
 else if(funct===5)value=bu===0n?mask:au/bu;
 else if(funct===6)value=sb===0n?sa:sa%sb;
 else value=bu===0n?au:au%bu;
 return Number(value&mask);
}
const edges=[0,1,2,3,0xffff,0x10000,0x10001,0x7fffffff,0x80000000,0x80000001,0xfffeffff,0xffff0000,0xfffffffe,0xffffffff],pairs=[];
for(const a of edges)for(const b of edges)pairs.push([a,b]);
let seed=0x172905;const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return seed>>>0;};
for(let i=0;i<2048;i++)pairs.push([random(),random()]);
for(const [a,b]of pairs)for(let funct=0;funct<8;funct++){
 const f=fixture(R(3,1,2,funct,1),{a,b}),regs=f.state.registers.slice(),ram=f.ram.slice(),r=f.run('rv32im');
 assert.equal(r.retired,true);assert.equal(r.trapCode,0);assert.equal(r.destination,3);assert.equal(r.result,oracle(a,b,funct),JSON.stringify({a,b,funct}));
 assert.deepEqual(f.state.registers,regs);assert.deepEqual(f.ram,ram);
}
""")

    def test_decoder_uses_only_current_reads_and_never_caches_instruction_bytes(self):
        self.run_js(r"""
const f=fixture(I(3,1,1),{a:1});assert.equal(f.run().result,2);
new DataView(f.ram.buffer).setUint32(0,I(3,1,7),true);f.state.registers[1]=10;
assert.equal(f.run().result,17);assert.deepEqual(f.reads,[0,1,2,3,0,1,2,3]);
""")

    def test_invalid_host_shapes_and_read_values_fail_without_mutation(self):
        self.run_js(r"""
const f=fixture(I(3,1,1)),original=f.state.registers.slice(),memory=f.ram.slice();
for(const pc of [-1,.5,NaN,Infinity,2**32])assert.throws(()=>step({...f.state,pc}),/RISCV_PC_INVALID/);
for(const registers of [[],new Uint16Array(32),new Uint32Array(31),new Uint32Array(33)])assert.throws(()=>step({...f.state,registers}),/RISCV_REGISTERS_INVALID/);
if(typeof SharedArrayBuffer==='function')assert.throws(()=>step({...f.state,registers:new Uint32Array(new SharedArrayBuffer(128))}),/RISCV_REGISTERS_INVALID/);
for(const ramBytes of [-1,.5,NaN,Infinity,2**32+1])assert.throws(()=>step({...f.state,ramBytes}),/RISCV_RAM_INVALID/);
for(const read8 of [null,1,{}])assert.throws(()=>step({...f.state,read8}),/RISCV_READ8_INVALID/);
for(const value of [-1,256,.5,NaN,undefined])assert.throws(()=>step({...f.state,read8:()=>value}),/RISCV_READ8_INVALID/);
assert.throws(()=>step(f.state,{isa:'rv64im'}),/RISCV_ISA_INVALID/);
assert.deepEqual(f.state.registers,original);assert.deepEqual(f.ram,memory);
""")


if __name__=='__main__':
    unittest.main()
