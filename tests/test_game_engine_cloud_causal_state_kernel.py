"""The decoder consumes operands observed at explicit state boundaries.

This module uses a tiny controlled register adapter to isolate the numerical
contract. It does not claim that its test register maps are geometric memory;
production coordinate/register integration is verified by its owning module.
Shared Node fixtures own TemporaryDirectory/ArtifactBudget and clean on failure.
"""
import unittest

from tests import test_game_engine_cloud_geometric_computer as fixture


BRIDGE = r"""
const L=await import('./qml/components/engine/RelationCloudCausalLanguage.js');
function registerBridge(initial,hook=null){
 const records=new WeakMap(),canonical=Float64Array.from(initial,value=>value/1024),trace=[];
 const bridge={canonical,trace,weightReads:0,
  stored(array){return records.get(array)?.value;},
  *transition(phase,mode,tree){
   trace.push([phase,mode]);hook?.({phase,mode,tree,bridge});yield;
   const seen=new WeakMap();
   function walk(value){
    if(value===null||typeof value!=='object')return value;
    if(seen.has(value))return seen.get(value);
    if(ArrayBuffer.isView(value)){
     let record=records.get(value);
     if(mode==='leave'||!record){record??={value:null};record.value=value.slice();records.set(value,record);}
     const observed=record.value.slice();records.set(observed,record);seen.set(value,observed);return observed;
    }
    const observed=Array.isArray(value)?[]:{};seen.set(value,observed);
    for(const key of Object.keys(value))observed[key]=walk(value[key]);return observed;
   }
   const result=walk(tree);yield;return result;
  },
  *weights(){this.weightReads++;yield;return canonical.slice();}
 };
 return bridge;
}
const small=L.config({width:8,layers:2,heads:2,ffn:8,context:8}),
 initial=L.initialize(small,42),sequence=Uint16Array.of(L.BOS,97,98,99,L.EOS),
 examples=[{group:'language',tokens:sequence,targetStart:2,targetCount:2},
  {group:'arithmetic',tokens:Uint16Array.of(L.BOS,49,43,49,61,50),targetStart:4,targetCount:1}];
"""


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudCausalStateKernelTests(unittest.TestCase):
    def run_js(self, source, timeout=60):
        return fixture.RelationCloudGeometricComputerTests.run_js(self, BRIDGE+source, timeout=timeout)

    def test_identity_state_boundaries_keep_reference_arithmetic_and_balanced_update_exact(self):
        self.run_js(r"""
const w=initial.slice(),ids=sequence.slice(),bridge=registerBridge(w),
 reference=L.forward(small,w,ids),observed=await L.forwardAsync(small,w,ids,{geometryBridge:bridge});
assert.equal(observed.status,'PASS');assert.deepEqual(observed.logits,reference.logits);
for(const phase of ['INPUT','EMBED','ATTENTION','FFN','OUTPUT'])assert.ok(bridge.trace.some(([p])=>p===phase));
assert.ok(bridge.weightReads>=6);
const batchBridge=registerBridge(w),expected=L.trainBatch(small,w,examples,{learningRate:.2}),
 batch=await L.trainBatchAsync(small,w,examples,{learningRate:.2,geometryBridge:batchBridge});
assert.deepEqual(batch,expected);
for(const phase of ['SUPERVISION','LOSS','BACKWARD','ACCUMULATE','UPDATE'])assert.ok(batchBridge.trace.some(([p])=>p===phase));
const trained=await L.trainStepAsync(small,w,sequence,{learningRate:.2,geometryBridge:registerBridge(w)}),
 single=L.trainStep(small,w,sequence,{learningRate:.2});assert.deepEqual(trained,single);
assert.deepEqual(w,initial);assert.deepEqual(ids,sequence);
""")

    def test_observed_attention_input_is_used_instead_of_the_previous_cpu_array(self):
        self.run_js(r"""
let replaced=false,oldMirror;
const bridge=registerBridge(initial,({phase,mode,tree,bridge})=>{
 if(!replaced&&phase==='ATTENTION'&&mode==='enter'){
  oldMirror=tree.x.slice();bridge.stored(tree.x)[0]+=2;replaced=true;
  assert.deepEqual(tree.x,oldMirror,'Changing the register did not mutate the stale CPU operand');
 }
}),reference=L.forward(small,initial,sequence),actual=await L.forwardAsync(small,initial,sequence,{geometryBridge:bridge});
assert.equal(replaced,true);assert.equal(actual.status,'PASS');assert.notDeepEqual(actual.logits,reference.logits);
assert.deepEqual(initial,L.initialize(small,42));
""")

    def test_backward_consumes_cached_registers_after_forward_not_the_stale_cache(self):
        self.run_js(r"""
let changed=false;
const bridge=registerBridge(initial,({phase,mode,tree,bridge})=>{
 if(phase==='BACKWARD'&&mode==='enter'){
  const mirror=tree.cache.final.inverse.slice();bridge.stored(tree.cache.final.inverse).fill(0);changed=true;
  assert.deepEqual(tree.cache.final.inverse,mirror);
 }
}),expected=L.trainStep(small,initial,sequence,{learningRate:.2}),
 actual=await L.trainStepAsync(small,initial,sequence,{learningRate:.2,geometryBridge:bridge});
assert.equal(changed,true);assert.equal(actual.loss,expected.loss,'The forward loss preceded the cache mutation');
assert.notEqual(actual.gradNorm,expected.gradNorm);assert.notDeepEqual(actual.weights,expected.weights);
assert.deepEqual(initial,L.initialize(small,42));
""")

    def test_each_forward_instruction_observes_current_geometric_weights(self):
        self.run_js(r"""
let changed=false;
const bridge=registerBridge(initial,({phase,mode,bridge})=>{
 if(!changed&&phase==='ATTENTION'&&mode==='enter'){bridge.canonical.fill(0);changed=true;}
}),reference=L.forward(small,initial,sequence),actual=await L.forwardAsync(small,initial,sequence,{geometryBridge:bridge});
assert.ok(reference.logits.some(value=>value!==0));assert.equal(changed,true);
assert.ok(actual.logits.every(value=>value===0),'Fresh zero projection/norm weights must be consumed');
assert.deepEqual(initial,L.initialize(small,42));
""")

    def test_final_update_uses_observed_mean_gradient_and_generates_from_observed_state(self):
        self.run_js(r"""
let changed=false;
const bridge=registerBridge(initial,({phase,mode,tree,bridge})=>{
 if(phase==='UPDATE'&&mode==='enter'){bridge.stored(tree.gradients).fill(0);changed=true;}
}),expected=L.trainBatch(small,initial,examples,{learningRate:.2}),
 actual=await L.trainBatchAsync(small,initial,examples,{learningRate:.2,geometryBridge:bridge});
assert.equal(changed,true);assert.notDeepEqual(expected.weights,initial);assert.deepEqual(actual.weights,initial);assert.equal(actual.gradNorm,0);
const generated=await L.generateAsync(small,initial,'a',{maxTokens:3,geometryBridge:registerBridge(initial)}),
 reference=await L.generateAsync(small,initial,'a',{maxTokens:3});assert.deepEqual(generated,reference);
""")

    def test_invalid_bridge_results_are_rejected_before_numeric_consumption(self):
        self.run_js(r"""
const badReturn=modify=>({*transition(phase,mode,tree){
 const copy=structuredClone(tree);if(phase==='EMBED'&&mode==='leave')modify(copy);yield;return copy;
},*weights(fallback){return fallback.slice();}});
for(const mutate of [state=>state.x=new Float64Array(1),state=>state.x=new Float32Array(state.x),state=>state.x[0]=NaN,
 state=>state.extra=true]){
 await assert.rejects(L.forwardAsync(small,initial,sequence,{geometryBridge:badReturn(mutate)}),/CAUSAL_GEOMETRY_STATE_INVALID/);
}
const metadata={*transition(phase,mode,tree){const out=structuredClone(tree);
 if(phase==='BACKWARD'&&mode==='enter')out.cache.blocks[0].part.q.offset++;return out;
},*weights(fallback){return fallback.slice();}};
await assert.rejects(L.trainStepAsync(small,initial,sequence,{geometryBridge:metadata}),/CAUSAL_GEOMETRY_STATE_INVALID/);
await assert.rejects(L.forwardAsync(small,initial,sequence,{geometryBridge:{transition(){return {};},*weights(w){return w;}}}),/BRIDGE_INVALID/);
await assert.rejects(L.forwardAsync(small,initial,sequence,{geometryBridge:{*transition(p,m,v){return v;},*weights(){return new Float64Array(1);}}}),/WEIGHTS_INVALID/);
await assert.rejects(L.forwardAsync(small,initial,sequence,{geometryBridge:{}}),/BRIDGE_INVALID/);
assert.throws(()=>L.trainBatch(small,initial,examples,{geometryBridge:registerBridge(initial)}),/BATCH_OPTIONS_INVALID/);
""")

    def test_public_inputs_and_bridge_methods_are_captured_before_callbacks(self):
        self.run_js(r"""
const source=initial.slice(),tokens=sequence.slice(),bridge=registerBridge(initial),expected=L.trainStep(small,source,tokens,{learningRate:.2});let mutated=false;
const result=await L.trainStepAsync(small,source,tokens,{learningRate:.2,geometryBridge:bridge,shouldCancel:()=>{
 if(!mutated){mutated=true;source.fill(0);tokens.fill(0);bridge.transition=()=>{throw Error('REPLACED');};bridge.weights=()=>{throw Error('REPLACED');};}return false;
}});
assert.equal(mutated,true);assert.deepEqual(result,expected);assert.ok(source.every(value=>value===0));
""")

    def test_cancel_budget_and_bridge_faults_preserve_source_coefficients(self):
        self.run_js(r"""
let cancelled=false;
const source=initial.slice(),bridge=registerBridge(initial,({phase,mode})=>{if(phase==='ATTENTION'&&mode==='leave')cancelled=true;});
await assert.rejects(L.trainBatchAsync(small,source,examples,{geometryBridge:bridge,shouldCancel:()=>cancelled}),/GEOMETRIC_CANCELLED/);
const fault={*transition(){yield;throw Error('STATE_READ_FAULT');},*weights(w){return w;}};
await assert.rejects(L.forwardAsync(small,source,sequence,{geometryBridge:fault}),/STATE_READ_FAULT/);
const realPerformance=globalThis.performance;let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{
 const result=await L.trainBatchAsync(small,source,examples,{geometryBridge:registerBridge(initial),budgetMs:1});
 assert.equal(result.status,'BUDGET');assert.equal(result.weights,null);
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:realPerformance});}
assert.deepEqual(source,initial);
""")
