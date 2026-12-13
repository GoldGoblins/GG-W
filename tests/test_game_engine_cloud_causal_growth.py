"""Function-preserving decoder growth and answer-only supervision.

Installed Node executes the production module inside the shared fixture's
owned ArtifactBudget/TemporaryDirectory. Only small RAM models are created.
"""
import unittest

from tests import test_game_engine_cloud_geometric_computer as fixture


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudCausalGrowthTests(unittest.TestCase):
    def run_js(self, source, timeout=60):
        return fixture.RelationCloudGeometricComputerTests.run_js(self,
            "const L=await import('./qml/components/engine/RelationCloudCausalLanguage.js');\n"+source, timeout=timeout)

    def test_ffn_growth_by_one_remaps_trained_multiblock_weights_and_preserves_logits(self):
        self.run_js(r"""
const c=L.config({width:8,layers:2,heads:2,ffn:9,context:8}),sequence=Uint16Array.of(L.BOS,97,98,99,L.EOS);
let weights=L.initialize(c,42);
for(let n=0;n<12;n++)weights=L.trainStep(c,weights,sequence,{learningRate:.2}).weights;
const source=weights.slice(),oldMap=L.layout(c),grown=L.grow(c,weights,{add:1,seed:77}),nextMap=L.layout(grown.config);
assert.equal(grown.config.ffn,10);assert.equal(grown.afterParameters-grown.beforeParameters,3*c.width*c.layers);
assert.equal(grown.status,'PASS');assert.equal(grown.kind,'ffn');assert.deepEqual(weights,source);
assert.notEqual(grown.weights.buffer,weights.buffer);
for(const tokens of [Uint16Array.of(L.BOS),Uint16Array.of(L.BOS,97),sequence,Uint16Array.of(0,255,63,49,97,33,L.EOS)]){
 assert.deepEqual(L.forward(c,weights,tokens).logits,L.forward(grown.config,grown.weights,tokens).logits);
}
const parts=[[oldMap.embedding,nextMap.embedding],[oldMap.finalNorm,nextMap.finalNorm],
 ...oldMap.blocks.flatMap((block,index)=>Object.keys(block).map(name=>[block[name],nextMap.blocks[index][name]]))];
for(const [oldPart,nextPart] of parts)for(let row=0;row<oldPart.rows;row++)for(let column=0;column<oldPart.columns;column++)
 assert.equal(grown.weights[nextPart.offset+row*nextPart.columns+column],weights[oldPart.offset+row*oldPart.columns+column]);
for(const block of nextMap.blocks){
 for(const name of ['gate','up'])assert.ok(grown.weights.subarray(block[name].offset+c.ffn*c.width,block[name].offset+block[name].length).some(value=>value!==0));
 for(let row=0;row<c.width;row++)assert.equal(grown.weights[block.down.offset+row*grown.config.ffn+c.ffn],0);
}
const defaultGrowth=L.grow(L.config(),L.initialize(),{add:1});
assert.equal(defaultGrowth.beforeParameters,6736);assert.equal(defaultGrowth.afterParameters,6784);
""")

    def test_appended_residual_layers_are_exact_identity_before_learning(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:16,context:8}),sequence=Uint16Array.of(L.BOS,104,101,106,L.EOS);
let weights=L.initialize(c,9);for(let n=0;n<15;n++)weights=L.trainStep(c,weights,sequence,{learningRate:.25}).weights;
const source=weights.slice(),grown=L.grow(c,weights,{kind:'layer',add:2,seed:22}),map=L.layout(grown.config);
assert.equal(grown.config.layers,3);assert.equal(grown.config.ffn,c.ffn);assert.deepEqual(weights,source);
for(const ids of [Uint16Array.of(L.BOS),sequence,Uint16Array.of(33,34,35,36,37,38,39,40)])
 assert.deepEqual(L.forward(c,weights,ids).logits,L.forward(grown.config,grown.weights,ids).logits);
