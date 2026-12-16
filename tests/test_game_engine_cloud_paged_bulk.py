"""Packed proposal arithmetic and bounded whole-word coordinate transactions.

Production JavaScript executes in the existing ArtifactBudget-owned Node
fixture. Literal Float32 world decoding is the independent write oracle;
models and instrumentation exist only in RAM and leave no retained files.
"""
import unittest

from tests import test_game_engine_cloud_tensor_geometry as fixture


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudPagedBulkTests(unittest.TestCase):
    def run_js(self, source):
        return fixture.RelationCloudTensorGeometryTests.run_js(self, source)

    def test_ordered_halfwords_cross_sparse_pages_and_observe_new_coordinates(self):
        self.run_js(r"""
const positions=Uint32Array.of(0,0,2,4094,4096,4098,8192,8192,8194,12286,12288,16382);
for(const fixedCloud of [0,5,8]){
 const shared=pose(1.34),memory=P.createMemory({fixedCloud,byteLength:16384}),h=P.prepareMemory(memory,shared);
 try{
  P.write32(h,0,0xfedcba98);
  P.write32(h,4092,0x76543210);
  P.write32(h,8192,0x0ccba100);
  const check=()=>assert.deepEqual(P.read16Batch(h,positions),Uint16Array.from(positions,x=>P.read16(h,x)));
  check();
  P.write16(h,8194,0xabcd);
  P.write16(h,4096,0xc001);
  check();
  assert.throws(()=>P.read16Batch(h,Uint32Array.of(0,1)),/PAGED_ALIGNMENT_INVALID/);
  const original=memory.pages[0];
  memory.pages[0]=structuredClone(original);
  assert.throws(()=>P.read16Batch(h,positions),/PAGED_MEMORY_STALE/);
 }finally{P.releaseMemory(h);}
}
""")

    def test_packed_proposals_match_literal_float32_world_decoder_at_exact_margins(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudPagedGeometry.js',import.meta.url),
 source=await readFile(url,'utf8'),instrumented=source+`
export function proposalProbe(value,word,source,noise,cloud){
 const owned=preparePose(source),position=encode(value,word),literal=decode(position,word,owned,noise,0,cloud),
  expectedCell=(Math.floor((position[0]+.5)*2048)|(Math.floor((position[1]+.5)*2048)<<11)|(Math.floor((position[2]+.5)*1024)<<22))>>>0,
  state={memory:{schema:SINGLE_CLOUD_MEMORY_SCHEMA},pose:owned,noise,minMargin:4,fixedCloud:cloud},
  capture=fn=>{try{return {status:'PASS',value:fn()};}catch(error){return {status:error.message};}},
  thresholds=[4,Math.max(4,literal.margin),Math.max(4,literal.margin*(1-16*Number.EPSILON)),Math.max(4,literal.margin*(1+16*Number.EPSILON))];
 return thresholds.map(minMargin=>{state.minMargin=minMargin;return {minMargin,
  old:capture(()=>{const observed=decode(position,word,owned,noise,minMargin,cloud);need(observed.value===value,'PAGED_WRITE_MISMATCH');return expectedCell;}),
  actual:capture(()=>candidate(state,word,value))};});
}`,
 module=await import('data:text/javascript;base64,'+Buffer.from(instrumented).toString('base64'));
let seed=20261207,cases=0;const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return seed>>>0;};
for(const angle of [0,.37,Math.PI/2,1.9,Math.PI])for(const noise of [0,1e-8,1e-6,1e-4,.01]){
 const shared=pose(angle);for(let i=0;i<27;i++)shared.centers[i]=Math.fround(random()/4294967296*16-8);
 for(let i=0;i<128;i++){
  const value=[0,0xffffffff,0x80000000,0x7fffffff][i]??random(),word=i<4?[0,1023,1024,P.MAX_SINGLE_CLOUD_BYTES/4-1][i]:random()%(P.MAX_SINGLE_CLOUD_BYTES/4),cloud=random()%9;
  for(const result of module.proposalProbe(value,word,shared,noise,cloud))assert.deepEqual(result.actual,result.old,
   'proposal mismatch '+JSON.stringify({value,word,noise,cloud,minMargin:result.minMargin}));
  cases++;
 }
}
assert.equal(cases,3200);
""")

    def test_bulk_roundtrips_match_scalar_words_and_preserve_existing_page_identity(self):
        self.run_js(r"""
