"""The existing MLP learns through the same coordinate factor stream.

Reuses bounded fixtures and independent legacy numerical references. Models,
factor pages and checkpoints stay in owned temporary scratch or RAM.
"""
import unittest

from tests import test_game_engine_cloud_geometric_computer as fixture


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudFactorLearningTests(unittest.TestCase):
    def run_js(self, source, timeout=60):
        return fixture.RelationCloudGeometricComputerTests.run_js(self, source, timeout)

    def test_shared_byte_features_enable_without_reset_and_protect_occupied_capacity(self):
        self.run_js(r"""
const config={width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2},base=C.createModel(installation(128),vocab,{hidden:8,seed:42}),
 factors=C.attachFactorizedTensor(base,{rows:2048,columns:64,rank:2}),source=(await C.enableCausalLanguageAsync(factors,config)).model,
 original=plain(source),enabled=await C.enableSharedFeaturesAsync(source),shared=enabled.model;
assert.equal(enabled.status,'PASS');assert.equal(enabled.alreadyEnabled,false);assert.equal(enabled.adapterParameters,16);
assert.deepEqual(shared.sharedFeatures,{schema:C.SHARED_FEATURES_SCHEMA,offset:(2048+32)*2,width:8});
assert.deepEqual(shared.tensor,source.tensor);assert.deepEqual(shared.language,source.language);assert.deepEqual(C.inspect(shared).words,C.inspect(source).words);
const report=C.describe(shared).sharedNetwork;assert.equal(report.connected,false);assert.equal(report.nonzeroAdapterCoefficients,0);
assert.equal(report.adapterParameters,16);assert.equal(report.sharedEmbeddingParameters,258*8);
for(const input of [[0,0,1,1],[0,2,2,2]]){
 const a=C.forward(source,input),b=C.forward(shared,input),c=await C.predictAsync(shared,input,{execution:'reference'});
 assert.deepEqual(C.inspect(a.model).words,C.inspect(b.model).words);assert.deepEqual(C.inspect(b.model).words,C.inspect(c.model).words);
}
const opts={steps:1,learningRate:.1,sampleRound:3,validationExecution:'sequential'},a=await C.trainAsync(source,data(),opts),b=await C.trainAsync(shared,data(),opts);
for(const name of ['inputW','hiddenBias','outputW','outputBias'])assert.deepEqual(C.inspect(a.model)[name],C.inspect(b.model)[name],name+' first zero-adapter SGD preserves old learned head');
assert.deepEqual(b.model.language,source.language);assert.equal(C.assertSharedPrimaryLearningDelta(shared,b.model),true);
const again=(await C.enableSharedFeaturesAsync(shared)).model,clone=C.cloneModel(shared),asyncClone=await C.cloneModelAsync(shared);
assert.deepEqual(again,shared);clone.sharedFeatures.width=16;asyncClone.sharedFeatures.offset++;assert.equal(shared.sharedFeatures.width,8);
assert.equal(shared.sharedFeatures.offset,(2048+32)*2);
const occupied=C.cloneModel(source),pose=G.observeGeometry(occupied.scene.geometry,occupied.scene.time).pose,h=Paged.prepareMemory(occupied.tensor.memory,pose,{admitted:true});
try{Paged.write16(h,2*shared.sharedFeatures.offset,19);}finally{Paged.releaseMemory(h);}
const prior=plain(occupied);await assert.rejects(C.enableSharedFeaturesAsync(occupied),/SHARED_FEATURES_OCCUPIED/);assert.equal(plain(occupied),prior);
for(const change of [m=>m.sharedFeatures.offset++,m=>m.sharedFeatures.width=16,m=>m.sharedFeatures.extra=1]){
 const invalid=C.cloneModel(shared);change(invalid);assert.throws(()=>C.validateModel(invalid),/SHARED_FEATURES_INVALID/);
}
const budget=await C.enableSharedFeaturesAsync(source,{budgetMs:.000001});assert.equal(budget.status,'BUDGET');assert.equal(budget.model,null);
await assert.rejects(C.enableSharedFeaturesAsync(source,{shouldCancel:()=>true}),/CANCELLED/);assert.equal(plain(source),original);
""",timeout=90)

    def test_shared_primary_gradients_activate_real_embedding_and_reject_stale_composition(self):
        self.run_js(r"""
const L=await import('./qml/components/engine/RelationCloudCausalLanguage.js'),config={width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2},
 primary=C.createModel(installation(128),vocab,{hidden:8,seed:42}),source=(await C.enableSharedFeaturesAsync((await C.enableCausalLanguageAsync(
 C.attachFactorizedTensor(primary,{rows:2048,columns:64,rank:2}),config)).model)).model,original=plain(source),
 read=(m,offset,n)=>{const h=Paged.prepareMemory(m.tensor.memory,G.observeGeometry(m.scene.geometry,m.scene.time).pose,{admitted:true});
  try{return Int16Array.from(Paged.read16Batch(h,Uint32Array.from({length:n},(_,i)=>2*(offset+i))));}finally{Paged.releaseMemory(h);}},
 beforeE=read(source,source.language.offset,258*8),beforeLogits=L.forward(config,read(source,source.language.offset,L.layout(config).parameterCount),Uint16Array.of(L.BOS,97)).logits;
const options={steps:24,learningRate:1,sampleRound:3,validationExecution:'sequential'},trained=await C.trainAsync(source,data(),options),candidate=trained.model,
 afterB=read(candidate,candidate.sharedFeatures.offset,16),afterE=read(candidate,candidate.language.offset,258*8),report=C.describe(candidate).sharedNetwork;
assert.ok(afterB.some(value=>value!==0),'Actual primary SGD must activate the adapter');
assert.notDeepEqual(afterE,beforeE,'Subsequent real primary gradients must reach the same byte embedding');
assert.equal(report.nonzeroAdapterCoefficients,afterB.reduce((n,value)=>n+Number(value!==0),0));assert.equal(report.connected,true);
assert.deepEqual(candidate.language,source.language);assert.equal(C.assertSharedPrimaryLearningDelta(source,candidate),true);
const afterLogits=L.forward(config,read(candidate,candidate.language.offset,L.layout(config).parameterCount),Uint16Array.of(L.BOS,97)).logits;
assert.notDeepEqual(afterLogits,beforeLogits,'The existing causal inference consumes the updated shared coefficients');
const guest=C.attachGuest(candidate,Uint8Array.of(0x73,0,0x10,0),{entry:0}),closed=C.detachGuest(guest),
 Codec=await import('./qml/components/engine/RelationCloudModelCodec.js'),restored=(await Codec.unpackModel((await Codec.packModel(closed)).bytes)).model;
for(const m of [guest,closed,restored]){
 assert.deepEqual(m.sharedFeatures,candidate.sharedFeatures);assert.deepEqual(m.tensor,candidate.tensor);
 assert.deepEqual(m.language,candidate.language);
 const words=C.inspect(m).words,primaryWords=C.inspect(candidate).words;
 // An installed guest appends its own device/control words; those are not
 // primary-network coefficients. Closing removes that processor section.
 assert.deepEqual(m===guest?words.slice(0,primaryWords.length):words,primaryWords);
 assert.deepEqual(C.forward(m,[0,0,1,1]).probabilities,C.forward(candidate,[0,0,1,1]).probabilities);
}
assert.notEqual(guest.tensor.memory.pages[0].cells.buffer,candidate.tensor.memory.pages[0].cells.buffer);
assert.notEqual(closed.tensor.memory.pages[0].cells.buffer,guest.tensor.memory.pages[0].cells.buffer);
const reference=await C.trainAsync(source,data(),{...options,execution:'reference'});
assert.deepEqual(C.inspect(reference.model).words,C.inspect(candidate).words);assert.deepEqual(reference.model.tensor,candidate.tensor);
const adopted=await C.applyPrimaryUpdateAsync(source,candidate,C.cloneModel(source));assert.deepEqual(adopted.model.tensor,candidate.tensor);
assert.deepEqual(C.inspect(adopted.model).words,C.inspect(candidate).words);
const newer=C.cloneModel(source),pose=G.observeGeometry(newer.scene.geometry,newer.scene.time).pose,h=Paged.prepareMemory(newer.tensor.memory,pose,{admitted:true});
try{Paged.write16(h,2*(source.language.offset+97*8),123);}finally{Paged.releaseMemory(h);}
await assert.rejects(C.applyPrimaryUpdateAsync(source,candidate,newer),/PRIMARY_UPDATE_STALE/);
for(const address of [2*(source.language.offset+258*8),2*(source.sharedFeatures.offset-1),2*(source.sharedFeatures.offset+16)]){
 const forged=C.cloneModel(candidate),handle=Paged.prepareMemory(forged.tensor.memory,pose,{admitted:true});
 try{Paged.write16(handle,address,77);}finally{Paged.releaseMemory(handle);}
 assert.throws(()=>C.assertSharedPrimaryLearningDelta(source,forged),/SHARED_PRIMARY_CHANGED/);
}
assert.equal(plain(source),original);
""",timeout=90)

    def test_shared_features_support_existing_bound_head_and_own_preview_tensor(self):
        self.run_js(r"""
const config={width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2},base=C.createModel(installation(128),vocab,{hidden:5,seed:42}),
 factors=C.enableFactorLearning(C.attachFactorizedTensor(base,{rows:128,columns:36,rank:128})),
 source=(await C.enableSharedFeaturesAsync((await C.enableCausalLanguageAsync(factors,config)).model)).model,original=plain(source),events=[];
const predicted=await C.predictAsync(source,[0,0,1,1],{yieldEvery:1,onGeometryPhase:event=>{
 assert.ok(event.tensor&&event.sharedFeatures);assert.deepEqual(event.sharedFeatures,source.sharedFeatures);events.push(event);
 event.sharedFeatures.width=16;event.tensor.memory.pages[0].cells.fill(0);
}});
assert.ok(events.length);assert.equal(predicted.model.sharedFeatures.width,8);assert.deepEqual(predicted.model.tensor,source.tensor);
const result=await C.trainAsync(source,data(),{steps:4,learningRate:.1,validationExecution:'sequential'});
assert.equal(C.assertSharedPrimaryLearningDelta(source,result.model),true);assert.deepEqual(result.model.language,source.language);
const adopted=await C.applyPrimaryUpdateAsync(source,result.model,source);assert.deepEqual(adopted.model.tensor,result.model.tensor);
const owner=C.createOwnedExecution(source);
try{let cancel=false;await assert.rejects(C.runOwnedExecutionAsync(owner,'train',data(),{steps:2,validationExecution:'sequential',
 onProgress:()=>{cancel=true;},shouldCancel:()=>cancel}),/CANCELLED/);assert.deepEqual(C.snapshotOwnedExecution(owner),source);}
finally{C.releaseOwnedExecution(owner);}assert.equal(plain(source),original);
""",timeout=90)

    def test_real_six_domain_shared_primary_activation_at_usual_learning_rate(self):
        self.run_js(r"""
const O=await import('./qml/components/engine/RelationCloudOmni.js'),primary=C.createModel(installation(576),O.OMNI_VOCAB,{hidden:107,context:16,seed:42}),
 config={width:16,layers:3,heads:2,ffn:161,context:16,factorRank:16},source=(await C.enableSharedFeaturesAsync((await C.enableCausalLanguageAsync(
 C.attachFactorizedTensor(primary,{rows:32768,columns:64,rank:2}),config)).model)).model,
 dataset=O.prepareDataset(O.initSession(),{vocab:primary.vocab,context:16,maxExamples:64,trainRound:0}),
 before=plain(source),result=await C.trainAsync(source,dataset,{steps:16,learningRate:.1,sampleRound:3,validationExecution:'sequential',preserveWindow:true}),
 report=C.describe(result.model).sharedNetwork;
assert.equal(result.updates,16);assert.equal(result.status,'PASS');
assert.equal(new Set(dataset.train.groups).size,6);assert.ok(report.nonzeroAdapterCoefficients>0,'Normal six-domain primary work must demonstrate real, measured activation');
assert.equal(report.connected,true);assert.equal(C.assertSharedPrimaryLearningDelta(source,result.model),true);
assert.equal(source.hidden,107);assert.equal(result.model.hidden,107);assert.deepEqual(result.model.language,source.language);assert.equal(plain(source),before);
console.log(JSON.stringify({scope:'RAM-only actual six-domain primary training; no saved checkpoint or speed claim',learningRate:.1,
 steps:result.updates,trainExamples:dataset.train.count,validationExamples:dataset.validation.count,...report}));
""",timeout=120)

    def test_existing_mlp_migrates_exactly_and_actual_factor_coordinates_learn(self):
        self.run_js(r"""
for(const hidden of [4,20]){
 const original=C.createModel(installation(128),vocab,{hidden,seed:42}),bound=C.enableFactorLearning(original),before=C.inspect(original),mapped=C.inspect(bound);
 assert.equal(C.describe(bound).factorLearning,true);assert.equal(C.describe(bound).parameterCount,C.describe(original).parameterCount);
 assert.deepEqual(mapped.words,before.words);assert.equal(bound.tensorBinding,C.TENSOR_BINDING_SCHEMA);
 assert.equal(C.describe(bound).tensor.rank,128);assert.equal(C.describe(bound).tensor.reservedWeights,4294967296);
 const physical=V.read(G.observeGeometry(bound.scene.geometry,bound.scene.time),{wordCount:mapped.words.length}).words,
  weights=hidden*(2*bound.context+1+bound.vocab.length)+bound.vocab.length;
 assert(physical.subarray(0,weights).every(value=>value===0));
 assert(mapped.wordSpans.slice(0,weights).every(span=>span.memory==='tensor'&&span.cloud===0));
 const clone=C.enableFactorLearning(bound);assert.deepEqual(clone,bound);assert.notEqual(clone.tensor.memory.pages[0].cells.buffer,bound.tensor.memory.pages[0].cells.buffer);
 const old=plain(bound.tensor),options={steps:5,learningRate:.1,sampleRound:3,validationExecution:'sequential',preserveWindow:true},
  a=await C.trainAsync(original,data(),options),b=await C.trainAsync(bound,data(),options);
 assert.deepEqual(C.inspect(b.model).words,C.inspect(a.model).words);assert.deepEqual(b.history,a.history);
 assert.equal(b.before.loss,a.before.loss);assert.equal(b.after.loss,a.after.loss);assert.equal(b.after.accuracy,a.after.accuracy);
 assert.notEqual(plain(b.model.tensor),old);assert.equal(plain(bound.tensor),old);
 assert.equal(C.assertTensorLearningDelta(bound,b.model),true);
 const reference=await C.trainAsync(bound,data(),{...options,execution:'reference'});
 assert.deepEqual(C.inspect(reference.model).words,C.inspect(b.model).words);assert.deepEqual(reference.model.tensor,b.model.tensor);
 for(const values of [[0,0,1,1],[0,2,2,2]]){
  const x=C.forward(a.model,values),y=C.forward(b.model,values);
  assert.equal(x.answer,y.answer);assert.deepEqual(x.probabilities,y.probabilities);assert.deepEqual(x.hidden,y.hidden);
 }
}
""")

    def test_migration_protects_reserved_and_unrelated_general_matrix_values(self):
        self.run_js(r"""
const base=C.createModel(installation(64),vocab,{hidden:4,seed:42}),
 generic=C.writeTensorFactorTile(C.attachFactorizedTensor(base),'left',{row:1000,column:127,rows:1,columns:1},Int16Array.of(-88)),
 bound=C.enableFactorLearning(generic),tile={row:1000,column:127,rows:1,columns:1};
assert.deepEqual(C.readTensorFactorTile(bound,'left',tile),Int16Array.of(-88));
const busy=C.writeTensorFactorTile(C.attachFactorizedTensor(base),'left',{row:63,column:127,rows:1,columns:1},Int16Array.of(7)),prior=plain(busy);
assert.throws(()=>C.enableFactorLearning(busy),/RESERVED_NONZERO/);assert.equal(plain(busy),prior);
const invalid=C.attachFactorizedTensor(base,{rank:64});assert.throws(()=>C.enableFactorLearning(invalid),/BINDING_INVALID/);
const duplicate=C.cloneModel(bound),observed=V.capture(G.observeGeometry(duplicate.scene.geometry,duplicate.scene.time),{wordCount:C.inspect(duplicate).words.length});
observed.words[0]=1;duplicate.scene.geometry.localPositions=V.projectLocal(observed.words,observed.layout,duplicate.scene.geometry.localPositions);
assert.throws(()=>C.validateModel(duplicate),/PRIMARY_DUPLICATE/);
""")

    def test_context_growth_guest_and_checkpoint_continue_the_same_geometric_weights(self):
        self.run_js(r"""
const {packModel,unpackModel}=await import('./qml/components/engine/RelationCloudModelCodec.js');
const base=C.createModel(installation(128),vocab,{hidden:5,seed:42}),bound=C.enableFactorLearning(base),
 a=C.resizeContext(base,16),b=C.resizeContext(bound,16);
assert.deepEqual(C.inspect(b).words,C.inspect(a).words);assert.equal(C.validateModel(b),b);
const scene=installation(144,.7),moved=C.resizeScene(bound,scene);
assert.deepEqual(C.inspect(moved).words,C.inspect(bound).words);
const ga=await C.growCandidateAsync(base,data(),{steps:2,add:1,validationExecution:'sequential'}),
 gb=await C.growCandidateAsync(bound,data(),{steps:2,add:1,validationExecution:'sequential'});
assert.deepEqual(C.inspect(gb.model).words,C.inspect(ga.model).words);assert.deepEqual(gb.history,ga.history);
assert.equal(C.assertTensorLearningDelta(bound,gb.model,{growthWidth:6}),true);
const guest=C.attachGuest(gb.model,Uint8Array.of(0x73,0,0x10,0),{entry:0}),closed=C.detachGuest(guest);
assert.equal(closed.tensorBinding,C.TENSOR_BINDING_SCHEMA);assert.deepEqual(C.inspect(closed).words,C.inspect(gb.model).words);
assert.notEqual(closed.tensor.memory.pages[0].cells.buffer,guest.tensor.memory.pages[0].cells.buffer);
const restored=(await unpackModel((await packModel(closed)).bytes)).model;
assert.deepEqual(restored,closed);
const left=await C.trainAsync(restored,data(),{steps:2,validationExecution:'sequential'}),right=await C.trainAsync(closed,data(),{steps:2,validationExecution:'sequential'});
assert.deepEqual(left.model,right.model);
""")

    def test_delta_admission_rejects_unmapped_and_paired_half_changes(self):
        self.run_js(r"""
const F=await import('./qml/components/engine/RelationCloudFactorizedGeometry.js'),
 source=C.enableFactorLearning(C.createModel(installation(128),vocab,{hidden:5,seed:42})),pose=G.observeGeometry(source.scene.geometry,source.scene.time).pose;
assert.equal(C.assertTensorLearningDelta(source,source),true);
for(const [row,column] of [[0,5],[1000,127]]){
 const forged=C.cloneModel(source);forged.tensor=F.writeFactorTile(forged.tensor,pose,'left',{row,column,rows:1,columns:1},Int16Array.of(19));
 assert.throws(()=>C.assertTensorLearningDelta(source,forged),/GEOMETRIC_COMPUTE_TENSOR_CHANGED/);
}
const trained=await C.trainAsync(source,data(),{steps:1,validationExecution:'sequential'});assert.equal(C.assertTensorLearningDelta(source,trained.model),true);
const forged=C.cloneModel(trained.model);forged.tensor.rows++;
assert.throws(()=>C.assertTensorLearningDelta(source,forged),/TENSOR|MEMORY/);
""")

    def test_partial_last_factor_page_allows_verified_new_bias_writes(self):
        self.run_js(r"""
const base=C.createModel(installation(128),vocab,{hidden:5,seed:42}),
 source=C.enableFactorLearning(C.attachFactorizedTensor(base,{rows:64,columns:34,rank:128})),
 result=await C.trainAsync(source,data(),{steps:2,validationExecution:'sequential'});
assert.equal(source.tensor.memory.byteLength,25088);assert.equal(result.status,'PASS');
assert.equal(C.assertTensorLearningDelta(source,result.model),true);
const reference=await C.trainAsync(base,data(),{steps:2,validationExecution:'sequential'});
assert.deepEqual(C.inspect(result.model).words,C.inspect(reference.model).words);
""")

    def test_budget_and_cancel_preserve_coupled_primary_and_tensor_state(self):
        self.run_js(r"""
const source=C.enableFactorLearning(C.createModel(installation(128),vocab,{hidden:5,seed:42})),before=plain(source);let time=0;
const incomplete=await C.trainAsync(source,data(),{steps:2,budgetMs:1,now:()=>time,validationExecution:'sequential',
 onPhase:event=>{if(event.phase==='OUTPUT')time=2;}});
assert.equal(incomplete.status,'BUDGET');assert.equal(incomplete.updates,0);assert.deepEqual(incomplete.model,source);
const owner=C.createOwnedExecution(source);
try{
 let cancel=false;await assert.rejects(C.runOwnedExecutionAsync(owner,'train',data(),{steps:2,validationExecution:'sequential',
  onProgress:()=>{cancel=true;},shouldCancel:()=>cancel}),/GEOMETRIC_CANCELLED/);
 assert.deepEqual(C.snapshotOwnedExecution(owner),source);
}finally{C.releaseOwnedExecution(owner);}
assert.equal(plain(source),before);
""")

    def test_bounded_main_topology_probe_keeps_exact_quality_and_reports_scope(self):
        output=self.run_js(r"""
const O=await import('./qml/components/engine/RelationCloudOmni.js'),
 base=C.createModel(installation(576),O.OMNI_VOCAB,{hidden:20,context:16,seed:42}),bound=C.enableFactorLearning(base),
 d=O.prepareDataset(O.initSession(),{vocab:base.vocab,context:16,maxExamples:64}),
 options={steps:1,learningRate:.1,sampleRound:3,validationExecution:'sequential',preserveWindow:true};
await C.trainAsync(base,d,options);await C.trainAsync(bound,d,options);
const at=performance.now(),a=await C.trainAsync(base,d,options),plainMs=performance.now()-at,
 next=performance.now(),b=await C.trainAsync(bound,d,options),factorMs=performance.now()-next;
assert.deepEqual(C.inspect(b.model).words,C.inspect(a.model).words);assert.deepEqual(b.history,a.history);
assert.equal(C.assertTensorLearningDelta(bound,b.model),true);
console.log(JSON.stringify({scope:'Node; warm20H/context16; oneSGD and64holdouts before/after; exactwords/metrics; noGPU,rendering,native-save orspeedassertion',
 plainMs,factorMs,hidden:bound.hidden,updates:b.updates,trainExamples:d.train.count,holdouts:d.validation.count,
 coordinateBytes:C.describe(bound).tensor.coordinateBytes,afterCoordinateBytes:C.describe(b.model).tensor.coordinateBytes,
 factorWeightWritesVerified:plain(bound.tensor)!==plain(b.model.tensor)}));
""",timeout=90)
        print(output.strip())
