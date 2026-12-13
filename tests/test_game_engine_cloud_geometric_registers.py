"""Exact coordinate work registers, authoritative reads and owned cleanup.

Only small RAM banks are used. The existing tensor fixture owns and checks
TemporaryDirectory/ArtifactBudget scratch and cleans it even on failure.
"""
import unittest

from tests import test_game_engine_cloud_tensor_geometry as fixture


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudGeometricRegisterTests(unittest.TestCase):
    def run_js(self, source):
        return fixture.RelationCloudTensorGeometryTests.run_js(self,
            "import {createRegisterBridge} from './qml/components/engine/RelationCloudGeometricRegisters.js';\n"
            "function run(generator){let next;do{next=generator.next();}while(!next.done);return next.value;}\n"
            "const raw=value=>Array.from(new Uint8Array(value.buffer,value.byteOffset,value.byteLength));\n"+source)

    def test_scoped_rows_reuse_owned_highwater_and_preserve_persistent_registers(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:64*4096,fixedCloud:0}),shared=pose(.37),writer=P.prepareMemory(memory,shared);
try{P.write32(writer,0,0xfacebeef);P.write32(writer,40*4096,0x87654321);}finally{P.releaseMemory(writer);}
const initial=memory.pages,original=initial.map(page=>page.cells.slice()),
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,maxBytes:16*4096}),
 retained=run(bridge.transition('DOMAIN','leave',{mean:Float64Array.from({length:256},(_,i)=>i/1024)})),
 persistentBytes=bridge.stats().activeRegisterBytes;
let highwater=null,peak=null,escaped=null;
try{
 for(let row=0;row<24;row++){
  const token=bridge.beginScope(),state=run(bridge.transition('BACKWARD','leave',{gradient:new Float64Array(2048).fill(row+.5)}));
  assert.equal(bridge.stats().scopeDepth,1);assert.ok(state.gradient.every(value=>value===row+.5));
  const observed=run(bridge.transition('ACCUMULATE','enter',retained));
  assert.deepEqual(observed.mean,retained.mean,'persistent domain operands remain fresh and live');
  if(row===0){highwater=memory.pages;peak=bridge.stats().peakRegisterBytes;escaped=state.gradient;}
  bridge.endScope(token);
  assert.equal(bridge.stats().activeRegisterBytes,persistentBytes);assert.equal(bridge.stats().scopeDepth,0);
  assert.equal(memory.pages,highwater,'rewind does not replace Paged ownership tables');
  assert.equal(bridge.stats().peakRegisterBytes,peak,'later rows reuse the actual same physical pages');
 }
 assert.throws(()=>bridge.transition('OUTPUT','enter',{escaped}),/REGISTERS_ARRAY_STALE/);
 assert.deepEqual(run(bridge.transition('DOMAIN','enter',retained)).mean,retained.mean);
 const outer=bridge.beginScope(),inner=bridge.beginScope();
 assert.throws(()=>bridge.endScope(outer),/REGISTERS_SCOPE_INVALID/);
 assert.equal(bridge.stats().scopeDepth,2);bridge.endScope(inner);bridge.endScope(outer);
 assert.throws(()=>bridge.endScope(outer),/REGISTERS_SCOPE_INVALID/);
}finally{bridge.close();}
assert.equal(memory.pages,initial);assert.deepEqual(memory.pages.map(page=>page.cells),original);
assert.equal(bridge.stats().registerBytes,0);assert.equal(bridge.stats().cacheBytes,0);
""")

    def test_verified_write_observations_match_fresh_decode_for_exact_bits_aliases_and_odd_edges(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudGeometricRegisters.js',import.meta.url);
let source=await readFile(url,'utf8');const anchor='entry=record.start%2===0?witness(record):null;';assert.ok(source.includes(anchor));
source=source.replace(anchor,'entry=null;').replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const fresh=(await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))).createRegisterBridge,results=[];
for(const make of [fresh,createRegisterBridge]){
 const memory=P.createMemory({byteLength:256*4096,fixedCloud:3}),shared=pose(.37),h=P.prepareMemory(memory,shared);
 try{P.write32(h,0,0xfacebeef);P.write32(h,200*4096,0x87654321);}finally{P.releaseMemory(h);}
 const original=memory.pages,originalBytes=original.map(page=>page.cells.slice()),bridge=make({memory,pose:shared,weightOffset:0,weightCount:8}),out=[];
 try{
  const values=Float64Array.from({length:3001},(_,i)=>i%5===0?-0:(i-1500)/1024),
   state=run(bridge.transition('BACKWARD','leave',{values,alias:values,u8:Uint8Array.of(7,8,9),u16:Uint16Array.of(65535),
    f32:Float32Array.of(-0,Number.MIN_VALUE,1.25),tail:Uint8Array.of(1,2,3)}));
  assert.equal(state.values,state.alias);assert.notEqual(state.values.buffer,values.buffer);
  assert.deepEqual(raw(state.values),raw(values));assert.ok(Object.is(state.values[0],-0));
  values.fill(9);state.values.fill(8);const reread=run(bridge.transition('OUTPUT','enter',state));
  for(const name of ['values','u8','u16','f32','tail'])out.push(raw(reread[name]));
  if((bridge.stats().activeRegisterBytes/2)%2)run(bridge.transition('INPUT','leave',{align:Uint8Array.of(0)}));
  const prefix=run(bridge.transition('INPUT','leave',{prefix:Uint8Array.of(71)})),prior=bridge.stats().writeWitnessHits,
   odd=run(bridge.transition('FFN','leave',{odd:Uint16Array.from({length:8203},(_,i)=>i&65535)}));
  assert.equal(bridge.stats().writeWitnessHits,prior,'odd-halfword starts keep independent fresh decoding');
  assert.deepEqual(run(bridge.transition('INPUT','enter',prefix)).prefix,Uint8Array.of(71));out.push(raw(odd.odd));
  results.push({out,stats:bridge.stats()});
 }finally{bridge.close();}
 assert.equal(memory.pages,original);assert.deepEqual(memory.pages.map(page=>page.cells),originalBytes);
 assert.equal(bridge.stats().cacheBytes,0);
}
assert.deepEqual(results[0].out,results[1].out);
for(const key of ['writtenHalfwords','observedScalars','transitions','phaseCount'])assert.equal(results[0].stats[key],results[1].stats[key],key);
assert.equal(results[0].stats.writeWitnessHits,0);assert.ok(results[1].stats.writeWitnessHits>0);
assert.ok(results[1].stats.readHalfwords<results[0].stats.readHalfwords,'verified current-cell witnesses replace only redundant fresh decoding');
""")

    def test_write_witness_detects_later_range_callbacks_chunk_callbacks_and_final_yield_mutations(self):
        self.run_js(r"""
for(const moment of ['next-range','next-chunk','final-yield']){
 const memory=P.createMemory({byteLength:64*4096,fixedCloud:4}),shared=pose(.29);
 // A physical page gap keeps the two commits inside this first logical chunk
 // separate; a callback can therefore alter its already committed first span.
 if(moment==='next-range'){const h=P.prepareMemory(memory,shared);try{P.write32(h,2*4096,0xfacebeef);}finally{P.releaseMemory(h);}}
 const initial=memory.pages,originalBytes=initial.map(page=>page.cells.slice());
 let armed=moment==='next-range',changed=false;
 function mutate(){const alias={...memory,pages:memory.pages},h=P.prepareMemory(alias,shared,{admitted:true});
  try{P.write16(h,4096,1);}finally{P.releaseMemory(h);}changed=true;}
 const bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,shouldCancel:()=>{
  if(armed&&!changed&&memory.pages.some(page=>page.index===1))mutate();return false;
 }}),length=moment==='final-yield'?1000:3001,work=bridge.transition('BACKWARD','leave',{x:new Float64Array(length).fill(1.25)});
 try{
  assert.equal(work.next().done,false);
  if(moment==='next-chunk')armed=true;
  if(moment==='final-yield')mutate();
  const observed=run(work);assert.equal(changed,true,moment);
  assert.equal(observed.x[0],1.2500000000000002,'changed current geometry must replace the proposed CPU value: '+moment);
  assert.equal(bridge.stats().writeWitnessHits,0,moment);assert.ok(bridge.stats().readHalfwords>0);
 }finally{bridge.close();}
 assert.equal(memory.pages,initial);assert.deepEqual(memory.pages.map(page=>page.cells),originalBytes);assert.equal(bridge.stats().cacheBytes,0);
}
""")

    def test_natural_register_alignment_accounts_for_padding_budget_and_scope_rewind(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:16*4096,fixedCloud:1}),shared=pose(.37),initial=memory.pages,
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,maxBytes:4096,maxCacheBytes:0});
try{
 const prefix=run(bridge.transition('INPUT','leave',{x:new Uint16Array(2043).fill(17)}));
 assert.equal(bridge.stats().activeRegisterBytes,4086);assert.equal(bridge.stats().paddingHalfwords,0);
 const scope=bridge.beginScope(),value=run(bridge.transition('FFN','leave',{x:Float64Array.of(-0)}));
 assert.ok(Object.is(value.x[0],-0));assert.equal(bridge.stats().activeRegisterBytes,4096);
 assert.equal(bridge.stats().reservedBytes,4096);assert.equal(bridge.stats().paddingHalfwords,1);
 assert.equal(bridge.stats().writtenHalfwords,2047,'padding consumes capacity without pretending to store another scalar');
 assert.deepEqual(run(bridge.transition('INPUT','enter',prefix)).x,new Uint16Array(2043).fill(17));
 assert.throws(()=>run(bridge.transition('NEXT','leave',{x:Uint16Array.of(9)})),/REGISTERS_BUDGET_EXCEEDED/);
 bridge.endScope(scope);assert.equal(bridge.stats().closed,true);assert.equal(bridge.stats().scopeDepth,0);
}finally{bridge.close();}
assert.equal(memory.pages,initial);
const second=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,maxBytes:8192,maxCacheBytes:0}),
 prefix=run(second.transition('INPUT','leave',{x:Uint16Array.of(7)})),bytes=second.stats().activeRegisterBytes;