for(const fixedCloud of [undefined,0,8]){
 const shared=pose(.81),memory=P.createMemory({byteLength:5*4096,...(fixedCloud===undefined?{}:{fixedCloud})}),
  reference=P.cloneMemory(memory,{admitted:true}),h=P.prepareMemory(memory,shared),r=P.prepareMemory(reference,shared),
  values=Uint32Array.from({length:2200},(_,i)=>(Math.imul(i+1,0x9e3779b1)^0x80000000)>>>0);
 try{
  const receipt=P.write32Range(h,4088,values);
  for(let i=0;i<values.length;i++)P.write32(r,4088+i*4,values[i]);
  assert.deepEqual(memory,reference);assert.deepEqual(receipt,{words:2200,pagesAllocated:4,pagesTouched:4});
  assert.deepEqual(P.read32Range(h,4088,values.length),values);
  const initialPages=memory.pages,initial=memory.pages.map(page=>({page,buffer:(page.cells??page.positions).buffer}));
  const replacement=Uint32Array.from(values,value=>(value^0xffffffff)>>>0);P.write32Range(h,4088,replacement);
  assert.equal(memory.pages,initialPages);
  initial.forEach((entry,i)=>{assert.equal(memory.pages[i],entry.page);assert.equal((memory.pages[i].cells??memory.pages[i].positions).buffer,entry.buffer);});
  assert.deepEqual(P.read32Range(h,4088,replacement.length),replacement);
  const snapshot=P.read32Range(h,4088,3);snapshot.fill(0);assert.notEqual(P.read32(h,4088),0);
 }finally{P.releaseMemory(h);P.releaseMemory(r);}
 P.validateMemory(memory,{pose:shared});
}
""")

    def test_new_bulk_pages_project_only_untouched_zero_cells_before_publishing_verified_spans(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudPagedGeometry.js',import.meta.url),
 source=await readFile(url,'utf8'),anchor='function encodePacked(value,word){';
assert.equal(source.split(anchor).length,2);
const probe=await import('data:text/javascript;base64,'+Buffer.from(source.replace(anchor,
 anchor+'if(value===0)zeroProjections++;')+'\nlet zeroProjections=0;export function projectedZeros(){return zeroProjections;}').toString('base64'));
for(const [offset,count] of [[0,1024],[1000,300],[23,1],[0,4096]]){
 const memory=probe.createMemory({byteLength:4*4096,fixedCloud:6}),reference=P.createMemory({byteLength:4*4096,fixedCloud:6}),shared=pose(.53),
  h=probe.prepareMemory(memory,shared),r=P.prepareMemory(reference,shared),
  values=Uint32Array.from({length:count},(_,i)=>Math.imul(i+1,0x9e3779b1)>>>0),before=probe.projectedZeros();
 try{
  const receipt=probe.write32Range(h,offset*4,values);
  assert.equal(probe.projectedZeros()-before,receipt.pagesAllocated*1024-count,
   'New private pages project zero only outside the already checked contiguous proposals');
  for(let i=0;i<values.length;i++)P.write32(r,(offset+i)*4,values[i]);
  assert.deepEqual(memory,reference,'Every published packed coordinate matches the independent scalar writer');
  for(const page of memory.pages){const observed=probe.read32Range(h,page.index*4096,1024);
   for(let at=0;at<observed.length;at++){const index=page.index*1024+at-offset;
    assert.equal(observed[at],index>=0&&index<count?values[index]:0,'Untouched prefix, suffix and boundary cells remain architectural zero');}}
 }finally{probe.releaseMemory(h);P.releaseMemory(r);}
}
const empty=probe.createMemory({byteLength:8192,fixedCloud:6}),h=probe.prepareMemory(empty,pose(.53)),before=probe.projectedZeros();
try{assert.equal(probe.write32Range(h,0,new Uint32Array(1500)).pagesAllocated,0);assert.equal(empty.pages.length,0);
 assert.equal(probe.projectedZeros(),before);}finally{probe.releaseMemory(h);}
""")

    def test_packed_public_stores_match_independent_literal_proposal_implementation(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudPagedGeometry.js',import.meta.url),
 source=await readFile(url,'utf8'),anchor='function candidate(state,word,value){',
 literal=`const p=encode(value,word),observed=decode(p,word,state.pose,state.noise,state.minMargin,state.fixedCloud);
 need(observed.value===value,'PAGED_WRITE_MISMATCH');
 return singleCloud(state.memory)?(Math.floor((p[0]+.5)*2048)|(Math.floor((p[1]+.5)*2048)<<11)|(Math.floor((p[2]+.5)*1024)<<22))>>>0:p;
}\nfunction unusedCandidate(state,word,value){`,
 // Disable both packed and legacy compiled dispatch in the reference. Every
 // read/proposal there must traverse the independent literal Float32 observer.
 reference=await import('data:text/javascript;base64,'+Buffer.from(source.replace(anchor,anchor+literal)
  .replace('function certifiedPacked(state){','function certifiedPacked(state){return false;')
  .replace('function certifiedPackedCloud(state,cloud){','function certifiedPackedCloud(state,cloud){return false;')
  .replace('function observePackedValue(cell,word,pose,noise,minMargin,fixedCloud){',
   'function observePackedValue(cell,word,pose,noise,minMargin,fixedCloud){return decode(packedPosition(cell),word,pose,noise,minMargin,fixedCloud).value;')
  .replace('function certifiedLegacyPosition(position,word,pose,noise,minMargin,fixedCloud){',
   'function certifiedLegacyPosition(position,word,pose,noise,minMargin,fixedCloud){return null;')).toString('base64')),
 capture=fn=>{try{return {status:'PASS',value:fn()};}catch(error){return {status:error.message};}};
assert.equal(source.split(anchor).length,2);
assert.equal(source.split('function certifiedPacked(state){').length,2);
for(const angle of [0,.91,Math.PI/2])for(const noise of [0,1e-8,1e-4,.01])for(const routed of [false,true]){
 const shared=pose(angle),a=P.createMemory({byteLength:4*4096,fixedCloud:6}),b=reference.cloneMemory(a,{admitted:true}),
  options={noise,...(routed?{scratch:{weightOffset:0,weightCount:1}}:{})},
  h=P.prepareMemory(a,shared,options),r=reference.prepareMemory(b,shared,options),
  values=Uint32Array.from({length:1100},(_,i)=>(Math.imul(i+1,0x85ebca6b)^0xffffffff)>>>0);
 try{
  assert.deepEqual(capture(()=>P.write32(h,0,0xffffffff)),capture(()=>reference.write32(r,0,0xffffffff)));
  assert.deepEqual(capture(()=>P.write16Batch(h,Uint32Array.of(2,4094,4096,4098),Uint16Array.of(0x8000,7,0xffff,0x8001))),
   capture(()=>reference.write16Batch(r,Uint32Array.of(2,4094,4096,4098),Uint16Array.of(0x8000,7,0xffff,0x8001))));
  assert.deepEqual(capture(()=>P.loadBytes(h,8191,Uint8Array.of(1,2,3,4,255))),capture(()=>reference.loadBytes(r,8191,Uint8Array.of(1,2,3,4,255))));
  assert.deepEqual(capture(()=>P.write32Range(h,4088,values)),capture(()=>reference.write32Range(r,4088,values)));
  assert.deepEqual(a,b);assert.deepEqual(capture(()=>P.read32Range(h,4088,1100)),capture(()=>reference.read32Range(r,4088,1100)));
 }finally{P.releaseMemory(h);reference.releaseMemory(r);}
}
""")

    def test_bulk_captures_values_before_callbacks_and_rejects_reentrant_stores(self):
        self.run_js(r"""
for(const fixedCloud of [undefined,4]){
 const memory=P.createMemory({byteLength:3*4096,...(fixedCloud===undefined?{}:{fixedCloud})}),h=P.prepareMemory(memory,pose(.52)),
  source=new Uint32Array(400).fill(0xfedcba98);let calls=0;
 try{
  P.write32Range(h,4088,source,{shouldCancel:()=>{
   calls++;source.fill(0);assert.equal(P.read32(h,4088),0);
   assert.throws(()=>P.write32(h,0,1),/PAGED_TRANSACTION_BUSY/);
   assert.throws(()=>P.write32Range(h,0,Uint32Array.of(1)),/PAGED_TRANSACTION_BUSY/);
   assert.throws(()=>P.write16Batch(h,Uint32Array.of(0),Uint16Array.of(1)),/PAGED_TRANSACTION_BUSY/);return false;
  }});
  assert.ok(calls>=5);assert.ok(P.read32Range(h,4088,400).every(value=>value===0xfedcba98));
  assert.deepEqual(source,new Uint32Array(400));P.write32(h,0,9);assert.equal(P.read32(h,0),9);
 }finally{P.releaseMemory(h);}
}
""")

    def test_bulk_cancel_pose_fault_and_page_swap_rollback_without_partial_publication(self):
        self.run_js(r"""
for(const fixedCloud of [undefined,7])for(const fault of ['cancel','pose','page','release']){
 const shared=pose(.41),memory=P.createMemory({byteLength:4*4096,...(fixedCloud===undefined?{}:{fixedCloud})}),h=P.prepareMemory(memory,shared);
 P.write32(h,0,17);P.write32(h,4096,23);const before=structuredClone(memory),oldFrame=shared.frames[0];let calls=0;
 const callback=()=>{if(++calls===4){
  if(fault==='cancel')return true;
  if(fault==='pose')shared.frames[0]+=.001;
  if(fault==='page'){const page=memory.pages[0];memory.pages[0]={...page,...(page.cells?{cells:page.cells.slice()}:{positions:page.positions.slice()})};}
  if(fault==='release')P.releaseMemory(h);
 }return false;};
 try{
  assert.throws(()=>P.write32Range(h,0,new Uint32Array(2200).fill(99),{shouldCancel:callback}),
   fault==='cancel'?/GEOMETRIC_CANCELLED/:fault==='pose'?/PAGED_POSE_STALE/:fault==='page'?/PAGED_MEMORY_STALE/:/PAGED_HANDLE_INVALID/);
  assert.deepEqual(memory,before);shared.frames[0]=oldFrame;
 }finally{P.releaseMemory(h);}
}
""")

    def test_ranges_are_bounded_aligned_owned_and_padding_safe(self):
        self.run_js(r"""
for(const fixedCloud of [undefined,2]){
 const shared=pose(.32),memory=P.createMemory({byteLength:4100,...(fixedCloud===undefined?{}:{fixedCloud})}),h=P.prepareMemory(memory,shared);
 try{
  assert.deepEqual(P.write32Range(h,0,new Uint32Array(1025)),{words:1025,pagesAllocated:0,pagesTouched:2});assert.equal(memory.pages.length,0);
  assert.deepEqual(P.read32Range(h,4100,0),new Uint32Array());
  assert.deepEqual(P.write32Range(h,4100,new Uint32Array()),{words:0,pagesAllocated:0,pagesTouched:0});
  const source=new Uint32Array([0,0x80000000,0xffffffff,0]);P.write32Range(h,4092,source.subarray(1,3));
  assert.deepEqual(P.read32Range(h,4092,2),source.subarray(1,3));const before=structuredClone(memory);
  for(const [at,n] of [[-4,1],[1,1],[4096,2],[0,-1],[0,1.5],[0,NaN],[0,4097]])assert.throws(()=>P.read32Range(h,at,n),/PAGED_/);
  for(const [at,values] of [[1,Uint32Array.of(1)],[4096,Uint32Array.of(1,2)],[0,new Uint32Array(4097)],
   [0,new Uint16Array(2)],[0,new Uint32Array(new SharedArrayBuffer(4))]])assert.throws(()=>P.write32Range(h,at,values),/PAGED_/);
  assert.throws(()=>P.write32Range(h,0,Uint32Array.of(1),{shouldCancel:1}),/PAGED_OPTIONS_INVALID/);
  assert.deepEqual(memory,before);
 }finally{P.releaseMemory(h);}
 P.validateMemory(memory,{pose:shared});
 assert.throws(()=>P.read32Range(h,0,0),/PAGED_HANDLE_INVALID/);
 assert.throws(()=>P.write32Range(h,0,new Uint32Array()),/PAGED_HANDLE_INVALID/);
}
""")

    def test_last_cancellation_fence_precedes_every_page_span_commit(self):
        self.run_js(r"""
for(const fixedCloud of [undefined,0,8])for(const words of [129,1025,4096]){
 const shared=pose(.63),memory=P.createMemory({byteLength:6*4096,...(fixedCloud===undefined?{}:{fixedCloud})}),
  h=P.prepareMemory(memory,shared),values=new Uint32Array(words).fill(0xa5a5a5a5);
 try{
  P.write32(h,4088,17);P.write32(h,8192,23);
  const before=structuredClone(memory),table=memory.pages,pages=memory.pages.map(page=>page),
   // Initial fence, one before each128 proposal words and terminal fence.
   finalFence=2+Math.ceil(words/128);let calls=0;
  assert.throws(()=>P.write32Range(h,4088,values,{shouldCancel:()=>{
   assert.deepEqual(memory,before,'no span may commit before the final fence');
   return ++calls===finalFence;
  }}),/GEOMETRIC_CANCELLED/);
  assert.equal(calls,finalFence);assert.equal(memory.pages,table);
  assert.deepEqual(memory,before);pages.forEach((page,index)=>assert.equal(memory.pages[index],page));
 }finally{P.releaseMemory(h);}
}
""")

    def test_sparse_page_publication_merges_unordered_replacements_and_preserves_identity_guards(self):
        self.run_js(r"""
for(const fixedCloud of [undefined,6]){
 const shared=pose(.47),memory=P.createMemory({byteLength:12*4096,...(fixedCloud===undefined?{}:{fixedCloud})}),
  h=P.prepareMemory(memory,shared);
 try{
  for(const index of [2,4,5])P.write32(h,index*4096,index+100);
  const unchanged=memory.pages.find(page=>page.index===4),table=memory.pages,
   addresses=Uint32Array.from([7,2,0,5,3,7],index=>index*4096),values=Uint16Array.of(71,21,1,51,31,72);
  const result=P.write16Batch(h,addresses,values);
  assert.deepEqual(result,{halfwords:6,changed:6,pagesAllocated:3,pagesTouched:5});
  assert.deepEqual(memory.pages.map(page=>page.index),[0,2,3,4,5,7]);assert.notEqual(memory.pages,table);
  assert.equal(memory.pages.find(page=>page.index===4),unchanged);
  assert.deepEqual(P.read16Batch(h,addresses),Uint16Array.of(72,21,1,51,31,72));assert.equal(P.read32(h,4*4096),104);
  // An unrelated replacement cannot become trusted merely because a later
  // valid page is appended. The private page-identity registry is retained.
  const at=memory.pages.indexOf(unchanged);
  memory.pages[at]={...unchanged,...(fixedCloud===undefined?{positions:unchanged.positions.slice()}:{cells:unchanged.cells.slice()})};
  P.write32(h,9*4096,91);
  assert.throws(()=>P.read32(h,4*4096),/PAGED_MEMORY_STALE/);
  memory.pages[at]=unchanged;assert.equal(P.read32(h,4*4096),104);assert.equal(P.read32(h,9*4096),91);
 }finally{P.releaseMemory(h);}
}
""")

    def test_margin_rejection_keeps_all_old_pages_and_absent_pages_unchanged(self):
        self.run_js(r"""
for(const fixedCloud of [undefined,5]){
 const shared=pose(.76),memory=P.createMemory({byteLength:3*4096,...(fixedCloud===undefined?{}:{fixedCloud})});
 let h=P.prepareMemory(memory,shared);P.write32(h,0,17);P.releaseMemory(h);
 const before=structuredClone(memory);h=P.prepareMemory(memory,shared,{noise:.01});
 try{
  assert.throws(()=>P.write32Range(h,0,new Uint32Array(1500).fill(1)),/PAGED_READ_MARGIN_UNSAFE/);
  assert.deepEqual(memory,before);assert.throws(()=>P.read32Range(h,0,1),/PAGED_READ_MARGIN_UNSAFE/);
 }finally{P.releaseMemory(h);}
}
""")

    def test_compiled_all_cell_proofs_enclose_literal_projection_and_margin_arithmetic(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudPagedGeometry.js',import.meta.url),
 source=await readFile(url,'utf8'),returnAnchor='return {value:result,margin,world};',instrumented=source.replace(returnAnchor,
 'return {value:result,margin,world,local,error};')+`
export function compiledProbe(cell,word,source,noise,minMargin,cloud){
 const owned=preparePose(source,{fixedCloud:cloud,noise,minMargin}),proof=owned.packedProof,
  literal=decode(packedPosition(cell),word,owned,noise,0,cloud),center=packedPosition(cell),
  capture=fn=>{try{return {status:'PASS',value:fn()};}catch(error){return {status:error.message};}},
  actual=capture(()=>observePackedValue(cell,word,owned,noise,minMargin,cloud)),
  expected=capture(()=>decode(packedPosition(cell),word,owned,noise,minMargin,cloud).value);
 return {proof,literal,center,actual,expected};
}`,
 module=await import('data:text/javascript;base64,'+Buffer.from(instrumented).toString('base64'));
assert.equal(source.split(returnAnchor).length,2);
let seed=123456789,accepted=0,rejected=0,cases=0;const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return seed>>>0;};
for(const angle of [0,.37,Math.PI/2,1.9,Math.PI])for(const cloud of [0,4,8])for(const noise of [0,1e-8,1e-6,1e-4,.01]){
 const shared=pose(angle);for(let i=0;i<27;i++)shared.centers[i]=i%3===0?8:i%3===1?-8:Math.fround(random()/4294967296*16-8);
 // Stay inside public pose tolerances while testing a nonzero inverse/frame
 // residual and the actual stored binary64 inverse, rather than a transpose.
 shared.frames[cloud*9]+=.000001;
 const initial=module.compiledProbe(0,0,shared,noise,4,cloud).proof,
  ceiling=Math.min(...Array.from(initial.distanceLower,(value,i)=>value/initial.errorUpper[i])),
  thresholds=[4,Math.max(4,ceiling*(1-1e-10)),Math.max(4,ceiling*(1+1e-10)),1e30];
 for(const minMargin of thresholds)for(let i=0;i<48;i++){
  const cell=[0,0xffffffff,0x80000000,0x7fffffff][i]??random(),word=i<4?[0,1023,1024,P.MAX_SINGLE_CLOUD_BYTES/4-1][i]:random()%(P.MAX_SINGLE_CLOUD_BYTES/4),
   out=module.compiledProbe(cell,word,shared,noise,minMargin,cloud);
  assert.deepEqual(out.actual,out.expected,'compiled/literal mismatch '+JSON.stringify({cell,word,angle,cloud,noise,minMargin}));
  if(out.proof.safe){accepted++;assert.equal(out.actual.status,'PASS');assert.ok(out.literal.margin>=minMargin);
   for(let axis=0;axis<3;axis++){
    assert.ok(Math.abs(out.literal.local[axis]-out.center[axis])<=out.proof.deviation[axis]);
    assert.ok(out.literal.error[axis]<=out.proof.errorUpper[axis]);
    const q=Math.floor((out.literal.local[axis]+.5)*[2048,2048,1024][axis]),lower=q/[2048,2048,1024][axis]-.5,upper=(q+1)/[2048,2048,1024][axis]-.5;
    assert.ok(Math.min(out.literal.local[axis]-lower,upper-out.literal.local[axis])>=out.proof.distanceLower[axis]);
   }
  }else rejected++;
  cases++;
 }
}
assert.equal(cases,14400);assert.ok(accepted>1000&&rejected>1000);
""")

    def test_compiled_decoder_reads_current_coordinates_and_keeps_all_owner_guards(self):
        self.run_js(r"""
const shared=pose(.65),memory=P.createMemory({byteLength:8192,fixedCloud:6}),h=P.prepareMemory(memory,shared);
try{
 P.write32Range(h,0,Uint32Array.of(0x12345678,0x80000000));const first=P.read32Range(h,0,2),
  replacement=P.createMemory({byteLength:8192,fixedCloud:6}),other=P.prepareMemory(replacement,shared);
 try{P.write32Range(other,0,Uint32Array.of(0xfedcba98,0xffffffff));}finally{P.releaseMemory(other);}
 // Mutate the actual packed coordinate cells, keeping page/table identity.
 // A pose proof cannot act as a certificate for earlier numeric contents.
 memory.pages[0].cells.set(replacement.pages[0].cells);
 assert.deepEqual(P.read32Range(h,0,2),Uint32Array.of(0xfedcba98,0xffffffff));
 assert.deepEqual(first,Uint32Array.of(0x12345678,0x80000000));
 const old=shared.frames[54];shared.frames[54]+=.000001;assert.throws(()=>P.read32Range(h,0,1),/PAGED_POSE_STALE/);shared.frames[54]=old;
 memory.fixedCloud=5;assert.throws(()=>P.read32(h,0),/PAGED_MEMORY_STALE/);memory.fixedCloud=6;
}finally{P.releaseMemory(h);}
for(const options of [{noise:.01},{minMargin:1e30}]){
 const reader=P.prepareMemory(memory,shared,{...options,admitted:true});
 try{assert.throws(()=>P.read32Range(reader,0,1),/PAGED_READ_MARGIN_UNSAFE/);}finally{P.releaseMemory(reader);}
}
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudPagedGeometry.js',import.meta.url),source=await readFile(url,'utf8'),
 module=await import('data:text/javascript;base64,'+Buffer.from(source+`
export function wrongProofOptions(source){
 const pose=preparePose(source,{fixedCloud:6,noise:0,minMargin:4});
 return [()=>observePackedValue(0,0,pose,.01,4,6),()=>observePackedValue(0,0,pose,0,1e30,6)].map(read=>{
  try{read();return 'PASS';}catch(error){return error.message;}
 });
}`).toString('base64'));
assert.deepEqual(module.wrongProofOptions(shared),['PAGED_READ_MARGIN_UNSAFE','PAGED_READ_MARGIN_UNSAFE']);
""")

    def test_legacy_canonical_nine_cloud_proofs_match_full_float32_oracle_and_keep_noncanonical_fallback(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudPagedGeometry.js',import.meta.url),
 source=await readFile(url,'utf8'),instrumented=source+`
export function legacyProbe(entries,source,noise,minMargin,noncanonical){
 const owned=preparePose(source),capture=fn=>{try{return {status:'PASS',value:fn()};}catch(error){return {status:error.message};}},results=[];
 for(const [word,value] of entries){const position=encode(value,word);
  if(noncanonical)position[word%3]+=2**-20;
  const fast=certifiedLegacyPosition(position,word,owned,noise,minMargin);
  results.push({fast:fast!==null,actual:capture(()=>observeLegacyValue(position,word,owned,noise,minMargin)),
   literal:capture(()=>decode(position,word,owned,noise,minMargin).value)});
 }
 return {results,proofClouds:legacyPoseProofs.get(owned)?.filter(Boolean).length??0};
}`,
 module=await import('data:text/javascript;base64,'+Buffer.from(instrumented).toString('base64'));
let seed=123456789,certified=0,fallback=0,cases=0;const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return seed>>>0;};
for(const angle of [0,.37,Math.PI/2,1.9])for(const noise of [0,1e-8,1e-6,1e-4,.01])for(const minMargin of [4,1e30]){
 const shared=pose(angle);for(let i=0;i<27;i++)shared.centers[i]=i%3===0?8:i%3===1?-8:Math.fround(random()/4294967296*16-8);
 const entries=[];
 for(let cloud=0;cloud<9;cloud++)for(let i=0;i<32;i++){
  const word=cloud+9*(random()%Math.floor(P.MAX_BYTES/4/9)),value=[0,0xffffffff,0x80000000,0x7fffffff][i]??random();entries.push([word,value]);
 }
 for(const noncanonical of [false,true]){
  const output=module.legacyProbe(entries,shared,noise,minMargin,noncanonical);
  assert.equal(output.proofClouds,noncanonical?0:9);
  for(const result of output.results){assert.deepEqual(result.actual,result.literal);
   if(result.fast){certified++;assert.equal(result.actual.status,'PASS');assert.equal(noncanonical,false);}else fallback++;
   cases++;
  }
 }
}
assert.equal(cases,23040);assert.ok(certified>1000&&fallback>1000);
""")

    def test_legacy_fast_value_routes_admit_clone_and_observe_current_positions_without_numeric_cache(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudPagedGeometry.js',import.meta.url),
 source=await readFile(url,'utf8'),decodeAnchor='function decode(position,word,pose,noise,minMargin,fixedCloud){',
 probe=await import('data:text/javascript;base64,'+Buffer.from(source.replace(decodeAnchor,decodeAnchor+'globalThis.__legacyLiteralReads++;')).toString('base64')),
 reference=await import('data:text/javascript;base64,'+Buffer.from(source
  .replace('function certifiedPacked(state){','function certifiedPacked(state){return false;')
  .replace('function certifiedLegacyPosition(position,word,pose,noise,minMargin,fixedCloud){',
   'function certifiedLegacyPosition(position,word,pose,noise,minMargin,fixedCloud){return null;')).toString('base64'));
assert.equal(source.split(decodeAnchor).length,2);globalThis.__legacyLiteralReads=0;
const shared=pose(.52),memory=probe.createMemory({byteLength:4*4096}),h=probe.prepareMemory(memory,shared),
 original=probe.createMemory({byteLength:4*4096}),r=reference.prepareMemory(original,shared),
 values=Uint32Array.from({length:2200},(_,i)=>(Math.imul(i+1,0x9e3779b1)^0x80000000)>>>0);
try{
 probe.write32Range(h,4088,values);reference.write32Range(r,4088,values);assert.deepEqual(memory,original);
 assert.deepEqual(probe.read32Range(h,4088,2200),values);
 assert.deepEqual(probe.read16Batch(h,Uint32Array.of(4088,4090,4092,4094)),reference.read16Batch(r,Uint32Array.of(4088,4090,4092,4094)));
 assert.deepEqual(probe.readBytes(h,4091,19),reference.readBytes(r,4091,19));
 probe.validateMemory(memory,{pose:shared});
 const cloned=await probe.cloneMemoryAndPoseAsync(memory,{pose:shared});assert.deepEqual(cloned.memory,memory);assert.deepEqual(cloned.pose,shared);
 assert.equal(globalThis.__legacyLiteralReads,0,'canonical values should use the proved read while every cell is still checked');
 const replacement=probe.createMemory({byteLength:4*4096}),other=probe.prepareMemory(replacement,shared);
 try{probe.write32Range(other,4088,new Uint32Array(2200).fill(0xfedcba98));}finally{probe.releaseMemory(other);}
 memory.pages.forEach((page,i)=>page.positions.set(replacement.pages[i].positions));
 assert.ok(probe.read32Range(h,4088,2200).every(value=>value===0xfedcba98),'old decoded values must never become authority');
 const page=memory.pages[0],at=(4088%4096)/4*3;
 page.positions[at]+=2**-20;assert.equal(probe.read32(h,4088),0xfedcba98);assert.ok(globalThis.__legacyLiteralReads>0,'noncanonical positions require the full observer');
 const frame=shared.frames[0];shared.frames[0]+=.000001;assert.throws(()=>probe.read32(h,4088),/PAGED_POSE_STALE/);shared.frames[0]=frame;
}finally{probe.releaseMemory(h);reference.releaseMemory(r);delete globalThis.__legacyLiteralReads;}
for(const options of [{noise:.01},{minMargin:1e30}]){
 const unsafe=probe.prepareMemory(memory,shared,{...options,admitted:true});
 try{assert.throws(()=>probe.read32(unsafe,4088),/PAGED_READ_MARGIN_UNSAFE/);}finally{probe.releaseMemory(unsafe);}
}
""")

    def test_legacy_async_admission_captures_pose_and_cells_and_preserves_cancel_and_error_order(self):
        self.run_js(r"""
const shared=pose(.62),memory=P.createMemory({byteLength:3*4096}),h=P.prepareMemory(memory,shared);
try{P.write32Range(h,4088,new Uint32Array(1100).fill(0x81234567));}finally{P.releaseMemory(h);}
const original=structuredClone(memory),poseBefore=structuredClone(shared);let callbacks=0;
const captured=await P.cloneMemoryAndPoseAsync(memory,{pose:shared,shouldCancel:()=>{
 if(++callbacks===2){memory.pages[0].positions.fill(NaN);shared.centers.fill(NaN);}return false;
}});
assert.ok(callbacks>2);assert.deepEqual(captured.memory,original);assert.deepEqual(captured.pose,poseBefore);
let checks=0;
await assert.rejects(P.cloneMemoryAndPoseAsync(original,{pose:poseBefore,shouldCancel:()=>++checks===3}),/GEOMETRIC_CANCELLED/);
const usable=P.prepareMemory(original,poseBefore);try{assert.equal(P.read32(usable,4088),0x81234567);}finally{P.releaseMemory(usable);}
const bothInvalid=structuredClone(original),badPose=structuredClone(poseBefore);bothInvalid.pages[0].positions[0]=NaN;badPose.frames.fill(NaN);
assert.throws(()=>P.validateMemory(bothInvalid,{pose:badPose}),/PAGED_PAGE_POSITION_INVALID/);
await assert.rejects(P.cloneMemoryAndPoseAsync(bothInvalid,{pose:badPose}),/PAGED_PAGE_POSITION_INVALID/);
assert.deepEqual(original,captured.memory);
""")

    def test_scratch_routes_only_new_nonweight_pages_and_samples_the_same_owned_cloud_pose(self):
        self.run_js(r"""
const shared=pose(.57),memory=P.createMemory({byteLength:16*4096,fixedCloud:7});
let seed=P.prepareMemory(memory,shared);try{P.write32(seed,4*4096,0xfacebeef);}finally{P.releaseMemory(seed);}
const options={weightOffset:2047,weightCount:2},h=P.prepareMemory(memory,shared,{scratch:options});
options.weightOffset=0;options.weightCount=8192; // The operation owns its plan.
try{
 for(let index=0;index<15;index++)P.write32Range(h,index*4096,Uint32Array.of(0x81234567,index));
 const indices=memory.pages.map(page=>page.index),sample=P.sampleHandle(h,{limit:135,pageIndices:indices}),observedClouds=new Set();
 assert.deepEqual(Object.keys(memory).sort(),['byteLength','fixedCloud','pages','schema']);assert.equal(memory.fixedCloud,7);
 assert.equal(sample.totalPoints,15*1024);assert.equal(sample.storedPoints,15*1024);assert.equal(sample.positions.length,135*3);
 for(let i=0;i<sample.addresses.length;i++){
  const word=sample.addresses[i]/4,index=Math.floor(word/1024),offset=word%1024,
   cloud=index===4||index<=1?7:index%9,cell=memory.pages.find(page=>page.index===index).cells[offset],
   local=[((cell&2047)+.5)/2048-.5,(((cell>>>11)&2047)+.5)/2048-.5,((cell>>>22)+.5)/1024-.5],
   p=cloud*3,f=cloud*9,expected=new Float32Array(3);
  for(let axis=0;axis<3;axis++)expected[axis]=shared.centers[p+axis]+shared.frames[f+axis]*local[0]
   +shared.frames[f+3+axis]*local[1]+shared.frames[f+6+axis]*local[2];
  assert.equal(sample.clouds[i],cloud);assert.deepEqual(sample.positions.slice(i*3,i*3+3),expected);observedClouds.add(cloud);
 }
 assert.equal(observedClouds.size,9);
 for(let index=0;index<15;index++)assert.equal(P.read32(h,index*4096),0x81234567);
 // The existing public sampler remains fixed-cloud; the operation sample must
 // genuinely differ for a routed page, not merely recolour a fixed-cloud point.
 const routed=P.sampleHandle(h,{limit:3,pageIndices:[3]}),fixed=P.sample({...memory,pages:[memory.pages.find(page=>page.index===3)]},{limit:3,pose:shared});
 assert.ok(routed.clouds.every(value=>value===3));assert.ok(fixed.clouds.every(value=>value===7));assert.notDeepEqual(routed.positions,fixed.positions);
 routed.positions.fill(NaN);routed.clouds.fill(99);assert.ok(P.sampleHandle(h,{limit:3,pageIndices:[3]}).positions.every(Number.isFinite));
 const previous=P.read32Range(h,3*4096,2),replacement=P.createMemory({byteLength:16*4096,fixedCloud:7}),other=P.prepareMemory(replacement,shared);
 try{P.write32Range(other,3*4096,Uint32Array.of(0xfedcba98,99));}finally{P.releaseMemory(other);}
 memory.pages.find(page=>page.index===3).cells.set(replacement.pages[0].cells);
 assert.deepEqual(P.read32Range(h,3*4096,2),Uint32Array.of(0xfedcba98,99));assert.deepEqual(previous,Uint32Array.of(0x81234567,3));
 // A pose proof cannot outlive changes to any original source pose array.
 const old=shared.centers[9];shared.centers[9]+=.001;
 assert.throws(()=>P.sampleHandle(h,{limit:1,pageIndices:[3]}),/PAGED_POSE_STALE/);shared.centers[9]=old;
}finally{P.releaseMemory(h);}
assert.throws(()=>P.sampleHandle(h,{pageIndices:[]}),/PAGED_HANDLE_INVALID/);
""")

    def test_routed_cloud_uses_its_own_margin_proof_and_rejects_without_partial_store(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudPagedGeometry.js',import.meta.url),
 source=await readFile(url,'utf8'),probe=await import('data:text/javascript;base64,'+Buffer.from(source+`
export function routeCeilings(source){const owned=preparePose(source);return [7,8].map(cloud=>{
 const proof=proofForCloud(owned,cloud,0,4);return Math.min(...Array.from(proof.distanceLower,(value,i)=>value/proof.errorUpper[i]));
});}
export function literalAbsent(source,word,minMargin,cloud){const owned=preparePose(source);
 try{return {value:decode(encode(0,word),word,owned,0,minMargin,cloud).value};}catch(error){return {error:error.message};}}
`).toString('base64')),
 shared=pose(0);
shared.centers.set([0,0,0],21);shared.centers.set([8,8,8],24);
const [fixedCeiling,routedCeiling]=probe.routeCeilings(shared),minMargin=(fixedCeiling+routedCeiling)/2;
assert.ok(fixedCeiling>routedCeiling*2);assert.equal(probe.literalAbsent(shared,8*1024,minMargin,8).error,'PAGED_READ_MARGIN_UNSAFE');
const memory=P.createMemory({byteLength:10*4096,fixedCloud:7}),h=P.prepareMemory(memory,shared,{minMargin,scratch:{weightOffset:0,weightCount:1}});
try{
 P.write32(h,0,1);const original=structuredClone(memory);
 assert.equal(P.read32(h,0),1);
 assert.throws(()=>P.read32(h,8*4096),/PAGED_READ_MARGIN_UNSAFE/);
 assert.throws(()=>P.read32Range(h,8*4096,1),/PAGED_READ_MARGIN_UNSAFE/);
 assert.throws(()=>P.write32Range(h,8*4096,Uint32Array.of(1)),/PAGED_READ_MARGIN_UNSAFE/);
 assert.deepEqual(memory,original);assert.equal(memory.pages.length,1);
}finally{P.releaseMemory(h);}
""")

    def test_scratch_plan_and_owned_sampler_reject_invalid_or_stale_inputs(self):
        self.run_js(r"""
const shared=pose(.31),memory=P.createMemory({byteLength:4*4096,fixedCloud:0});
for(const scratch of [{weightOffset:-1,weightCount:1},{weightOffset:0,weightCount:0},{weightOffset:0,weightCount:1.5},
 {weightOffset:8192,weightCount:1},{weightOffset:0,weightCount:1,cloud:2},{weightOffset:0},false]){
 assert.throws(()=>P.prepareMemory(memory,shared,{scratch}),/PAGED_SCRATCH_INVALID/);
}
assert.throws(()=>P.prepareMemory(P.createMemory({byteLength:4096}),shared,{scratch:{weightOffset:0,weightCount:1}}),/PAGED_SCRATCH_INVALID/);
const h=P.prepareMemory(memory,shared,{scratch:{weightOffset:0,weightCount:1}});
try{
 P.write32(h,4096,17);P.write32(h,8192,23);
 for(const pageIndices of [[2,1],[1,1],[0],[3],[-1],[1.5],new Uint32Array(new SharedArrayBuffer(4)),undefined])
  assert.throws(()=>P.sampleHandle(h,{pageIndices}),/PAGED_SAMPLE_PAGE_INVALID/);
 for(const limit of [-1,1.5,2049,NaN])assert.throws(()=>P.sampleHandle(h,{limit,pageIndices:[1]}),/PAGED_SAMPLE_LIMIT_INVALID/);
 assert.deepEqual(P.sampleHandle(h,{limit:0,pageIndices:[]}),{positions:new Float32Array(),addresses:new Uint32Array(),clouds:new Uint8Array(),totalPoints:0,storedPoints:0});
 const getter=[1];Object.defineProperty(getter,0,{get(){shared.frames[0]+=.001;return 1;}});
 assert.throws(()=>P.sampleHandle(h,{limit:1,pageIndices:getter}),/PAGED_POSE_STALE/);shared.frames[0]-=.001;
}finally{P.releaseMemory(h);}
""")

    def test_routed_bulk_final_cancel_and_pose_fault_keep_original_pages_exact(self):
        self.run_js(r"""
for(const fault of ['cancel','pose']){
 const shared=pose(.43),memory=P.createMemory({byteLength:12*4096,fixedCloud:7});
 let seed=P.prepareMemory(memory,shared);try{P.write32(seed,4*4096,0xfacebeef);}finally{P.releaseMemory(seed);}
 const h=P.prepareMemory(memory,shared,{scratch:{weightOffset:0,weightCount:1}}),before=structuredClone(memory),table=memory.pages,
  page=memory.pages[0],values=new Uint32Array(1100).fill(0x81234567),last=2+Math.ceil(values.length/128);let callbacks=0;
 try{
  assert.throws(()=>P.write32Range(h,8*4096,values,{shouldCancel:()=>{
   assert.deepEqual(memory,before);if(++callbacks!==last)return false;
   if(fault==='cancel')return true;shared.frames[8*9]+=.001;return false;
  }}),fault==='cancel'?/GEOMETRIC_CANCELLED/:/PAGED_POSE_STALE/);
  assert.equal(callbacks,last);assert.deepEqual(memory,before);assert.equal(memory.pages,table);assert.equal(memory.pages[0],page);
 }finally{P.releaseMemory(h);}
}
""")


if __name__ == '__main__':
    unittest.main()