for(const block of map.blocks.slice(c.layers)){
 for(const name of ['o','down'])assert.ok(grown.weights.subarray(block[name].offset,block[name].offset+block[name].length).every(value=>value===0));
 for(const name of ['attentionNorm','ffnNorm'])assert.ok(grown.weights.subarray(block[name].offset,block[name].offset+block[name].length).every(value=>value===1024));
 for(const name of ['q','k','v','gate','up'])assert.ok(grown.weights.subarray(block[name].offset,block[name].offset+block[name].length).some(value=>value!==0));
}
""")

    def test_new_zero_outputs_receive_real_gradients_and_learn_after_growth(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:16,context:8}),source=L.initialize(c,42),ids=Uint16Array.of(L.BOS,104,101,106,L.EOS);
for(const kind of ['ffn','layer']){
 const grown=L.grow(c,source,{kind,add:1,seed:77}),map=L.layout(grown.config),
  observed=L.lossAndGradients(grown.config,Float64Array.from(grown.weights,v=>v/1024),ids),
  indices=kind==='ffn'?Array.from({length:c.width},(_,row)=>map.blocks[0].down.offset+row*grown.config.ffn+c.ffn)
   :[...Array.from({length:map.blocks[1].o.length},(_,i)=>map.blocks[1].o.offset+i),
     ...Array.from({length:map.blocks[1].down.length},(_,i)=>map.blocks[1].down.offset+i)];
 assert.ok(indices.some(index=>Math.abs(observed.gradients[index])>1e-7),'New outputs receive an actual first gradient');
 let weights=grown.weights;for(let n=0;n<16;n++)weights=L.trainStep(grown.config,weights,ids,{learningRate:.25}).weights;
 assert.ok(indices.some(index=>weights[index]!==0),'Actual quantized updates use the added capacity');
 const after=L.lossAndGradients(grown.config,Float64Array.from(weights,v=>v/1024),ids);
 assert.ok(after.loss<observed.loss);assert.deepEqual(source,L.initialize(c,42));
}
""")

    def test_async_growth_matches_sync_and_captures_sources_before_callbacks(self):
        self.run_js(r"""
for(const kind of ['ffn','layer']){
 const c=L.config({width:8,layers:2,heads:2,ffn:8,context:8}),weights=L.initialize(c,42),before=weights.slice(),
  expected=L.grow(c,weights,{kind,add:2,seed:99}),actual=await L.growAsync(c,weights,{kind,add:2,seed:99});
 assert.deepEqual(actual,expected);assert.deepEqual(weights,before);
 let mutated=false;const options={kind,add:2,seed:99,shouldCancel:()=>{
  if(!mutated){mutated=true;weights.fill(0);c.ffn=4096;options.kind='bad';options.add=128;options.seed=1;}return false;
 }};
 const owned=await L.growAsync(c,weights,options);assert.equal(mutated,true);assert.deepEqual(owned,expected);
}
""")

    def test_growth_limits_are_checked_before_large_allocation_or_copy(self):
        self.run_js(r"""
const c=L.config(),weights=L.initialize(c,42),before=weights.slice();
for(const options of [{add:0},{add:129},{kind:'width'},{seed:-1},{secret:true}])assert.throws(()=>L.grow(c,weights,options));
const large={width:256,layers:2,heads:8,ffn:384,context:32};
assert.throws(()=>L.grow(large,new Int16Array(0),{kind:'layer',add:2}),/EXECUTION_PARAMETER_LIMIT/);
const largeCache={width:64,layers:24,heads:8,ffn:320,context:256};
assert.throws(()=>L.grow(largeCache,new Int16Array(0),{add:1}),/EXECUTION_MEMORY_LIMIT/);
assert.throws(()=>L.grow({width:8,layers:24,heads:2,ffn:8,context:8},new Int16Array(0),{kind:'layer'}),/LAYERS_INVALID/);
assert.throws(()=>L.grow({width:8,layers:1,heads:2,ffn:4096,context:8},new Int16Array(0)),/FFN_INVALID/);
if(typeof SharedArrayBuffer==='function')assert.throws(()=>L.grow(c,new Int16Array(new SharedArrayBuffer(weights.byteLength))),/WEIGHTS_INVALID/);
assert.deepEqual(weights,before);
""")

    def test_budget_cancel_and_callback_fault_do_not_publish_partial_growth(self):
        self.run_js(r"""
const c=L.config(),weights=L.initialize(c,42),before=weights.slice();
await assert.rejects(L.growAsync(c,weights,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
await assert.rejects(L.growAsync(c,weights,{shouldCancel:()=>{throw new Error('GROW_CALLBACK_FAULT');}}),/GROW_CALLBACK_FAULT/);
const actualPerformance=globalThis.performance;let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{const result=await L.growAsync(c,weights,{budgetMs:1});assert.equal(result.status,'BUDGET');assert.equal(result.weights,null);}
finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:actualPerformance});}
assert.deepEqual(weights,before);
const bigger=L.config({width:128,layers:4,heads:8,ffn:512,context:32}),large=L.initialize(bigger,42),copy=large.slice();
let cancelled=false;const timer=setTimeout(()=>cancelled=true,0);
try{await assert.rejects(L.growAsync(bigger,large,{add:128,shouldCancel:()=>cancelled}),/GEOMETRIC_CANCELLED/);assert.equal(cancelled,true);assert.deepEqual(large,copy);}
finally{clearTimeout(timer);}
""")

    def test_answer_only_gradients_match_numeric_loss_and_ignore_unscored_suffix(self):
        self.run_js(r"""
const c=L.config({width:8,layers:2,heads:2,ffn:8,context:8}),integerWeights=L.initialize(c,13),
 w=Float64Array.from(integerWeights,value=>value/1024),sequence=Uint16Array.of(L.BOS,11,12,13,14,L.EOS),
 settings={targetStart:2,targetCount:2},actual=L.lossAndGradients(c,w,sequence,settings),map=L.layout(c),
 logits=L.forward(c,integerWeights,sequence.subarray(0,-1)).logits;
let manual=0;for(let t=settings.targetStart;t<settings.targetStart+settings.targetCount;t++){
 const row=logits.subarray(t*258,(t+1)*258),max=Math.max(...row),sum=row.reduce((n,value)=>n+Math.exp(value-max),0);
 manual+=(Math.log(sum)+max-row[sequence[t+1]])/settings.targetCount;
}assert.equal(actual.loss,manual);
const indices=new Set([11*8+2,12*8+3]);
for(const part of [map.embedding,...map.blocks.flatMap(block=>Object.values(block)),map.finalNorm]){
 indices.add(part.offset);indices.add(part.offset+Math.floor(part.length/2));indices.add(part.offset+part.length-1);
}
const epsilon=1e-5;for(const index of indices){
 const plus=w.slice(),minus=w.slice();plus[index]+=epsilon;minus[index]-=epsilon;
 const numeric=(L.lossAndGradients(c,plus,sequence,settings).loss-L.lossAndGradients(c,minus,sequence,settings).loss)/(2*epsilon);
 assert.ok(Math.abs(numeric-actual.gradients[index])<2e-6+Math.abs(numeric)*2e-4,`masked gradient ${index}`);
}
const a=Uint16Array.of(L.BOS,11,12,13,14),b=Uint16Array.of(L.BOS,11,12,254,255),mask={targetStart:1,targetCount:1},
 first=L.lossAndGradients(c,w,a,mask),second=L.lossAndGradients(c,w,b,mask);
assert.equal(first.loss,second.loss);assert.deepEqual(first.gradients,second.gradients);
assert.notEqual(L.lossAndGradients(c,w,a).loss,L.lossAndGradients(c,w,b).loss);
""")

    def test_answer_only_supervision_captures_validates_and_learns_prefix_relationships(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:16,context:8}),weights=L.initialize(c,42),sequence=Uint16Array.of(L.BOS,97,63,49,L.EOS),
 options={learningRate:.25,targetStart:2,targetCount:1},expected=L.trainStep(c,weights,sequence,options),
 actual=await L.trainStepAsync(c,weights,sequence,{...options,shouldCancel:()=>{options.targetStart=0;options.targetCount=4;return false;}});