try{for(let i=0;i<8;i++){const scope=second.beginScope();run(second.transition('FFN','leave',{x:Float64Array.of(i)}));
 assert.equal(second.stats().activeRegisterBytes,12);second.endScope(scope);assert.equal(second.stats().activeRegisterBytes,bytes);}
 assert.deepEqual(run(second.transition('INPUT','enter',prefix)).x,Uint16Array.of(7));
}finally{second.close();}
assert.equal(memory.pages,initial);
""")

    def test_adjacent_physical_page_spans_coalesce_without_crossing_occupied_gaps_or_changing_values(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudGeometricRegisters.js',import.meta.url),
 pgURL=new URL('./RelationCloudPagedGeometry.js',url).href,rawSource=await readFile(url,'utf8'),
 shim='import * as actual from '+JSON.stringify(pgURL)+';export * from '+JSON.stringify(pgURL)+';'+
 'export function read32Range(h,a,n){globalThis.__mergedRanges.reads++;globalThis.__mergedRanges.max=Math.max(globalThis.__mergedRanges.max,n);return actual.read32Range(h,a,n);}'+
 'export function write32Range(h,a,v,o){globalThis.__mergedRanges.writes++;globalThis.__mergedRanges.max=Math.max(globalThis.__mergedRanges.max,v.length);return actual.write32Range(h,a,v,o);}',
 shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64'),factories=[],results=[];
for(const merged of [false,true]){
 let source=rawSource.replace("from './RelationCloudPagedGeometry.js'",'from '+JSON.stringify(shimURL))
  .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
 if(!merged)source=source.replace('while(count<length-at&&count<CHUNK_WORDS){','while(false&&count<length-at&&count<CHUNK_WORDS){');
 factories.push((await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))).createRegisterBridge);
}
for(const make of factories){
 globalThis.__mergedRanges={reads:0,writes:0,max:0};
 const memory=P.createMemory({byteLength:128*4096,fixedCloud:8}),shared=pose(.67),h=P.prepareMemory(memory,shared);
 try{for(const index of [2,4,8])P.write32(h,index*4096,0xface0000+index);}finally{P.releaseMemory(h);}
 const original=memory.pages,originalBytes=original.map(page=>page.cells.slice()),bridge=make({memory,pose:shared,weightOffset:0,weightCount:8,maxCacheBytes:0,routeScratch:true});
 try{
  const tree={prefix:Uint16Array.of(7),values:Float64Array.from({length:5001},(_,i)=>i%2?-0:i/3),tail:Uint8Array.of(1,2,3)},
   state=run(bridge.transition('FFN','leave',tree)),next=run(bridge.transition('OUTPUT','enter',state));
  for(const name of Object.keys(tree))assert.deepEqual(raw(next[name]),raw(tree[name]),name);
  results.push({bytes:Object.values(next).map(raw),counts:{...globalThis.__mergedRanges},stats:bridge.stats()});
 }finally{bridge.close();}
 assert.equal(memory.pages,original);assert.deepEqual(memory.pages.map(page=>page.cells),originalBytes);
}
assert.deepEqual(results[0].bytes,results[1].bytes);
assert.ok(results[1].counts.reads<results[0].counts.reads);assert.ok(results[1].counts.writes<results[0].counts.writes);
assert.ok(results[1].counts.max>1024&&results[1].counts.max<=4096);
for(const key of ['writtenHalfwords','observedScalars','transitions','phaseCount'])assert.equal(results[0].stats[key],results[1].stats[key],key);
""")

    def test_write_witness_keeps_quota_large_entry_and_cancel_cleanup_contracts(self):
        self.run_js(r"""
for(const [length,quota,expectReuse] of [[1000,0,false],[16384,1024*1024,true],[17000,1024*1024,false]]){
 const memory=P.createMemory({byteLength:512*4096,fixedCloud:6}),shared=pose(.41),initial=memory.pages;
 let cancelled=false;const bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,maxBytes:1024*1024,maxCacheBytes:quota,shouldCancel:()=>cancelled});
 try{
  const input=Float64Array.from({length},(_,i)=>i%2?-0:i/1024),state=run(bridge.transition('BACKWARD','leave',{x:input})),stats=bridge.stats();
  assert.deepEqual(raw(state.x),raw(input));assert.equal(stats.writeWitnessHits>0,expectReuse);
  assert.ok(stats.cacheBytes<=quota&&stats.cacheBytes+stats.reservedBytes<=stats.budgetBytes);
  assert.equal(stats.cacheEntryLimitBytes,256*1024);
  const scope=bridge.beginScope(),work=bridge.transition('FFN','leave',{next:new Float64Array(3000).fill(3)});
  assert.equal(work.next().done,false);cancelled=true;assert.throws(()=>run(work),/GEOMETRIC_CANCELLED/);
  bridge.endScope(scope);assert.equal(bridge.stats().scopeDepth,0);assert.equal(bridge.stats().closed,true);
 }finally{bridge.close();}
 assert.equal(memory.pages,initial);assert.equal(bridge.stats().registerBytes,0);assert.equal(bridge.stats().cacheBytes,0);
}
""")

    def test_scoped_delayed_generators_and_cancelled_finally_cannot_reuse_retired_values(self):
        self.run_js(r"""
for(const alreadyRegistered of [false,true]){
 const memory=P.createMemory({byteLength:64*4096,fixedCloud:0}),shared=pose(.3),initial=memory.pages,
  bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8}),token=bridge.beginScope(),
  state=alreadyRegistered?run(bridge.transition('EMBED','leave',{x:Float64Array.of(1,2)})):{x:Float64Array.of(1,2)},
  delayed=bridge.transition('OUTPUT','enter',state);
 bridge.endScope(token);
 assert.throws(()=>run(delayed),/REGISTERS_SCOPE_STALE/);
 assert.equal(bridge.stats().closed,true);assert.equal(memory.pages,initial);
}
const memory=P.createMemory({byteLength:64*4096,fixedCloud:0}),shared=pose(.3),initial=memory.pages;let cancelled=false;
const bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,shouldCancel:()=>cancelled}),token=bridge.beginScope(),
 work=bridge.transition('BACKWARD','leave',{x:new Float64Array(4000).fill(3)});
assert.equal(work.next().done,false);cancelled=true;
assert.throws(()=>work.next(),/GEOMETRIC_CANCELLED/);
assert.equal(bridge.stats().closed,true);assert.equal(bridge.endScope(token),true,'finally cleanup preserves the cancellation error');
assert.equal(bridge.stats().scopeDepth,0);assert.equal(memory.pages,initial);assert.equal(bridge.stats().cacheBytes,0);
""")

    def test_scoped_capture_cannot_move_into_a_different_live_child_scope(self):
        self.run_js(r"""
for(const parentScope of [false,true]){
 const memory=P.createMemory({byteLength:64*4096,fixedCloud:0}),shared=pose(.3),initial=memory.pages,
  bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8}),outer=parentScope?bridge.beginScope():null,
  delayed=bridge.transition('OUTPUT','leave',{x:Float64Array.of(1,2)}),inner=bridge.beginScope();
 assert.throws(()=>run(delayed),/REGISTERS_SCOPE_STALE/);
 bridge.endScope(inner);if(parentScope)bridge.endScope(outer);
 assert.equal(bridge.stats().scopeDepth,0);assert.equal(bridge.stats().closed,true);assert.equal(memory.pages,initial);
}
""")

    def test_eight_kib_register_spans_match_retired_small_chunks_and_cancel_owned_work(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudGeometricRegisters.js',import.meta.url);
let source=await readFile(url,'utf8');assert.ok(source.includes('const CHUNK_WORDS=4096,'));
source=source.replace('const CHUNK_WORDS=4096,','const CHUNK_WORDS=1024,')
 .replace('const start=words&&spec.bytes>=4?cursor+cursor%2:cursor;','const start=cursor;')
 .replace('while(count<length-at&&count<CHUNK_WORDS){','while(false&&count<length-at&&count<CHUNK_WORDS){')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const retired=(await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))).createRegisterBridge,
 shared=pose(.37),values=Float64Array.from({length:5001},(_,i)=>i%5===0?-0:(i-2500)/1024),results=[];
