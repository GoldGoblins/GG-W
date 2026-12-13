"""The same live machine trains its actual factors and preserves its commands."""
import unittest

from tests import test_game_engine_cloud_validation as validation_fixture
from tests import test_game_engine_cloud_geometric_workbench as workbench_fixture


@unittest.skipUnless(validation_fixture.NODE, 'Installed Node required')
class RelationCloudFactorLearningMachineTests(unittest.TestCase):
    def run_js(self, source, timeout=90):
        validation_fixture.RelationCloudValidationTests.run_js(self, source, timeout=timeout)

    def test_real_resident_worker_updates_the_actual_factors_and_keeps_other_matrix_values(self):
        self.run_js(r"""
const source=C.enableFactorLearning(model()),before=structuredClone(source.tensor),d=dataset(),
 opts={steps:1,validationExecution:'sequential',budgetMs:15000};let worker,changeOutside=false;
const lane=createComputeLane({resident:true,cooperativePreparation:true,workerFactory:()=>{
 worker=new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),{name:'gg-geometric-compute',dedicatedScope:true});
 worker.native.prependListener('message',data=>{if(changeOutside&&data.kind==='result')data.result.model=C.writeTensorFactorTile(data.result.model,
  'right',{row:65535,column:127,rows:1,columns:1},Int16Array.of(17));});return worker;
}});
try{
 const first=lane.start('train',source,d,opts),a=await first.promise,expected=await C.trainAsync(source,d,opts);
 assert.deepEqual(a.model,expected.model);assert.notDeepEqual(a.model.tensor,before);
 assert.equal(C.assertTensorLearningDelta(source,a.model),true);assert.equal(await first.discard(),true);
 const second=lane.start('train',source,d,opts),b=await second.promise;
 assert.equal(second.sourceReused,true);assert.deepEqual(a.model,b.model);assert.equal(await second.discard(),true);
 changeOutside=true;const bad=lane.start('train',source,d,opts);await assert.rejects(bad.promise,/GEOMETRIC_COMPUTE_TENSOR_CHANGED/);
 assert.deepEqual(source.tensor,before);
}finally{lane.dispose();await closed();}
""")

    def test_small_factor_shape_can_add_its_partial_final_page_in_a_real_worker(self):
        self.run_js(r"""
const source=C.enableFactorLearning(C.attachFactorizedTensor(model(),{rows:64,columns:34,rank:128})),d=dataset(),
 opts={steps:1,validationExecution:'sequential',budgetMs:15000};
assert.equal(source.tensor.memory.byteLength,25088);
const lane=createComputeLane({workerFactory:()=>new BrowserWorker(new URL('./qml/components/engine/RelationCloudValidationWorker.js',import.meta.url),
 {name:'gg-geometric-compute',dedicatedScope:true})});
try{
 const actual=await lane.start('train',source,d,opts).promise,expected=await C.trainAsync(source,d,opts);
 assert.deepEqual(actual.model,expected.model);assert.equal(C.assertTensorLearningDelta(source,actual.model),true);
 assert(actual.model.tensor.memory.pages.some(page=>page.index===6));
}finally{lane.dispose();await closed();}
""")

    def test_live_activation_saves_same_parameters_and_resumes_existing_learning(self):
        workbench_fixture.RelationCloudGeometricWorkbenchTests.run_js(self, r"""
const pool=computeWorkers({mode:'stall'}),h=await ready({computeWorkerFactory:pool.factory}),before=C.inspect(h.wb.api.model()).words,
 execution=h.wb.api.start({steps:1});
await until(()=>!!pool.workers[0]?.received);
const queued=await h.wb.api.enableFactorLearning();assert.equal(queued.status,'QUEUED');
await until(()=>h.wb.status().factorLearning===true&&pool.workers.length>=2&&!!pool.workers[1].received);
assert.equal(h.wb.status().machine.live,true);h.wb.api.pause();await execution;
const current=h.wb.api.model();assert.equal(C.describe(current).factorLearning,true);assert.deepEqual(C.inspect(current).words,before);
const reopened=await ready({files:h.files});assert.deepEqual(reopened.wb.api.model(),current);
assert.equal(reopened.wb.status().factorLearning,true);h.wb.cancel('TEST_DONE');reopened.wb.cancel('TEST_DONE');
""")

    def test_query_arriving_during_automatic_activation_keeps_machine_running(self):
        workbench_fixture.RelationCloudGeometricWorkbenchTests.run_js(self, r"""
const pool=computeWorkers({mode:'stall'}),h=await ready({computeWorkerFactory:pool.factory});
await h.wb.api.reserveMatrix();
let queued=null;const execution=h.wb.api.start({steps:1});
queueMicrotask(()=>{h.wb.api.predict('hej ').then(result=>queued=result);});
await until(()=>!!queued);assert.equal(queued.status,'QUEUED');
await until(()=>h.operations.some(event=>event.kind==='geometric-predict')&&h.wb.status().factorLearning&&pool.workers.some(worker=>worker.received));
assert.equal(h.wb.status().machine.live,true);assert.equal(h.wb.status().machine.queryPending,false);
h.wb.api.pause();await execution;assert.equal(h.wb.status().running,false);
assert.equal(h.wb.status().factorLearning,true);h.wb.cancel('TEST_DONE');
""")