assert.deepEqual(actual,expected);
for(const range of [{targetStart:-1},{targetStart:4},{targetCount:0},{targetStart:3,targetCount:2}]){
 assert.throws(()=>L.trainStep(c,weights,sequence,range),/TARGET_RANGE/);
 await assert.rejects(L.trainStepAsync(c,weights,sequence,range),/TARGET_RANGE/);
 assert.throws(()=>L.lossAndGradients(c,Float64Array.from(weights,v=>v/1024),sequence,range),/TARGET_RANGE/);
}
const rows=[Uint16Array.of(L.BOS,97,63,49,L.EOS),Uint16Array.of(L.BOS,98,63,48,L.EOS)],start=weights.slice();let trained=weights;
for(let n=0;n<180;n++)for(const row of rows)trained=L.trainStep(c,trained,row,{learningRate:.25,targetStart:2,targetCount:1}).weights;
for(const [i,prefix] of ['a?','b?'].entries()){
 const result=await L.generateAsync(c,trained,prefix,{maxTokens:1});assert.equal(result.text,i?'0':'1');
 const oldLoss=L.lossAndGradients(c,Float64Array.from(start,v=>v/1024),rows[i],{targetStart:2,targetCount:1}).loss,
  loss=L.lossAndGradients(c,Float64Array.from(trained,v=>v/1024),rows[i],{targetStart:2,targetCount:1}).loss;
 assert.ok(loss<oldLoss*.1,`prefix ${prefix}: ${oldLoss} -> ${loss}`);
}
assert.deepEqual(weights,start);
""")

    def test_batch_is_one_macro_mean_gradient_update_from_the_same_initial_weights(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:16,context:8}),weights=L.initialize(c,42),source=weights.slice(),
 examples=[{tokens:Uint16Array.of(L.BOS,97,63,49,L.EOS),targetStart:2,targetCount:1,group:'language'},
  {tokens:Uint16Array.of(L.BOS,98,63,48,49,L.EOS),targetStart:2,targetCount:2,group:'arithmetic'}],
 dequantized=Float64Array.from(weights,v=>v/1024),g=examples.map(example=>L.lossAndGradients(c,dequantized,example.tokens,
  {targetStart:example.targetStart,targetCount:example.targetCount})),
 mean=Float64Array.from(g[0].gradients,(value,i)=>value*.5+g[1].gradients[i]*.5);
let squared=0;for(const value of mean)squared+=value*value;
const norm=Math.sqrt(squared),rate=.2,clip=.4,fraction=Math.min(1,clip/norm),
 expected=Int16Array.from(dequantized,(value,i)=>Math.max(-32768,Math.min(32767,Math.round((value-rate*fraction*mean[i])*1024)))),
 result=await L.trainBatchAsync(c,weights,examples,{learningRate:rate,clipNorm:clip}),
 sync=L.trainBatch(c,weights,examples,{learningRate:rate,clipNorm:clip});
assert.deepEqual(result,sync);assert.deepEqual(result.weights,expected);assert.equal(result.gradNorm,norm);
assert.equal(result.loss,g[0].loss*.5+g[1].loss*.5);assert.equal(result.examples,2);
assert.deepEqual(result.groups,['language','arithmetic']);assert.deepEqual(weights,source);
const duplicated=L.trainBatch(c,weights,[examples[0],examples[0],examples[1]],{learningRate:rate,clipNorm:clip});
assert.deepEqual(duplicated.weights,result.weights);assert.equal(duplicated.loss,result.loss);assert.equal(duplicated.gradNorm,result.gradNorm);
const sequential=L.trainStep(c,L.trainStep(c,weights,examples[0].tokens,{learningRate:rate,targetStart:2,targetCount:1}).weights,
 examples[1].tokens,{learningRate:rate,targetStart:2,targetCount:2});
assert.notDeepEqual(sequential.weights,result.weights,'The batch is not sequential optimizer updates');
""")

    def test_batch_captures_every_domain_and_input_before_callbacks(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:16,context:8}),weights=L.initialize(c,42),before=weights.slice(),
 groups=['language','arithmetic','logic','geometry','science','state'],examples=groups.map((group,i)=>({
  group,tokens:Uint16Array.of(L.BOS,97+i,63,48+i,L.EOS),targetStart:2,targetCount:1})),
 expected=L.trainBatch(c,weights,examples,{learningRate:.25});let called=false;