for(const make of [retired,createRegisterBridge]){
 const memory=P.createMemory({byteLength:64*4096,fixedCloud:0}),initial=memory.pages;
 let cancelled=false;const bridge=make({memory,pose:shared,weightOffset:0,weightCount:8,maxCacheBytes:0,shouldCancel:()=>cancelled});
 try{
  const first=run(bridge.transition('DOMAIN','leave',{pad:Uint8Array.of(77),values}));
  assert.deepEqual(raw(first.values),raw(values));assert.deepEqual(first.pad,Uint8Array.of(77));
  const observed=run(bridge.transition('BALANCE','enter',first));assert.deepEqual(raw(observed.values),raw(values));
  results.push({bytes:raw(observed.values),stats:bridge.stats()});
  const scope=bridge.beginScope(),work=bridge.transition('BACKWARD','leave',{x:new Float64Array(12000).fill(7)});
  assert.equal(work.next().done,false);cancelled=true;assert.throws(()=>work.next(),/GEOMETRIC_CANCELLED/);
  bridge.endScope(scope);assert.equal(bridge.stats().scopeDepth,0);assert.equal(memory.pages,initial);
 }finally{bridge.close();}
}
assert.deepEqual(results[0].bytes,results[1].bytes);
for(const key of ['writtenHalfwords','observedScalars','phaseCount'])assert.equal(results[0].stats[key],results[1].stats[key],key);
assert.ok(results[1].stats.writtenCells<results[0].stats.writtenCells,'fewer partial chunk boundaries repeat a neighbour cell');
assert.ok(results[1].stats.readHalfwords<results[0].stats.readHalfwords);
""")

    def test_temporary_register_routes_use_all_nine_carriers_and_fresh_cells_then_disappear(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:64*4096,fixedCloud:0}),shared=pose(.37),h=P.prepareMemory(memory,shared);
try{P.write32(h,0,0x1234abcd);P.write32(h,20*4096,0x87654321);}finally{P.releaseMemory(h);}
const initial=memory.pages,before=initial.map(page=>page.cells.slice()),events=[],
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,routeScratch:true,onPhase:event=>events.push(event)}),
 values=Float64Array.from({length:9*512},(_,i)=>i/1024),expected=values.slice();
try{
 const written=run(bridge.transition('EMBED','leave',{values}));assert.deepEqual(written.values,values);
 const sample=events[0].registerSample;assert.equal(new Set(sample.clouds).size,9);
 for(let i=0;i<sample.addresses.length;i++){
  const address=sample.addresses[i],page=Math.floor(address/P.PAGE_BYTES),cloud=page%9,
   cell=memory.pages.find(value=>value.index===page).cells[(address%4096)/4],
   x=((cell&2047)+.5)/2048-.5,y=(((cell>>>11)&2047)+.5)/2048-.5,z=((cell>>>22)+.5)/1024-.5,
   point=new Float32Array(3),p=cloud*3,f=cloud*9;
  for(let d=0;d<3;d++)point[d]=shared.centers[p+d]+shared.frames[f+d]*x+shared.frames[f+3+d]*y+shared.frames[f+6+d]*z;
  assert.equal(sample.clouds[i],cloud);assert.deepEqual(sample.positions.subarray(i*3,i*3+3),point);
 }
 // Mutate one actual register value on every routed carrier. Old CPU arrays
 // remain unchanged; exact cell witnesses must reject their cached values.
 const alias={...memory,pages:memory.pages},writer=P.prepareMemory(alias,shared,{admitted:true});
 try{for(let page=1;page<=9;page++){
  const value=1000+page,bytes=new ArrayBuffer(8);new DataView(bytes).setFloat64(0,value,true);
  P.write32Range(writer,page*4096,new Uint32Array(bytes));expected[(page-1)*512]=value;
 }}finally{P.releaseMemory(writer);}
 assert.deepEqual(written.values,values);const observed=run(bridge.transition('ATTENTION','enter',written));
 assert.deepEqual(observed.values,expected);assert.ok(bridge.stats().cacheMisses>0);
}finally{bridge.close();}
assert.equal(memory.pages,initial);assert.deepEqual(memory.pages.map(page=>page.cells),before);
assert.equal(bridge.stats().registerBytes,0);assert.equal(bridge.stats().cacheBytes,0);
assert.equal(memory.fixedCloud,0,'The retained one-sphere model did not move');
""")

    def test_float_bits_views_aliases_and_fresh_reads_are_exact(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:64*4096,fixedCloud:3}),shared=pose(.73),
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8}),
 values=Float64Array.of(0,-0,Number.MIN_VALUE,-Number.MIN_VALUE,Number.MAX_VALUE,-Number.MAX_VALUE,Math.PI,1/3),
 original=raw(values),bytes=new Uint8Array([99,1,2,3,88]),view=bytes.subarray(1,4),
 tree={values,again:values,nested:[{u8:view,i16:Int16Array.of(-32768,32767,0),u32:Uint32Array.of(0xffffffff,0),
  f32:Float32Array.of(-0,1e-40,1.25)}],flag:true,name:'state',nothing:null,count:3};
