"""Addressed matrices stay inside the existing machine and worker protocol.

Reuses the established bounded Node/worker fixture; no user model is opened.
"""
import unittest

from tests import test_game_engine_cloud_validation as validation_fixture
from tests import test_game_engine_cloud_geometric_workbench as workbench_fixture


@unittest.skipUnless(validation_fixture.NODE, 'Installed Node required')
class RelationCloudTensorMachineTests(unittest.TestCase):
    def run_js(self, source, timeout=60):
        validation_fixture.RelationCloudValidationTests.run_js(self, source, timeout=timeout)

    def test_one_sphere_high_addresses_and_exact_integer_matrix_product(self):
        self.run_js(r"""
const one=(row,column)=>({row,column,rows:1,columns:1});
let m=C.attachTensor(model(),{cloud:8});
const primary=C.describe(m);assert.equal(primary.tensor.reservedWeights,144000000);
assert.equal(primary.tensor.coordinateBytes,0);assert.equal(primary.parameterCount,C.describe(model()).parameterCount);
for(const [row,column,value] of [[0,0,32767],[8192,8192,-765],[11999,11999,-32768]])
 m=C.writeTensorTile(m,one(row,column),new Int16Array([value]));
const before=plain(m),input=new Int16Array(12000);input[0]=32767;input[8192]=-31;input[11999]=-32768;
const result=await C.multiplyTensorAsync(m,input);
assert.equal(result.status,'PASS');assert.equal(result.logicalWeights,144000000);
assert.equal(result.allocatedCoordinateBytes,12288);assert(result.visitedWeights<=3*2048);
const expected=new Float64Array(12000);expected[0]=32767*32767;expected[8192]=765*31;expected[11999]=32768*32768;
assert.deepEqual(result.output,expected);assert.equal(plain(m),before);
assert.equal(C.describe(m).geometryBytes-C.describe(model()).geometryBytes,12288);
assert.throws(()=>C.attachTensor(m,{cloud:0}),/REPLACEMENT_FORBIDDEN/);
const small=C.attachTensor(model(),{rows:7,columns:13,cloud:2}),tile={row:0,column:0,rows:7,columns:13},
 values=Int16Array.from({length:91},(_,i)=>(i%3?-32768:32767)+i),dense=C.writeTensorTile(small,tile,values),
 x=Int16Array.from({length:13},(_,i)=>i%2?-32768:32767),actual=await C.multiplyTensorAsync(dense,x);
for(let row=0;row<7;row++){
 let exact=0n;for(let column=0;column<13;column++)exact+=BigInt(values[row*13+column])*BigInt(x[column]);
 assert.equal(actual.output[row],Number(exact));
}
""")

    def test_tensor_survives_clone_context_growth_guest_and_exact_sgd(self):
        self.run_js(r"""
const tile={row:11999,column:11998,rows:1,columns:2},base=model(),
 source=C.writeTensorTile(C.attachTensor(base),tile,Int16Array.of(-7,312)),original=C.cloneModel(source),
 d=dataset(),opts={steps:1,validationExecution:'sequential'},expected=await C.trainAsync(base,d,opts),
 actual=await C.trainAsync(source,d,opts);
const neural={...actual.model};delete neural.tensor;assert.deepEqual(neural,expected.model);
assert.deepEqual(actual.model.tensor,source.tensor);assert.notEqual(actual.model.tensor.memory.pages[0].cells.buffer,source.tensor.memory.pages[0].cells.buffer);
const longer=C.resizeContext(source,16),grown=await C.growCandidateAsync(source,d,{...opts,add:1});
assert.equal(longer.hidden,source.hidden);assert.deepEqual(longer.tensor,source.tensor);
assert.deepEqual(grown.model.tensor,source.tensor);
const guest=C.attachGuest(source,Uint8Array.of(0x73,0,0x10,0),{entry:0}),closedGuest=C.detachGuest(guest);
assert.deepEqual(closedGuest.tensor,source.tensor);assert.deepEqual(C.readTensorTile(closedGuest,tile),Int16Array.of(-7,312));
assert.notEqual(closedGuest.tensor.memory.pages[0].cells.buffer,source.tensor.memory.pages[0].cells.buffer);
const invalid=C.cloneModel(guest);invalid.memory=structuredClone(source.tensor.memory);invalid.memory.byteLength=invalid.machine.ramBytes;invalid.memory.pages=[];
assert.throws(()=>C.validateModel(invalid),/GEOMETRIC_GUEST_MEMORY_INVALID/);
const before=plain(original),pending=C.cloneModelAsync(source);source.tensor.memory.pages[0].cells.fill(0);
const owned=await pending;assert.equal(plain(owned),before);assert.equal(plain(original),before);
""")

    def test_real_resident_worker_preserves_tensor_and_rejects_forged_changes(self):
        self.run_js(r"""
const source=C.writeTensorTile(C.attachTensor(model()),{row:11999,column:11999,rows:1,columns:1},Int16Array.of(219)),
 original=C.cloneModel(source),d=dataset(),opts={steps:1,validationExecution:'sequential',budgetMs:15000};let worker,forge=false;
const lane=createComputeLane({resident:true,cooperativePreparation:true,workerFactory:()=>{
 worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true});
 worker.native.prependListener('message',data=>{if(forge&&data.kind==='result')data.result.model.tensor.memory.pages[0].cells[0]^=1;});return worker;
}});
try{
 const first=lane.start('train',source,d,opts),result=await first.promise;
 assert.deepEqual(result.model,(await C.trainAsync(original,d,opts)).model);assert.equal(await first.discard(),true);
 const second=lane.start('train',original,d,opts),again=await second.promise;
 assert.equal(second.sourceReused,true);assert.deepEqual(again.model,result.model);assert.equal(await second.discard(),true);
 forge=true;const bad=lane.start('train',original,d,opts);await assert.rejects(bad.promise,/GEOMETRIC_COMPUTE_TENSOR_CHANGED/);
 assert.deepEqual(original.tensor,source.tensor);
}finally{lane.dispose();await closed();}
""", timeout=90)

    def test_cancellation_input_capture_and_shape_changes_never_publish_partial_results(self):
        self.run_js(r"""
const source=C.attachTensor(model(),{rows:3,columns:4}),original=plain(source),tile={row:0,column:0,rows:1,columns:1},input=Int16Array.of(37);
let changed=false;const written=C.writeTensorTile(source,tile,input,{shouldCancel:()=>{
 if(!changed){changed=true;input[0]=999;tile.column=3;}return false;
}});
assert.deepEqual(C.readTensorTile(written,{row:0,column:0,rows:1,columns:4}),Int16Array.of(37,0,0,0));
assert.equal(plain(source),original);
assert.throws(()=>C.writeTensorTile(source,tile,input,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
await assert.rejects(C.multiplyTensorAsync(source,new Int16Array(4),{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
let once=false;await assert.rejects(C.multiplyTensorAsync(source,new Int16Array(4),{shouldCancel:()=>{
 if(!once){once=true;source.tensor.rows=2;source.tensor.columns=6;}return false;
}}),/GEOMETRIC_TENSOR_INPUT_INVALID/);
""")

    def test_factorized_matrix_core_product_checkpoint_and_learner_preservation(self):
        self.run_js(r"""
let source=C.attachFactorizedTensor(model()),s=C.describe(source).tensor;
assert.equal(s.reservedWeights,4294967296);assert.equal(s.independentFactorWeights,16777216);
assert.equal(s.logicalBytes,33554432);assert.equal(s.coordinateBytes,0);
const tile={row:65535,column:127,rows:1,columns:1};
source=C.writeTensorFactorTile(source,'left',tile,Int16Array.of(32767));
source=C.writeTensorFactorTile(source,'right',tile,Int16Array.of(-32768));
assert.deepEqual(C.readTensorFactorTile(source,'left',tile),Int16Array.of(32767));
assert.equal(C.readTensorTile(source,{row:65535,column:65535,rows:1,columns:1})[0],32767*-32768);
assert.throws(()=>C.writeTensorTile(source,tile,Int16Array.of(1)),/FACTOR_REQUIRED/);
const x=new Int16Array(65536);x[65535]=-32768;const result=await C.multiplyTensorAsync(source,x),
 numerator=32767n*-32768n*-32768n;
assert.equal(result.status,'PASS');assert.equal(result.exactNumerators[65535],numerator);assert.equal(result.outputScale,1024**3);
assert.equal(result.output[65535],Number(numerator));assert(result.visitedFactorWeights<=4096);
const expired=await C.multiplyTensorAsync(source,x,{budgetMs:Number.MIN_VALUE});
assert.equal(expired.status,'BUDGET');assert.equal(expired.output,null);assert.equal(expired.exactNumerators,null);
assert.equal(C.describe(source).tensor.coordinateBytes,8192);
const trained=await C.trainAsync(source,dataset(),{steps:1,validationExecution:'sequential'});
assert.deepEqual(trained.model.tensor,source.tensor);
const guest=C.attachGuest(trained.model,Uint8Array.of(0x73,0,0x10,0),{entry:0}),closedGuest=C.detachGuest(guest);
assert.deepEqual(closedGuest.tensor,source.tensor);
const packed=await packModel(closedGuest),restored=await unpackModel(packed.bytes);
assert.deepEqual(restored.model,closedGuest);assert(packed.bytes.length<1024*1024);
""", timeout=90)

    def test_factorized_reservation_uses_same_live_command_slot_and_checkpoint(self):
        workbench_fixture.RelationCloudGeometricWorkbenchTests.run_js(self, r"""
const h=await ready(),before=C.describe(h.wb.api.model()),result=await h.wb.api.reserveMatrix();
assert.equal(result.status,'PASS');assert.equal(result.tensor.rank,128);assert.equal(result.tensor.reservedWeights,4294967296);
assert.equal(result.tensor.coordinateBytes,0);assert.equal(result.tensor.logicalBytes,33554432);
for(const name of ['hidden','steps','seed','rng','transitions','parameterCount'])assert.equal(C.describe(h.wb.api.model())[name],before[name]);
const restored=await ready({files:h.files});assert.deepEqual(restored.wb.api.model(),h.wb.api.model());
h.wb.cancel('TEST_DONE');restored.wb.cancel('TEST_DONE');
const pool=computeWorkers({mode:'stall'}),live=await ready({computeWorkerFactory:pool.factory}),
 execution=live.wb.api.start({steps:1});
await until(()=>!!pool.workers[0]?.received);
const queued=await live.wb.api.reserveMatrix();assert.equal(queued.status,'QUEUED');assert.equal(live.wb.status().machine.live,true);
await until(()=>live.wb.status().factorLearning===true);
live.wb.api.pause();await execution;assert.equal(live.wb.status().running,false);
const reopened=await ready({files:live.files});assert.equal(reopened.wb.status().tensor.rank,128);
assert(reopened.wb.status().tensor.coordinateBytes>0);assert.equal(reopened.wb.status().factorLearning,true);
assert.equal(live.wb.status().machine.queryPending,false);
assert(pool.workers[0].terminated);live.wb.cancel('TEST_DONE');reopened.wb.cancel('TEST_DONE');
""")