const options={learningRate:.25,shouldCancel:()=>{
 if(!called){called=true;weights.fill(0);c.ffn=4096;options.learningRate=1;
  for(const example of examples){example.tokens.fill(257);example.group='bad';example.targetStart=0;example.targetCount=999;}examples.length=0;}
 return false;
}};
const actual=await L.trainBatchAsync(c,weights,examples,options);
assert.equal(called,true);assert.deepEqual(actual,expected);assert.deepEqual(actual.groups,groups);assert.equal(actual.examples,6);
assert.notDeepEqual(weights,before);
""")

    def test_batch_budget_cancellation_and_strict_inputs_preserve_source(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:16,context:8}),weights=L.initialize(c,42),before=weights.slice(),
 example={tokens:Uint16Array.of(L.BOS,97,63,49,L.EOS),targetStart:2,targetCount:1,group:'language'};
for(const examples of [[],new Array(33).fill(example),[{...example,group:'unknown'}],[{...example,extra:true}],
 [{...example,targetCount:0}],[{...example,targetStart:99}],[{tokens:example.tokens,group:'language'}]]){
 assert.throws(()=>L.trainBatch(c,weights,examples));await assert.rejects(L.trainBatchAsync(c,weights,examples));
}
assert.throws(()=>L.trainBatch(c,weights,[example],{targetStart:2}),/BATCH_OPTIONS/);
await assert.rejects(L.trainBatchAsync(c,weights,[example],{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
await assert.rejects(L.trainBatchAsync(c,weights,[example],{shouldCancel:()=>{throw new Error('BATCH_CALLBACK_FAULT');}}),/BATCH_CALLBACK_FAULT/);
const actualPerformance=globalThis.performance;let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{const result=await L.trainBatchAsync(c,weights,[example],{budgetMs:1});
 assert.equal(result.status,'BUDGET');assert.equal(result.weights,null);assert.equal(result.examples,1);
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:actualPerformance});}
assert.deepEqual(weights,before);
const larger=L.config({width:32,layers:2,heads:4,ffn:64,context:32}),large=L.initialize(larger,42),copy=large.slice(),
 rows=Array.from({length:6},(_,i)=>({group:['language','arithmetic','logic','geometry','science','state'][i],
  tokens:Uint16Array.from({length:33},(_,n)=>n?97+(n%3):L.BOS),targetStart:15,targetCount:16}));
let cancelled=false;const timer=setTimeout(()=>cancelled=true,0);
try{await assert.rejects(L.trainBatchAsync(larger,large,rows,{shouldCancel:()=>cancelled}),/GEOMETRIC_CANCELLED/);
 assert.equal(cancelled,true);assert.deepEqual(large,copy);
}finally{clearTimeout(timer);}
""")


if __name__=='__main__':
    unittest.main()