try{
 const written=run(bridge.transition('INPUT','leave',tree));
 assert.deepEqual(raw(written.values),original);assert.equal(written.values,written.again);
 assert.equal(written.values.byteOffset,0);assert.notEqual(written.values.buffer,values.buffer);
 assert.deepEqual(written.nested[0].u8,Uint8Array.of(1,2,3));assert.equal(written.nested[0].u8.buffer.byteLength,3);
 assert.ok(Object.is(written.values[1],-0));assert.ok(Object.is(written.nested[0].f32[0],-0));
 values.fill(NaN);written.values.fill(777);view.fill(7);
 const observed=run(bridge.transition('ATTENTION','enter',written));
 assert.deepEqual(raw(observed.values),original);assert.deepEqual(observed.nested[0].u8,Uint8Array.of(1,2,3));
 assert.equal(observed.values,observed.again);assert.equal(bridge.stats().phaseCount,1);
 assert.ok(bridge.stats().writtenHalfwords>0&&bridge.stats().readHalfwords>0);
}finally{bridge.close();}
assert.equal(memory.pages.length,0);assert.equal(bridge.stats().registerBytes,0);
""")

    def test_changing_geometric_register_cells_changes_the_next_observed_operand(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:16*4096,fixedCloud:2}),shared=pose(.31),events=[],
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,onPhase:event=>events.push(event)}),
 input=Int16Array.of(7,8),first=run(bridge.transition('EMBED','leave',{input}));
assert.equal(events.length,1);const firstPositions=events[0].registerSample.positions.slice();
assert.equal(events[0].registerSample.addresses[0],4096);
// Deliberately perturb the actual shared coordinate page through a separate
// descriptor, as a diagnostic; no decoded array is edited for this change.
const alias={...memory,pages:memory.pages},h=P.prepareMemory(alias,shared,{admitted:true});
try{P.write16(h,4096,99);}finally{P.releaseMemory(h);}
const next=run(bridge.transition('FFN','enter',{input:first.input}));assert.deepEqual(next.input,Int16Array.of(99,8));
input[0]=13;input[1]=14;const second=run(bridge.transition('FFN','leave',{input}));
assert.deepEqual(second.input,Int16Array.of(13,14));assert.equal(events.length,2);
assert.deepEqual(events[0].registerSample.addresses,events[1].registerSample.addresses);
assert.notDeepEqual(firstPositions,events[1].registerSample.positions);
for(const event of events){assert.equal(event.verified,true);assert.ok(event.registerSample.positions.length<=256*3);
 assert.ok(event.registerSample.clouds.every(cloud=>cloud===2));assert.ok(event.registerSample.addresses.every(address=>address>=4096));}
events[1].registerSample.positions.fill(NaN);events[1].registerSample.addresses.fill(0);
assert.deepEqual(run(bridge.transition('OUTPUT','enter',{input})).input,Int16Array.of(13,14));
bridge.close();assert.equal(memory.pages.length,0);
""")

    def test_borrowing_skips_occupied_and_sparse_weight_pages_and_cleans_exactly(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:12*4096,fixedCloud:7}),shared=pose(.5),h=P.prepareMemory(memory,shared);
try{for(const page of [1,3,7])P.write32(h,page*4096,0xface0000+page);}finally{P.releaseMemory(h);}
const original=memory.pages,bytes=original.map(page=>raw(page.cells)),events=[],
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:5*2048,weightCount:2048,maxBytes:5*4096,onPhase:event=>events.push(event)}),
 input=Float64Array.from({length:2200},(_,i)=>i+.125),result=run(bridge.transition('BACKWARD','leave',{input}));
assert.deepEqual(raw(result.input),raw(input));assert.equal(bridge.stats().registerBytes,5*4096);
assert.deepEqual(memory.pages.filter(page=>![1,3,7].includes(page.index)).map(page=>page.index),[0,2,4,6,8]);
assert.ok(events[0].registerSample.addresses.every(address=>[0,2,4,6,8].includes(Math.floor(address/4096))));
assert.deepEqual(run(bridge.weights(new Float64Array(2048))).slice(0,8),new Float64Array(8));
bridge.close();assert.equal(memory.pages,original);assert.deepEqual(memory.pages.map(page=>raw(page.cells)),bytes);
assert.equal(bridge.stats().registerBytes,0);assert.equal(bridge.stats().borrowedPages,0);assert.equal(bridge.close(),false);
""")

    def test_weights_are_fresh_geometric_values_and_pose_is_owned(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:8*4096,fixedCloud:5}),shared=pose(.9),h=P.prepareMemory(memory,shared);
try{P.write16Batch(h,Uint32Array.of(6,8,10,12,14),Uint16Array.of(32767,32768,0,1,65535));}finally{P.releaseMemory(h);}
const original=memory.pages.map(page=>raw(page.cells)),bridge=createRegisterBridge({memory,pose:shared,weightOffset:3,weightCount:5}),
 stale=new Float64Array(5).fill(NaN),expected=Float64Array.of(32767/1024,-32,0,1/1024,-1/1024);
shared.frames.fill(0);shared.centers.fill(8);assert.deepEqual(run(bridge.weights(stale)),expected);
stale.fill(5);assert.deepEqual(run(bridge.weights(stale)),expected);
assert.throws(()=>bridge.weights(new Float64Array(4)),/WEIGHTS_INVALID/);
bridge.close();assert.deepEqual(memory.pages.map(page=>raw(page.cells)),original);
""")

    def test_exact_cache_reuses_only_private_observations_and_unchanged_stores(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:32*4096,fixedCloud:1}),shared=pose(.62),h=P.prepareMemory(memory,shared);
try{P.write16Batch(h,Uint32Array.of(0,2,4),Uint16Array.of(1536,65535,32768));}finally{P.releaseMemory(h);}
const bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:3}),
 source=Float64Array.of(-0,Number.MIN_VALUE,Math.PI),original=raw(source),
 first=run(bridge.transition('EMBED','leave',{source})),before=bridge.stats(),
 unchanged=run(bridge.transition('ATTENTION','leave',first)),after=bridge.stats();
assert.deepEqual(raw(unchanged.source),original);assert.equal(after.writtenHalfwords,before.writtenHalfwords);
assert.equal(after.readHalfwords,before.readHalfwords);assert.equal(after.unchangedStores,1);
assert.ok(after.cacheHits>before.cacheHits&&after.cacheCellsRead>before.cacheCellsRead);
first.source.fill(NaN);source.fill(777);unchanged.source.fill(888);
assert.deepEqual(raw(run(bridge.transition('FFN','enter',first)).source),original);
const fresh=run(bridge.transition('OUTPUT','enter',first));fresh.source[0]=0;fresh.source[1]=0;
const zero=run(bridge.transition('OUTPUT','leave',fresh));
assert.equal(Object.is(zero.source[0],-0),false);assert.equal(zero.source[1],0);
assert.ok(bridge.stats().writtenHalfwords>after.writtenHalfwords);
assert.equal(bridge.stats().readHalfwords,after.readHalfwords,'verified rewritten cells need no redundant decode');
assert.ok(bridge.stats().writeWitnessHits>after.writeWitnessHits&&bridge.stats().cacheCellsRead>after.cacheCellsRead);
const expected=Float64Array.of(1.5,-1/1024,-32),stale=new Float64Array(3).fill(NaN),weights=run(bridge.weights(stale)),a=bridge.stats();
assert.deepEqual(weights,expected);weights.fill(99);stale.fill(5);
assert.deepEqual(run(bridge.weights(stale)),expected);const b=bridge.stats();
assert.equal(b.readHalfwords,a.readHalfwords);assert.ok(b.cacheHits>a.cacheHits&&b.cacheCellsRead>=a.cacheCellsRead+2);
assert.ok(b.cacheBytes>0&&b.cacheBytes+b.reservedBytes<=b.budgetBytes);bridge.close();
assert.equal(bridge.stats().cacheBytes,0);assert.equal(bridge.stats().cacheEntries,0);
""")

    def test_cell_page_and_cell_buffer_changes_invalidate_cache_before_observation(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:16*4096,fixedCloud:2}),shared=pose(.41),
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8}),
 source=Int16Array.of(7,8),first=run(bridge.transition('EMBED','leave',{source}));
run(bridge.transition('INPUT','enter',first));const a=bridge.stats();
// Whole-cell writes on private borrowed pages retain page identity. A
// neighbouring disjoint register must not invalidate our unchanged cells.
run(bridge.transition('ATTENTION','leave',{other:Int16Array.of(11,12)}));
assert.deepEqual(run(bridge.transition('OUTPUT','enter',first)).source,source);
assert.ok(bridge.stats().cacheHits>a.cacheHits);let previous=bridge.stats();
const page=memory.pages.find(page=>page.index===1);page.cells=page.cells.slice();
assert.deepEqual(run(bridge.transition('OUTPUT','enter',first)).source,source);
assert.ok(bridge.stats().readHalfwords>previous.readHalfwords&&bridge.stats().cacheMisses>previous.cacheMisses);
const alias={...memory,pages:memory.pages},h=P.prepareMemory(alias,shared,{admitted:true});
try{P.write16(h,4096,99);}finally{P.releaseMemory(h);}
previous=bridge.stats();const changed=run(bridge.transition('FFN','enter',first));
assert.deepEqual(changed.source,Int16Array.of(99,8));assert.ok(bridge.stats().cacheMisses>previous.cacheMisses);
changed.source.fill(500);assert.deepEqual(run(bridge.transition('FFN','enter',changed)).source,Int16Array.of(99,8));
// A foreign page-object substitution is not an owned publication. The Paged
// authority check rejects it rather than blessing equal numeric contents.
const slot=memory.pages.findIndex(page=>page.index===1);memory.pages[slot]={index:1,cells:page.cells.slice()};
assert.throws(()=>run(bridge.transition('FFN','enter',first)),/PAGED_MEMORY_STALE/);
assert.equal(bridge.stats().closed,true);assert.equal(memory.pages.length,0);
""")

    def test_weight_cache_detects_changed_shared_coordinates_and_invalid_cell_storage(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:16*4096,fixedCloud:6}),shared=pose(.23),h=P.prepareMemory(memory,shared);
try{P.write16Batch(h,Uint32Array.of(2,4,6),Uint16Array.of(1024,2048,3072));}finally{P.releaseMemory(h);}
const initial=memory.pages,bridge=createRegisterBridge({memory,pose:shared,weightOffset:1,weightCount:3}),fallback=new Float64Array(3);
assert.deepEqual(run(bridge.weights(fallback)),Float64Array.of(1,2,3));
assert.deepEqual(run(bridge.weights(fallback)),Float64Array.of(1,2,3));let before=bridge.stats();
const alias={...memory,pages:memory.pages},diagnostic=P.prepareMemory(alias,shared,{admitted:true});
try{P.write16(diagnostic,4,4096);}finally{P.releaseMemory(diagnostic);}
assert.deepEqual(run(bridge.weights(fallback)),Float64Array.of(1,4,3));
assert.ok(bridge.stats().cacheMisses>before.cacheMisses&&bridge.stats().readHalfwords>before.readHalfwords);
// The cache cannot make malformed geometry readable. Changed cell storage
// returns to Paged's fresh shape/pose/margin-checked observation path.
memory.pages[0].cells=new Uint32Array(2);
assert.throws(()=>run(bridge.weights(fallback)),/PAGED_PAGE_CELLS_INVALID/);
assert.equal(bridge.stats().closed,true);assert.equal(memory.pages,initial);
""")

    def test_witness_cache_shares_the_workspace_budget_and_can_be_disabled(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:32*4096,fixedCloud:0}),shared=pose(.52),
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,maxBytes:8192});
const x=new Float64Array(200).fill(1),y=new Float64Array(200).fill(2),z=new Float64Array(400).fill(3),
 a=run(bridge.transition('INPUT','leave',{x}));
assert.ok(bridge.stats().cacheBytes>0);
const b=run(bridge.transition('FFN','leave',{y}));
assert.equal(bridge.stats().cacheEntries,1);assert.ok(bridge.stats().cacheBytes+bridge.stats().reservedBytes<=8192);
const c=run(bridge.transition('OUTPUT','leave',{z}));
assert.equal(bridge.stats().reservedBytes,8192);assert.equal(bridge.stats().cacheBytes,0);
assert.deepEqual(run(bridge.transition('LOSS','enter',{a,b,c})),{a,b,c});bridge.close();
const uncached=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,maxCacheBytes:0}),
 first=run(uncached.transition('EMBED','leave',{x:Float64Array.of(1,2)})),before=uncached.stats();
run(uncached.transition('FFN','leave',first));assert.ok(uncached.stats().writtenHalfwords>before.writtenHalfwords);
assert.ok(uncached.stats().readHalfwords>before.readHalfwords);assert.equal(uncached.stats().cacheBytes,0);
assert.equal(uncached.stats().cacheHits,0);uncached.close();
assert.throws(()=>createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,maxBytes:4096,maxCacheBytes:4097}),/BUDGET_INVALID/);
""")

    def test_cache_preflights_cancel_and_cannot_reuse_late_closed_work(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:64*4096,fixedCloud:8}),shared=pose(.17);let cancel=false;
const bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,shouldCancel:()=>cancel}),
 first=run(bridge.transition('EMBED','leave',{x:new Float64Array(2000).fill(.25)})),
 next=bridge.transition('ATTENTION','enter',first);
cancel=true;
assert.throws(()=>next.next(),/GEOMETRIC_CANCELLED/);assert.equal(bridge.stats().cacheBytes,0);assert.equal(memory.pages.length,0);
const late=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8}),
 state=run(late.transition('EMBED','leave',{x:new Float64Array(1000).fill(.5)})),
 work=late.transition('FFN','leave',state);assert.equal(work.next().done,false);late.close();
assert.throws(()=>work.next(),/REGISTERS_CLOSED/);assert.equal(late.stats().cacheBytes,0);assert.equal(memory.pages.length,0);
""")

    def test_cache_preflight_callback_changes_are_observed_before_atomic_reuse(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:64*4096,fixedCloud:4}),shared=pose(.47);let armed=false,calls=0,changed=false,diagnostic;
const bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,shouldCancel:()=>{
 if(armed&&++calls===3){P.write16(diagnostic,4096,1);changed=true;}return false;
}}),first=run(bridge.transition('EMBED','leave',{x:new Float64Array(1000).fill(1.25)})),
 alias={...memory,pages:memory.pages};diagnostic=P.prepareMemory(alias,shared,{admitted:true});
try{
 armed=true;const observed=run(bridge.transition('ATTENTION','enter',first));
 assert.equal(changed,true);assert.ok(calls>=3);assert.equal(observed.x[0],1.2500000000000002);
 assert.equal(P.read16(diagnostic,4096),1);assert.ok(bridge.stats().cacheMisses>0);
}finally{P.releaseMemory(diagnostic);bridge.close();}
assert.equal(memory.pages.length,0);
""")

    def test_cache_certificate_never_spans_external_generator_yields(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:64*4096,fixedCloud:5}),shared=pose(.19),
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8}),
 first=run(bridge.transition('EMBED','leave',{x:new Float64Array(1000).fill(1.25)})),
 before=bridge.stats(),observation=bridge.transition('ATTENTION','enter',first).next();
// Every physical cell, page identity and private result copy complete in this
// one next() interval. There is no suspended cache certificate to invalidate.
assert.equal(observation.done,true);assert.ok(bridge.stats().cacheHits>before.cacheHits);
const alias={...memory,pages:memory.pages},diagnostic=P.prepareMemory(alias,shared,{admitted:true});
try{
 const rewrite=bridge.transition('FFN','leave',first),prior=bridge.stats();
 // Comparing the computed CPU bits can yield BEFORE the coordinate witness.
 assert.equal(rewrite.next().done,false);P.write16(diagnostic,4096,1);
 const rewritten=run(rewrite);assert.equal(rewritten.x[0],1.25);
 assert.equal(P.read16(diagnostic,4096),0);
 assert.ok(bridge.stats().writtenHalfwords>prior.writtenHalfwords&&bridge.stats().cacheMisses>prior.cacheMisses);
}finally{P.releaseMemory(diagnostic);bridge.close();}
assert.equal(memory.pages.length,0);
""")

    def test_large_operands_do_not_create_unbounded_atomic_cache_scans(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:128*4096,fixedCloud:1}),shared=pose(.38),
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8}),
 first=run(bridge.transition('EMBED','leave',{x:new Float64Array(20000).fill(.25)}));
assert.equal(bridge.stats().cacheEntryLimitBytes,256*1024);assert.equal(bridge.stats().cacheEntries,0);
const fresh=bridge.transition('ATTENTION','enter',first);assert.equal(fresh.next().done,false);
const observed=run(fresh);assert.deepEqual(observed.x,first.x);assert.equal(bridge.stats().cacheHits,0);
bridge.close();assert.equal(memory.pages.length,0);
""")

    def test_word_comparison_keeps_all_byte_lanes_odd_tails_and_original_yield_chunks(self):
        self.run_js(r"""
for(const length of [1,3,4,7,2047,2048,2049]){
 const memory=P.createMemory({byteLength:32*4096,fixedCloud:3}),shared=pose(.51),
  bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8}),
  original=Uint8Array.from({length},(_,i)=>(i*31+17)&255);
 try{
  let state=run(bridge.transition('INPUT','leave',{x:original})),compared=bridge.transition('FFN','leave',state),yields=0,next;
  do{next=compared.next();if(!next.done)yields++;}while(!next.done);
  assert.equal(yields,Math.ceil(length/2048),'Unchanged-store comparison retains the same cancellation/yield chunk');
  assert.deepEqual(next.value.x,original);assert.equal(bridge.stats().unchangedStores,1);state=next.value;
  for(const index of new Set([0,Math.min(1,length-1),Math.min(2,length-1),Math.min(3,length-1),length-1])){
   state.x[index]^=1;const expected=state.x.slice(),before=bridge.stats();
   state=run(bridge.transition('FFN','leave',state));
   assert.deepEqual(state.x,expected);assert.ok(bridge.stats().writtenHalfwords>before.writtenHalfwords,
    'Every changed byte lane and non-word tail must commit fresh geometric cells');
  }
 }finally{bridge.close();}
 assert.equal(memory.pages.length,0);
}
""")

    def test_peak_register_bytes_count_committed_pages_and_preserve_original_pages(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:32*4096,fixedCloud:7}),shared=pose(.43),h=P.prepareMemory(memory,shared);
try{P.write32(h,20*4096,0xfacebeef);}finally{P.releaseMemory(h);}
const original=memory.pages,originalBytes=raw(original[0].cells),
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,maxCacheBytes:0});
try{
 const empty=run(bridge.transition('INPUT','leave',{x:new Uint32Array(512)}));
 assert.equal(bridge.stats().peakRegisterBytes,0);assert.equal(bridge.stats().registerBytes,0);
 const small=run(bridge.transition('FFN','leave',{x:Uint16Array.of(7)}));
 assert.equal(bridge.stats().peakRegisterBytes,4096);assert.equal(bridge.stats().registerBytes,4096);
 const large=run(bridge.transition('BACKWARD','leave',{x:new Uint8Array(9000).fill(41)}));
 assert.equal(bridge.stats().peakRegisterBytes,bridge.stats().registerBytes);
 assert.equal(bridge.stats().registerBytes,memory.pages.filter(page=>page.index!==20).length*P.PAGE_BYTES);
 assert.deepEqual(run(bridge.transition('OUTPUT','enter',{empty,small,large})),{empty,small,large});
 assert.deepEqual(raw(original[0].cells),originalBytes);
}finally{bridge.close();}
assert.equal(memory.pages,original);assert.equal(bridge.stats().registerBytes,0);assert.ok(bridge.stats().peakRegisterBytes>4096);
""")

    def test_whole_cell_stores_preserve_both_odd_halfword_edges_and_neighbours(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:32*4096,fixedCloud:3}),shared=pose(.81),
 bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8}),
 // 16-bit registers intentionally remain unaligned, so this still exercises
 // both shared halfword edges after natural alignment of Float32/64 values.
 prefix=Uint16Array.from({length:2047},(_,i)=>i+1),middle=Uint16Array.of(0x1234,0,65535,17),suffix=Uint16Array.of(0xabcd),
 a=run(bridge.transition('EMBED','leave',{prefix})),b=run(bridge.transition('ATTENTION','leave',{middle})),
 c=run(bridge.transition('FFN','leave',{suffix}));
assert.deepEqual(raw(run(bridge.transition('OUTPUT','enter',a)).prefix),raw(prefix));
assert.deepEqual(raw(run(bridge.transition('OUTPUT','enter',b)).middle),raw(middle));
assert.deepEqual(run(bridge.transition('OUTPUT','enter',c)).suffix,suffix);
prefix[prefix.length-1]=0xbeef;const nextA=run(bridge.transition('EMBED','leave',{prefix}));
assert.deepEqual(raw(run(bridge.transition('ATTENTION','enter',b)).middle),raw(middle));
middle.set([0xabcd,1,7,65534]);const nextB=run(bridge.transition('FFN','leave',{middle}));
assert.deepEqual(raw(run(bridge.transition('OUTPUT','enter',nextA)).prefix),raw(prefix));
assert.deepEqual(raw(run(bridge.transition('OUTPUT','enter',nextB)).middle),raw(middle));
assert.deepEqual(run(bridge.transition('OUTPUT','enter',c)).suffix,suffix);
assert.ok(bridge.stats().writtenCells>0&&bridge.stats().cacheMisses>0);bridge.close();assert.equal(memory.pages.length,0);
""")

    def test_bulk_range_path_uses_bounded_page_spans_and_exact_direct_byte_copies(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudGeometricRegisters.js',import.meta.url),
 pgURL=new URL('./RelationCloudPagedGeometry.js',url).href;
globalThis.__registerRanges={reads:0,writes:0,scalarWrites:0,maxWords:0};
const shim='import * as actual from '+JSON.stringify(pgURL)+';export * from '+JSON.stringify(pgURL)+';'+
 'export function read32Range(h,a,n){globalThis.__registerRanges.reads++;globalThis.__registerRanges.maxWords=Math.max(globalThis.__registerRanges.maxWords,n);return actual.read32Range(h,a,n);}'+
 'export function write32Range(h,a,v,o){globalThis.__registerRanges.writes++;globalThis.__registerRanges.maxWords=Math.max(globalThis.__registerRanges.maxWords,v.length);return actual.write32Range(h,a,v,o);}'+
 'export function write32(...args){globalThis.__registerRanges.scalarWrites++;return actual.write32(...args);}',
 shimURL='data:text/javascript;base64,'+Buffer.from(shim).toString('base64'),
 source=(await readFile(url,'utf8')).replace("from './RelationCloudPagedGeometry.js'",'from '+JSON.stringify(shimURL))
  .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href)),
 {createRegisterBridge:bulk}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')),
 memory=P.createMemory({byteLength:32*4096,fixedCloud:7}),shared=pose(.67),h=P.prepareMemory(memory,shared);
try{for(const index of [2,4,8])P.write32(h,index*4096,0xface0000+index);}finally{P.releaseMemory(h);}
const original=memory.pages,originalBytes=memory.pages.map(page=>raw(page.cells)),
 bridge=bulk({memory,pose:shared,weightOffset:0,weightCount:8}),
 values=Float64Array.from({length:4096},(_,i)=>i%5===0?-0:(i%5===1?Number.MIN_VALUE:(i%5===2?-Number.MAX_VALUE:(i%5===3?Math.PI:-i)))),
 result=run(bridge.transition('EMBED','leave',{values}));
assert.deepEqual(raw(result.values),raw(values));
assert.equal(globalThis.__registerRanges.writes,6);assert.equal(globalThis.__registerRanges.reads,0);
assert.equal(bridge.stats().writeWitnessHits,1);assert.ok(bridge.stats().cacheCellsRead>=8192);
assert.equal(globalThis.__registerRanges.scalarWrites,0);assert.equal(globalThis.__registerRanges.maxWords,2048);
assert.equal(bridge.stats().writtenCells,8192);assert.equal(bridge.stats().writtenHalfwords,16384);
const before={...globalThis.__registerRanges};assert.deepEqual(raw(run(bridge.transition('ATTENTION','enter',result)).values),raw(values));
assert.deepEqual(globalThis.__registerRanges,before);bridge.close();
assert.equal(memory.pages,original);assert.deepEqual(memory.pages.map(page=>raw(page.cells)),originalBytes);
""")

    def test_portable_endian_conversion_keeps_exact_types_and_odd_byte_padding(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudGeometricRegisters.js',import.meta.url),
 pgURL=new URL('./RelationCloudPagedGeometry.js',url).href,
 source=(await readFile(url,'utf8')).replace("from './RelationCloudPagedGeometry.js'",'from '+JSON.stringify(pgURL))
  .replace('const LITTLE_ENDIAN=new Uint8Array(Uint16Array.of(1).buffer)[0]===1;','const LITTLE_ENDIAN=false;')
  .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href)),
 {createRegisterBridge:portable}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')),
 memory=P.createMemory({byteLength:32*4096,fixedCloud:6}),shared=pose(.28),h=P.prepareMemory(memory,shared);
try{P.write16Batch(h,Uint32Array.of(2,4,6),Uint16Array.of(1024,32768,65535));}finally{P.releaseMemory(h);}
const bridge=portable({memory,pose:shared,weightOffset:1,weightCount:3}),input={
 u8:Uint8Array.of(1,2,255),i8:Int8Array.of(-128,-1,127),i16:Int16Array.of(-32768,0,32767),u16:Uint16Array.of(0xffff,0xface,1),
 i32:Int32Array.of(-2147483648,2147483647,-1),u32:Uint32Array.of(0xfacebeef,0xffffffff,0),
 f32:Float32Array.of(-0,1e-40,-1.25),f64:Float64Array.of(-0,Number.MIN_VALUE,-Number.MAX_VALUE,Math.PI)},
 written=run(bridge.transition('EMBED','leave',input));
for(const name of Object.keys(input))assert.deepEqual(raw(written[name]),raw(input[name]));
assert.deepEqual(run(bridge.weights(new Float64Array(3))),Float64Array.of(1,-32,-1/1024));
input.u8.set([3,5,7]);input.i8.set([9,11,13]);input.f64[3]=-Math.PI;
const changed=run(bridge.transition('FFN','leave',input)),observed=run(bridge.transition('OUTPUT','enter',changed));
for(const name of Object.keys(input))assert.deepEqual(raw(observed[name]),raw(input[name]));
bridge.close();assert.equal(memory.pages.length,1);
""")

    def test_partial_cell_commit_keeps_guard_callbacks_outside_neighbour_preservation(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:16*4096,fixedCloud:8}),shared=pose(.35);let armed=false,calls=0,changed=false,diagnostic;
const bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,shouldCancel:()=>{
 if(armed&&++calls===4){P.write16(diagnostic,4096,9);changed=true;}return false;
}}),prefix=run(bridge.transition('EMBED','leave',{prefix:Uint16Array.of(7)})),alias={...memory,pages:memory.pages};
diagnostic=P.prepareMemory(alias,shared,{admitted:true});
try{
 armed=true;const middle=run(bridge.transition('FFN','leave',{middle:Uint16Array.of(99)}));
 assert.equal(changed,true);assert.ok(calls>=4);assert.deepEqual(middle.middle,Uint16Array.of(99));
 assert.equal(P.read16(diagnostic,4096),9);
 assert.deepEqual(run(bridge.transition('OUTPUT','enter',prefix)).prefix,Uint16Array.of(9));
}finally{P.releaseMemory(diagnostic);bridge.close();}
assert.equal(memory.pages.length,0);
""")

    def test_one_mib_cache_preserves_six_domain_updates_io_and_phases_with_less_workspace(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),root=new URL('./qml/components/engine/',import.meta.url),
 registerURL=new URL('RelationCloudGeometricRegisters.js',root),coreURL=new URL('RelationCloudGeometricComputer.js',root),
 O=await import(new URL('RelationCloudOmni.js',root)),S=await import(new URL('RelationCloudLanguageScene.js',root)),
 G=await import(new URL('RelationCloudGeometry.js',root)),M=await import(new URL('RelationCloudMath.js',root));
globalThis.__cacheQuota=null;globalThis.__quotaStats=[];
let registerSource=await readFile(registerURL,'utf8');const quotaAnchor="integer(maxCacheBytes,0,maxBytes,'REGISTERS_BUDGET_INVALID');";
assert.ok(registerSource.includes(quotaAnchor));
registerSource=registerSource.replace(quotaAnchor,'maxCacheBytes=globalThis.__cacheQuota??maxBytes;'+quotaAnchor)
 .replace('return Object.freeze({transition,weights,close,stats,beginScope,endScope});','return Object.freeze({transition,weights,beginScope,endScope,close(){globalThis.__quotaStats.push(stats());return close();},stats});')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,registerURL).href));
const registerShim='data:text/javascript;base64,'+Buffer.from(registerSource).toString('base64');
let coreSource=await readFile(coreURL,'utf8');coreSource=coreSource.replace("from './RelationCloudGeometricRegisters.js'",'from '+JSON.stringify(registerShim))
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,coreURL).href));
const C=await import('data:text/javascript;base64,'+Buffer.from(coreSource).toString('base64')),
 scene=S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:128,layout:'central',distribution:'volume'}),{normalize:true}),.5),
 model=(await C.enableCausalLanguageAsync(C.createModel(scene,['\ufffd','a','b'],{hidden:5,seed:42}))).model,
 original=JSON.stringify(model),rows=O.causalKnowledgeDataset(O.initSession(),{round:1}).train,encoder=new TextEncoder(),
 full32=rows.map(row=>({...row,input:' '.repeat(32-encoder.encode(row.input+row.target).length)+row.input}));
for(const examples of [rows,full32]){
 let reference=null;
 for(const quota of [null,1024*1024]){
  globalThis.__cacheQuota=quota;globalThis.__quotaStats=[];
  const result=await C.trainCausalKnowledgeAsync(model,examples,{learningRate:.1});assert.equal(result.status,'PASS');
  const stats=globalThis.__quotaStats,actual={model:result.model,before:result.before,after:result.after,phases:result.virtualTransitions,
   reads:stats.reduce((sum,value)=>sum+value.readHalfwords,0),hits:stats.reduce((sum,value)=>sum+value.cacheHits,0)},
   workspace=Math.max(...stats.map(value=>value.workspaceBytes)),peakCache=Math.max(...stats.map(value=>value.peakCacheBytes));
  assert.equal(stats.reduce((sum,value)=>sum+value.phaseCount,0),result.virtualTransitions);
  if(reference){assert.deepEqual(actual,reference.actual);assert.ok(peakCache<=1024*1024);assert.ok(workspace<=reference.workspace);
   // Row scopes can keep even the unrestricted cache below one MiB. The
   // quota must still help when this real fixture actually creates pressure.
   if(reference.peakCache>1024*1024)assert.ok(workspace<reference.workspace);}
  else reference={actual,workspace,peakCache};
 }
}
assert.equal(JSON.stringify(model),original);
""")

    def test_cancel_fault_and_external_close_cannot_leave_late_workspace_writes(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:32*4096,fixedCloud:0}),shared=pose(.4);let cancelled=false;
const bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,shouldCancel:()=>cancelled}),
 work=bridge.transition('FORWARD','leave',{x:new Float64Array(3000).fill(1)});
assert.equal(work.next().done,false);assert.ok(memory.pages.length>0);cancelled=true;
assert.throws(()=>work.next(),/GEOMETRIC_CANCELLED/);assert.equal(memory.pages.length,0);assert.equal(bridge.stats().closed,true);
assert.throws(()=>bridge.transition('NEXT','enter',{}),/REGISTERS_CLOSED/);
const late=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8}),g=late.transition('BACKWARD','leave',{x:new Float64Array(2000).fill(3)});
assert.equal(g.next().done,false);late.close();assert.equal(memory.pages.length,0);
assert.throws(()=>g.next(),/REGISTERS_CLOSED/);assert.equal(memory.pages.length,0);
const failed=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,onPhase:()=>{throw Error('VIEW_FAULT');}});
assert.throws(()=>run(failed.transition('UPDATE','leave',{x:Float64Array.of(1,2)})),/VIEW_FAULT/);
assert.equal(memory.pages.length,0);assert.equal(failed.stats().closed,true);
""")

    def test_callbacks_cannot_reenter_or_close_an_active_bridge(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:8*4096,fixedCloud:4}),shared=pose(.1);let bridge,calls=0;
bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,onPhase:event=>{
 calls++;assert.throws(()=>bridge.close(),/REGISTERS_REENTRANT/);
 assert.throws(()=>bridge.transition('BAD','leave',{}),/REGISTERS_BUSY/);
 assert.throws(()=>bridge.weights(new Float64Array(8)),/REGISTERS_BUSY/);
 event.registerSample.positions.fill(NaN);
}});
const first=run(bridge.transition('INPUT','leave',{x:Float64Array.of(1,2,3)}));
assert.equal(calls,1);assert.deepEqual(run(bridge.transition('OUTPUT','enter',first)).x,Float64Array.of(1,2,3));
bridge.close();assert.equal(memory.pages.length,0);
""")

    def test_publication_gate_does_not_skip_geometric_work(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:8*4096,fixedCloud:0}),shared=pose(.7);let calls=0,gates=0;
const bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,onPhase:()=>calls++,shouldPublishPhase:()=>{gates++;return false;}}),
 source=Float64Array.of(1.25,2.5),written=run(bridge.transition('FFN','leave',{source}));
assert.equal(calls,0);assert.equal(gates,1);assert.equal(bridge.stats().phaseCount,1);
assert.ok(bridge.stats().writtenHalfwords>=8);assert.equal(bridge.stats().observedScalars,2);
assert.equal(bridge.stats().writeWitnessHits,1);assert.ok(bridge.stats().cacheCellsRead>=4);
source.fill(9);assert.deepEqual(run(bridge.transition('NEXT','enter',written)).source,Float64Array.of(1.25,2.5));bridge.close();
const invalid=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,onPhase:()=>{},shouldPublishPhase:()=>1});
assert.throws(()=>run(invalid.transition('FFN','leave',{x:Float64Array.of(1)})),/PUBLICATION_GATE_INVALID/);
assert.equal(memory.pages.length,0);assert.equal(invalid.stats().closed,true);
""")

    def test_resource_invalid_tree_pose_and_shared_memory_inputs_fail_safely(self):
        self.run_js(r"""
const memory=P.createMemory({byteLength:4*4096,fixedCloud:0}),shared=pose(.3),bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,maxBytes:4096});
assert.throws(()=>bridge.transition('INPUT','leave',{x:new Float64Array(513)}),/ARRAY_LIMIT/);
assert.throws(()=>bridge.transition('INPUT','leave',{x:Float64Array.of(Infinity)}),/NONFINITE/);
assert.throws(()=>bridge.transition('INPUT','leave',{x:new Float64Array(new SharedArrayBuffer(8))}),/ARRAY_INVALID/);
const cyclic={};cyclic.self=cyclic;assert.throws(()=>bridge.transition('INPUT','leave',cyclic),/TREE_CYCLE/);
let invoked=false;const getter={get x(){invoked=true;return 3;}};assert.throws(()=>bridge.transition('INPUT','leave',getter),/TREE_INVALID/);assert.equal(invoked,false);
assert.throws(()=>bridge.transition('INPUT','leave',{x:new Uint8ClampedArray(1)}),/ARRAY_INVALID/);
bridge.close();const badPose=pose(.3);badPose.frames.fill(0);
assert.throws(()=>createRegisterBridge({memory,pose:badPose,weightOffset:0,weightCount:8}),/POSE_INVALID/);
assert.throws(()=>createRegisterBridge({memory,pose:shared,weightOffset:memory.byteLength/2,weightCount:8}),/WEIGHTS_INVALID/);
const h=P.prepareMemory(memory,shared);try{for(let page=1;page<4;page++)P.write32(h,page*4096,page);}finally{P.releaseMemory(h);}
const original=memory.pages,limited=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:8,maxBytes:4*4096});
assert.throws(()=>run(limited.transition('INPUT','leave',{x:Float64Array.of(1)})),/CAPACITY_EXCEEDED/);
assert.equal(limited.stats().closed,true);assert.equal(memory.pages,original);
""")


if __name__=='__main__':
    unittest.main()
