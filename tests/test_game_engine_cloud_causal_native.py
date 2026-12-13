"""Opt-in native causal feasibility probes using installed MSVC and Node.

Compilation fixtures and their frozen checkpoints/binaries live in owned
ArtifactBudget scratch. The compass pilot instead pipes one stable saved
checkpoint read directly into a private Node process and never stages it.
No test writes the user's checkpoint or installs a native backend. The probe
checks complete canonical-model and metric parity before reporting timings.
The read-only learning diagnostic reuses the installed verified runtime and
checks current learning gates; it makes no adoption or throughput claim.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from backend.platform_build import build_environment, build_tool
from backend.test_artifact_budget import ArtifactBudget
from tests import test_game_engine_cloud_geometric_computer as fixture


@unittest.skipUnless(os.name == 'nt' and fixture.NODE, 'Installed Windows MSVC and Node required')
class RelationCloudCausalNativeTests(unittest.TestCase):
    """One owned build; each case uses a fresh Node environment and RAM model."""

    def test_component_training_matches_core_and_cannot_change_adjacent_factors(self):
        self.run_js(r"""
const config={width:8,layers:2,heads:2,ffn:13,context:8,factorRank:3},source=await nativeSource(config),
 initial=structuredClone(source),session=createNativeSession(NATIVE_BINARY,source,{directMath:true}),
 examples=[{group:'language',input:'ab',target:'ba'},{group:'logic',input:'a',target:'1'}];
let changed=0;
try{
 for(const index of [0,3,5,6,8,11,13,41]){
  const gradientMask='factor-'+index,opts={gradientMask,learningRate:.25,gradientStrategy:'domain-minnorm'},
   expected=await C.trainCausalKnowledgeAsync(source,examples,opts),actual=await session.run('causal-train',{examples},opts);
  sameNativeResult(actual,expected);
  const observed=C.causalFactorChanges(source,actual.model,gradientMask);
  assert.equal(observed.coefficients,actual.native.changedCoefficients);
  assert.equal(await C.assertCausalWorkDeltaAsync(source,actual.model,{factorMask:gradientMask}),true);
  if(observed.entries){
   changed++;await assert.rejects(C.assertCausalWorkDeltaAsync(source,actual.model,{factorMask:'factor-'+(index^1)}),/WORK_CHANGED/);
  }
  session.discard();
 }
 assert.ok(changed>0);assert.deepEqual(source,initial);
}finally{session.close();}
""")

    def test_native_shared_network_preserves_adapter_and_matches_causal_core_after_primary_training(self):
        self.run_js(r"""
const configured=(await C.enableCausalLanguageAsync(C.attachFactorizedTensor(C.createModel(installation(128),vocab,{hidden:5,seed:42}),
 {rows:4194304,columns:4194304,rank:2}),{width:8,layers:2,heads:2,ffn:8,context:8,factorRank:4})).model,
 joined=(await C.enableSharedFeaturesAsync(configured)).model,
 source=(await C.trainAsync(joined,data(),{steps:16,learningRate:.1,validationExecution:'sequential'})).model,
 original=C.cloneModel(source),examples=[{group:'language',input:'ab',target:'a'},{group:'arithmetic',input:'b',target:'ba'}],
 validationExamples=[{group:'language',input:'a',target:'b'},{group:'arithmetic',input:'b',target:'a'}];
assert.ok(C.describe(source).sharedNetwork.connected,'the real primary path must activate shared coordinates first');
for(const directMath of [false,true]){
 const session=createNativeSession(NATIVE_BINARY,source,{directMath});
 try{for(const gradientMask of ['all','norm'])for(const trialSteps of [1,2]){
  const options={gradientMask,trialSteps,learningRate:.1,gradientStrategy:'domain-minnorm',budgetMs:15000},
   expected=await C.trainCausalKnowledgeAsync(source,examples,{...options,validationExamples}),
   result=await session.run('causal-train',{examples,validationExamples},options);
  sameNativeResult(result,expected);await C.assertCausalWorkDeltaAsync(source,result.model,{trialSteps});
  assert.deepEqual(result.model.sharedFeatures,source.sharedFeatures);assert.deepEqual(session.snapshot(),original);session.discard();
 }
 const growth={kind:'ffn',add:1,seed:7},grown=await C.growCausalLanguageAsync(source,growth),
  options={gradientMask:'norm',learningRate:.1,gradientStrategy:'domain-minnorm',budgetMs:15000},
  actual=await session.run('causal-grow-train',{examples,validationExamples},{...options,growth});
 // The ordinary norm path preserves the same shared adapter through growth.
 const normExpected=await C.trainCausalKnowledgeAsync(grown.model,examples,{...options,validationExamples});
 sameNativeResult(actual,normExpected);assert.deepEqual(actual.model.sharedFeatures,source.sharedFeatures);
 }finally{session.close();}
}
assert.deepEqual(source,original);native.close();
""",timeout=50)

    @classmethod
    def setUpClass(cls):
        cls.scratch=ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        cls.scratch.__enter__()
        try:
            source=cls.scratch.path/'causal.c'
            raw=(fixture.PROJECT/'native/cloud-causal/causal.c').read_text(encoding='utf-8')
            raw=arena_allocation_fixture(raw)
            anchor='API NV napi_register_module_v1(NE e, NV exports) {'
            if raw.count(anchor)!=1:
                raise RuntimeError('Native codec reference fixture anchor changed')
            raw=raw.replace(anchor,CODEC_REFERENCE_PROBE+'\n'+anchor)
            raw=raw.replace('  NV fn;\n',
                '  NV fn;\n  if(nc(e,"codecProbe",10,nativeCodecProbe,0,&fn)||ns(e,exports,"codecProbe",fn)||nc(e,"spanProbe",9,nativeSpanProbe,0,&fn)||ns(e,exports,"spanProbe",fn)||nc(e,"boundProbe",10,nativeBoundProbe,0,&fn)||ns(e,exports,"boundProbe",fn)||nc(e,"topologyProbe",13,nativeTopologyProbe,0,&fn)||ns(e,exports,"topologyProbe",fn)||nc(e,"mathProbe",9,nativeMathProbe,0,&fn)||ns(e,exports,"mathProbe",fn)||nc(e,"finiteProbe",11,nativeFiniteProbe,0,&fn)||ns(e,exports,"finiteProbe",fn))return 0;\n'
                '  if(nc(e,"arenaFault",10,nativeArenaFault,0,&fn)||ns(e,exports,"arenaFault",fn)||nc(e,"sequenceProbe",13,nativeSequenceProbe,0,&fn)||ns(e,exports,"sequenceProbe",fn)||nNumber(e,GG_NATIVE_REUSE_REGISTERS,&fn)||ns(e,exports,"testRegisterReuse",fn))return 0;\n')
            source.write_text(raw,encoding='utf-8')
            cls.binary=cls.scratch.path/'causal.node'
            env=build_environment();env.update(TEMP=str(cls.scratch.path),TMP=str(cls.scratch.path))
            args=[build_tool('cl.exe',env),'/nologo','/O2','/MD','/TC','/fp:strict',
                  '/DGG_NATIVE_SIMD_CODEC='+str(int(getattr(cls,'simd_codec',True))),
                  '/DGG_NATIVE_REUSE_REGISTERS='+str(int(getattr(cls,'reuse_registers',False))),
                  '/LD',str(source),
                  '/Fo'+str(cls.scratch.path/'causal.obj'),'/Fe'+str(cls.binary),'/link',
                  '/IMPLIB:'+str(cls.scratch.path/'causal.lib'),'/PDB:'+str(cls.scratch.path/'causal.pdb')]
            compiled=subprocess.run(args,cwd=cls.scratch.path,env=env,capture_output=True,text=True,
                                    timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
            if compiled.returncode:
                raise RuntimeError((compiled.stdout+compiled.stderr)[-3000:])
            cls.scratch.check_budget()
        except BaseException:
            cls.scratch.__exit__(None,None,None)
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            cls.scratch.check_budget()
        finally:
            cls.scratch.__exit__(None,None,None)

    def run_js(self,source,timeout=25):
        program=fixture.HARNESS+NATIVE_GUARD_HARNESS.replace('__NATIVE_BINARY__',json.dumps(str(self.binary)))+source
        result=subprocess.run([fixture.NODE,'--input-type=module'],input=program,cwd=fixture.PROJECT,
            capture_output=True,text=True,encoding='utf-8',timeout=timeout)
        self.scratch.check_budget()
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    def test_generic_dense_factorized_replay_and_short_ffn_match_complete_core(self):
        self.run_js(r"""
const groups=['language','arithmetic','logic','geometry','science','state','replay'];
for(const shape of [{width:8,layers:1,heads:2,ffn:8,context:8},
 {width:16,layers:2,heads:2,ffn:8,factorRank:16,context:8}]){
 const source=await nativeSource(shape),original=structuredClone(source),session=createNativeSession(NATIVE_BINARY,source),
  examples=[...groups.map((group,i)=>({group,input:'ab',target:i%2?'a':'ba'})),
   ...groups.map(group=>({group,input:'b',target:'a'})),{group:'arithmetic',input:'b',target:'bbb'}],
  validationExamples=groups.map(group=>({group,input:'a',target:'bb'}));
 try{for(const gradientMask of ['all','norm'])for(const gradientStrategy of ['mean','domain-minnorm']){
   const opts={gradientMask,gradientStrategy,learningRate:.23,clipNorm:.7,budgetMs:15000},
    expected=await C.trainCausalKnowledgeAsync(source,examples,{...opts,validationExamples}),
    actual=await session.run('causal-train',{examples,validationExamples},opts);
   try{sameNativeResult(actual,expected);}catch(error){throw new Error(JSON.stringify({shape,gradientMask,gradientStrategy})+' '+error.stack);}
   assert.deepEqual(source,original);session.discard();
   const direct=createNativeSession(NATIVE_BINARY,source,{directMath:true});
   try{const accelerated=await direct.run('causal-train',{examples,validationExamples},opts);
    sameNativeResult(accelerated,expected);assert.equal(accelerated.native.mathPolicy,'installed-v8-direct');
   }finally{direct.close();}
  }
 }finally{session.close();}
}
""")

    def test_raw_abi_rejects_malformed_alias_shared_and_out_of_bound_inputs(self):
        self.run_js(r"""
assert.equal(native.rowTimeline,undefined,'PROFILE=0 must not expose the private row timeline');
const source=await nativeSource(),good=rawNative(source);runNative(good);
const malformed=[a=>a.pop(),a=>a[0]=new Float64Array(a[0].length),a=>a[2][0]=65,
 a=>a[2][10]=8,a=>a[2][11]=2,a=>a[2][12+1]=34,a=>a[2][12+2]=-1,
 a=>a[2][12+3]=100,a=>a[1][1]=258,a=>a[2][a[2].length-1]=1,a=>a[2][a[2].length-1]=0,
 a=>a[3][0]=NaN,a=>a[7][0]=2,a=>a[8][0]=NaN,a=>a[8][1]=0,
 a=>a[4]=new Float64Array(4),a=>a[9]=a[0],
 a=>a[0]=new Uint32Array(new SharedArrayBuffer(a[0].byteLength)),
 a=>a[10]=new Uint32Array(771)];
for(const change of malformed){const a=rawNative(source);change(a);const before=snapshotOutputs(a);
 assert.throws(()=>native.batchV2(...a));assertOutputsUnpublished(a,before);
 assert.equal(runNative(rawNative(source)),0);
}
native.close();
""")

    def test_strict_simd_projection_and_backward_bits_match_scalar_across_tiles_and_extremes(self):
        self.run_js(r"""
const outputs=[3,15,16,17,31,32,33,161,258],inputs=[3,16,17,31,64,161],
 edges=[0,-0,Number.MIN_VALUE,-Number.MIN_VALUE,2**-1022,-(2**-1022),2**-500,-(2**-500),2**480,-(2**480),1,-1,.1,-.1];
let cases=0;
for(let oi=0;oi<outputs.length;oi++)for(const requestedRank of [0,7,16,31,64])for(const rows of [1,3,32])for(const inputOnly of [0,1]){
 const ni=inputs[(oi+requestedRank)%inputs.length],no=outputs[oi],rank=requestedRank?Math.min(requestedRank,ni,no):0,
  N=rank?(ni+no)*rank:ni*no,x=new Float64Array(rows*ni),dy=new Float64Array(rows*no),w=new Float64Array(N);
 for(let i=0;i<x.length;i++)x[i]=edges[(i+oi)%edges.length];
 for(let i=0;i<dy.length;i++)dy[i]=edges[(i*3+requestedRank)%edges.length];
 for(let i=0;i<w.length;i++)w[i]=((i*17+13)%29-14)/1024;
 const original=[x.slice(),dy.slice(),w.slice()],result=native.mathProbe(x,dy,w,Int32Array.of(ni,no,rank,rows,inputOnly)),half=result.length/2,
  a=new Uint8Array(result.buffer,result.byteOffset,half*8),b=new Uint8Array(result.buffer,result.byteOffset+half*8,half*8);
 assert.deepEqual(a,b,JSON.stringify({ni,no,rank,rows,inputOnly}));
 assert.deepEqual([x,dy,w],original);cases++;
}
assert.equal(cases,270);
""",timeout=40)

    def test_exact_finite_predicates_match_crt_for_exponents_vector_lanes_tails_and_payloads(self):
        self.run_js(r"""
function finiteProof(words){const original=words.slice(),result=native.finiteProbe(words),n=words.length/2;
 assert.equal(result.length,2+2*n);let all=1;
 for(let i=0;i<n;i++){const expected=Number((words[2*i+1]&0x7ff00000)!==0x7ff00000);
  assert.equal(result[2+i],expected);assert.equal(result[2+n+i],expected);all&=expected;}
 assert.equal(result[0],all);assert.equal(result[1],all);assert.deepEqual(words,original);
}
const exhaustive=new Uint32Array(2048*2*3*2);let at=0;
for(let exponent=0;exponent<2048;exponent++)for(const sign of [0,0x80000000])for(const mantissa of [[0,0],[1,0],[0xffffffff,0xfffff]]){
 exhaustive[at++]=mantissa[0];exhaustive[at++]=(sign|(exponent<<20)|mantissa[1])>>>0;
}
finiteProof(exhaustive);
for(let n=0;n<=17;n++){
 const words=new Uint32Array(2*n);for(let i=0;i<n;i++)words[2*i+1]=i%2?0xbff00000:0x3ff00000;
 finiteProof(words);
 for(let lane=0;lane<n;lane++)for(const [low,high]of [[0,0x7ff00000],[0,0xfff00000],[1,0x7ff00000],[1,0xfff00000],[0x12345678,0x7ffabcde]]){
  const invalid=words.slice();invalid[2*lane]=low;invalid[2*lane+1]=high;finiteProof(invalid);
  assert.throws(()=>native.spanProbe(invalid,1023),/Nonfinite register span/);
 }
}
for(const n of [31,32,33,35872]){
 const owner=new Uint32Array(2*n+2),words=owner.subarray(1,1+2*n);for(let i=0;i<n;i++)words[2*i+1]=0x3ff00000;
 finiteProof(words);
 for(const lane of [0,1,2,3,n-1]){const invalid=words.slice();invalid[2*lane]=1;invalid[2*lane+1]=0xfff00000;finiteProof(invalid);}
}
""",timeout=35)

    def test_physical_core_budget_counts_affinity_siblings_and_has_bounded_logical_fallback(self):
        self.run_js(r"""
for(const cores of [1,2,3,8,12]){
 const records=Array.from({length:cores},(_,i)=>(3<<(i*2))>>>0),all=(2**(cores*2)-1)>>>0,
  physical=native.topologyProbe(Uint32Array.of(all,...records));
 assert.deepEqual(Array.from(physical),[cores,cores*2,Math.min(9,Math.max(1,cores-2))]);
 const oneSibling=records.reduce((mask,_,i)=>mask|(1<<(i*2)),0)>>>0,
  subset=native.topologyProbe(Uint32Array.of(oneSibling,...records));
 assert.deepEqual(Array.from(subset),[cores,cores,Math.min(9,Math.max(1,cores-2))]);
}
for(const masks of [[0xffff],[15,3,3],[15,3],[15,0,15]]){
 const result=native.topologyProbe(Uint32Array.from(masks));assert.equal(result[0],0);
 assert.equal(result[2],Math.min(6,Math.max(1,result[1]-2)));
}
const actual=native.topologyProbe();
if(actual[3]===1)assert.ok(actual[0]>0,'Single-group Windows topology query must successfully cover current affinity');
else assert.equal(actual[0],0,'Unknown/multiple processor groups retain the logical fallback');
assert.ok(actual[0]<=actual[1]);assert.equal(actual[2],Math.min(actual[0]?9:6,Math.max(1,(actual[0]||actual[1])-2)));
const source=await nativeSource(),session=createNativeSession(NATIVE_BINARY,source,{directMath:true});
try{await session.run('causal-train',{examples:[{group:'language',input:'ab',target:'a'},{group:'replay',input:'a',target:'b'}]});
 assert.equal(native.workerCount(),actual[2]);
}finally{session.close();native.close();}
""")

    def test_projected_rows_use_real_bounded_workers_and_original_domain_reduction_order(self):
        self.run_js(r"""
const config={width:8,layers:2,heads:2,ffn:13,context:8,factorRank:3},source=await nativeSource(config),original=structuredClone(source),
 groups=['language','arithmetic','logic','geometry','science','state'],
 examples=Array.from({length:24},(_,i)=>({group:groups[i%6],input:i%3===0?'ab':'b',target:i%2?'a':'ba'})),
 validationExamples=groups.map(group=>({group,input:'a',target:'bb'})),
 opts={gradientMask:'norm',gradientStrategy:'domain-minnorm',learningRate:.23,clipNorm:.7},
 expected=await C.trainCausalKnowledgeAsync(source,examples,{...opts,validationExamples}),
 session=createNativeSession(NATIVE_BINARY,source,{directMath:true});
try{
 const actual=await session.run('causal-train',{examples,validationExamples},opts),stats=native.executionStats(),pool=native.workerCount();
 sameNativeResult(actual,expected);assert.equal(stats.length,10);assert.equal(actual.native.parallelDomainGroups,0);
 assert.equal(stats[8],pool,'Small rows fit every CPU-admitted physical slot');
 assert.equal(stats[9],Math.min(pool,examples.length+validationExamples.length));assert.ok(stats[8]>=1&&stats[8]<=9);
 assert.equal(actual.native.trainWorkers,stats[8]);assert.equal(actual.native.scoreWorkers,stats[9]);
 if(pool>6)assert.ok(stats[8]>6,'More than six real TRAIN row threads execute when affinity and encoded capacity permit');
 assert.ok(actual.native.coordinateUsedPeakBytes<=4*1024*1024);assert.deepEqual(source,original);
 session.discard();sameNativeResult(await session.run('causal-train',{examples,validationExamples},opts),expected);
}finally{session.close();native.close();}
assert.equal(native.workerCount(),0);assert.equal(native.retainedBytes(),0);
""",timeout=40)

    def test_exact_row_bounds_and_worker_arenas_cover_context_layers_and_projection_tails(self):
        self.run_js(r"""
for(const config of [{width:16,layers:4,heads:2,ffn:17,context:32},
 {width:16,layers:5,heads:2,ffn:17,context:32},
 {width:32,layers:3,heads:4,ffn:33,context:32,factorRank:7},
 {width:64,layers:1,heads:8,ffn:65,context:32,factorRank:31}]){
 const source=await nativeSource(config),original=structuredClone(source),N=L.layout(config).parameterCount;
 for(const [T,A]of [[2,1],[32,1],[32,32]])for(const gradientMask of ['all','norm']){
  const mask=L.batchParameterMask(config,{gradientMask})??new Uint8Array(N).fill(1),K=mask.reduce((n,v)=>n+v,0),
   example={group:'language',input:'a'.repeat(T-A),target:'a'.repeat(A)},options={gradientMask,gradientStrategy:'domain-minnorm',learningRate:.23,clipNorm:.7,budgetMs:15000},
   expected=await C.trainCausalKnowledgeAsync(source,[example],options),a=rawNative(source),head=config.width/config.heads,rc=T*head/2;
  a[1]=Uint16Array.from([L.BOS,...Array(T).fill(97)]);a[2]=Int32Array.from([config.width,config.layers,config.heads,config.ffn,config.factorRank??0,1,0,N,source.language.offset,T,1,1,0,T+1,T-A,A,0,1048576]);
  a[3]=new Float64Array(rc*4);a[5]=new Float64Array(N+25);a[7]=mask;a[8]=Float64Array.of(.23,.7);
  for(let t=0;t<T;t++)for(let i=0;i<head;i+=2){const angle=t*10000**(-i/head),at=t*head/2+i/2;
   a[3][at]=Math.cos(angle);a[3][rc+at]=Math.sin(angle);a[3][2*rc+at]=Math.cos(-angle);a[3][3*rc+at]=Math.sin(-angle);}
  const bound=native.boundProbe(Int32Array.of(T,config.width,config.ffn,config.heads,config.layers,N,K,A,0));
  native.batchV2Direct(...a);assert.equal(a[5][N],expected.beforeLoss);assert.equal(a[5][N+2],expected.afterLoss);assert.equal(a[5][N+6],expected.gradNorm);
  const balance=native.testRegisterReuse?2*Math.max(1,K):2*(4+(gradientMask==='all'?K:2*K));
  assert.equal(a[5][N+11],Math.max(bound[0],balance),'Every actual stored span fits the exact geometric bound');
  assert.equal(a[5][N+12],bound[1]*8,'Operand bound equals actual single-row allocations');
  // Two identical rows force the worker arena path; each buffer must start
  // freshly zeroed on every reused row and every separately joined job.
  const session=createNativeSession(NATIVE_BINARY,source,{directMath:true});
  try{const actual=await session.run('causal-train',{examples:[example,example]},options),reference=await C.trainCausalKnowledgeAsync(source,[example,example],options);
   sameNativeResult(actual,reference);session.discard();
   const again=await session.run('causal-train',{examples:[example,example]},options);sameNativeResult(again,reference);
  }finally{session.close();}
  assert.deepEqual(source,original);
 }
}
native.close();assert.equal(native.retainedBytes(),0);
""",timeout=90)

    def test_five_layer_shape_and_layer_growth_match_core_without_expanding_other_limits(self):
        self.run_js(r"""
const config={width:16,layers:5,heads:2,ffn:166,context:32,factorRank:16},
 source=await nativeSource(config),original=structuredClone(source),
 examples=[{group:'language',input:'ab',target:'a'},{group:'replay',input:'b',target:'ba'}],
 validationExamples=[{group:'language',input:'b',target:'a'},{group:'replay',input:'a',target:'bb'}];
assert.equal(L.layout(config).parameterCount,58224);
for(const directMath of [false,true])for(const gradientMask of ['all','norm'])for(const trialSteps of [1,2,4]){
 const session=createNativeSession(NATIVE_BINARY,source,{directMath}),
  options={gradientMask,trialSteps,gradientStrategy:'domain-minnorm',learningRate:.23,budgetMs:15000},
  expected=await C.trainCausalKnowledgeAsync(source,examples,{...options,validationExamples});
 try{const actual=await session.run('causal-train',{examples,validationExamples},options);
  sameNativeResult(actual,expected);assert.equal(actual.model.language.layers,5);
  assert.ok(actual.native.coordinateUsedPeakBytes<=4*1024*1024);
  assert.equal(actual.native.trainedRows,examples.length*trialSteps);assert.deepEqual(session.snapshot(),original);
 }finally{session.close();}
}
const previousConfig={...config,layers:4},previous=await nativeSource(previousConfig),old=structuredClone(previous),
 growth={kind:'layer',add:1,seed:7},grown=await C.growCausalLanguageAsync(previous,growth),
 growthBase={ffn:config.ffn,layers:4};
assert.equal(L.layout(previousConfig).parameterCount,47408);
for(const directMath of [false,true])for(const trialSteps of [1,2,4]){
 const options={gradientMask:'norm-growth',trialSteps,gradientStrategy:'domain-minnorm',learningRate:.23,budgetMs:15000},
  expected=await C.trainCausalKnowledgeAsync(grown.model,examples,{...options,growthBase,validationExamples}),
  session=createNativeSession(NATIVE_BINARY,previous,{directMath});
 try{const actual=await session.run('causal-grow-train',{examples,validationExamples},{...options,growth});
  sameNativeResult(actual,expected);assert.equal(actual.model.language.layers,5);assert.deepEqual(session.snapshot(),old);
 }finally{session.close();}
}
const malformed=rawNative(source);malformed[2][1]=6;const before=snapshotOutputs(malformed);
assert.throws(()=>native.batchV2(...malformed));assertOutputsUnpublished(malformed,before);
assert.equal(runNative(rawNative(source)),0,'Rejecting layer6 must leave the layer5 pool recoverable');
const sixth=await C.growCausalLanguageAsync(source,{kind:'layer',add:1,seed:7});
assert.throws(()=>createNativeSession(NATIVE_BINARY,sixth.model),/NATIVE_CAUSAL_SHAPE_UNSUPPORTED/);
const session=createNativeSession(NATIVE_BINARY,source);
try{await assert.rejects(session.run('causal-grow-train',{examples},{growth:{kind:'layer',add:1,seed:7}}),/NATIVE_CAUSAL_SHAPE_UNSUPPORTED/);
 sameNativeResult(await session.run('causal-train',{examples,validationExamples}),
  await C.trainCausalKnowledgeAsync(source,examples,{validationExamples}));
}finally{session.close();}
assert.deepEqual(source,original);assert.deepEqual(previous,old);native.close();assert.equal(native.retainedBytes(),0);
""",timeout=120)

    def test_projected_odd_shapes_growth_and_bounded_validation_row_receipts_match_core(self):
        self.run_js(r"""
const config={width:8,layers:2,heads:2,ffn:13,context:8,factorRank:7},
 source=await nativeSource(config),original=structuredClone(source),
 examples=[{group:'language',input:'ab',target:'ba'},{group:'replay',input:'b',target:'a'}],
 validationExamples=[{group:'replay',input:'a',target:'bb'},{group:'language',input:'b',target:'a'}];
assert.equal(native.validationRowsAvailable,1);
for(const growth of [undefined,{kind:'ffn',add:1,featureRow:0,seed:7},{kind:'layer',add:1,seed:7}]){
 const session=createNativeSession(NATIVE_BINARY,source,{directMath:true}),
  opts={gradientMask:growth?'norm-growth':'norm',gradientStrategy:'domain-minnorm',learningRate:.23,clipNorm:.7},
  base=growth?(await C.growCausalLanguageAsync(source,growth)).model:source,
  expected=await C.trainCausalKnowledgeAsync(base,examples,{...opts,validationExamples,
   ...(growth?{growthBase:{ffn:config.ffn,layers:config.layers}}:{})});
 try{const actual=await session.run(growth?'causal-grow-train':'causal-train',{examples,validationExamples},{...opts,...(growth?{growth}:{})});
  sameNativeResult(actual,expected);const N=L.layout(Object.fromEntries(['width','layers','heads','ffn','context','factorRank'].map(k=>[k,base.language[k]]))).parameterCount,
   mask=L.batchParameterMask(Object.fromEntries(['width','layers','heads','ffn','context','factorRank'].map(k=>[k,base.language[k]])),
    {...(growth?{growthBase:{ffn:config.ffn,layers:config.layers}}:{}),gradientMask:opts.gradientMask}),
   count=mask.reduce((n,v)=>n+v,0),stats=native.executionStats();
  assert.equal(stats[6],count);assert.ok(count<N);assert.ok(stats[7]>0);
  assert.deepEqual(source,original);
 }finally{session.close();}
}
// Every validation row is identical in this raw fixture. Its independent
// aggregate is therefore also the exact expected per-row receipt.
for(const direct of [false,true])for(const maskKind of ['norm','zero','alternating']){
 const a=rawNative(source),N=a[2][7],G=a[2][10],base=N+16+G*9;
 if(maskKind==='norm')a[7]=L.batchParameterMask(config,{gradientMask:'norm'});
 if(maskKind==='zero')a[7].fill(0);
 if(maskKind==='alternating')for(let i=0;i<N;i++)a[7][i]=i%2;
 a[5]=new Float64Array(base+4).fill(-771);
 assert.equal((direct?native.batchV2Direct:native.batchV2)(...a),0);
 for(let row=0;row<2;row++){
  assert.equal(a[5][base+row*2],a[5][N+4]);
  assert.equal(a[5][base+row*2+1],a[5][N+5]);
 }
 assert.equal(native.executionStats()[6],a[7].reduce((n,v)=>n+v,0));
 if(maskKind==='zero'){assert.equal(a[5][N+6],0);assert.deepEqual(a[9],a[0]);}
 const bad=rawNative(source);bad[5]=new Float64Array(base+3).fill(-771);
 const untouched=snapshotOutputs(bad);assert.throws(()=>native.batchV2(...bad));assertOutputsUnpublished(bad,untouched);
 const cancelled=rawNative(source);cancelled[5]=new Float64Array(base+4).fill(-771);
 cancelled[6]=()=>{throw new Error('EXPECTED_ROW_RECEIPT_CANCEL');};
 const before=snapshotOutputs(cancelled);assert.throws(()=>native.batchV2(...cancelled));assertOutputsUnpublished(cancelled,before);
}
native.close();
""",timeout=40)

    def test_pool_math_throw_and_nonfinite_results_drain_and_recover_without_publish(self):
        self.run_js(r"""
const source=await nativeSource(),reference=rawNative(source);runNative(reference);
const workers=native.workerCount();assert.ok(workers>=0&&workers<=9);
for(let round=0;round<12;round++){
 const a=rawNative(source),before=snapshotOutputs(a);let called=0;
 a[6]=(op,values)=>{if(++called===1+round%3){if(round%2)throw new Error('EXPECTED_MATH_CALLBACK');values[0]=NaN;}else mathNative(op,values);};
 assert.throws(()=>native.batchV2(...a));assert.ok(called>0);assertOutputsUnpublished(a,before);
 const recovered=rawNative(source);runNative(recovered);assertSameNativeOutputs(recovered,reference);
 assert.equal(native.workerCount(),workers,'failure/recovery must reuse the bounded pool');
}
// Every vector lane and the final scalar tail must reject callback NaN/Inf,
// including when no gradient coefficient is selected. Use raw payload bits.
for(const zeroMask of [false,true])for(const selector of [0,1,2,3,-1])for(const [low,high]of [[0,0x7ff00000],[1,0xfff00000],[0x12345678,0x7ffabcde]]){
 const a=rawNative(source),before=snapshotOutputs(a);let injected=false;
 if(zeroMask)a[7].fill(0);
 a[6]=(op,values)=>{mathNative(op,values);if(!injected&&values.length){injected=true;
  const lane=selector<0?values.length-1:Math.min(selector,values.length-1),view=new DataView(values.buffer,values.byteOffset,values.byteLength);
  view.setUint32(lane*8,low,true);view.setUint32(lane*8+4,high,true);}};
 assert.throws(()=>native.batchV2(...a));assert.ok(injected);assertOutputsUnpublished(a,before);
}
const recovered=rawNative(source);runNative(recovered);assertSameNativeOutputs(recovered,reference);
native.close();assert.equal(native.workerCount(),0);assert.equal(native.retainedBytes(),0);native.close();
""")

    def test_reentry_and_close_during_math_are_rejected_without_stopping_outer_pool(self):
        self.run_js(r"""
const source=await nativeSource(),reference=rawNative(source);runNative(reference);
const a=rawNative(source);let called=false;
a[6]=(op,values)=>{if(!called){called=true;const nested=rawNative(source),before=snapshotOutputs(nested);
 assert.throws(()=>native.batchV2(...nested),/without publishing/);assertOutputsUnpublished(nested,before);
 assert.throws(()=>native.close(),/active job/);}mathNative(op,values);};
runNative(a);assert.ok(called);assertSameNativeOutputs(a,reference);native.close();
""")

    def test_detach_and_resize_during_math_never_publish_and_subsequent_jobs_recover(self):
        self.run_js(r"""
const source=await nativeSource();
for(const index of [0,1,2,3,4,5,7,8,9,10]){
 const a=rawNative(source),before=snapshotOutputs(a);let called=false;
 a[6]=(op,values)=>{if(!called){called=true;structuredClone(a[index].buffer,{transfer:[a[index].buffer]});}
  if(index!==4)mathNative(op,values);};
 assert.throws(()=>native.batchV2(...a));assert.ok(called);assertOutputsUnpublished(a,before,index);
 assert.equal(runNative(rawNative(source)),0);
}
for(const index of [0,4,5,9,10]){
 const a=rawNative(source),old=a[index],backing=new ArrayBuffer(old.byteLength,{maxByteLength:old.byteLength+16});
 a[index]=new old.constructor(backing,0,old.length);a[index].set(old);const before=snapshotOutputs(a);let called=false;
 a[6]=(op,values)=>{if(!called){called=true;backing.resize(backing.byteLength+8);}mathNative(op,values);};
 assert.throws(()=>native.batchV2(...a));assertOutputsUnpublished(a,before);
 assert.equal(runNative(rawNative(source)),0);
}
native.close();
""")

    def test_callback_input_mutation_cannot_change_private_operand_snapshot(self):
        self.run_js(r"""
const source=await nativeSource(),reference=rawNative(source);runNative(reference);
const a=rawNative(source);let called=false;
a[6]=(op,values)=>{if(!called){called=true;a[0].fill(0);a[1].fill(257);a[2].fill(-1);a[3].fill(1);a[7].fill(0);a[8].fill(.9);}mathNative(op,values);};
runNative(a);assert.ok(called);assertSameNativeOutputs(a,reference);native.close();
""")

    def test_budget_and_cancel_leave_session_healthy_and_source_unchanged(self):
        self.run_js(r"""
const source=await nativeSource(),original=structuredClone(source),session=createNativeSession(NATIVE_BINARY,source),
 examples=[{group:'language',input:'ab',target:'a'},{group:'replay',input:'b',target:'ba'}];
try{
 const budget=await session.run('causal-train',{examples},{budgetMs:.00001});assert.equal(budget.status,'BUDGET');assert.equal(budget.model,null);
 for(const clipNorm of [0,-1,NaN,Infinity,101])await assert.rejects(session.run('causal-train',{examples},{clipNorm}),/RATE_INVALID/);
 let called=0;await assert.rejects(session.run('causal-train',{examples},{shouldCancel:()=>++called>2}),/GEOMETRIC_CANCELLED/);
 assert.equal(session.stats().busy,false);assert.deepEqual(session.snapshot(),original);
 const actual=await session.run('causal-train',{examples},{gradientStrategy:'domain-minnorm'}),
  expected=await C.trainCausalKnowledgeAsync(source,examples,{gradientStrategy:'domain-minnorm'});
 sameNativeResult(actual,expected);assert.deepEqual(source,original);
}finally{session.close();}assert.equal(session.stats().retainedArrayBytes,0);
""")

    def test_installed_v8_math_matches_finite_bits_edges_and_owned_output(self):
        self.run_js(r"""
assert.equal(native.directMathAvailable,1);
const values=Float64Array.of(-Infinity,-800,-745,-709,-100,-10,-1,-Number.MIN_VALUE,-0,0,
 Number.MIN_VALUE,2**-1022,.1,.5,1,2,10,100,709,710,Infinity,NaN),random=new Float64Array(50000);
let state=7;for(let i=0;i<random.length;i++){state=(Math.imul(state,1664525)+1013904223)>>>0;random[i]=-800+state/2**32*1510;}
for(const input of [values,random])for(let op=0;op<2;op++){
 const original=input.slice(),actual=native.v8Math(op,input),expected=input.map(op===0?Math.exp:Math.log);
 for(let i=0;i<actual.length;i++){if(Number.isNaN(expected[i]))assert.ok(Number.isNaN(actual[i]));
  else assert.deepEqual(copyBits(actual.subarray(i,i+1)),copyBits(expected.subarray(i,i+1)));}
 assert.deepEqual(input,original);actual.fill(0);assert.deepEqual(input,original);
}
for(const [op,input]of [[3,values],[0,new Float32Array(2)],[1,new Float64Array(new SharedArrayBuffer(16))]])assert.throws(()=>native.v8Math(op,input));
""")

    def test_direct_policy_checkpoints_drain_on_throw_reentry_detach_and_recover(self):
        self.run_js(r"""
const source=await nativeSource(),reference=rawNative(source);runNative(reference);
function direct(a){return native.batchV2Direct(...a);}
for(const action of ['throw','detach-workspace','detach-input','resize-output','nested']){
 const a=rawNative(source);if(action==='resize-output'){const old=a[5],backing=new ArrayBuffer(old.byteLength,{maxByteLength:old.byteLength+8});a[5]=new Float64Array(backing,0,old.length);a[5].set(old);}
 const before=snapshotOutputs(a);let called=0;
 a[6]=(op,values)=>{assert.equal(op,0);assert.equal(values.length,0);if(++called===3){
  if(action==='throw')throw new Error('EXPECTED_CHECKPOINT');
  if(action==='detach-workspace')structuredClone(a[4].buffer,{transfer:[a[4].buffer]});
  if(action==='detach-input')structuredClone(a[0].buffer,{transfer:[a[0].buffer]});
  if(action==='resize-output')a[5].buffer.resize(a[5].buffer.byteLength+8);
  if(action==='nested'){const n=rawNative(source),untouched=snapshotOutputs(n);assert.throws(()=>direct(n));assertOutputsUnpublished(n,untouched);assert.throws(()=>native.close());}
 }};
 if(action==='nested'){assert.equal(direct(a),0);assertSameNativeOutputs(a,reference);}
 else{assert.throws(()=>direct(a));assertOutputsUnpublished(a,before);}
 const recovered=rawNative(source);recovered[6]=(op,values)=>assert.equal(values.length,0);
 assert.equal(direct(recovered),0);assertSameNativeOutputs(recovered,reference);
}
const session=createNativeSession(NATIVE_BINARY,source,{directMath:true}),examples=[{group:'language',input:'ab',target:'a'},{group:'replay',input:'b',target:'ba'}];
try{let checks=0;await assert.rejects(session.run('causal-train',{examples},{shouldCancel:()=>++checks>6}),/GEOMETRIC_CANCELLED/);
 assert.equal(session.stats().busy,false);assert.deepEqual(session.snapshot(),source);
 const actual=await session.run('causal-train',{examples},{gradientStrategy:'domain-minnorm'}),expected=await C.trainCausalKnowledgeAsync(source,examples,{gradientStrategy:'domain-minnorm'});
 sameNativeResult(actual,expected);
}finally{session.close();}native.close();assert.equal(native.workerCount(),0);assert.equal(native.retainedBytes(),0);
""")

    def test_missing_direct_export_uses_captured_standard_math_fallback(self):
        self.run_js(r"""
const source=await nativeSource(),available=native.directMathAvailable;native.directMathAvailable=0;
const session=createNativeSession(NATIVE_BINARY,source,{directMath:true}),examples=[{group:'language',input:'a',target:'b'}];
try{const actual=await session.run('causal-train',{examples}),expected=await C.trainCausalKnowledgeAsync(source,examples);
 assert.equal(actual.native.mathPolicy,'captured-js-callback');sameNativeResult(actual,expected);
}finally{session.close();native.directMathAvailable=available;}
""")

    def test_private_packed_growth_keeps_no_owner_and_releases_on_close_or_error(self):
        self.run_js(r"""
const source=await nativeSource(),original=structuredClone(source),session=createNativeSession(NATIVE_BINARY,source,{directMath:true}),
 base=session.stats().retainedArrayBytes,examples=[{group:'language',input:'ab',target:'a'},{group:'replay',input:'b',target:'ba'}],
 growth={kind:'ffn',add:1,featureRow:0,seed:7},options={growth,gradientStrategy:'domain-minnorm',gradientMask:'norm-growth'},
 grown=await C.growCausalLanguageAsync(source,growth),expected=await C.trainCausalKnowledgeAsync(grown.model,examples,
 {gradientStrategy:'domain-minnorm',gradientMask:'norm-growth',growthBase:{ffn:source.language.ffn,layers:source.language.layers}});
try{
 assert.equal(session.stats().growthOwnerArrayBytes,0);
 for(let i=0;i<3;i++){const actual=await session.run('causal-grow-train',{examples},options);sameNativeResult(actual,expected);
  session.discard();assert.equal(session.stats().growthOwnerArrayBytes,0);
  assert.equal(session.stats().retainedArrayBytes,base+session.stats().growthOwnerArrayBytes);assert.deepEqual(session.snapshot(),original);}
 await assert.rejects(session.run('causal-grow-train',{examples},{...options,growth:{kind:'bogus',add:1}}));
 assert.equal(session.stats().growthOwnerArrayBytes,0);assert.equal(session.stats().retainedArrayBytes,base);
 sameNativeResult(await session.run('causal-grow-train',{examples},options),expected);session.discard();
 let checks=0;await assert.rejects(session.run('causal-grow-train',{examples},{...options,shouldCancel:()=>{if(++checks===3)session.close();return false;}}),/CANCELLED/);
 assert.equal(session.stats().retainedArrayBytes,0);assert.deepEqual(source,original);
}finally{session.close();}
""")

    def test_packed_growth_preserves_odd_boundary_neighbours_and_rejects_occupied_extension(self):
        self.run_js(r"""
const config={width:8,layers:1,heads:2,ffn:9,context:8,factorRank:3},base=await nativeSource(config),
 source=C.cloneModel(base),N=L.layout(config).parameterCount,nextCount=L.layout({...config,ffn:10}).parameterCount,
 oldOffset=source.language.offset,offset=(oldOffset&1)?oldOffset:oldOffset+1,pose=G.observeGeometry(source.scene.geometry,source.scene.time).pose,
 handle=Paged.prepareMemory(source.tensor.memory,pose,{admitted:true});
try{
 const weights=Paged.read16Batch(handle,Uint32Array.from({length:N},(_,i)=>2*(oldOffset+i)));
 Paged.write16Batch(handle,Uint32Array.from({length:N+2},(_,i)=>2*(oldOffset+i)),new Uint16Array(N+2));
 Paged.write16Batch(handle,Uint32Array.from({length:N},(_,i)=>2*(offset+i)),weights);
 Paged.write16Batch(handle,Uint32Array.of(2*(offset-1),2*(offset+nextCount)),Uint16Array.of(81,65536-79));
}finally{Paged.releaseMemory(handle);}
source.language.offset=offset;C.validateModel(source);const original=structuredClone(source),
 examples=[{group:'language',input:'ab',target:'a'},{group:'replay',input:'b',target:'ba'}],
 growth={kind:'ffn',add:1,featureRow:0,seed:7},options={growth,gradientStrategy:'domain-minnorm',gradientMask:'norm-growth'},
 grown=await C.growCausalLanguageAsync(source,growth),expected=await C.trainCausalKnowledgeAsync(grown.model,examples,
 {gradientStrategy:'domain-minnorm',gradientMask:'norm-growth',growthBase:{ffn:config.ffn,layers:config.layers}}),
 session=createNativeSession(NATIVE_BINARY,source,{directMath:true});
try{
 const actual=await session.run('causal-grow-train',{examples},options);sameNativeResult(actual,expected);session.discard();
 assert.equal(session.stats().growthOwnerArrayBytes,0);assert.deepEqual(session.snapshot(),original);
 const budget=await session.run('causal-grow-train',{examples},{...options,budgetMs:.00001});assert.deepEqual(budget,{status:'BUDGET',model:null,updates:0});
 let calls=0;await assert.rejects(session.run('causal-grow-train',{examples},{...options,shouldCancel:()=>++calls>8}),/CANCELLED/);
 assert.deepEqual(source,original);assert.equal(session.stats().candidateArrayBytes,0);
}finally{session.close();}
for(const side of [0,1]){
 const broken=C.cloneModel(source),h=Paged.prepareMemory(broken.tensor.memory,pose,{admitted:true});
 try{Paged.write16Batch(h,Uint32Array.of(2*(offset+N+side)),Uint16Array.of(71));}finally{Paged.releaseMemory(h);}
 const before=structuredClone(broken),s=createNativeSession(NATIVE_BINARY,broken,{directMath:true});
 try{await assert.rejects(s.run('causal-grow-train',{examples},options),/GROWTH_OCCUPIED/);
  assert.deepEqual(s.snapshot(),before);assert.equal(s.stats().candidateArrayBytes,0);assert.deepEqual(broken,before);
 }finally{s.close();}
}
native.close();
""",timeout=40)

    def test_integer_codec_matches_canonical_cells_for_all_bits_offsets_and_odd_tails(self):
        self.run_js(r"""
for(const size of [1,2,7,8,9,15,16,17,257,4096])for(const base of [0,1,1023,1024,2097151,134217728-size]){
 const words=new Uint32Array(size),edges=[0,0xffffffff,0x80000000,0x7ff00000,0x7ff80000,0xfff00000,0x001fffff,0xaaaaaaaa,0x55555555];
 let state=17;for(let i=0;i<size;i++){state=(Math.imul(state,1664525)+1013904223)>>>0;words[i]=i<edges.length?edges[i]:state;}
 const original=words.slice(),output=native.codecProbe(words,base);assert.equal(output.length,size*2);
 for(let i=0;i<size;i++){const value=words[i],word=base+i,
  expected=((((value&2047)+testSalt(word,0))&2047)|((((((value>>>11)&2047)+testSalt(word,1))&2047)<<11))|((((value>>>22)+testSalt(word,2))&1023)<<22))>>>0;
  assert.equal(output[i],expected,'Every stored cell must match the independent JS canonical codec');assert.equal(output[size+i],value);}
 assert.deepEqual(words,original);output.fill(0);assert.deepEqual(words,original);
}
""")

    def test_bulk_register_span_preserves_finite_bits_and_fresh_canonical_cells(self):
        self.run_js(r"""
for(const size of [1,2,3,4,5,7,8,9,257,4096])for(const base of [0,1,1023,1024,2097151,134217728-size*2]){
 const words=new Uint32Array(size*2),edges=[0,0x80000000,0x00100000,0x3ff00000,0x7fefffff,0xffefffff];
 let state=17;for(let i=0;i<words.length;i++){state=(Math.imul(state,1664525)+1013904223)>>>0;words[i]=state;}
 for(let i=0;i<size;i++){
  if(i<edges.length){words[i*2]=i<2?0:0xffffffff;words[i*2+1]=edges[i];}
  if((words[i*2+1]&0x7ff00000)===0x7ff00000)words[i*2+1]^=0x00100000;
 }
 const original=words.slice(),output=native.spanProbe(words,base);
 for(let i=0;i<words.length;i++){
  const value=words[i],word=base+i,expected=((((value&2047)+testSalt(word,0))&2047)|
   ((((((value>>>11)&2047)+testSalt(word,1))&2047)<<11))|((((value>>>22)+testSalt(word,2))&1023)<<22))>>>0;
  assert.equal(output[i],expected);assert.equal(output[words.length+i],value);
 }
 assert.deepEqual(words,original);
}
for(const high of [0x7ff00000,0xfff00000,0x7ff80000,0xfff12345]){
 const values=new Uint32Array(10);values[9]=high;
 assert.throws(()=>native.spanProbe(values,1023));
 assert.equal(values[9],high);
}
""")

    def test_exact_unchanged_coefficients_reuse_train_metrics_and_freshly_score_heldout(self):
        self.run_js(r"""
const source=await nativeSource(),original=structuredClone(source),examples=[{group:'language',input:'ab',target:'a'},
 {group:'replay',input:'b',target:'ba'}],heldout=[{group:'language',input:'b',target:'a'},{group:'replay',input:'a',target:'bb'}];
for(const directMath of [false,true])for(const gradientStrategy of ['mean','domain-minnorm'])for(const validation of [undefined,heldout]){
 const session=createNativeSession(NATIVE_BINARY,source,{directMath}),options={learningRate:1e-12,gradientStrategy},
  expected=await C.trainCausalKnowledgeAsync(source,examples,{...options,...(validation?{validationExamples:validation}:{})});
 try{const actual=await session.run('causal-train',{examples,...(validation?{validationExamples:validation}:{})},options);
  sameNativeResult(actual,expected);assert.equal(actual.native.changedCoefficients,0);assert.equal(actual.native.trainAfterRows,0);
  assert.equal(actual.native.heldoutRows,validation?.length??0);assert.deepEqual(actual.after,actual.before);
  const N=L.layout({width:8,layers:2,heads:2,ffn:8,context:8,factorRank:4}).parameterCount,
   observed=N*(validation?2:1);
  assert.equal(actual.native.stageWeightHalfwordObservations,observed);
  assert.equal(actual.native.repeatedWeightObservationsAvoided,(examples.length+(validation?.length??0))*N-observed);
  assert.ok(actual.native.packedWrites>0);assert.ok(actual.registerSample.cells.length>0);
  if(validation){assert.equal(actual.validation.examples,validation.length);assert.ok(actual.registerSample.phase.startsWith('VALIDATION/'));}
  else assert.ok(actual.registerSample.phase.startsWith('TRAIN/')||actual.registerSample.phase.startsWith('BALANCE/'));
  assert.deepEqual(actual.model.tensor,source.tensor);assert.equal(actual.model.language.steps,source.language.steps+1);
  assert.deepEqual(source,original);
 }finally{session.close();}
}
const session=createNativeSession(NATIVE_BINARY,source,{directMath:true});
try{const options={learningRate:1,gradientStrategy:'domain-minnorm'},expected=await C.trainCausalKnowledgeAsync(source,examples,{...options,validationExamples:heldout}),
 actual=await session.run('causal-train',{examples,validationExamples:heldout},options);
 sameNativeResult(actual,expected);assert.ok(actual.native.changedCoefficients>0);assert.equal(actual.native.trainAfterRows,examples.length);
 assert.equal(actual.native.heldoutRows,heldout.length);
}finally{session.close();}
""")

    def test_explicit_pool_close_reseeds_parallel_workers_in_the_same_host(self):
        self.run_js(r"""
const source=await nativeSource(),original=structuredClone(source),examples=[{group:'language',input:'ab',target:'a'},
 {group:'replay',input:'b',target:'ba'},{group:'language',input:'a',target:'bb'},{group:'replay',input:'bb',target:'a'}],
 validationExamples=[{group:'language',input:'b',target:'a'},{group:'replay',input:'a',target:'bb'}],
 options={gradientStrategy:'domain-minnorm',learningRate:.23},expected=await C.trainCausalKnowledgeAsync(source,examples,{...options,validationExamples});
for(let cycle=0;cycle<4;cycle++){
 const session=createNativeSession(NATIVE_BINARY,source,{directMath:cycle%2===0});
 try{const actual=await session.run('causal-train',{examples,validationExamples},options);
  sameNativeResult(actual,expected);assert.ok(native.workerCount()>0&&native.workerCount()<=9,'close must permit a fresh native pool');
  if(native.workerCount()>1)assert.ok(actual.native.workers>=2,'parallel execution must return after release, not silently fall back to serial');
  assert.deepEqual(session.snapshot(),original);assert.deepEqual(source,original);
 }finally{session.close();}
 assert.equal(native.close(),0);assert.equal(native.workerCount(),0);assert.equal(native.retainedBytes(),0);
 assert.equal(native.close(),0);assert.equal(native.workerCount(),0);
}
""")

    def test_private_multistep_trials_match_core_and_publish_only_final_candidate(self):
        self.run_js(r"""
const config={width:8,layers:2,heads:2,ffn:8,context:8,factorRank:4},source=await nativeSource(config),original=structuredClone(source),examples=[{group:'language',input:'ab',target:'a'},
 {group:'replay',input:'b',target:'ba'},{group:'language',input:'a',target:'bb'}],
 validationExamples=[{group:'language',input:'b',target:'a'},{group:'replay',input:'a',target:'bb'}];
for(const directMath of [false,true])for(const trialSteps of [1,2,4])for(const gradientMask of ['all','norm'])for(const gradientStrategy of ['mean','domain-minnorm']){
 const session=createNativeSession(NATIVE_BINARY,source,{directMath}),options={trialSteps,gradientMask,gradientStrategy,learningRate:.23,clipNorm:.7},
  expected=await C.trainCausalKnowledgeAsync(source,examples,{...options,validationExamples});
 try{const actual=await session.run('causal-train',{examples,validationExamples},options);sameNativeResult(actual,expected);
  assert.equal(actual.updates,trialSteps);assert.equal(actual.model.language.steps,source.language.steps+trialSteps);
  assert.equal(actual.native.trainedRows,examples.length*trialSteps);assert.equal(actual.native.heldoutRows,validationExamples.length);
   assert.equal(actual.native.trainAfterRows,actual.native.changedCoefficients?examples.length:0,'Only the final update scores TRAIN_AFTER');
   assert.equal(actual.native.stageWeightHalfwordObservations,L.layout(config).parameterCount*(trialSteps+1),'Each derivative observes its own updated source; only final scoring observes it again');
  assert.equal(actual.virtualTransitions,actual.native.spanPasses);assert.deepEqual(session.snapshot(),original);
  assert.deepEqual(session.snapshot({candidate:true}),expected.model);assert.deepEqual(source,original);
 }finally{session.close();}
}
const growth={kind:'ffn',add:1,featureRow:0,seed:7},grown=await C.growCausalLanguageAsync(source,growth),
 growthBase={ffn:source.language.ffn,layers:source.language.layers};
for(const directMath of [false,true])for(const trialSteps of [1,2,4]){
 const session=createNativeSession(NATIVE_BINARY,source,{directMath}),
 options={trialSteps,gradientStrategy:'domain-minnorm',gradientMask:'norm-growth',learningRate:.23},
 expected=await C.trainCausalKnowledgeAsync(grown.model,examples,{...options,growthBase,validationExamples});
try{const actual=await session.run('causal-grow-train',{examples,validationExamples},{...options,growth});sameNativeResult(actual,expected);
  assert.equal(actual.model.language.ffn,source.language.ffn+1);assert.equal(actual.model.language.steps,source.language.steps+trialSteps);
  assert.equal(actual.native.trainedRows,examples.length*trialSteps);assert.equal(actual.native.heldoutRows,validationExamples.length);
  assert.equal(actual.native.trainAfterRows,actual.native.changedCoefficients?examples.length:0);
  assert.equal(actual.native.stageWeightHalfwordObservations,L.layout({...config,ffn:config.ffn+1}).parameterCount*(trialSteps+1));
 assert.deepEqual(session.snapshot(),original);
}finally{session.close();}
}
""",timeout=90)

    def test_intermediate_train_flags_are_bounded_and_legacy_capability_falls_back(self):
        self.run_js(r"""
assert.equal(native.intermediateTrainAvailable,1);
const source=await nativeSource(),original=structuredClone(source),N=rawNative(source)[2][7];
const trainOnly=(flag)=>{const a=rawNative(source);a[2][6]=0;
 a[2]=Int32Array.from([...a[2].slice(0,12+a[2][5]*5),1048576,...(flag===undefined?[]:[flag])]);return a;};
const reference=trainOnly();runNative(reference);
const zero=trainOnly(0);runNative(zero);assertSameNativeOutputs(zero,reference);
for(const flag of [-1,2,3,2147483647]){const a=trainOnly(flag),before=snapshotOutputs(a);
 assert.throws(()=>runNative(a));assertOutputsUnpublished(a,before);}
for(const scoreOnly of [false,true]){const a=rawNative(source);a[2]=Int32Array.from([...a[2],1]);
 if(scoreOnly){a[2][5]=0;a[2][6]=8;a[2][11]=0;}
 const before=snapshotOutputs(a);assert.throws(()=>(scoreOnly?native.scoreV2:native.batchV2)(...a));assertOutputsUnpublished(a,before);}
const extra=trainOnly(1);extra[2]=Int32Array.from([...extra[2],0]);assert.throws(()=>runNative(extra));
const broken=trainOnly(1),before=snapshotOutputs(broken);broken[6]=(op,values)=>{mathNative(op,values);if(values.length)values[0]=NaN;};
assert.throws(()=>runNative(broken));assertOutputsUnpublished(broken,before);
const step=trainOnly(1);runNative(step);const stats=native.executionStats();assert.equal(stats[3],0);assert.equal(stats[4],N);
assert.deepEqual(copyBits(step[5].slice(0,N+2)),copyBits(reference[5].slice(0,N+2)));
assert.equal(step[5][N+6],reference[5][N+6]);assert.deepEqual(step[9],reference[9]);
assert.ok(step[5][N+8]<reference[5][N+8]);assert.ok(step[5][N+10]<reference[5][N+10]);
delete native.intermediateTrainAvailable;
try{for(const directMath of [false,true]){
 const session=createNativeSession(NATIVE_BINARY,source,{directMath}),examples=[{group:'language',input:'ab',target:'a'},{group:'replay',input:'b',target:'ba'}],
  options={trialSteps:4,learningRate:.23,gradientStrategy:'domain-minnorm'},expected=await C.trainCausalKnowledgeAsync(source,examples,options);
 try{const actual=await session.run('causal-train',{examples},options);sameNativeResult(actual,expected);
  assert.ok(actual.native.trainAfterRows>examples.length,'Missing capability retains the full legacy scoring path');
  assert.deepEqual(session.snapshot(),original);
 }finally{session.close();}
}}finally{native.intermediateTrainAvailable=1;native.close();}
assert.equal(native.retainedBytes(),0);assert.deepEqual(source,original);
""",timeout=40)

    def test_candidate_word_verification_rejects_tampered_interior_and_outside_cells(self):
        self.run_js(r"""
const source=await nativeSource(),original=structuredClone(source),first=source.language.offset,
 examples=[{group:'language',input:'ab',target:'a'}],execute=native.batchV2Direct;
for(const tamper of [args=>args[9][Math.ceil(first/2)]^=1,args=>args[5][1]+=1,
 args=>args[9][0]^=1]){
 const session=createNativeSession(NATIVE_BINARY,source,{directMath:true});
 native.batchV2Direct=(...args)=>{const status=execute(...args);tamper(args);return status;};
 try{await assert.rejects(session.run('causal-train',{examples}),/COORDINATE_MISMATCH|OUTSIDE_WRITE/);
  assert.equal(session.stats().candidateArrayBytes,0);assert.deepEqual(session.snapshot(),original);
 }finally{native.batchV2Direct=execute;session.close();}
}
const session=createNativeSession(NATIVE_BINARY,source,{directMath:true});
try{sameNativeResult(await session.run('causal-train',{examples}),await C.trainCausalKnowledgeAsync(source,examples));}
finally{session.close();}assert.deepEqual(source,original);
""")

    def test_multistep_cancel_and_budget_discard_intermediates_and_reject_invalid_bounds(self):
        self.run_js(r"""
const source=await nativeSource(),original=structuredClone(source),examples=[{group:'language',input:'ab',target:'a'},{group:'replay',input:'b',target:'ba'}],
 originalPerformance=globalThis.performance;
for(const directMath of [false,true])for(const mode of ['cancel','budget']){
 const method=directMath?'batchV2Direct':'batchV2',actualBatch=native[method];
 let calls=0,cancelled=false,tick=0;
 if(mode==='budget')Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>tick}});
 const session=createNativeSession(NATIVE_BINARY,source,{directMath});
 native[method]=(...args)=>{const value=actualBatch(...args);if(++calls===2){cancelled=true;tick=100;}return value;};
 try{
  const task=session.run('causal-train',{examples},{trialSteps:4,gradientStrategy:'domain-minnorm',budgetMs:50,shouldCancel:()=>mode==='cancel'&&cancelled});
  if(mode==='cancel')await assert.rejects(task,/CANCELLED/);
  else{const result=await task;assert.deepEqual(result,{status:'BUDGET',model:null,updates:0});}
  assert.equal(calls,2);assert.equal(session.stats().candidateArrayBytes,0);assert.deepEqual(session.snapshot(),original);
  assert.throws(()=>session.snapshot({candidate:true}),/CANDIDATE_MISSING/);assert.deepEqual(source,original);
 }finally{native[method]=actualBatch;session.close();Object.defineProperty(globalThis,'performance',{configurable:true,value:originalPerformance});}
}
const session=createNativeSession(NATIVE_BINARY,source,{directMath:true});
try{for(const trialSteps of [0,5,-1,1.5,NaN,Infinity,'2'])await assert.rejects(session.run('causal-train',{examples},{trialSteps}),/TRIAL_STEPS_INVALID/);
 const actual=await session.run('causal-train',{examples},{trialSteps:2,gradientStrategy:'domain-minnorm'}),expected=await C.trainCausalKnowledgeAsync(source,examples,{trialSteps:2,gradientStrategy:'domain-minnorm'});
 sameNativeResult(actual,expected);
}finally{session.close();}
""")

    def test_forward_only_native_score_matches_core_and_cannot_publish_a_model(self):
        self.run_js(r"""
const groups=['language','arithmetic','logic','geometry','science','state','replay'];
for(const config of [{width:8,layers:1,heads:2,ffn:8,context:8},{width:16,layers:2,heads:2,ffn:8,factorRank:16,context:8}]){
 const source=await nativeSource(config),original=structuredClone(source),examples=groups.map((group,i)=>({group,input:i%2?'ab':'b',target:i%2?'å':'ba'})),
  expected=await C.scoreCausalKnowledgeAsync(source,examples);
 for(const directMath of [false,true]){
  const session=createNativeSession(NATIVE_BINARY,source,{directMath});
  try{const actual=await session.run('causal-score',{examples});
   for(const key of ['status','loss','accuracy','examples','groups','scope'])assert.deepEqual(actual[key],expected[key],key);
   assert.equal(Object.hasOwn(actual,'model'),false);assert.equal(Object.hasOwn(actual,'updates'),false);
   assert.equal(actual.native.trainedRows,0);assert.equal(actual.native.scoreRows,examples.length);assert.equal(actual.native.changedCoefficients,0);
   assert.ok(actual.virtualTransitions>0);assert.ok(actual.registerSample.phase.startsWith('SCORE/'));
   assert.equal(session.stats().candidateArrayBytes,0);assert.deepEqual(session.snapshot(),original);assert.deepEqual(source,original);
   assert.throws(()=>session.snapshot({candidate:true}),/CANDIDATE_MISSING/);
   await assert.rejects(session.run('causal-score',{examples},{trialSteps:1}),/TRIAL_STEPS_INVALID/);
   const budget=await session.run('causal-score',{examples},{budgetMs:.00001});assert.deepEqual(budget,{status:'BUDGET',loss:null,groups:null});
  }finally{session.close();}
 }
}
""")

    def test_forward_only_score_callback_failures_drain_without_mutating_source_or_outputs(self):
        self.run_js(r"""
const source=await nativeSource(),original=structuredClone(source);
for(const direct of [false,true])for(const mode of ['normal','throw','detach']){
 const a=rawNative(source);a[2][5]=0;a[2][6]=8;a[2][11]=0;const before=snapshotOutputs(a),packed=a[0].slice();let called=0;
 a[6]=(op,values)=>{if(++called===3&&mode==='throw')throw new Error('EXPECTED_SCORE_CALLBACK');
  if(called===3&&mode==='detach')structuredClone(a[4].buffer,{transfer:[a[4].buffer]});
  if(mode!=='detach'||called!==3){if(direct)assert.equal(values.length,0);else mathNative(op,values);}};
 const invoke=()=>direct?native.scoreV2Direct(...a):native.scoreV2(...a);
 if(mode==='normal'){assert.equal(invoke(),0);assert.deepEqual(a[0],packed);assert.deepEqual(a[9],packed);assert.equal(a[10][3],5);
  const examples=Array.from({length:8},(_,i)=>({group:i%2?'replay':'language',input:'ab',target:'a'})),expected=await C.scoreCausalKnowledgeAsync(source,examples),N=a[2][7];
  assert.equal(a[5][N],expected.loss);assert.equal(a[5][N+1],expected.accuracy);
 }else{assert.throws(invoke);assertOutputsUnpublished(a,before);}
 assert.deepEqual(source,original);assert.equal(native.workerCount()>=0&&native.workerCount()<=9,true);
}
native.close();assert.equal(native.workerCount(),0);
""")

    def test_guarded_panels_reuse_wide_rows_and_stop_before_rejected_work(self):
        self.run_js(r"""
const Q=await import('./qml/components/engine/RelationCloudTrainingPolicy.js'),
 groups=['language','arithmetic','logic','geometry','science','state'],source=await nativeSource({width:8,layers:1,heads:2,ffn:8,context:8,factorRank:2}),
 original=structuredClone(source),examples=groups.map(group=>({group,input:'ab',target:'a'})),
 validationExamples=groups.flatMap(group=>[{group,input:'b',target:'a'},{group,input:'a',target:'bb'}]),
 discoveryExamples=groups.map(group=>({group,input:'a',target:'a'})),retentionExamples=groups.map(group=>({group,input:'b',target:'a'})),
 options={trialSteps:2,learningRate:1,gradientStrategy:'domain-minnorm',budgetMs:15000},
 expected=await C.trainCausalKnowledgeAsync(source,examples,{...options,validationExamples}),
 baseline=(rows,loss=999,accuracy=0)=>({loss,accuracy,examples:rows.length,groups:Object.fromEntries(groups.map(group=>[group,
  {loss,accuracy,examples:rows.filter(row=>row.group===group).length}]))}),
 anchorIndices=groups.map((_,index)=>index*2),anchors=Object.fromEntries(groups.map(group=>[group,999]));
assert.ok(expected.afterLoss<expected.beforeLoss);assert.equal(native.validationRowsAvailable,1);
const wrongTarget=(await C.scoreCausalKnowledgeAsync(expected.model,[{group:'language',input:'a',target:'a'}])).accuracy===1?'b':'a';
for(const row of retentionExamples){row.input='a';row.target=wrongTarget;}
const realDirect=native.scoreV2Direct,realCallback=native.scoreV2;let scores=0;
native.scoreV2Direct=(...args)=>{scores++;return realDirect(...args);};native.scoreV2=(...args)=>{scores++;return realCallback(...args);};
try{for(const scenario of ['qualified','wide','anchor','discovery','exact','retention']){
 const plan={schema:Q.CAUSAL_QUALIFICATION_SCHEMA,before:baseline(validationExamples),beforeAnchor:baseline(anchorIndices.map(i=>validationExamples[i])),
  anchors:{...anchors},anchorIndices:[...anchorIndices],discoveryExamples:structuredClone(discoveryExamples),beforeDiscovery:baseline(discoveryExamples),
  retentionExamples:scenario==='retention'?structuredClone(retentionExamples):[]};
 if(scenario==='wide')plan.before=baseline(validationExamples,0);
 if(scenario==='anchor'){plan.beforeAnchor=baseline(anchorIndices.map(i=>validationExamples[i]),0);plan.anchors=Object.fromEntries(groups.map(group=>[group,0]));}
 if(scenario==='discovery')plan.beforeDiscovery=baseline(discoveryExamples,0);
 if(scenario==='exact'){for(const row of plan.discoveryExamples)row.target=wrongTarget;plan.beforeDiscovery=baseline(discoveryExamples,999,1);}
 const session=createNativeSession(NATIVE_BINARY,source,{directMath:true});scores=0;
 try{
  const actual=await session.run('causal-train',{examples,validationExamples,qualification:plan},options,{observe:false}),q=actual.qualification;
  sameNativeResult(actual,expected);assert.equal(actual.registerSample,null);assert.deepEqual(session.snapshot(),original);
  assert.equal(q.validationRows.length,validationExamples.length*2);
  for(let i=0;i<validationExamples.length;i++){
   const reference=await C.scoreCausalKnowledgeAsync(actual.model,[validationExamples[i]]);
   assert.equal(q.validationRows[i*2],reference.loss);assert.equal(q.validationRows[i*2+1],reference.accuracy);
  }
  const expectedStop={qualified:'QUALIFIED',wide:'WIDE_REJECTED',anchor:'ANCHOR_REJECTED',discovery:'DISCOVERY_REJECTED',exact:'DISCOVERY_REJECTED',retention:'RETENTION_REJECTED'}[scenario];
  assert.equal(q.stoppedAt,expectedStop,scenario);assert.equal(scores,scenario==='wide'||scenario==='anchor'?0:scenario==='retention'?2:1,scenario);
  for(const [name,rows]of [['anchor',anchorIndices.map(i=>validationExamples[i])],['discovery',plan.discoveryExamples],['retention',retentionExamples]]){
   if(!q[name])continue;const reference=await C.scoreCausalKnowledgeAsync(actual.model,rows);
   for(const key of ['loss','accuracy','examples','groups','scope'])assert.deepEqual(q[name][key],reference[key],scenario+' '+name+' '+key);
  }
  assert.equal(actual.virtualTransitions,actual.native.spanPasses);assert.deepEqual(source,original);
 }finally{session.close();}
}
// Exhausting a guard budget retains the completed TRAIN proposal; explicit
// cancellation invalidates the entire private result and cannot publish it.
{
 const growth={kind:'ffn',add:1,featureRow:0,seed:7},grown=await C.growCausalLanguageAsync(source,growth),
  growthOptions={...options,growth,gradientMask:'norm-growth'},
  reference=await C.trainCausalKnowledgeAsync(grown.model,examples,{...options,gradientMask:'norm-growth',
   growthBase:{ffn:source.language.ffn,layers:source.language.layers},validationExamples});
 assert.ok(reference.afterLoss<reference.beforeLoss);
 for(const reject of [false,true]){
  const plan={schema:Q.CAUSAL_QUALIFICATION_SCHEMA,deferGuards:true,before:baseline(validationExamples,reject?0:999),
   beforeAnchor:baseline(anchorIndices.map(i=>validationExamples[i])),anchors:{...anchors},anchorIndices:[...anchorIndices],
   discoveryExamples:structuredClone(discoveryExamples),beforeDiscovery:baseline(discoveryExamples),retentionExamples:structuredClone(retentionExamples)},
   session=createNativeSession(NATIVE_BINARY,source,{directMath:true});scores=0;
  try{const actual=await session.run('causal-grow-train',{examples,validationExamples,qualification:plan},growthOptions,{observe:false});
   sameNativeResult(actual,reference);assert.equal(actual.qualification.stoppedAt,reject?'WIDE_REJECTED':'DEFERRED');
   assert.equal(scores,0);assert.equal(actual.qualification.anchor,null);assert.equal(actual.qualification.discovery,null);assert.equal(actual.qualification.retention,null);
   assert.deepEqual(session.snapshot(),original);
  }finally{session.close();}
 }
}
for(const mode of ['budget','cancel']){
 const originalPerformance=globalThis.performance;let now=0,cancelled=false;
 Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>now}});
 native.scoreV2Direct=(...args)=>{const result=realDirect(...args);if(mode==='budget')now=100;else cancelled=true;return result;};
 const session=createNativeSession(NATIVE_BINARY,source,{directMath:true}),
  plan={schema:Q.CAUSAL_QUALIFICATION_SCHEMA,before:baseline(validationExamples),beforeAnchor:baseline(anchorIndices.map(i=>validationExamples[i])),
   anchors:{...anchors},anchorIndices:[...anchorIndices],discoveryExamples:structuredClone(discoveryExamples),beforeDiscovery:baseline(discoveryExamples),retentionExamples:[]};
 try{
  const task=session.run('causal-train',{examples,validationExamples,qualification:plan},
   {...options,budgetMs:50,shouldCancel:()=>cancelled},{observe:false});
  if(mode==='cancel'){await assert.rejects(task,/CANCELLED/);assert.equal(session.stats().candidateArrayBytes,0);}
  else{const actual=await task;sameNativeResult(actual,expected);assert.equal(actual.updates,2);assert.equal(actual.qualification.stoppedAt,'DISCOVERY_BUDGET');}
  assert.deepEqual(source,original);assert.deepEqual(session.snapshot(),original);
 }finally{session.close();Object.defineProperty(globalThis,'performance',{configurable:true,value:originalPerformance});}
}
}finally{native.scoreV2Direct=realDirect;native.scoreV2=realCallback;native.close();}
""",timeout=60)

    def test_fixed_native_worker_routes_multistep_delta_and_model_free_scores(self):
        self.run_js(r"""
const {spawn}=await import('node:child_process'),{createInterface}=await import('node:readline'),{once}=await import('node:events'),
 {encodeCausalWire,decodeCausalWire}=await import('./qml/components/engine/RelationCloudNativeClient.js'),
 source=await nativeSource(),original=structuredClone(source),examples=[{group:'language',input:'ab',target:'a'},{group:'replay',input:'b',target:'ba'}],
 validationExamples=[{group:'language',input:'b',target:'a'},{group:'replay',input:'a',target:'bb'}],options={trialSteps:2,gradientStrategy:'domain-minnorm',gradientMask:'norm',learningRate:.23},
 expectedTrain=await C.trainCausalKnowledgeAsync(source,examples,{...options,validationExamples}),expectedScore=await C.scoreCausalKnowledgeAsync(source,validationExamples),
 child=spawn(process.execPath,['--max-old-space-size=128','native/cloud-causal/worker.mjs',NATIVE_BINARY],{cwd:process.cwd(),windowsHide:true,stdio:['pipe','pipe','pipe']}),
 exited=once(child,'exit'),lines=createInterface({input:child.stdout}),pending=[];
let stderr='';child.stderr.on('data',data=>{stderr=(stderr+data.toString()).slice(-4000);});
lines.on('line',line=>{const next=pending.shift();if(next)next(line);});
const outerTimer=setTimeout(()=>child.kill(),20000),request=value=>new Promise((resolve,reject)=>{
 const timer=setTimeout(()=>{child.kill();reject(new Error('NATIVE_WORKER_RESPONSE_TIMEOUT '+stderr));},10000);
 pending.push(line=>{clearTimeout(timer);try{const reply=JSON.parse(line);assert.equal(reply.ok,true,reply.error);resolve(reply.result);}catch(error){reject(error);}});
 child.stdin.write(JSON.stringify(value)+'\n');
}),resident=id=>({schema:'gg.cloud-geometric.compute.resident.v1',generation:1,sourceId:id,revision:0}),lane='native-feature-test';
try{
 const capability=await request({op:'capability',lane});assert.ok(capability.kinds.includes('causal-score'));
 for(const id of [1,2]){
  const ref=resident(id);await request({op:'seed',lane,resident:ref,model:encodeCausalWire(source)});
  if(id===1){const trained=await request({op:'run',lane,resident:ref,kind:'causal-train',data:encodeCausalWire({examples,validationExamples}),options}),
   metadata=decodeCausalWire(trained.result),candidate=structuredClone(source),pages=new Map(candidate.tensor.memory.pages.map(p=>[p.index,p]));
   assert.equal(metadata.updates,2);assert.equal(Object.hasOwn(metadata,'model'),false);assert.equal(trained.delta.schema,'gg.cloud-geometric.causal.delta.v1');
   candidate.language=trained.delta.language;for(const page of trained.delta.pages)pages.set(page.index,{index:page.index,cells:decodeCausalWire(page.cells)});
   candidate.tensor.memory.pages=[...pages.values()].sort((a,b)=>a.index-b.index);assert.deepEqual(candidate,expectedTrain.model);
   const Q=await import('./qml/components/engine/RelationCloudTrainingPolicy.js'),groups=['language','arithmetic','logic','geometry','science','state'],
    guardTrain=groups.map(group=>({group,input:'ab',target:'a'})),wide=groups.map(group=>({group,input:'b',target:'a'})),
    baseScore=loss=>({loss,accuracy:0,examples:6,groups:Object.fromEntries(groups.map(group=>[group,{loss,accuracy:0,examples:1}]))}),
    growth={kind:'ffn',add:1,featureRow:0,seed:7},grown=await C.growCausalLanguageAsync(source,growth),
    growthOptions={growth,learningRate:1,gradientStrategy:'domain-minnorm',gradientMask:'norm-growth'},
    expected=await C.trainCausalKnowledgeAsync(grown.model,guardTrain,{learningRate:1,gradientStrategy:'domain-minnorm',gradientMask:'norm-growth',
     growthBase:{ffn:source.language.ffn,layers:source.language.layers},validationExamples:wide});
   assert.ok(expected.afterLoss<expected.beforeLoss);
   for(const reject of [true,false]){
    const plan={schema:Q.CAUSAL_QUALIFICATION_SCHEMA,deferGuards:true,before:baseScore(reject?0:999),beforeAnchor:baseScore(999),
     anchors:Object.fromEntries(groups.map(group=>[group,999])),anchorIndices:[0,1,2,3,4,5],discoveryExamples:[],beforeDiscovery:null,retentionExamples:[]},
     reply=await request({op:'run',lane,resident:ref,kind:'causal-grow-train',data:encodeCausalWire({examples:guardTrain,validationExamples:wide,qualification:plan}),
      options:growthOptions,omitRejectedCandidate:true}),meta=decodeCausalWire(reply.result);
    assert.equal(meta.qualification.stoppedAt,reject?'WIDE_REJECTED':'DEFERRED');assert.equal(meta.updates,1);
    assert.ok(reply.previews.length>0,'Rejected proposals still carry observed real native coordinates');
    if(reject){assert.equal(reply.delta,null);assert.equal(meta.candidateDiscarded,true);}
    else{assert.ok(reply.delta);assert.equal(Object.hasOwn(meta,'candidateDiscarded'),false);
     const candidate=structuredClone(source),pages=new Map(candidate.tensor.memory.pages.map(p=>[p.index,p]));candidate.language=reply.delta.language;
     for(const page of reply.delta.pages)pages.set(page.index,{index:page.index,cells:decodeCausalWire(page.cells)});
     candidate.tensor.memory.pages=[...pages.values()].sort((a,b)=>a.index-b.index);assert.deepEqual(candidate,expected.model);
    }
   }
  }
  const scored=await request({op:'run',lane,resident:ref,kind:'causal-score',data:encodeCausalWire({examples:validationExamples}),options:{}}),
   metadata=decodeCausalWire(scored.result);
  assert.equal(scored.delta,null);assert.equal(Object.hasOwn(metadata,'model'),false);
  for(const key of ['status','loss','accuracy','examples','groups','scope'])assert.deepEqual(metadata[key],expectedScore[key]);
  assert.deepEqual(scored.resident,ref);assert.ok(scored.previews.length>0);
  const event=decodeCausalWire(scored.previews[0]);assert.equal(event.scoring,true);assert.equal(event.scoringLabel,'native knowledge');
  assert.equal(event.aiSteps,source.language.steps);assert.deepEqual(source,original);
  const quiet=await request({op:'run',lane,resident:ref,kind:'causal-score',data:encodeCausalWire({examples:validationExamples}),options:{},observe:false});
  assert.equal(Object.hasOwn(quiet,'previews'),false,'Unrequested geometry must not cross the pipe');
  await request({op:'release',lane});
 }
}finally{clearTimeout(outerTimer);lines.close();child.stdin.end();child.kill();await exited;}
""",timeout=30)


    def test_partial_arena_allocation_failure_reports_actual_peak_and_recovers(self):
        self.run_js(r"""
for(const config of [{width:8,layers:2,heads:2,ffn:8,context:8,factorRank:4},
 {width:8,layers:5,heads:2,ffn:13,context:8,factorRank:4}]){
const source=await nativeSource(config),original=structuredClone(source),reference=rawNative(source);runNative(reference);
const c=reference[2],N=c[7],bounds=[0,1].map(scoring=>native.boundProbe(Int32Array.of(3,c[0],c[3],c[2],c[1],N,N,1,scoring))),
 outputBytes=(N+6)*8,serialPeak=Math.max(...bounds.map(bound=>bound[1]*8));
function exactPeak(failedSlot,afterRows){
 let peak=serialPeak;
 for(const [scoring,count]of [[0,c[5]],[1,afterRows+c[6]]]){
  const [words,operands]=bounds[scoring],slotWords=Math.ceil(words/1024)*1024,
   workers=Math.min(native.workerCount(),count,Math.floor(1048576/slotWords));
  if(workers<2)continue;
  const acquired=failedSlot<0?workers*(outputBytes+operands*8):
   (failedSlot+1)*outputBytes+failedSlot*operands*8;
  peak=Math.max(peak,acquired);
 }
 return peak;
}
assert.ok(native.workerCount()>=2);
assert.equal(reference[5][N+12],exactPeak(-1,native.executionStats()[3]));
try{
 for(const failedSlot of [0,1]){
  native.arenaFault(failedSlot);
  const a=rawNative(source);runNative(a);
  assert.ok(native.arenaFault()[1]>0,'The scratch-only fault must exercise an actual worker arena allocation');
  assert.equal(a[5][N+12],exactPeak(failedSlot,native.executionStats()[3]),'Peak includes every successful output/arena allocation before fallback');
  if(failedSlot===1)assert.ok(a[5][N+12]>serialPeak,'Partially allocated workers contribute a real additional peak');
  assert.deepEqual(copyBits(a[5].slice(0,N+8)),copyBits(reference[5].slice(0,N+8)),'Fallback preserves all coefficients and scalar metrics exactly');
  assert.deepEqual(copyBits(a[5].slice(N+16)),copyBits(reference[5].slice(N+16)),'Fallback preserves all domain metrics exactly');
  assert.deepEqual(a[9],reference[9]);
  const again=rawNative(source);runNative(again);assertSameNativeOutputs(again,a);
 }
 native.arenaFault(-1);
 const recovered=rawNative(source);runNative(recovered);assertSameNativeOutputs(recovered,reference);
 assert.equal(recovered[5][N+12],reference[5][N+12]);assert.equal(native.arenaFault()[1],0);
 assert.deepEqual(source,original);
}finally{native.arenaFault(-1);}
}
native.close();
assert.equal(native.retainedBytes(),0);
""")

    def test_register_sequence_samples_latest_span_and_exact_maximum_capacity(self):
        self.run_js(r"""
for(const sizes of [[7,3,9,1],[1],[1,4,8,2,17],[257,4,3]])for(const base of [0,1,1023,134217728-sizes.reduce((a,b)=>a+b,0)*2]){
 const words=new Uint32Array(sizes.reduce((a,b)=>a+b,0)*2),edges=[0,0x80000000,0x00100000,0x3ff00000,0x7fefffff,0xffefffff];
 for(let i=0;i<words.length/2;i++){words[i*2]=(i*1597334677)>>>0;words[i*2+1]=edges[i%edges.length];}
 const original=words.slice(),result=native.sequenceProbe(words,Uint32Array.from(sizes),base),reuse=!!native.testRegisterReuse,
  lastWords=(reuse?sizes.at(-1):sizes.reduce((a,b)=>a+b,0))*2,highWords=(reuse?Math.max(...sizes):sizes.reduce((a,b)=>a+b,0))*2,
  sample=result.subarray(5,777),cells=result.subarray(777,777+words.length),values=result.subarray(777+words.length);
 assert.deepEqual(words,original);assert.deepEqual(values,original);
 assert.deepEqual(Array.from(result.subarray(0,5)),[lastWords,highWords,words.length,words.length,sizes.length]);
 assert.equal(sample[0],Math.min(256,lastWords));assert.equal(sample[2],lastWords);
 for(let i=0;i<sample[0];i++){
  const word=Math.floor(i*lastWords/sample[0]),source=reuse?words.length-lastWords+word:word,address=base+word,
   value=words[source],encoded=((((value&2047)+testSalt(address,0))&2047)|
    ((((((value>>>11)&2047)+testSalt(address,1))&2047)<<11))|((((value>>>22)+testSalt(address,2))&1023)<<22))>>>0;
  assert.equal(sample[4+i*3],address*4);assert.equal(sample[5+i*3],encoded);assert.equal(cells[word],encoded);
  assert.equal(sample[6+i*3],Math.floor(address/1024)%9);
 }
}
for(const [T,D,F,H,layers,K,A]of [[1,8,8,1,1,0,1],[32,64,256,32,4,100000,32],
 [32,64,256,32,1,1,1],[32,64,256,1,4,17,1],[2,8,9,4,1,100000,2]])for(const scoring of [0,1]){
 const bound=native.boundProbe(Int32Array.of(T,D,F,H,layers,100000,K,A,scoring)),Q=layers>1?T:A,
  maximum=2*Math.max(T*D,258*A,Q*F,H*Q*T,scoring?0:K);
 if(native.testRegisterReuse)assert.equal(bound[0],maximum);
 else assert.ok(bound[0]>=maximum);
}
""")


@unittest.skipUnless(os.name == 'nt' and fixture.NODE, 'Installed Windows MSVC and Node required')
class RelationCloudCausalRegisterReuseTests(RelationCloudCausalNativeTests):
    """The complete existing suite with only the owned scratch build switched."""
    reuse_registers=True


@unittest.skipUnless(os.name == 'nt' and fixture.NODE, 'Installed Windows MSVC and Node required')
class RelationCloudCausalRegisterReuseScalarTests(unittest.TestCase):
    """Bounded scalar admission, complete-result, liveness and recovery controls."""
    reuse_registers=True
    simd_codec=False
    setUpClass=classmethod(RelationCloudCausalNativeTests.setUpClass.__func__)
    tearDownClass=classmethod(RelationCloudCausalNativeTests.tearDownClass.__func__)
    run_js=RelationCloudCausalNativeTests.run_js
    test_complete_steps_and_growth=RelationCloudCausalNativeTests.test_private_multistep_trials_match_core_and_publish_only_final_candidate
    test_five_layers=RelationCloudCausalNativeTests.test_five_layer_shape_and_layer_growth_match_core_without_expanding_other_limits
    test_exact_bounds_and_arenas=RelationCloudCausalNativeTests.test_exact_row_bounds_and_worker_arenas_cover_context_layers_and_projection_tails
    test_partial_allocation_recovery=RelationCloudCausalNativeTests.test_partial_arena_allocation_failure_reports_actual_peak_and_recovers
    test_latest_span_and_capacity=RelationCloudCausalNativeTests.test_register_sequence_samples_latest_span_and_exact_maximum_capacity
    test_finite_bits=RelationCloudCausalNativeTests.test_bulk_register_span_preserves_finite_bits_and_fresh_canonical_cells
    test_callback_recovery=RelationCloudCausalNativeTests.test_pool_math_throw_and_nonfinite_results_drain_and_recover_without_publish
    test_direct_recovery=RelationCloudCausalNativeTests.test_direct_policy_checkpoints_drain_on_throw_reentry_detach_and_recover


NATIVE_GUARD_HARNESS=r"""
import {createRequire} from 'node:module';
import * as L from './qml/components/engine/RelationCloudCausalLanguage.js';
import {createNativeSession} from './native/cloud-causal/bridge.js';
const NATIVE_BINARY=__NATIVE_BINARY__,native=createRequire(import.meta.url)(NATIVE_BINARY),
 fields=['status','updates','examples','groups','beforeLoss','afterLoss','before','after','validation','gradNorm','activatedGrowthOutputs'];
async function nativeSource(config={width:8,layers:2,heads:2,ffn:8,context:8,factorRank:4}){
 return (await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),config)).model;
}
function sameNativeResult(actual,expected){for(const key of fields)assert.deepEqual(actual[key],expected[key],key);assert.deepEqual(actual.model,expected.model);}
function testSalt(word,axis){let x=(word+Math.imul(axis+1,0x9e3779b1))>>>0;x^=x>>>16;x=Math.imul(x,0x7feb352d)>>>0;x^=x>>>15;x=Math.imul(x,0x846ca68b)>>>0;x^=x>>>16;return x&(axis===2?1023:2047);}
function mathNative(op,values){for(let i=0;i<values.length;i++)values[i]=op===0?Math.exp(values[i]):Math.log(values[i]);}
function rawNative(source){
 const config=Object.fromEntries(['width','layers','heads','ffn','context','factorRank'].filter(k=>Object.hasOwn(source.language,k)).map(k=>[k,source.language[k]])),N=L.layout(config).parameterCount,
  packed=new Uint32Array(Math.ceil((source.language.offset+N)/2));
 for(let w=0;w<packed.length;w++){const page=source.tensor.memory.pages.find(p=>p.index===Math.floor(w/1024));packed[w]=page?page.cells[w%1024]:(testSalt(w,0)|(testSalt(w,1)<<11)|(testSalt(w,2)<<22))>>>0;}
 const infos=[],tokens=[];for(let i=0;i<8;i++){infos.push(tokens.length,4,2,1,i%2);tokens.push(L.BOS,97,98,97);}
 const T=3,head=config.width/config.heads,rc=T*head/2,rope=new Float64Array(rc*4);
 for(let t=0;t<T;t++)for(let i=0;i<head;i+=2){const angle=t*10000**(-i/head),at=t*head/2+i/2;rope[at]=Math.cos(angle);rope[rc+at]=Math.sin(angle);rope[2*rc+at]=Math.cos(-angle);rope[3*rc+at]=Math.sin(-angle);}
 return [packed,Uint16Array.from(tokens),Int32Array.from([config.width,config.layers,config.heads,config.ffn,config.factorRank??0,6,2,N,source.language.offset,T,2,1,...infos,1024*1024]),
  rope,new Float64Array(8192),new Float64Array(N+16+18).fill(-771),mathNative,new Uint8Array(N).fill(1),Float64Array.of(.1,1),new Uint32Array(packed.length).fill(0xdeadbeef),new Uint32Array(772).fill(0xabcdef98)];
}
const runNative=a=>native.batchV2(...a),outputIndices=[5,9,10],copyBits=x=>Buffer.from(x.buffer,x.byteOffset,x.byteLength).slice();
const snapshotOutputs=a=>outputIndices.map(i=>a[i]?.buffer instanceof ArrayBuffer?copyBits(a[i]):null);
function assertOutputsUnpublished(a,before,detached=-1){for(let n=0;n<outputIndices.length;n++){const i=outputIndices[n];if(i!==detached&&before[n])assert.deepEqual(copyBits(a[i]),before[n]);}}
function assertSameNativeOutputs(a,b){
 // Arithmetic, transition and read/write counts are deterministic. The row
 // versus domain schedule legitimately changes used high water/peak memory,
 // active workers and Math dispatch counts; these are bounded observations.
 const N=b[2][7],x=a[5].slice(),y=b[5].slice();
 for(const out of [x,y]){assert.ok(out[N+11]>0&&out[N+11]<=1048576);assert.ok(out[N+12]>0);assert.ok(out[N+13]>=1&&out[N+13]<=9);}
 x.fill(0,N+11,N+16);y.fill(0,N+11,N+16);
 const first=x.findIndex((v,i)=>!Object.is(v,y[i]));assert.equal(first,-1,'Native scalar differs at index '+first+' (header-relative '+(first-N)+'): '+x[first]+' vs '+y[first]);
 assert.deepEqual(copyBits(x),copyBits(y));assert.deepEqual(a[9],b[9]);
}
"""


def arena_allocation_fixture(raw):
    """Inject worker-arena OOM only into the existing owned scratch fixture."""
    include='#include <string.h>\n'
    arena='p->slots[i].arena = (double *)malloc(maximumOperands * sizeof(double));'
    if raw.count(include)!=1 or raw.count(arena)!=1:
        raise RuntimeError('Native arena allocation fixture anchors changed')
    return raw.replace(include,include+'static int testArenaFailure=-1,testArenaFailures;\n').replace(
        arena,'p->slots[i].arena = i == testArenaFailure ? (testArenaFailures++, (double *)0) : (double *)malloc(maximumOperands * sizeof(double));')


# Test-only entries appended in owned compiler scratch exercise production
# allocation and codec helpers, including arbitrary NaN payload bits without
# weakening the production finite-register admission rule.
CODEC_REFERENCE_PROBE=r"""
static NV nativeSequenceProbe(NE e,NI info){
  NV args[3],buffer,out;size_t argc=3,n[2],offset,bytes;void *data[2],*backing;
  int type;int32_t base;bool live;
  if(ng(e,info,&argc,args,0,0)||argc!=3||nInt32(e,args[2],&base)||base<0)return argumentError(e,"Invalid sequence reference");
  for(int i=0;i<2;i++)if(na(e,args[i],&type,n+i,data+i,&buffer,&offset)||type!=6||nIsBuffer(e,buffer,&live)||!live||nBuffer(e,buffer,&backing,&bytes))return argumentError(e,"Invalid sequence arrays");
  if(!n[0]||n[0]>16384||n[0]%2||!n[1]||n[1]>16||(uint64_t)base+n[0]>134217728)return argumentError(e,"Invalid sequence shape");
  uint32_t *sizes=(uint32_t*)data[1];size_t sum=0;
  for(size_t i=0;i<n[1];i++){if(!sizes[i]||sizes[i]>n[0]/2-sum)return argumentError(e,"Invalid sequence spans");sum+=sizes[i];}
  if(sum!=n[0]/2)return argumentError(e,"Invalid sequence total");
  double *values=(double*)malloc(n[0]*4);uint32_t *cells=(uint32_t*)calloc(n[0],4),*returned;
  if(!values||!cells){free(values);free(cells);return argumentError(e,"Sequence allocation failed");}
  memcpy(values,data[0],n[0]*4);
  if(nNewBuffer(e,(777+2*n[0])*4,(void**)&returned,&buffer)||nTyped(e,6,777+2*n[0],buffer,0,&out)){free(values);free(cells);return 0;}
  memset(returned,0,(777+2*n[0])*4);Run r={0};r.cells=cells;r.cellLimit=n[0];r.cellBaseWord=(uint32_t)base;r.sampleOutput=returned+5;
  if(setjmp(r.escape)){free(values);free(cells);return argumentError(e,"Nonfinite sequence span");}
  size_t first=0;for(size_t i=0;i<n[1];i++){r.phase=1+(int)(i%7);r.stage=1;geo(&r,values+first,sizes[i]);first+=sizes[i];}
  freeRow(&r);double stats[16]={0};finishNativeStatistics(&r,stats,0);
  returned[0]=(uint32_t)r.lastCellCount;returned[1]=(uint32_t)r.cellHighWater;returned[2]=(uint32_t)r.writes;returned[3]=(uint32_t)r.reads;returned[4]=(uint32_t)r.spanPasses;
  memcpy(returned+777,cells,n[0]*4);memcpy(returned+777+n[0],values,n[0]*4);free(values);free(cells);return out;
}
static NV nativeArenaFault(NE e,NI info){
  NV args[1],buffer,out;size_t argc=1;
  if(ng(e,info,&argc,args,0,0))return 0;
  if(argc){
    int32_t failedSlot;
    if(InterlockedCompareExchange(&nativeBusy,0,0)||nInt32(e,args[0],&failedSlot)||failedSlot< -1||failedSlot>=GG_NATIVE_MAX_WORKERS)
      return argumentError(e,"Arena fault controls require an idle fixture and a valid slot");
    testArenaFailure=failedSlot;testArenaFailures=0;
  }
  int32_t *values;if(nNewBuffer(e,8,(void**)&values,&buffer)||nTyped(e,5,2,buffer,0,&out))return 0;
  values[0]=testArenaFailure;values[1]=testArenaFailures;return out;
}
static NV nativeFiniteProbe(NE e,NI info){
  NV args[1],buffer,out;size_t argc=1,n,offset,bytes;void *data,*backing;
  int type;bool live;
  if(ng(e,info,&argc,args,0,0)||argc!=1||na(e,args[0],&type,&n,&data,&buffer,&offset)||
     type!=6||n>131072||n%2||nIsBuffer(e,buffer,&live)||!live||nBuffer(e,buffer,&backing,&bytes))
    return argumentError(e,"Invalid finite reference");
  double *values=(double*)malloc(n?n*4:8);if(!values)return argumentError(e,"Allocation failed");
  memcpy(values,data,n*4);const size_t count=n/2;uint32_t *returned;
  if(nNewBuffer(e,(2+2*count)*4,(void**)&returned,&buffer)||nTyped(e,6,2+2*count,buffer,0,&out)){free(values);return 0;}
  if(InterlockedCompareExchange(&nativeBusy,1,0)){free(values);return argumentError(e,"Finite reference is busy");}
  returned[0]=finiteSpan(values,count);bool previous=simdCodecEnabled;simdCodecEnabled=false;
  returned[1]=finiteSpan(values,count);simdCodecEnabled=previous;
  for(size_t i=0;i<count;i++){returned[2+i]=finiteD(values[i]);returned[2+count+i]=isfinite(values[i])?1:0;}
  InterlockedExchange(&nativeBusy,0);free(values);return out;
}
static NV nativeMathProbe(NE e,NI info){
  NV args[4],buffer,out;size_t argc=4,n[4],offset,bytes;void *data[4],*backing;
  int type;bool live;
  if(ng(e,info,&argc,args,0,0)||argc!=4)return argumentError(e,"Invalid math reference");
  for(int i=0;i<4;i++)if(na(e,args[i],&type,n+i,data+i,&buffer,&offset)||type!=(i==3?5:8)||
      nIsBuffer(e,buffer,&live)||!live||nBuffer(e,buffer,&backing,&bytes))return argumentError(e,"Invalid math arrays");
  if(n[3]!=5)return argumentError(e,"Invalid math dimensions");
  int32_t c[5];memcpy(c,data[3],sizeof(c));int ni=c[0],no=c[1],rank=c[2],rows=c[3],inputOnly=c[4];
  if(ni<1||ni>258||no<1||no>258||rank<0||rank>64||rank>ni||rank>no||rows<1||rows>32||inputOnly<0||inputOnly>1)
    return argumentError(e,"Invalid math shape");
  int off=0;Part p=rank?factor(ni,no,rank,&off):dense(ni,no,&off);
  if(n[0]!=(size_t)rows*ni||n[1]!=(size_t)rows*no||n[2]!=(size_t)off)return argumentError(e,"Invalid math lengths");
  size_t ny=(size_t)rows*no,nx=(size_t)rows*ni,span=ny+nx+off;double *values;
  if(nNewBuffer(e,span*16,(void**)&values,&buffer)||nTyped(e,8,span*2,buffer,0,&out))return 0;
  memset(values,0,span*16);double *reference=values,*actual=values+span,*transpose=(double*)calloc(off,8);
  if(!transpose)return argumentError(e,"Math allocation failed");
  for(int i=0;i<off;i++)reference[ny+nx+i]=actual[ny+nx+i]=(i%7-3)/256.0;
  const double *x=(double*)data[0],*dy=(double*)data[1],*w=(double*)data[2];
  int error=ggp_linear(x,w,reference,ni,no,rank,p.offset,p.left,p.right,rows,off)||
      ggp_backward(x,dy,w,reference+ny+nx,reference+ny,ni,no,rank,p.offset,p.left,p.right,rows,off);
  transposePart(w,transpose,p);
#if GG_NATIVE_SIMD_CODEC
  if(simdCodecEnabled)error=error||linearSpan(x,w,transpose,actual,p,rows,off)||
      backwardSpan(x,dy,w,transpose,actual+ny+nx,actual+ny,p,rows,off,inputOnly!=0);
  else
#endif
  {error=error||ggp_linear(x,w,actual,ni,no,rank,p.offset,p.left,p.right,rows,off)||
      ggp_backward(x,dy,w,actual+ny+nx,actual+ny,ni,no,rank,p.offset,p.left,p.right,rows,off);
    if(inputOnly)for(int i=0;i<off;i++)actual[ny+nx+i]=(i%7-3)/256.0;}
  if(inputOnly)for(int i=0;i<off;i++)reference[ny+nx+i]=(i%7-3)/256.0;
  free(transpose);if(error)return argumentError(e,"Math reference failed");return out;
}
static NV nativeTopologyProbe(NE e,NI info){
  NV args[1],buffer,out;size_t argc=1,n,offset,bytes;void *data,*backing;
  int type,logical=0,physical=0,groups=0;bool live;DWORD_PTR affinity=0;
  if(ng(e,info,&argc,args,0,0))return 0;
  if(!argc){DWORD_PTR system=0;if(!GetProcessAffinityMask(GetCurrentProcess(),&affinity,&system))return argumentError(e,"Affinity unavailable");physical=availablePhysicalCores(affinity);
    typedef WORD(WINAPI *GROUPCOUNT)(void);HMODULE kernel=GetModuleHandleW(L"kernel32.dll");GROUPCOUNT query=kernel?(GROUPCOUNT)GetProcAddress(kernel,"GetActiveProcessorGroupCount"):0;groups=query?query():0;}
  else{
    if(na(e,args[0],&type,&n,&data,&buffer,&offset)||type!=6||n<1||n>65||
       nIsBuffer(e,buffer,&live)||!live||nBuffer(e,buffer,&backing,&bytes))return argumentError(e,"Invalid topology reference");
    uint32_t *values=(uint32_t*)data;affinity=values[0];SYSTEM_LOGICAL_PROCESSOR_INFORMATION records[64]={0};
    for(size_t i=1;i<n;i++){records[i-1].Relationship=RelationProcessorCore;records[i-1].ProcessorMask=values[i];}
    physical=countAffinityCores(affinity,records,n-1);
  }
  for(DWORD_PTR bits=affinity;bits;bits>>=1)logical+=(int)(bits&1);
  size_t returned=argc?3:4;double *values;if(nNewBuffer(e,returned*8,(void**)&values,&buffer)||nTyped(e,8,returned,buffer,0,&out))return 0;
  values[0]=physical;values[1]=logical;values[2]=topologyWorkerBudget(logical,physical);if(!argc)values[3]=groups;return out;
}
static NV nativeBoundProbe(NE e,NI info){
  NV args[1],buffer,out;size_t argc=1,n,offset,bytes;void *data,*backing;
  int type;bool live;
  if(ng(e,info,&argc,args,0,0)||argc!=1||na(e,args[0],&type,&n,&data,&buffer,&offset)||
     type!=5||n!=9||nIsBuffer(e,buffer,&live)||!live||nBuffer(e,buffer,&backing,&bytes))
    return argumentError(e,"Invalid row bound reference");
  int32_t c[9];memcpy(c,data,sizeof(c));
  if(c[0]<1||c[0]>32||c[1]<2||c[1]>64||c[2]<8||c[2]>256||c[3]<1||c[3]>32||
     c[4]<1||c[4]>GG_NATIVE_MAX_LAYERS||c[5]<1||c[5]>100000||c[6]<0||c[6]>c[5]||c[7]<1||c[7]>c[0]||c[8]<0||c[8]>1)
    return argumentError(e,"Invalid row bound dimensions");
  double *values;if(nNewBuffer(e,16,(void**)&values,&buffer)||nTyped(e,8,2,buffer,0,&out))return 0;
  values[0]=(double)rowWordBound(c[0],c[1],c[2],c[3],c[4],c[6],c[7],c[8]);
  values[1]=(double)rowOperandBound(c[0],c[1],c[2],c[3],c[4],c[5],c[7],c[8]);return out;
}
static NV nativeSpanProbe(NE e,NI info){
  NV args[2],buffer,out;size_t argc=2,n,offset,bytes;void *data,*backing;
  int type;int32_t base;bool live;
  if(ng(e,info,&argc,args,0,0)||argc!=2||nInt32(e,args[1],&base)||base<0||
     na(e,args[0],&type,&n,&data,&buffer,&offset)||type!=6||n<2||n>131072||n%2||
     (uint64_t)base+n>134217728||nIsBuffer(e,buffer,&live)||!live||
     nBuffer(e,buffer,&backing,&bytes))return argumentError(e,"Invalid span reference");
  double *values=(double*)malloc(n*4);if(!values)return argumentError(e,"Allocation failed");
  memcpy(values,data,n*4);uint32_t *target;
  if(nNewBuffer(e,n*8,(void**)&target,&buffer)||nTyped(e,6,n*2,buffer,0,&out)){free(values);return 0;}
  Run r={0};r.cells=target;r.cellLimit=n;r.cellBaseWord=(uint32_t)base;
  if(setjmp(r.escape)==0)geo(&r,values,n/2);
  else{
    free(values);return argumentError(e,"Nonfinite register span");}
  memcpy(target+n,values,n*4);free(values);return out;
}
static NV nativeCodecProbe(NE e,NI info){
  NV args[2],buffer,out;size_t argc=2,n,offset,bytes;void *data,*backing;
  int type;int32_t base;bool live;
  if(ng(e,info,&argc,args,0,0)||argc!=2||nInt32(e,args[1],&base)||base<0||
     na(e,args[0],&type,&n,&data,&buffer,&offset)||type!=6||n<1||n>65536||
     (uint64_t)base+n>134217728||nIsBuffer(e,buffer,&live)||!live||
     nBuffer(e,buffer,&backing,&bytes))return argumentError(e,"Invalid codec reference");
  uint32_t *target;const uint32_t *source=(const uint32_t*)data;
  if(nNewBuffer(e,n*8,(void**)&target,&buffer)||nTyped(e,6,n*2,buffer,0,&out))return 0;
  size_t encoded=0,decoded=0;
#if GG_NATIVE_SIMD_CODEC
  if(simdCodecEnabled)for(;encoded+8<=n;encoded+=8)
    if(!encodeVerifyCells8(source+encoded,target+encoded,(uint32_t)base+(uint32_t)encoded))
      return argumentError(e,"Codec inverse mismatch");
#endif
  for(size_t i=encoded;i<n;i++)target[i]=cell(source[i],(uint32_t)base+(uint32_t)i);
#if GG_NATIVE_SIMD_CODEC
  if(simdCodecEnabled)for(;decoded+8<=n;decoded+=8)
    decodeCells8(target+decoded,target+n+decoded,(uint32_t)base+(uint32_t)decoded);
#endif
  for(size_t i=decoded;i<n;i++)target[n+i]=uncell(target[i],(uint32_t)base+(uint32_t)i);
  return out;
}
"""


def probe_native_causal_batch(checkpoint_path, *, rounds=5, round_number=1, _script=None, _profile=False, _direct_math=False, _simd_codec=None, _reuse_registers=None):
    """Compile source into owned scratch and run both full all/norm controls."""
    if os.name != 'nt' or not fixture.NODE:
        raise RuntimeError('Installed Windows MSVC and Node required')
    if type(rounds) is not int or not 1 <= rounds <= 8:
        raise ValueError('NATIVE_CAUSAL_PROBE_OPTIONS_INVALID')
    if type(round_number) is not int or not 0 <= round_number <= 65535:
        raise ValueError('NATIVE_CAUSAL_PROBE_OPTIONS_INVALID')
    raw=Path(checkpoint_path).read_bytes()
    if not 0 < len(raw) <= 16*1024**2:
        raise ValueError('NATIVE_CAUSAL_PROBE_SOURCE_BUDGET')
    began=time.perf_counter()
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        source=scratch.path/'causal.c'
        source.write_bytes((fixture.PROJECT/'native/cloud-causal/causal.c').read_bytes())
        model=scratch.path/'frozen.ggmodel';model.write_bytes(raw)
        binary=scratch.path/'causal.node'
        env=build_environment();env.update(TEMP=str(scratch.path),TMP=str(scratch.path))
        command=[build_tool('cl.exe',env),'/nologo','/O2','/MD','/TC','/fp:strict',
                 '/LD',str(source),
                 '/DGG_NATIVE_PROFILE='+str(int(_profile)),
                 *([] if _simd_codec is None else ['/DGG_NATIVE_SIMD_CODEC='+str(int(_simd_codec))]),
                 *([] if _reuse_registers is None else ['/DGG_NATIVE_REUSE_REGISTERS='+str(int(_reuse_registers))]),
                 '/Fo'+str(scratch.path/'causal.obj'),'/Fe'+str(binary),'/link',
                 '/IMPLIB:'+str(scratch.path/'causal.lib'),'/PDB:'+str(scratch.path/'causal.pdb')]
        compiled=subprocess.run(command,cwd=scratch.path,env=env,capture_output=True,text=True,
                                timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
        if compiled.returncode:
            raise RuntimeError((compiled.stdout+compiled.stderr)[-3000:])
        scratch.check_budget()
        script=_script or NATIVE_BATCH_PROBE
        if _direct_math:
            script=script.replace('createNativeSession(DLL,source)','createNativeSession(DLL,source,{directMath:true})')
        script=script.replace('DLL',json.dumps(str(binary))).replace('PATH',json.dumps(str(model)))
        script=script.replace('i<5;i++','i<'+str(rounds)+';i++')
        script=script.replace('round:1','round:'+str(round_number))
        result=subprocess.run([fixture.NODE,'--input-type=module'],input=script,cwd=fixture.PROJECT,
                              capture_output=True,text=True,encoding='utf-8',timeout=50)
        scratch.check_budget()
        if result.returncode:
            raise RuntimeError(result.stderr[-4000:])
        if len(result.stdout.encode('utf-8'))>64*1024:
            raise RuntimeError('NATIVE_CAUSAL_PROBE_SUMMARY_BUDGET')
        out=json.loads(result.stdout)
        out.update(seconds=time.perf_counter()-began,dllBytes=binary.stat().st_size,
                   compiler='Installed MSVC',directMath=bool(_direct_math),simdCodec=_simd_codec,flags=['/O2','/MD','/TC','/fp:strict','/LD'])
        return out


def probe_native_causal_session(checkpoint_path, *, rounds=3, round_number=1, _profile=False, _direct_math=False, _simd_codec=None, _reuse_registers=None):
    """Full V2 source/model/metrics/growth/preview/session ownership control."""
    return probe_native_causal_batch(checkpoint_path,rounds=rounds,round_number=round_number,_script=NATIVE_SESSION_PROBE,_profile=_profile,_direct_math=_direct_math,_simd_codec=_simd_codec,_reuse_registers=_reuse_registers)


def probe_native_causal_row_timeline(frozen_path, reference_binary, *, rounds=0, round_number=1):
    """Private PROFILE build; explicit already-frozen source, never user state.

    rounds=0 verifies complete parity and bounded timeline ownership only.
    Positive rounds require the caller's exclusive measurement window. Raw
    models, authored rows and timelines stay in the bounded Node process;
    only numeric aggregate summaries leave it. Scratch is always reclaimed.
    """
    if os.name != 'nt' or not fixture.NODE:
        raise RuntimeError('Installed Windows MSVC and Node required')
    if type(rounds) is not int or not 0 <= rounds <= 6 or type(round_number) is not int or not 0 <= round_number <= 65535:
        raise ValueError('NATIVE_CAUSAL_TIMELINE_OPTIONS_INVALID')
    frozen=Path(frozen_path).resolve(strict=True)
    reference=Path(reference_binary).resolve(strict=True)
    before=frozen.stat()
    if not 0 < before.st_size <= 16*1024**2 or reference.suffix.lower() != '.node':
        raise ValueError('NATIVE_CAUSAL_TIMELINE_SOURCE_INVALID')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        source=scratch.path/'causal.c'
        source.write_bytes((fixture.PROJECT/'native/cloud-causal/causal.c').read_bytes())
        binary=scratch.path/'timeline.node'
        env=build_environment();env.update(TEMP=str(scratch.path),TMP=str(scratch.path))
        command=[build_tool('cl.exe',env),'/nologo','/O2','/MD','/TC','/fp:strict',
                 '/DGG_NATIVE_PROFILE=1','/DGG_NATIVE_SIMD_CODEC=1','/LD',str(source),
                 '/Fo'+str(scratch.path/'causal.obj'),'/Fe'+str(binary),'/link',
                 '/IMPLIB:'+str(scratch.path/'causal.lib'),'/PDB:'+str(scratch.path/'causal.pdb')]
        compiled=subprocess.run(command,cwd=scratch.path,env=env,capture_output=True,text=True,
                                timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
        if compiled.returncode:
            raise RuntimeError((compiled.stdout+compiled.stderr)[-3000:])
        scratch.check_budget()
        script=NATIVE_ROW_TIMELINE_PROBE.replace('__DLL__',json.dumps(str(binary))).replace('__REFERENCE__',json.dumps(str(reference)))
        script=script.replace('__FROZEN__',json.dumps(str(frozen))).replace('__ROUNDS__',str(rounds)).replace('__ROUND__',str(round_number))
        result=subprocess.run([fixture.NODE,'--max-old-space-size=256','--input-type=module'],input=script,
            cwd=fixture.PROJECT,capture_output=True,text=True,encoding='utf-8',timeout=120,
            creationflags=subprocess.CREATE_NO_WINDOW)
        scratch.check_budget()
        if result.returncode:
            raise RuntimeError(result.stderr[-6000:])
        if len(result.stdout.encode('utf-8'))>128*1024:
            raise RuntimeError('NATIVE_CAUSAL_TIMELINE_SUMMARY_BUDGET')
        after=frozen.stat()
        if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):
            raise RuntimeError('NATIVE_CAUSAL_TIMELINE_SOURCE_CHANGED')
        return json.loads(result.stdout)


NATIVE_ROW_TIMELINE_PROBE = r"""
import assert from'node:assert/strict';import{createRequire}from'node:module';import{readFile}from'node:fs/promises';
import{isDeepStrictEqual}from'node:util';
import*as O from'./qml/components/engine/RelationCloudOmni.js';
import{unpackModel}from'./qml/components/engine/RelationCloudModelCodec.js';
import{createNativeSession}from'./native/cloud-causal/bridge.js';
const require=createRequire(import.meta.url),native=require(__DLL__),reference=require(__REFERENCE__),
 source=(await unpackModel(new Uint8Array(await readFile(__FROZEN__)))).model,
 control=createNativeSession(__REFERENCE__,source,{directMath:true}),profile=createNativeSession(__DLL__,source,{directMath:true}),
 rounds=__ROUNDS__,encoder=new TextEncoder(),summaries=[],statsKeys=['mathHostCallbacks','packedWrites','packedReads','spanPasses',
 'mathCalls','mathValues','stageWeightHalfwordObservations','changedCoefficients','trainAfterRows','projectedGradientCoefficients','trainWorkers','scoreWorkers'];
assert.equal(typeof native.rowTimeline,'function');assert.equal(reference.rowTimeline,undefined);
function exact(a,b){
 for(const key of ['status','updates','examples','groups','beforeLoss','afterLoss','before','after','validation','gradNorm','model','activatedGrowthOutputs','registerSample'])
  assert.ok(isDeepStrictEqual(a[key],b[key]),key+' exact parity');
 for(const key of statsKeys)assert.equal(a.native[key],b.native[key],key);
}
const quantile=(a,p)=>{const sorted=[...a].sort((a,b)=>a-b);return sorted.length?sorted[Math.floor((sorted.length-1)*p)]:0;},
 range=a=>({min:Math.min(...a),max:Math.max(...a)}),
 describe=rows=>({count:rows.length,T:rows.map(r=>encoder.encode(r.input+r.target).length),A:rows.map(r=>encoder.encode(r.target).length)});
function timeline(){
 const raw=native.rowTimeline();assert.ok(raw instanceof Float64Array&&raw.byteLength<=32768);
 const [version,count,dropped,fields,groupCount,duration]=raw;
 assert.equal(version,1);assert.equal(fields,12);assert.ok(count>=0&&count<=256);assert.equal(dropped,0);
 assert.equal(raw.length,6+count*fields);assert.ok(raw.every(Number.isFinite));
 const rows=Array.from({length:count},(_,i)=>Array.from(raw.subarray(6+i*fields,6+(i+1)*fields))),groups=[];
 for(let group=1;group<=groupCount;group++){
  const entries=rows.filter(r=>r[4]===group);assert.ok(entries.length);
  const lastQueued=Math.max(...entries.map(r=>r[0])),firstQueued=Math.min(...entries.map(r=>r[0])),
   lastDone=Math.max(...entries.map(r=>r[2])),events=[],ordered=[...entries].sort((a,b)=>(a[6]<0?-a[6]-1:a[6])-(b[6]<0?-b[6]-1:b[6]));
  let pendingIdle=0,blockedRows=0,maxBlocked=0,busy=0,maxConcurrency=0,current=0;
  for(let i=0;i<ordered.length;i++){const r=ordered[i];
   assert.ok(r[0]<=r[1]&&r[1]<=r[2]&&r[2]<=r[3]&&r[3]<=duration);
   if(i)assert.ok(ordered[i-1][3]<=r[3]);
   assert.ok(r[5]>=0&&r[5]<9&&r[11]>=0&&r[11]<=64);
   if(r[6]>=0)assert.ok(r[9]>=1&&r[9]<=32&&r[10]>=1&&r[10]<=r[9]);
   else assert.equal(r[9],0,'Domain task is not one row');
   const idle=r[11]>0?Math.max(0,Math.min(r[3],lastQueued)-r[2]):0;
   pendingIdle+=idle;maxBlocked=Math.max(maxBlocked,idle);blockedRows+=Number(idle>0);busy+=r[2]-r[1];
   events.push([r[1],1],[r[2],-1]);
  }
  for(const [,delta]of events.sort((a,b)=>a[0]-b[0]||a[1]-b[1])){current+=delta;maxConcurrency=Math.max(maxConcurrency,current);}
  groups.push({group,tasks:entries.length,domainTasks:entries.filter(r=>r[6]<0).length,
   stages:[...new Set(entries.map(r=>r[7]))],slots:new Set(entries.map(r=>r[5])).size,
   rowT:range(entries.map(r=>r[9])),rowA:range(entries.map(r=>r[10])),
   wallMs:lastDone-firstQueued,busySlotWallMs:busy,pendingDoneIdleSlotMs:pendingIdle,
   pendingDoneIdleCapacityFraction:pendingIdle/Math.max(Number.MIN_VALUE,(lastDone-firstQueued)*new Set(entries.map(r=>r[5])).size),
   blockedRows,maxBlockedMs:maxBlocked,maxConcurrentRowIntervals:maxConcurrency,
   dispatchDelayMs:entries.reduce((sum,r)=>sum+r[1]-r[0],0)});
 }
 raw.fill(-1);assert.notEqual(native.rowTimeline()[0],-1,'Snapshot must own its buffer');
 return {records:count,dropped,bytes:raw.byteLength,groups,aggregateProfileMs:Array.from(native.profile())};
}
try{
 for(const shape of ['prior24','live30']){
  const data=O.causalKnowledgeDataset(O.initSession(),{round:__ROUND__,context:source.language.context,examplesPerDomain:4,
   ...(shape==='live30'?{trainingSelection:'spread',progressiveStage:0,validationPerDomain:4,anchorValidation:true}:{})});
  assert.equal(data.train.length,shape==='live30'?30:24);assert.equal(data.validation.length,shape==='live30'?24:12);
  for(const mask of ['all','norm','norm-growth']){
   const kind=mask==='norm-growth'?'causal-grow-train':'causal-train',
    options={gradientStrategy:'domain-minnorm',gradientMask:mask,learningRate:.1,budgetMs:15000,
     ...(mask==='norm-growth'?{growth:{kind:'ffn',add:1}}:{})},
    run=session=>session.run(kind,{examples:data.train,validationExamples:data.validation},options),samples=[];
   const expected=await run(control),actual=await run(profile);exact(actual,expected);
   const proof=timeline();assert.ok(proof.records>0);assert.equal(proof.aggregateProfileMs.length,8);
   control.discard();profile.discard();
   for(let round=0;round<rounds;round++){
    let a,b,detail;
    if(round%2){b=await run(profile);detail=timeline();a=await run(control);}
    else{a=await run(control);b=await run(profile);detail=timeline();}
    exact(a,b);samples.push({controlKernelMs:a.nativeKernelMs,profileKernelMs:b.nativeKernelMs,
     controlSessionMs:a.cpuMs,profileSessionMs:b.cpuMs,...detail});control.discard();profile.discard();
   }
   summaries.push({shape,mask,exactCanonicalModelAndMetrics:true,exactWorkCounters:true,
    train:describe(data.train),validation:describe(data.validation),
    timeline:{records:proof.records,dropped:proof.dropped,bytes:proof.bytes},
    work:Object.fromEntries(statsKeys.map(k=>[k,actual.native[k]])),
    ...(rounds?{samples:rounds,median:Object.fromEntries(['controlKernelMs','profileKernelMs','controlSessionMs','profileSessionMs'].map(k=>[k,quantile(samples.map(s=>s[k]),.5)])),
     aggregateProfileMedianMs:Array.from({length:8},(_,i)=>quantile(samples.map(s=>s.aggregateProfileMs[i]),.5)),
     groups:proof.groups.map((group,i)=>({...Object.fromEntries(['group','tasks','domainTasks','stages','slots','rowT','rowA'].map(k=>[k,group[k]])),
      ...Object.fromEntries(['wallMs','busySlotWallMs','pendingDoneIdleSlotMs','pendingDoneIdleCapacityFraction','blockedRows','maxBlockedMs','maxConcurrentRowIntervals','dispatchDelayMs']
       .map(k=>[k,quantile(samples.map(s=>s.groups[i][k]),.5)]))}))}:{}),
   });
  }
 }
 assert.ok(isDeepStrictEqual(control.snapshot(),source));assert.ok(isDeepStrictEqual(profile.snapshot(),source));
 process.stdout.write(JSON.stringify({status:'PASS',sourceUnchanged:true,rounds,summaries,
  scope:'One frozen source, independent installed-control and PROFILE sessions; complete candidate/metric/work parity. Timelines contain only bounded numeric task intervals, no model/token/text data, and are reduced in RAM. Pending-DONE idle is clipped to real unassigned queue lifetime; slot-wall sums and overlapping aggregate CPU spans are not serial whole-job latency. Domain-task records are explicitly distinct from individual rows. Snapshot capacity<=32KiB; production PROFILE=0 has no timeline export/hooks/storage. No scheduler behavior change.'}));
}finally{control.close();profile.close();reference.close();native.close();}
"""


def probe_native_learning_directions(checkpoint_path=None, *, max_cases=768,
                                    rounds=(1, 2, 7, 16, 31, 37, 63, 97), rates=None):
    """Frozen-source proposals with the current stage0 controller's gates.

    Uses the checkpoint's rehearsal session and the installed verified native
    runtime. Every proposal has the original TRAIN labels, broader24/original12
    language panels, procedural discovery/retention, and (when shared) actual
    Core primary validation. Primary historical anchors start at the frozen
    head, as in a fresh controller; this cannot recover a running UI's private
    best-loss history. No proposal is adopted or written to the checkpoint.
    """
    from math import isfinite
    from backend.application_paths import STATE_ROOT
    from backend.game_engine_cloud_causal import native_binary
    if type(max_cases) is not int or not 1 <= max_cases <= 1024:
        raise ValueError('NATIVE_CAUSAL_QUALITY_PROBE_OPTIONS_INVALID')
    if (not isinstance(rounds, (tuple, list)) or not 1 <= len(rounds) <= 16
            or any(type(value) is not int or not 0 <= value <= 65535 for value in rounds)
            or len(set(rounds)) != len(rounds)):
        raise ValueError('NATIVE_CAUSAL_QUALITY_PROBE_OPTIONS_INVALID')
    if rates is not None and (not isinstance(rates, (tuple, list)) or not 1 <= len(rates) <= 16
            or any(type(value) not in (int, float) or not isfinite(value) or not 0 < value <= 1 for value in rates)
            or len(set(rates)) != len(rates)):
        raise ValueError('NATIVE_CAUSAL_QUALITY_PROBE_OPTIONS_INVALID')
    path=Path(checkpoint_path) if checkpoint_path else STATE_ROOT/'relation-clouds-models'/'geometric-checkpoint.ggmodel'
    before=path.stat()
    if not 0 < before.st_size <= 16*1024**2:
        raise ValueError('NATIVE_CAUSAL_PROBE_SOURCE_BUDGET')
    with path.open('rb') as stream:
        raw=stream.read(before.st_size+1)
    after=path.stat()
    if len(raw)!=before.st_size or (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):
        raise RuntimeError('NATIVE_CAUSAL_PROBE_SOURCE_CHANGED')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        frozen=scratch.path/'frozen.ggmodel';frozen.write_bytes(raw)
        node,binary=native_binary()
        program=NATIVE_LEARNING_DIRECTIONS_PROBE.replace('__DLL__',json.dumps(str(binary))).replace('__FILE__',json.dumps(str(frozen)))
        program=program.replace('__MAX_CASES__',str(max_cases))
        program=program.replace('__ROUNDS__',json.dumps(rounds)).replace('__RATES__',json.dumps(rates))
        result=subprocess.run([node,'--max-old-space-size=256','--input-type=module'],input=program,
            cwd=fixture.PROJECT,capture_output=True,text=True,encoding='utf-8',timeout=180,
            creationflags=subprocess.CREATE_NO_WINDOW)
        scratch.check_budget()
        if result.returncode:
            raise RuntimeError(result.stderr[-5000:])
        if len(result.stdout.encode('utf-8'))>128*1024:
            raise RuntimeError('NATIVE_CAUSAL_PROBE_SUMMARY_BUDGET')
        return json.loads(result.stdout)


def _existing_compass_native_binary(node):
    """Verify the existing source/Node-ABI cache; never call its build branch."""
    import ast
    import hashlib
    from backend.application_paths import STATE_ROOT
    source = (fixture.PROJECT/'native/cloud-causal/causal.c').read_bytes()
    if not 0 < len(source) <= 1024**2:
        return None
    tree = ast.parse((fixture.PROJECT/'backend/game_engine_cloud_causal.py').read_text(encoding='utf-8'))
    flags = next(ast.literal_eval(row.value) for row in tree.body if isinstance(row, ast.Assign)
                 and any(isinstance(target, ast.Name) and target.id == '_FLAGS' for target in row.targets))
    abi = subprocess.check_output([node, '-p',
        'JSON.stringify({abi:process.versions.modules,arch:process.arch,platform:process.platform})'],
        stderr=subprocess.DEVNULL, timeout=5, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).strip()
    if len(abi) > 1024:
        return None
    key = hashlib.sha256(source+b'\0'+abi+repr(flags).encode()).hexdigest()
    target = STATE_ROOT/'native/cloud-causal'/key[:24]/'causal.node'
    manifest = target.with_suffix('.json')
    if not target.is_file() or not manifest.is_file() or not 0 < target.stat().st_size <= 2*1024**2 or manifest.stat().st_size > 1024:
        return None
    try:
        record = json.loads(manifest.read_text(encoding='utf-8'))
        if record.get('source') == key and record.get('binary') == hashlib.sha256(target.read_bytes()).hexdigest():
            return target
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return None


def probe_native_factor_sweep(*, qwen4=False, chatgpt=False, ordinary=False):
    """Compare factor vs norm, Qwen4 vs none, or both teachers vs Qwen4.

    Explicit diagnostic only. Both branches start at the same in-memory
    checkpoint and continue on their own guarded, reloaded learner. No app
    checkpoint, model archive, user material or game state is written.
    In the joint comparison ordinary=True exercises all 17 rotating batches
    with the single-step request planner instead of three factor sweeps.
    """
    import stat
    from backend.application_paths import STATE_ROOT
    from backend.platform_files import secure_open
    if not all(type(flag) is bool for flag in (qwen4, chatgpt, ordinary)) or (chatgpt and not qwen4) or (ordinary and not chatgpt):
        raise ValueError('FACTOR_PROBE_TEACHER_INVALID')
    node = fixture.NODE
    binary = _existing_compass_native_binary(node) if node else None
    if not binary:
        raise RuntimeError('FACTOR_PROBE_INSTALLED_RUNTIME_REQUIRED')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        path = STATE_ROOT/'relation-clouds-models'/'geometric-checkpoint.ggmodel'
        with os.fdopen(secure_open(path, os.O_RDONLY), 'rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= 64*1024**2:
                raise ValueError('FACTOR_PROBE_SOURCE_BUDGET')
            payload = stream.read(before.st_size+1)
            after = os.fstat(stream.fileno())
            if len(payload) != before.st_size or before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
                raise RuntimeError('FACTOR_PROBE_SOURCE_CHANGED')
        script = NATIVE_FACTOR_SWEEP.replace('__DLL__', json.dumps(str(binary)))
        script = script.replace('__TEACHER__', json.dumps(qwen4))
        script = script.replace('__CHATGPT__', json.dumps(chatgpt))
        script = script.replace('__ORDINARY__', json.dumps(ordinary))
        result = subprocess.run([node, '--max-old-space-size=512', '--input-type=module', '-e', script],
            cwd=fixture.PROJECT, input=payload, capture_output=True, timeout=120,
            env=dict(os.environ, TEMP=str(scratch.path), TMP=str(scratch.path)), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode or len(result.stdout)>8192:
            raise RuntimeError('FACTOR_PROBE_FAILED')
        summary = json.loads(result.stdout)
        summary['scratchBytes'] = scratch.check_budget()['artifact_bytes']
    summary['scratchCleaned'] = not scratch.path.exists()
    return summary


NATIVE_FACTOR_SWEEP = r"""
import assert from'node:assert/strict';import{createRequire}from'node:module';
import*as C from'./qml/components/engine/RelationCloudGeometricComputer.js';
import*as L from'./qml/components/engine/RelationCloudCausalLanguage.js';
import*as O from'./qml/components/engine/RelationCloudOmni.js';
import*as P from'./qml/components/engine/RelationCloudTrainingPolicy.js';
import{unpackModel,packModel}from'./qml/components/engine/RelationCloudModelCodec.js';
import{createNativeSession}from'./native/cloud-causal/bridge.js';
const binary=__DLL__,chunks=[];for await(const chunk of process.stdin)chunks.push(chunk);
const entry=await unpackModel(new Uint8Array(Buffer.concat(chunks))),original=structuredClone(entry.model),
 guest=original.schema===C.GUEST_MODEL_SCHEMA,{files,...head}=entry.model,
 source=guest?await C.createGuestLearningViewAsync(entry.model):await C.cloneModelAsync(C.migrateModel(head)),
 replay=O.cloneSession(entry.learningState??O.initSession()),base=structuredClone(source),
 total=L.factorComponentCount(source.language),info=C.describe(source),began=performance.now();
assert.ok(total>0&&total<=1024&&source.sharedFeatures);
const compareTeacher=__TEACHER__,compareGPT=__CHATGPT__,ordinary=__ORDINARY__,
 batch=(round,qwen4=false,chatgpt=false,single=ordinary,chatgptRound=round)=>O.causalKnowledgeDataset(replay,{round,chatgpt,chatgptRound,
 qwen4:qwen4?(single?'one':'all'):undefined,context:source.language.context,examplesPerDomain:compareTeacher&&!single?2:4,
 trainingSelection:'spread',progressiveStage:0,validationPerDomain:4,anchorValidation:true}),
 fixed=batch(0),protectedInputs=new Set([...fixed.validation,...fixed.anchorValidation,...fixed.discoveryValidation].map(row=>row.input)),
 primaryReplay={...replay,materials:replay.materials.filter(material=>O.requiredSymbols({...replay,materials:[material]},
  {vocab:source.vocab,context:source.context}).length===0)},
 primaryData=await O.prepareDatasetAsync(primaryReplay,{vocab:source.vocab,context:source.context,maxExamples:64,trainRound:0}),
 primary=await C.evaluateAsync(source,primaryData.validation,{budgetMs:15000});
assert.equal(primary.status,'PASS');assert.ok(primary.metricsComplete&&primary.examples===64);
assert.equal(fixed.validation.length,24);assert.equal(fixed.anchorValidation.length,12);
assert.equal(fixed.discoveryValidation.length,6);assert.equal(fixed.discoveryRetentionValidation.length,0);
const open=model=>createNativeSession(binary,model,{directMath:true}),
 score=async(lane,examples)=>{const s=await lane.run('causal-score',{examples});assert.equal(s.status,'PASS');return s;};
// Qwen4 TRAIN only. For the joint comparison, use a separate new panel
// after the two runs. Answers from this panel never enter the learner.
const teacherBase=batch(0,false,false,false),augmented=compareTeacher?batch(0,true,false,false):null,
 teacher=augmented?augmented.train.splice(teacherBase.train.length):[];
if(compareTeacher){assert.equal(teacher.length,12);assert.deepEqual(augmented,teacherBase);}
assert.equal(new Set(teacher.map(r=>r.input)).size,teacher.length);
const unseen=compareGPT?[
 ['language','l',[['plural:fisk','fiskar'],['plural:skola','skolor'],['plural:rum','rum'],['plural:bok','böcker']]],
 ['arithmetic','a',[['räkna 7+6','13'],['räkna 18-7','11'],['räkna 8*4','32'],['räkna 45/5','9']]],
 ['logic','o',[['är 2<9?','ja'],['är 8>9?','nej'],['är 2 jämnt?','ja'],['är 8 udda?','nej']]],
 ['geometry','g',[['area 4x3','12'],['area 2x8','16'],['area 5x5','25'],['area 6x4','24']]],
 ['science','n',[['3 kg * 5 m/s²','15 N'],['4 m i cm','400'],['3 kg i g','3000'],['3 min i s','180']]],
 ['state','t',[['x=4;x+=7;x','11'],['x=8;x-=5;x','3'],['x=2;x*=4;x','8'],['x=5;x=3;x','3']]]
].flatMap(([group,key,pairs])=>pairs.map(([text,target])=>({group,input:'@'+key+':'+text+'=',target}))):[];
for(const row of unseen)protectedInputs.add(row.input);
const authored=compareGPT?Array.from({length:17},(_,round)=>O.causalKnowledgeDataset(O.initSession(),
 {round,chatgpt:true,context:source.language.context,examplesPerDomain:1}).train.filter((_,index)=>index%2===1)):[];
if(compareGPT){
 assert.equal(new Set(authored.flat().map(r=>r.input)).size,102);
 assert.ok(authored.flat().every(r=>!protectedInputs.has(r.input)));
}
async function report(model){
 const lane=open(model);
 try{
  const test=await score(lane,unseen);let loss=0,correct=0;
  for(const rows of authored){
   const s=await score(lane,rows);loss+=s.loss;correct+=Math.round(s.accuracy*rows.length);
  }
  return {trainLoss:loss/authored.length,trainCorrect:correct,testLoss:test.loss,testCorrect:Math.round(test.accuracy*unseen.length)};
 }finally{lane.close();}
}
async function run(factors,qwen4=false,chatgpt=false){
 let current=source,lane=open(current),planner=P.initialCausalSearch();
 try{
  let wide=await score(lane,fixed.validation),anchor=await score(lane,fixed.anchorValidation),discovery=await score(lane,fixed.discoveryValidation);
  const startLoss=wide.loss,startDiscovery=discovery.loss,initial=await packModel(current,{learningState:replay}),
   teacherBefore=compareTeacher?await score(lane,teacher):null,
   counts={rounds:0,nonzero:0,trainGains:0,accepted:0,changedCoefficients:0,changedProjectionEntries:factors?0:null};
  const attempts=ordinary?authored.length*P.AUTOMATIC_RATES.length:total*(compareGPT?3:1);
  for(let i=0;i<attempts;i++){
   const cycle=ordinary?i%P.AUTOMATIC_RATES.length:Math.floor(i/total),round=ordinary?i+1:compareTeacher?cycle:i,
    chatgptRound=ordinary?round:i+cycle,data=batch(round,qwen4,chatgpt,ordinary,chatgptRound);
   let gradientMask=factors?'factor-'+(i%total):'norm';
   if(ordinary){
    const request=P.planCausalRequest(planner,{balanced:true,factorized:true});
    planner=P.causalRequestStarted(planner,request);gradientMask=request.gradientMask;
   }
   if(chatgpt&&ordinary)assert.deepEqual(data.train.slice(0,24).filter((_,index)=>index%4===3),authored[round%authored.length]);
   if(chatgpt&&!ordinary)assert.deepEqual(data.train[12],authored[Math.floor(chatgptRound/6)%authored.length][chatgptRound%6]);
   if(qwen4)assert.deepEqual(data.train.slice(ordinary?-1:-12),ordinary?[teacher[round%teacher.length]]:teacher);
   assert.ok(data.train.length<=32);
   assert.deepEqual(data.validation,fixed.validation);assert.deepEqual(data.discoveryValidation,fixed.discoveryValidation);
   assert.ok(data.train.every(row=>!protectedInputs.has(row.input)));
   const result=await lane.run('causal-train',{examples:data.train,validationExamples:data.validation},
    {learningRate:P.AUTOMATIC_RATES[cycle],gradientStrategy:'domain-minnorm',gradientMask,trialSteps:1});
   assert.equal(result.status,'PASS');assert.equal(result.validation.status,'PASS');counts.rounds++;lane.discard();
   if(result.native.changedCoefficients)counts.nonzero++;
   if(result.afterLoss>=result.beforeLoss)continue;counts.trainGains++;
   if(result.validation.loss>wide.loss+1e-10||!P.causalKnowledgeRetention(wide,result.validation,null,{requireNonRegression:true}).accepted)continue;
   const candidate=result.model,next=open(candidate);
   try{
    const old=current.language.knowledgeAnchors??Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,anchor.groups[name].loss])),
     updated=await score(next,fixed.anchorValidation);
    if(!P.causalKnowledgeRetention(anchor,updated,old).accepted)continue;
    const d=await score(next,fixed.discoveryValidation);
    if(d.loss>discovery.loss+1e-10||discovery.accuracy===1&&d.accuracy!==1)continue;
    const tested=await C.evaluateAsync(candidate,primaryData.validation,{budgetMs:15000});
    assert.equal(tested.status,'PASS');assert.ok(tested.metricsComplete&&tested.examples===64);
    assert.deepEqual(tested.groupedMetrics,primary.groupedMetrics);assert.equal(tested.loss,primary.loss);assert.equal(tested.accuracy,primary.accuracy);
    await C.assertCausalWorkDeltaAsync(current,candidate,factors?{factorMask:gradientMask}:{});
    if(factors){
     const delta=C.causalFactorChanges(current,candidate,gradientMask);
     assert.equal(delta.coefficients,result.native.changedCoefficients);assert.ok(delta.entries>0);
     counts.changedProjectionEntries+=delta.entries;
    }
    candidate.language.knowledgeAnchors=Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>
     [name,Math.min(old[name],anchor.groups[name].loss,updated.groups[name].loss)]));
    const packed=await packModel(candidate,{learningState:replay}),restored=await unpackModel(packed.bytes);
    assert.deepEqual(restored.model,candidate);assert.deepEqual(restored.learningState,replay);
    current=restored.model;lane.close();lane=open(current);
    wide=result.validation;anchor=updated;discovery=d;counts.accepted++;counts.changedCoefficients+=result.native.changedCoefficients;
   }finally{next.close();}
  }
  assert.equal(current.language.steps,source.language.steps+counts.accepted);
  assert.equal((await score(lane,fixed.validation)).loss,wide.loss);
  const teacherAfter=compareTeacher?await score(lane,teacher):null;
  return {current,...counts,startLoss,loss:wide.loss,startDiscovery,discovery:discovery.loss,bytesBefore:initial.byteLength,
   ...(compareTeacher?{qwen4,teacherBefore:teacherBefore.loss,teacherAfter:teacherAfter.loss,
    teacherCorrect:Math.round(teacherAfter.accuracy*teacher.length)}:{}),
   bytesAfter:(await packModel(current,{learningState:replay})).byteLength};
 }finally{lane.close();}
}
try{
 const {current:joint,...factors}=await run(!ordinary,compareTeacher,compareGPT),
  {current:reference,...control}=await run(compareTeacher&&!ordinary,compareGPT);
 const transfer=compareGPT?{before:await report(source),both:await report(joint),qwenOnly:await report(reference)}:undefined;
 assert.deepEqual(source,base);assert.deepEqual(entry.model,original);
 console.log(JSON.stringify({steps:source.language.steps,parameters:info.language.parameterCount,projectionFactors:info.language.factorParameterCount,
  ...(ordinary?{ordinary:factors}:{factors}),transfer,...(compareGPT?{qwenOnly:control}:compareTeacher?{withoutTeacher:control}:{norm:control}),
  wallMs:performance.now()-began,checkpointWritten:false}));
}finally{if(guest)C.releaseGuestLearningView(source);createRequire(import.meta.url)(binary).close();}
"""


def probe_actual_checkpoint_compass_distillation(*, profile='full'):
    """One opt-in, RAM-only response/example-transfer trial; never adopt/save.

    The fixed teacher labels below come from compass arithmetic, not another
    downloaded model. Training/holdout are disjoint after actual byte encoding.
    The current stage0 controller's original knowledge/primary guards apply.
    A fresh frozen-head primary anchor cannot recover Main's private history.
    """
    import stat
    from backend.application_paths import STATE_ROOT
    from backend.platform_files import secure_open
    if type(profile) is not str or profile not in ('full', 'norm'):
        raise ValueError('COMPASS_PILOT_PROFILE_INVALID')
    if os.environ.get('GG_CAUSAL_COMPASS_PILOT') != '1':
        raise ValueError('COMPASS_PILOT_EXPLICIT_OPT_IN_REQUIRED')
    if os.environ.get('GG_CAUSAL_COMPASS_PROFILE', 'full') != profile:
        raise ValueError('COMPASS_PILOT_PROFILE_OPT_IN_MISMATCH')
    node = fixture.NODE
    if not node:
        raise RuntimeError('COMPASS_PILOT_NODE_UNAVAILABLE')
    began = time.monotonic()
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        checkpoint = STATE_ROOT/'relation-clouds-models'/'geometric-checkpoint.ggmodel'
        fd = secure_open(checkpoint, os.O_RDONLY)
        with os.fdopen(fd, 'rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= 64*1024**2:
                raise ValueError('COMPASS_PILOT_SOURCE_BUDGET')
            raw = stream.read(before.st_size+1)
            after = os.fstat(stream.fileno())
            identity = lambda value: (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns)
            if identity(before) != identity(after) or len(raw) != before.st_size:
                raise RuntimeError('COMPASS_PILOT_SOURCE_CHANGED_DURING_READ')
        binary = _existing_compass_native_binary(node)
        remaining = max(.001, 90-(time.monotonic()-began))
        program = COMPASS_DISTILLATION_PILOT.replace('__BINARY__', json.dumps(str(binary) if binary else None))
        program = program.replace('__PROFILE__', json.dumps(profile))
        program = program.replace('__BUDGET_MS__', str(max(1, int((remaining-2)*1000))))
        try:
            # Source bytes go directly through stdin. No staged model file or
            # model-store object is created, and no UI/runtime request is sent.
            result = subprocess.run([node, '--max-old-space-size=512', '--input-type=module', '-e', program],
                input=raw, cwd=fixture.PROJECT, capture_output=True, timeout=remaining,
                env=dict(os.environ, TEMP=str(scratch.path), TMP=str(scratch.path)),
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if len(result.stdout) > 32*1024 or len(result.stderr) > 32*1024:
                raise RuntimeError('COMPASS_PILOT_OUTPUT_BUDGET')
            if result.returncode:
                raise RuntimeError('COMPASS_PILOT_NODE_EXIT')
            summary = json.loads(result.stdout.decode('utf-8'))
        except subprocess.TimeoutExpired:
            summary = {'status':'INCONCLUSIVE', 'reason':'PROCESS_DEADLINE', 'guardsComplete':False,
                       'adopted':False, 'checkpointWritten':False}
        finally:
            del raw
        summary.update(stableSourceRead=True, checkpointBytes=before.st_size,
                       wholePilotMs=round((time.monotonic()-began)*1000, 3))
        budget = scratch.check_budget()
    summary['scratchCleaned'] = not scratch.path.exists()
    summary['scratchBytesAtFinalCheck'] = budget['artifact_bytes']
    return summary


COMPASS_DISTILLATION_PILOT = r"""
import assert from'node:assert/strict';import{isDeepStrictEqual}from'node:util';import{createRequire}from'node:module';
import*as C from'./qml/components/engine/RelationCloudGeometricComputer.js';
import*as L from'./qml/components/engine/RelationCloudCausalLanguage.js';
import*as O from'./qml/components/engine/RelationCloudOmni.js';
import*as P from'./qml/components/engine/RelationCloudTrainingPolicy.js';
import{unpackModel}from'./qml/components/engine/RelationCloudModelCodec.js';
import{createNativeSession}from'./native/cloud-causal/bridge.js';
// Assistant-authored offline labels: target relative to facing -> forward,
// right, back, left. The oracle below validates labels before any inference;
// it is never called by the learned predictor or used to select its answers.
const teacherTrainRaw=[['face n to n','f'],['face n to e','r'],['face s to s','f'],['face s to w','r'],
 ['face e to w','b'],['face e to n','l'],['face w to e','b'],['face w to s','l']],
 teacherHoldoutRaw=[['face n to s','b'],['face n to w','l'],['face s to n','b'],['face s to e','l'],
 ['face e to e','f'],['face e to s','r'],['face w to w','f'],['face w to n','r']],
 profile=__PROFILE__,
 plan=Object.freeze({profile,learningRate:profile==='norm'?.00625:.1,gradientStrategy:'domain-minnorm',gradientMask:profile==='norm'?'norm':'all',trialSteps:4,
  arms:2,totalUpdateLimit:8}),
 encoder=new TextEncoder(),began=performance.now(),deadline=began+__BUDGET_MS__,binary=__BINARY__,
 summary={status:'INCONCLUSIVE',teacher:'assistant-authored deterministic compass examples',
  plan,adopted:false,checkpointWritten:false,guardsComplete:false,
  scope:'One frozen saved learner; narrow response transfer on unseen compass pairs. No imported teacher coefficients, action-head/gameplay test, or live-head equivalence.'};
let entry=null,original=null,source=null,sourceCopy=null,replay=null,replayCopy=null,lease=null,lane=null,candidateLane=null,controlLane=null;
const opts=()=>({budgetMs:Math.min(15000,Math.max(.001,deadline-performance.now())),shouldCancel:()=>performance.now()>=deadline}),
 check=()=>assert.ok(performance.now()<deadline,'COMPASS_PILOT_BUDGET'),
 metric=value=>value?{loss:value.loss,accuracy:value.accuracy,examples:value.examples,
  groups:structuredClone(value.groups??value.groupedMetrics??{})}:null,
 encoded=row=>Array.from(Uint16Array.from([L.BOS,...encoder.encode(row.input),...encoder.encode(row.target)])).join(','),
 inputKey=row=>Array.from(encoder.encode(row.input)).join(','),
 oracle=input=>{const match=/^face ([nesw]) to ([nesw])$/.exec(input);assert.ok(match,'COMPASS_PILOT_ROW_INVALID');
  return'frbl'[('nesw'.indexOf(match[2])-'nesw'.indexOf(match[1])+4)%4];},
 openLane=model=>{
  if(binary){try{return{backend:'verified-installed-native',session:createNativeSession(binary,model,{directMath:true})};}
   catch(error){if(!['NATIVE_CAUSAL_SHAPE_UNSUPPORTED','NATIVE_CAUSAL_POSE_UNSAFE','NATIVE_CAUSAL_SCRATCH_CAPACITY',
    'NATIVE_CAUSAL_PACKED_MEMORY_REQUIRED'].includes(error?.message))throw error;}}
  const held=structuredClone(model);return{backend:'core-budget-fallback',session:{
   run:(kind,data,options)=>kind==='causal-score'?C.scoreCausalKnowledgeAsync(held,data.examples,options)
    :C.trainCausalKnowledgeAsync(held,data.examples,{...options,validationExamples:data.validationExamples}),
   snapshot:()=>structuredClone(held),discard:()=>true,close:()=>true}};
 },
 score=async(selected,rows)=>{if(!rows.length)return null;check();const result=await selected.session.run('causal-score',{examples:rows},opts());
  assert.equal(result.status,'PASS','COMPASS_PILOT_SCORE_BUDGET');assert.equal(result.examples,rows.length,'COMPASS_PILOT_SCORE_INCOMPLETE');return result;};
try{
 assert.ok(['full','norm'].includes(profile),'COMPASS_PILOT_PROFILE_INVALID');
 const chunks=[];for await(const chunk of process.stdin)chunks.push(chunk);
 const raw=Buffer.concat(chunks);assert.ok(raw.length>0&&raw.length<=64*1024*1024,'COMPASS_PILOT_SOURCE_BUDGET');
 entry=await unpackModel(new Uint8Array(raw),{shouldCancel:()=>performance.now()>=deadline});original=structuredClone(entry.model);
 if(entry.model.schema===C.GUEST_MODEL_SCHEMA){lease=await C.createGuestLearningViewAsync(entry.model,opts());source=lease;}
 else{const{files,...head}=entry.model;source=await C.cloneModelAsync(C.migrateModel(head),opts());}
 sourceCopy=structuredClone(source);assert.ok(source.language,'COMPASS_PILOT_LANGUAGE_REQUIRED');
 summary.baselineConformance={primaryApplicable:!!source.sharedFeatures,
  primaryHistoricalScope:'Frozen-source baseline; running UI private best-loss history is unavailable.'};
 assert.ok(source.sharedFeatures,'COMPASS_PILOT_SHARED_PRIMARY_REQUIRED');
 replay=O.cloneSession(entry.learningState??O.initSession());replayCopy=O.cloneSession(replay);
 const config=Object.fromEntries(['width','layers','heads','ffn','context',...(source.language.factorRank===undefined?[]:['factorRank'])].map(k=>[k,source.language[k]])),
  info=C.describe(source);
 summary.sourceShape={hidden:source.hidden,primaryContext:source.context,primarySteps:info.steps,
  language:{...config,steps:source.language.steps,parameters:L.layout(config).parameterCount},sharedConnected:info.sharedNetwork?.connected??false};
 for(const rows of[teacherTrainRaw,teacherHoldoutRaw]){
  assert.equal(rows.length,8);const actions={},facings={};for(const[input,target]of rows){
   assert.ok(input.length<=16);assert.equal(target,oracle(input),'COMPASS_PILOT_LABEL_INVALID');
   actions[target]=(actions[target]??0)+1;const facing=input.split(' ')[1];facings[facing]=(facings[facing]??0)+1;}
  assert.deepEqual(Object.values(actions).sort(),[2,2,2,2]);assert.equal(Object.keys(facings).length,4);
 }
 const teacherMaterial=teacherTrainRaw.map(([input,target])=>JSON.stringify({input:[...input],target})).join('\n'),
  admitted=O.addMaterial(O.initSession(),teacherMaterial,{vocab:source.vocab,context:source.context});
 assert.ok(admitted.admission.accepted&&admitted.admission.representable&&admitted.admission.acceptedExamples===8
  &&admitted.admission.evictedMaterials===0,'COMPASS_PILOT_MATERIAL_ADMISSION');
 const settings={context:source.language.context,examplesPerDomain:1,trainingSelection:'spread',progressiveStage:0,validationPerDomain:4,anchorValidation:true},
  fixed=O.causalKnowledgeDataset(replay,{...settings,round:0}),teacher=[];
 for(let round=0;round<8;round++){
  const packet=O.causalKnowledgeDataset(admitted.session,{...settings,round}),row=packet.train.find(row=>row.group==='replay');
  assert.ok(row,'COMPASS_PILOT_TEACHER_SAMPLE_MISSING');const[input,target]=teacherTrainRaw[round];
  assert.deepEqual(row,{group:'replay',input:'@r:'+input+'=',target},'COMPASS_PILOT_TEACHER_SAMPLE_CHANGED');teacher.push(row);
 }
 const holdout=teacherHoldoutRaw.map(([input,target])=>({group:'replay',input:'@r:'+input+'=',target})),
  {progressiveStage:unusedStage,...authoredSettings}=settings,
  authored=O.causalKnowledgeDataset(replay,{...authoredSettings,round:0}),
  originalTrain=authored.train.filter(row=>row.group!=='replay'),train=[...originalTrain,...teacher],
  protectedRows=[...fixed.validation,...fixed.anchorValidation,...(fixed.discoveryValidation??[]),...(fixed.discoveryRetentionValidation??[])],
  trainedInputs=new Set(train.map(inputKey)),trainedEncoded=new Set(train.map(encoded));
 assert.equal(originalTrain.length,6);assert.equal(new Set(originalTrain.map(row=>row.group)).size,6);assert.equal(train.length,14);
 assert.deepEqual(authored.validation,fixed.validation,'COMPASS_PILOT_ORIGINAL_PANEL_CHANGED');
 assert.deepEqual(authored.anchorValidation,fixed.anchorValidation,'COMPASS_PILOT_ORIGINAL_ANCHORS_CHANGED');
 assert.equal(new Set(teacher.map(encoded)).size,8);assert.equal(new Set(holdout.map(encoded)).size,8);
 assert.ok(holdout.every(row=>!trainedInputs.has(inputKey(row))&&!trainedEncoded.has(encoded(row))),'COMPASS_PILOT_HOLDOUT_OVERLAP');
 assert.ok(train.every(row=>!protectedRows.some(old=>inputKey(old)===inputKey(row))),'COMPASS_PILOT_KNOWLEDGE_OVERLAP');
 for(const row of[...train,...holdout])assert.ok(encoder.encode(row.input).length+encoder.encode(row.target).length<=source.language.context,'COMPASS_PILOT_CONTEXT_REQUIRED');
 assert.equal(fixed.validation.length,24);assert.equal(fixed.anchorValidation.length,12);
 assert.ok(fixed.curriculumCoverage?.supported===true&&fixed.discoveryValidation?.length===6
  &&fixed.discoveryRetentionValidation?.length===0,'COMPASS_PILOT_PROCEDURAL_GUARD_REQUIRED');
 summary.examples={teacherTrain:8,teacherHoldout:8,originalTrain:6,totalTrain:14,wide:24,anchor:12,
  discovery:fixed.discoveryValidation?.length??0,retention:fixed.discoveryRetentionValidation?.length??0,
  exactEncodedDisjoint:true,materialAdmission:true};
 lane=openLane(source);summary.backend=lane.backend;
 const teacherBefore=await score(lane,teacher),holdoutBefore=await score(lane,holdout);
 summary.teacherTrain={before:metric(teacherBefore)};summary.teacherHoldout={before:metric(holdoutBefore)};
 const before=await score(lane,fixed.validation),beforeAnchor=await score(lane,fixed.anchorValidation),
  beforeDiscovery=await score(lane,fixed.discoveryValidation??[]),beforeRetention=await score(lane,fixed.discoveryRetentionValidation??[]),
  anchors=source.language.knowledgeAnchors??Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,beforeAnchor.groups[name].loss])),
  primaryReplay={...replay,materials:replay.materials.filter(material=>O.requiredSymbols({...replay,materials:[material]},
   {vocab:source.vocab,context:source.context}).length===0)},
  primaryData=source.sharedFeatures?await O.prepareDatasetAsync(primaryReplay,{vocab:source.vocab,context:source.context,maxExamples:64,trainRound:0},
   {isCancelled:()=>performance.now()>=deadline}):null,
  primaryBefore=primaryData?await C.evaluateAsync(source,primaryData.validation,opts()):null;
 if(primaryBefore)assert.ok(primaryData.validation.count===64&&primaryBefore.status==='PASS'&&primaryBefore.metricsComplete===true
  &&primaryBefore.examples===primaryData.validation.count,'COMPASS_PILOT_PRIMARY_BUDGET');
 summary.examples.primary=primaryData?.validation.count??0;
 summary.baselineConformance={...summary.baselineConformance,persistedLanguageAnchors:!!source.language.knowledgeAnchors,
  historicalLanguageAnchors:{...anchors},languageAnchorGate:P.causalKnowledgeRetention(beforeAnchor,beforeAnchor,anchors),
  primaryBaselineComplete:!!primaryBefore&&primaryBefore.status==='PASS'&&primaryBefore.metricsComplete===true
   &&primaryBefore.examples===primaryData.validation.count,
  primaryBaselineSelfGate:primaryBefore?C.retentionCheck(primaryBefore,primaryBefore):null};
 summary.guardBefore={wide:metric(before),anchor:metric(beforeAnchor),discovery:metric(beforeDiscovery),retention:metric(beforeRetention),primary:metric(primaryBefore)};
 // Matched base-only control is an independent frozen-source arm, never a
 // candidate-selection/rate search. Holdout results do not alter this plan.
 const trainOptions=()=>({...opts(),learningRate:plan.learningRate,gradientStrategy:plan.gradientStrategy,
  gradientMask:plan.gradientMask,trialSteps:plan.trialSteps});
 check();const control=await lane.session.run('causal-train',{examples:originalTrain},trainOptions());
 assert.ok(control.status==='PASS'&&control.model&&control.updates===4,'COMPASS_PILOT_CONTROL_BUDGET');
 await C.assertCausalWorkDeltaAsync(source,control.model,{trialSteps:4,shouldCancel:()=>performance.now()>=deadline});
 controlLane=openLane(control.model);const controlTeacher=await score(controlLane,teacher),controlHoldout=await score(controlLane,holdout);
 summary.baseOnlyControl={updates:control.updates,trainExamples:6,fullWorkDelta:true,teacherTrain:metric(controlTeacher),teacherHoldout:metric(controlHoldout),
  holdoutLossChange:controlHoldout.loss-holdoutBefore.loss,holdoutAccuracyChange:controlHoldout.accuracy-holdoutBefore.accuracy};
 controlLane.session.close();controlLane=null;lane.session.discard();
 check();const trained=await lane.session.run('causal-train',{examples:train,validationExamples:fixed.validation},trainOptions());
 assert.ok(trained.status==='PASS'&&trained.model&&trained.updates===4,'COMPASS_PILOT_TRAIN_BUDGET');
 summary.training={updates:trained.updates,beforeLoss:trained.beforeLoss,afterLoss:trained.afterLoss,
  lossChange:trained.afterLoss-trained.beforeLoss,changedCoefficients:trained.native?.changedCoefficientWrites??trained.native?.changedCoefficients??null};
 candidateLane=openLane(trained.model);const teacherAfter=await score(candidateLane,teacher),holdoutAfter=await score(candidateLane,holdout);
 summary.teacherTrain.after=metric(teacherAfter);summary.teacherTrain.lossChange=teacherAfter.loss-teacherBefore.loss;
 summary.teacherHoldout.after=metric(holdoutAfter);summary.teacherHoldout.lossChange=holdoutAfter.loss-holdoutBefore.loss;
 summary.teacherHoldout.accuracyChange=holdoutAfter.accuracy-holdoutBefore.accuracy;
 const after=trained.validation;assert.ok(after?.status==='PASS'&&after.examples===24,'COMPASS_PILOT_WIDE_BUDGET');
 const afterAnchor=await score(candidateLane,fixed.anchorValidation),afterDiscovery=await score(candidateLane,fixed.discoveryValidation??[]),
  afterRetention=await score(candidateLane,fixed.discoveryRetentionValidation??[]),
  primaryAfter=primaryData?await C.evaluateAsync(trained.model,primaryData.validation,opts()):null;
 if(primaryAfter)assert.ok(primaryAfter.status==='PASS'&&primaryAfter.metricsComplete===true&&primaryAfter.examples===primaryData.validation.count,'COMPASS_PILOT_PRIMARY_BUDGET');
 summary.primaryScoresExactlyUnchanged=!!primaryBefore&&isDeepStrictEqual(metric(primaryBefore),metric(primaryAfter));
 if(profile==='norm')assert.ok(summary.primaryScoresExactlyUnchanged,'COMPASS_PILOT_NORM_PRIMARY_CHANGED');
 const wide=P.causalKnowledgeRetention(before,after,null,{requireNonRegression:true}),anchor=P.causalKnowledgeRetention(beforeAnchor,afterAnchor,anchors),
  discovery=!beforeDiscovery||afterDiscovery.loss<=beforeDiscovery.loss+1e-10&&(beforeDiscovery.accuracy!==1||afterDiscovery.accuracy===1),
  retention=!beforeRetention||afterRetention.accuracy===1,
  primary=!primaryBefore||C.retentionCheck(primaryBefore,primaryAfter).accepted&&primaryAfter.loss<=primaryBefore.loss+1e-10
   &&(primaryBefore.accuracy!==1||primaryAfter.accuracy===1);
 await C.assertCausalWorkDeltaAsync(source,trained.model,{trialSteps:4,shouldCancel:()=>performance.now()>=deadline});
 summary.guardAfter={wide:metric(after),anchor:metric(afterAnchor),discovery:metric(afterDiscovery),retention:metric(afterRetention),primary:metric(primaryAfter)};
 summary.guards={wide:wide.accepted&&after.loss<=before.loss+1e-10,wideRejected:wide.rejected,anchor:anchor.accepted,
  anchorRejected:anchor.rejected,discovery,retention,primary,fullWorkDelta:true};summary.guardsComplete=true;
 const safe=summary.guards.wide&&anchor.accepted&&discovery&&retention&&primary,
  fit=teacherAfter.loss<teacherBefore.loss,
  lossBetter=holdoutAfter.loss+1e-8<holdoutBefore.loss&&holdoutAfter.loss+1e-8<controlHoldout.loss,
  accuracyBetter=holdoutAfter.accuracy>holdoutBefore.accuracy&&holdoutAfter.accuracy>controlHoldout.accuracy;
 summary.evidence={trainFit:fit,holdoutLossBeatsBaselineAndControl:lossBetter,holdoutAccuracyBeatsBaselineAndControl:accuracyBetter,
  holdoutLossVsControl:holdoutAfter.loss-controlHoldout.loss,holdoutAccuracyVsControl:holdoutAfter.accuracy-controlHoldout.accuracy};
 summary.status='COMPLETE';summary.verdict=!safe?'REJECTED':fit&&lossBetter&&accuracyBetter?'USABLE_NARROW_RESPONSE_TRANSFER'
  :lossBetter?'PROBABILITY_SHIFT_ONLY':fit?'FIT_WITHOUT_TRANSFER':'NO_MEASURED_TRANSFER';
 summary.qualified=safe&&fit&&lossBetter&&accuracyBetter;
}catch(error){summary.status='INCONCLUSIVE';summary.reason=/^[A-Z][A-Z0-9_]{0,100}$/.test(error?.message??'')?error.message:'COMPASS_PILOT_EXECUTION_ERROR';}
finally{
 if(lane){summary.sessionUnchanged=isDeepStrictEqual(lane.session.snapshot(),sourceCopy);lane.session.discard();lane.session.close();}
 candidateLane?.session.close();controlLane?.session.close();
 if(sourceCopy)summary.sourceUnchanged=isDeepStrictEqual(source,sourceCopy);
 if(original)summary.originalCheckpointModelUnchanged=isDeepStrictEqual(entry.model,original);
 if(replayCopy)summary.replayUnchanged=isDeepStrictEqual(replay,replayCopy);
 if(lease)C.releaseGuestLearningView(lease);
 if(binary)try{createRequire(import.meta.url)(binary).close();}catch{}
 if([summary.sessionUnchanged,summary.sourceUnchanged,summary.originalCheckpointModelUnchanged,summary.replayUnchanged].some(value=>value===false)){
  summary.status='INCONCLUSIVE';summary.reason='COMPASS_PILOT_SOURCE_CHANGED';summary.qualified=false;}
 summary.wallMs=performance.now()-began;
}
let output=JSON.stringify(summary);if(Buffer.byteLength(output)>32768)output=JSON.stringify({status:'INCONCLUSIVE',reason:'COMPASS_PILOT_OUTPUT_BUDGET',adopted:false,checkpointWritten:false});
process.stdout.write(output);
"""


@unittest.skipUnless(os.environ.get('GG_CAUSAL_COMPASS_PILOT') == '1', 'Explicit RAM-only saved-learner compass pilot required')
class RelationCloudCausalCompassDistillationPilotTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('GG_CAUSAL_COMPASS_PROFILE', 'full') == 'full', 'Full compass profile requires its own opt-in')
    def test_one_actual_checkpoint_compass_response_trial_without_adoption(self):
        self._run_profile('full')

    @unittest.skipUnless(os.environ.get('GG_CAUSAL_COMPASS_PROFILE') == 'norm', 'Norm compass profile requires its own opt-in')
    def test_one_actual_checkpoint_compass_norm_response_trial_without_adoption(self):
        self._run_profile('norm')

    def _run_profile(self, profile):
        result = probe_actual_checkpoint_compass_distillation(profile=profile)
        self.assertIn(result['status'], ('COMPLETE', 'INCONCLUSIVE'))
        self.assertTrue(result['stableSourceRead'])
        self.assertTrue(result['scratchCleaned'])
        self.assertFalse(result['adopted'])
        self.assertFalse(result['checkpointWritten'])
        if result['status'] == 'COMPLETE':
            self.assertTrue(result['guardsComplete'])
            for name in ('sourceUnchanged', 'sessionUnchanged', 'originalCheckpointModelUnchanged', 'replayUnchanged'):
                self.assertTrue(result[name])
        print('Actual saved-learner compass response pilot: '+json.dumps(result, separators=(',', ':')), flush=True)


def probe_actual_checkpoint_open_teacher_distillation(*, growth=False, layer=False, qwen_factors=False):
    """One opt-in teacher-text trial; source bytes stay in private RAM only."""
    import stat
    from backend.application_paths import STATE_ROOT
    from backend.app_patch import LOADED_PATCH
    from backend.platform_files import secure_open
    if os.environ.get('GG_CAUSAL_OPEN_TEACHER_PILOT') != '1':
        raise ValueError('OPEN_TEACHER_EXPLICIT_OPT_IN_REQUIRED')
    if type(growth) is not bool or growth != (os.environ.get('GG_CAUSAL_OPEN_TEACHER_GROWTH') == '1'):
        raise ValueError('OPEN_TEACHER_GROWTH_OPT_IN_MISMATCH')
    if type(layer) is not bool or layer != (os.environ.get('GG_CAUSAL_OPEN_TEACHER_LAYER') == '1') or layer and not growth:
        raise ValueError('OPEN_TEACHER_LAYER_OPT_IN_MISMATCH')
    if (type(qwen_factors) is not bool or qwen_factors != (os.environ.get('GG_CAUSAL_QWEN_FACTORS') == '1')
            or qwen_factors and growth):
        raise ValueError('OPEN_TEACHER_FACTORS_OPT_IN_MISMATCH')
    node = fixture.NODE
    if not node:
        raise RuntimeError('OPEN_TEACHER_NODE_UNAVAILABLE')
    began = time.monotonic()
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve(), byte_cap=512*1024**2) as scratch:
        pack_path = fixture.PROJECT/'knowledge/datasets/geometric-teacher-seed.json'
        with pack_path.open('rb') as stream:
            pack_before = os.fstat(stream.fileno())
            if not stat.S_ISREG(pack_before.st_mode) or not 0 < pack_before.st_size <= 64*1024:
                raise ValueError('OPEN_TEACHER_PACK_BUDGET')
            seed = stream.read(pack_before.st_size+1)
            pack_after = os.fstat(stream.fileno())
        identity = lambda value: (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns)
        if identity(pack_before) != identity(pack_after) or len(seed) != pack_before.st_size:
            raise RuntimeError('OPEN_TEACHER_PACK_CHANGED')
        checkpoint = STATE_ROOT/'relation-clouds-models'/'geometric-checkpoint.ggmodel'
        fd = secure_open(checkpoint, os.O_RDONLY)
        with os.fdopen(fd, 'rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= 64*1024**2:
                raise ValueError('OPEN_TEACHER_SOURCE_BUDGET')
            raw = stream.read(before.st_size+1)
            after = os.fstat(stream.fileno())
            if identity(before) != identity(after) or len(raw) != before.st_size:
                raise RuntimeError('OPEN_TEACHER_SOURCE_CHANGED_DURING_READ')
        binary = _existing_compass_native_binary(node)
        remaining = max(.001, 90-(time.monotonic()-began))
        program = OPEN_TEACHER_DISTILLATION_PILOT.replace('__BINARY__', json.dumps(str(binary) if binary else None))
        program = program.replace('__BUDGET_MS__', str(max(1, int((remaining-2)*1000))))
        program = program.replace('__GROWTH__', json.dumps(growth))
        program = program.replace('__LAYER__', json.dumps(layer))
        program = program.replace('__QWEN_FACTORS__', json.dumps(qwen_factors))
        try:
            # The public seed and the single stable checkpoint read share a
            # length-delimited stdin pipe, never a staged model/cache file.
            result = subprocess.run([node, '--max-old-space-size=512', '--input-type=module', '-e', program],
                input=len(seed).to_bytes(4, 'little')+seed+raw, cwd=fixture.PROJECT,
                capture_output=True, timeout=remaining,
                env=dict(os.environ, TEMP=str(scratch.path), TMP=str(scratch.path)),
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if len(result.stdout) > 32*1024 or len(result.stderr) > 32*1024:
                raise RuntimeError('OPEN_TEACHER_OUTPUT_BUDGET')
            if result.returncode:
                raise RuntimeError('OPEN_TEACHER_NODE_EXIT')
            summary = json.loads(result.stdout.decode('utf-8'))
        except subprocess.TimeoutExpired:
            summary = {'status':'INCONCLUSIVE', 'reason':'PROCESS_DEADLINE',
                       'adopted':False, 'checkpointWritten':False, 'teacherHoldoutScored':False}
        finally:
            del raw, seed
        summary.update(sourceVersion=LOADED_PATCH.number, stableSourceRead=True,
                       checkpointBytes=before.st_size, datasetBytes=pack_before.st_size,
                       wholePilotMs=round((time.monotonic()-began)*1000, 3))
        budget = scratch.check_budget()
    summary['scratchCleaned'] = not scratch.path.exists()
    summary['scratchBytesAtFinalCheck'] = budget['artifact_bytes']
    return summary


OPEN_TEACHER_DISTILLATION_PILOT = r"""
import assert from'node:assert/strict';import{isDeepStrictEqual}from'node:util';import{createRequire}from'node:module';
import*as C from'./qml/components/engine/RelationCloudGeometricComputer.js';
import*as L from'./qml/components/engine/RelationCloudCausalLanguage.js';
import*as O from'./qml/components/engine/RelationCloudOmni.js';
import*as P from'./qml/components/engine/RelationCloudTrainingPolicy.js';
import{unpackModel,packModel}from'./qml/components/engine/RelationCloudModelCodec.js';
import{createNativeSession}from'./native/cloud-causal/bridge.js';
const encoder=new TextEncoder(),began=performance.now(),deadline=began+__BUDGET_MS__,binary=__BINARY__,growthMode=__GROWTH__,layerMode=__LAYER__,
 factors=__QWEN_FACTORS__,steps=factors?1:4,
 rates=[.1,.025,.00625,.0015625],profiles=factors?[]:layerMode?rates.map(learningRate=>({add:1,gradientMask:'norm-growth',learningRate}))
  :growthMode?[1,4].flatMap(add=>rates.map(learningRate=>({add,gradientMask:'norm-growth',learningRate})))
  :['norm','all'].flatMap(gradientMask=>rates.map(learningRate=>({gradientMask,learningRate}))),
 summary={status:'INCONCLUSIVE',adopted:false,checkpointWritten:false,candidateExported:false,teacherHoldoutScored:false,
  teacherHoldoutScoringStarted:false,teacherHoldoutPanelsScored:0,
  plan:{profiles:factors?null:profiles,growthMode,layerMode,...(growthMode?{growthKind:layerMode?'layer':'ffn',...(!layerMode?{featureRow:0}:{}),growthSeed:'Original source language.seed',nativeParameterLimit:100000}:{}),
   gradientStrategy:factors?['domain-minnorm','mean']:'domain-minnorm',trialSteps:steps,candidateUpdateLimit:factors?896:layerMode?16:32,matchedControlUpdateLimit:steps,
   studentFileLimit:4*1024*1024,selection:'Teacher TRAIN loss among complete old-guard-qualified candidates; fixed first tie.'},
  scope:'Qwen short-question holdout within one real inference batch; DeepSeek literal-response continuation with document-disjoint holdout. No full QA, teacher-quality, Doom or live-head equivalence claim.',profiles:[]};
let entry=null,original=null,source=null,sourceCopy=null,replay=null,replayCopy=null,lease=null,lane=null,selected=null,otherLane=null;
const check=()=>assert.ok(performance.now()<deadline,'OPEN_TEACHER_DEADLINE'),
 opts=()=>({budgetMs:Math.min(15000,Math.max(.001,deadline-performance.now())),shouldCancel:()=>performance.now()>=deadline}),
 metric=value=>value?{loss:value.loss,accuracy:value.accuracy,examples:value.examples,
  groups:structuredClone(value.groups??value.groupedMetrics??{})}:null,
 inputKey=row=>Array.from(encoder.encode(row.input)).join(','),
 encoded=row=>Array.from([L.BOS,...encoder.encode(row.input),...encoder.encode(row.target)]).join(','),
 openLane=model=>{
  if(binary){try{return{backend:'verified-installed-native',session:createNativeSession(binary,model,{directMath:true})};}
   catch(error){if(!['NATIVE_CAUSAL_SHAPE_UNSUPPORTED','NATIVE_CAUSAL_POSE_UNSAFE','NATIVE_CAUSAL_SCRATCH_CAPACITY',
    'NATIVE_CAUSAL_PACKED_MEMORY_REQUIRED'].includes(error?.message))throw error;}}
  const held=structuredClone(model);return{backend:'core-budget-fallback',session:{
   run:async(kind,data,options)=>{
    if(kind==='causal-score')return C.scoreCausalKnowledgeAsync(held,data.examples,options);
    if(kind==='causal-grow-train'){
     const{growth,...trainingOptions}=options,grown=await C.growCausalLanguageAsync(held,growth,opts());
     if(grown.status!=='PASS'||!grown.model)return{status:'BUDGET',model:null,updates:0};
     const result=await C.trainCausalKnowledgeAsync(grown.model,data.examples,{...trainingOptions,
      growthBase:{ffn:held.language.ffn,layers:held.language.layers},validationExamples:data.validationExamples});
     return{...result,growth:{...growth,beforeParameters:grown.beforeParameters,afterParameters:grown.afterParameters}};
    }
    return C.trainCausalKnowledgeAsync(held,data.examples,{...options,validationExamples:data.validationExamples});
   },
   snapshot:()=>structuredClone(held),discard:()=>true,close:()=>true}};
 },
 score=async(selectedLane,rows)=>{if(!rows.length)return null;check();const result=await selectedLane.session.run('causal-score',{examples:rows},opts());
  assert.ok(result.status==='PASS'&&result.examples===rows.length,'OPEN_TEACHER_SCORE_INCOMPLETE');return result;},
 rowOf=row=>({group:'replay',input:row.input,target:row.target});
try{
 const chunks=[];for await(const chunk of process.stdin)chunks.push(chunk);const envelope=Buffer.concat(chunks);
 assert.ok(envelope.length>=5,'OPEN_TEACHER_INPUT_REQUIRED');const seedBytes=envelope.readUInt32LE(0);
 assert.ok(seedBytes>0&&seedBytes<=65536&&envelope.length>seedBytes+4,'OPEN_TEACHER_PACK_BUDGET');
 const seed=JSON.parse(envelope.subarray(4,4+seedBytes).toString('utf8')),raw=envelope.subarray(4+seedBytes);
 assert.equal(seed.schema,'gg.geometric-teacher-seed.v1','OPEN_TEACHER_PACK_SCHEMA');
 assert.ok(Array.isArray(seed.sources)&&seed.sources.length===2,'OPEN_TEACHER_SOURCES_REQUIRED');
 const sourceIds=seed.sources.map(value=>value.id);assert.equal(new Set(sourceIds).size,2);
 // Pin the open model's declared FP8 deployment; Qwen3/Max are not substitutes.
 const qwenSource=seed.sources.find(value=>value.teacher==='Qwen/Qwen4-35B-A3B-FP8'),
  deepSeekSource=seed.sources.find(value=>value.teacher==='DeepSeek-V3-0324');
 assert.ok(qwenSource&&deepSeekSource,'OPEN_TEACHER_MODEL_PROVENANCE');
 assert.equal(qwenSource.deploymentAttestation?.level,'public-source-declared','OPEN_TEACHER_DEPLOYMENT_ATTESTATION');
 const allRows=[...seed.train,...seed.holdout],seenConversations=new Set(),seenTasks=new Set(),seenWindows=new Set();
 for(const row of allRows){
  assert.ok(sourceIds.includes(row.sourceId)&&typeof row.conversationId==='string'&&row.conversationId.length>0,'OPEN_TEACHER_ROW_PROVENANCE');
  const declared=seed.sources.find(value=>value.id===row.sourceId);assert.equal(row.teacher,declared.teacher);
  assert.ok(typeof row.studentPrefix==='string'&&/^[\x20-\x7e]{4,16}$/.test(row.studentPrefix)&&/^[\x20-\x7e]$/.test(row.target),'OPEN_TEACHER_BYTE_WINDOW');
  assert.equal(row.input,'@r:'+row.studentPrefix+'=');assert.match(row.documentHash,/^[a-f0-9]{64}$/,'OPEN_TEACHER_CONTENT_PROVENANCE');
  if(row.sourceId===qwenSource.id){assert.ok(Number.isInteger(row.taskIndex)&&row.taskIndex>=0&&row.taskIndex<24,'OPEN_TEACHER_TASK_INDEX');
   assert.equal(row.format,'short-qa');assert.ok(typeof row.question==='string'&&row.question.length>0&&row.question.length<=16,'OPEN_TEACHER_QUESTION_REQUIRED');
   assert.equal(row.studentPrefix,row.question.padStart(4,' '),'OPEN_TEACHER_QUESTION_CHANGED');
   assert.ok(!seenTasks.has(row.taskIndex),'OPEN_TEACHER_TASK_OVERLAP');seenTasks.add(row.taskIndex);}
  else{assert.equal(row.format,'literal-continuation');assert.equal(row.studentPrefix.length,16);
   assert.ok(row.extraction?.prefixBytes===16&&row.extraction?.targetBytes===1,'OPEN_TEACHER_EXTRACTION_REQUIRED');
   for(const name of['promptHash','responseHash'])assert.match(row[name],/^[a-f0-9]{64}$/,'OPEN_TEACHER_CONTENT_PROVENANCE');
   const conversation=row.sourceId+':'+row.conversationId;assert.ok(!seenConversations.has(conversation),'OPEN_TEACHER_CONVERSATION_OVERLAP');seenConversations.add(conversation);}
  assert.ok(!seenWindows.has(encoded(row)),'OPEN_TEACHER_WINDOW_OVERLAP');seenWindows.add(encoded(row));
 }
 const qwenTrain=seed.train.filter(row=>row.sourceId===qwenSource.id).sort((a,b)=>a.taskIndex-b.taskIndex),
  qwenHoldout=seed.holdout.filter(row=>row.sourceId===qwenSource.id).sort((a,b)=>a.taskIndex-b.taskIndex),
  deepSeekTrain=seed.train.filter(row=>row.sourceId===deepSeekSource.id),deepSeekHoldout=seed.holdout.filter(row=>row.sourceId===deepSeekSource.id);
 assert.ok(qwenTrain.length===12&&qwenHoldout.length===12&&deepSeekTrain.length===8&&deepSeekHoldout.length===4,'OPEN_TEACHER_SPLIT_COUNTS');
 assert.ok(qwenTrain.every(row=>row.taskIndex%2===0)&&qwenHoldout.every(row=>row.taskIndex%2===1),'OPEN_TEACHER_PREDECLARED_TASK_SPLIT');
 assert.equal(new Set([...qwenTrain,...qwenHoldout].map(row=>row.conversationId)).size,1,'OPEN_TEACHER_TRUE_SHARED_BATCH_REQUIRED');
 assert.equal(new Set([...qwenTrain,...qwenHoldout].map(row=>row.documentHash)).size,1,'OPEN_TEACHER_TRUE_SHARED_DOCUMENT_REQUIRED');
 for(const name of['responseHash','documentHash']){const training=new Set(deepSeekTrain.map(row=>row[name]));
  assert.ok(deepSeekHoldout.every(row=>!training.has(row[name])),'OPEN_TEACHER_DOCUMENT_OVERLAP');}
 const chosenTrain=factors?qwenTrain:[...[0,3,6,9].map(index=>qwenTrain[index]),...deepSeekTrain.slice(0,4)],chosenHoldout=[...qwenHoldout,...deepSeekHoldout];
 assert.equal(chosenTrain.length,factors?12:8);assert.equal(chosenHoldout.length,16);
 assert.ok(raw.length>0&&raw.length<=64*1024*1024,'OPEN_TEACHER_SOURCE_BUDGET');
 entry=await unpackModel(new Uint8Array(raw),{shouldCancel:()=>performance.now()>=deadline});original=structuredClone(entry.model);
 if(entry.model.schema===C.GUEST_MODEL_SCHEMA){lease=await C.createGuestLearningViewAsync(entry.model,opts());source=lease;}
 else{const{files,...head}=entry.model;source=await C.cloneModelAsync(C.migrateModel(head),opts());}
 sourceCopy=structuredClone(source);assert.ok(source.language&&source.sharedFeatures,'OPEN_TEACHER_CONNECTED_LANGUAGE_REQUIRED');
 replay=O.cloneSession(entry.learningState??O.initSession());replayCopy=O.cloneSession(replay);
 const config=Object.fromEntries(['width','layers','heads','ffn','context',...(source.language.factorRank===undefined?[]:['factorRank'])].map(k=>[k,source.language[k]])),info=C.describe(source);
 summary.sourceShape={hidden:source.hidden,primaryContext:source.context,primarySteps:info.steps,
  language:{...config,steps:source.language.steps,parameters:L.layout(config).parameterCount},sharedConnected:info.sharedNetwork?.connected??false};
 const teacherMaterial=chosenTrain.map(row=>JSON.stringify({input:[...row.studentPrefix],target:row.target})).join('\n'),
  admitted=O.addMaterial(O.initSession(),teacherMaterial,{vocab:source.vocab,context:source.context});
 assert.ok(admitted.admission.accepted&&admitted.admission.acceptedExamples===chosenTrain.length&&admitted.admission.evictedMaterials===0,'OPEN_TEACHER_MATERIAL_ADMISSION');
 const settings={context:source.language.context,examplesPerDomain:factors?2:3,trainingSelection:'spread',progressiveStage:0,validationPerDomain:4,anchorValidation:true},
  fixed=O.causalKnowledgeDataset(replay,{...settings,round:0}),teacher=[];
 for(let round=0;round<chosenTrain.length;round++){
  const row=O.causalKnowledgeDataset(admitted.session,{...settings,round}).train.find(row=>row.group==='replay');
  assert.deepEqual(row,rowOf(chosenTrain[round]),'OPEN_TEACHER_ADMITTED_BYTES_CHANGED');teacher.push(row);
 }
 const rehearsal=fixed.train.filter(row=>row.group!=='replay'),train=[...rehearsal,...teacher],holdout=chosenHoldout.map(rowOf),
  protectedRows=[...fixed.validation,...fixed.anchorValidation,...(fixed.discoveryValidation??[]),...(fixed.discoveryRetentionValidation??[])],
  trainedInputs=new Set(train.map(inputKey)),trainedEncoded=new Set(train.map(encoded));
 assert.equal(rehearsal.length,factors?18:24);assert.equal(train.length,factors?30:32);
 for(const group of O.CAUSAL_KNOWLEDGE_DOMAINS)assert.equal(rehearsal.filter(row=>row.group===group).length,settings.examplesPerDomain+1);
 assert.ok(holdout.every(row=>!trainedInputs.has(inputKey(row))&&!trainedEncoded.has(encoded(row))),'OPEN_TEACHER_HOLDOUT_OVERLAP');
 assert.ok(train.every(row=>!protectedRows.some(old=>inputKey(old)===inputKey(row))),'OPEN_TEACHER_GUARD_OVERLAP');
 for(const row of[...train,...holdout])assert.ok(encoder.encode(row.input).length+encoder.encode(row.target).length<=source.language.context,'OPEN_TEACHER_CONTEXT_REQUIRED');
 assert.ok(fixed.validation.length===24&&fixed.anchorValidation.length===12&&fixed.curriculumCoverage?.supported===true
  &&fixed.discoveryValidation?.length===6&&fixed.discoveryRetentionValidation?.length===0,'OPEN_TEACHER_ORIGINAL_GUARDS_REQUIRED');
 summary.examples={teacherTrain:teacher.length,teacherHoldout:16,qwenTrain:factors?12:4,qwenHoldout:12,deepSeekTrain:factors?0:4,deepSeekHoldout:4,
  qwenTrainPositions:factors?[...qwenTrain.keys()]:[0,3,6,9],rehearsal:rehearsal.length,totalTrain:train.length,wide:24,anchor:12,discovery:6,retention:0,
  sourceCount:2,qwenSplit:'predeclared even/odd questions within one shared batch',deepSeekSplit:'conversation/document-disjoint',
  exactEncodedDisjoint:true,admittedBytesExact:true};
 summary.teachers=seed.sources.map(value=>({teacher:value.teacher,dataset:value.dataset,config:value.config,license:value.license,
  ...(value===qwenSource?{deploymentModelAttestation:value.deploymentAttestation.level}:{} )}));
 lane=openLane(source);summary.backend=lane.backend;
 const teacherBefore=await score(lane,teacher),before=await score(lane,fixed.validation),beforeAnchor=await score(lane,fixed.anchorValidation),
  beforeDiscovery=await score(lane,fixed.discoveryValidation),anchors=source.language.knowledgeAnchors??Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(name=>[name,beforeAnchor.groups[name].loss])),
  primaryReplay={...replay,materials:replay.materials.filter(material=>O.requiredSymbols({...replay,materials:[material]},
   {vocab:source.vocab,context:source.context}).length===0)},
  primaryData=await O.prepareDatasetAsync(primaryReplay,{vocab:source.vocab,context:source.context,maxExamples:64,trainRound:0},
   {isCancelled:()=>performance.now()>=deadline}),primaryBefore=await C.evaluateAsync(source,primaryData.validation,opts());
 assert.ok(primaryData.validation.count===64&&primaryBefore.status==='PASS'&&primaryBefore.metricsComplete===true&&primaryBefore.examples===64,'OPEN_TEACHER_PRIMARY_INCOMPLETE');
 summary.examples.primary=64;summary.teacherTrainBefore=metric(teacherBefore);
 summary.baselineConformance={persistedLanguageAnchors:!!source.language.knowledgeAnchors,historicalLanguageAnchors:{...anchors},
  languageAnchorGate:P.causalKnowledgeRetention(beforeAnchor,beforeAnchor,anchors),primaryBaselineComplete:true,
  primaryBaselineSelfGate:C.retentionCheck(primaryBefore,primaryBefore),
  primaryHistoricalScope:'Frozen saved-source baseline; running UI private best-loss history is unavailable.'};
 summary.guardBefore={wide:metric(before),anchor:metric(beforeAnchor),discovery:metric(beforeDiscovery),primary:metric(primaryBefore)};
 check();const packedBefore=await packModel(source,{learningState:replay,shouldCancel:()=>performance.now()>=deadline});
 summary.studentBytes={before:packedBefore.byteLength,scope:'Compact student plus unchanged original rehearsal; excludes guest CPU/RAM/files.'};
 if(factors){
  const count=L.factorComponentCount(config);
  assert.ok(count>0&&count*2<=summary.plan.candidateUpdateLimit,'OPEN_TEACHER_FACTOR_BUDGET');
  summary.plan.pairs=count;summary.plan.learningRate=.1;
  for(const gradientStrategy of summary.plan.gradientStrategy)for(let i=0;i<count;i++)
   profiles.push({gradientMask:'factor-'+i,gradientStrategy,learningRate:summary.plan.learningRate});
 }
 const growthOf=profile=>growthMode?{kind:layerMode?'layer':'ffn',add:profile.add,...(!layerMode?{featureRow:0}:{}),seed:source.language.seed}:null,
  trainOptions=profile=>({...opts(),learningRate:profile.learningRate,gradientMask:profile.gradientMask,
   gradientStrategy:profile.gradientStrategy??'domain-minnorm',trialSteps:steps,...(growthMode?{growth:growthOf(profile)}:{})}),
  workOptions=(profile,result)=>({trialSteps:steps,shouldCancel:()=>performance.now()>=deadline,...(factors?{factorMask:profile.gradientMask}:{}),
   ...(growthMode?{growth:growthOf(profile),activatedGrowthOutputs:result.activatedGrowthOutputs}:{})});
 for(const profile of profiles){
  check();const record={...profile,updates:0,guards:{wide:null,anchor:null,discovery:null,retention:null,primary:null,fullWorkDelta:null},guardsComplete:false,qualified:false};
  summary.profiles.push(record);lane.session.discard();
  if(growthMode){const capacity=C.planCausalGrowth(source,growthOf(profile),{maxGeometryBytes:4*1024*1024,maxEstimatedArrayBytes:64*1024*1024}),
   packedUpper=capacity.candidateGeometryBytesUpper===null?null:packedBefore.byteLength
    +Math.max(0,capacity.candidateGeometryBytesUpper-capacity.sourceGeometryBytes)+4096;
   record.capacity={status:capacity.status,reason:capacity.reason,beforeParameters:capacity.beforeParameters,
    afterParameters:capacity.afterParameters,estimatedArrayBytes:capacity.estimatedArrayBytes,packedBytesUpper:packedUpper};
   if(capacity.status!=='PASS'||capacity.afterParameters>100000||packedUpper>4*1024*1024){
    record.reason=capacity.status!=='PASS'?capacity.reason:capacity.afterParameters>100000?'NATIVE_PARAMETER_LIMIT':'PACKED_STUDENT_SIZE_LIMIT';continue;}}
  let trained;try{trained=await lane.session.run(growthMode?'causal-grow-train':'causal-train',
   {examples:train,validationExamples:fixed.validation},trainOptions(profile));}
  catch(error){if(growthMode&&['GEOMETRIC_LANGUAGE_GROWTH_OCCUPIED','GEOMETRIC_LANGUAGE_OVERLAP','NATIVE_CAUSAL_SHAPE_UNSUPPORTED',
   'NATIVE_CAUSAL_SCRATCH_CAPACITY','CAUSAL_EXECUTION_PARAMETER_LIMIT','CAUSAL_PARAMETER_CAPACITY'].includes(error?.message)){
    record.reason=error.message;continue;}throw error;}
  if(trained.status!=='PASS'||!trained.model||trained.updates!==steps){record.reason='TRAIN_INCOMPLETE';throw new Error('OPEN_TEACHER_SEARCH_INCOMPLETE');}
  record.updates=trained.updates;record.trainBeforeLoss=trained.beforeLoss;record.trainAfterLoss=trained.afterLoss;
  record.changedCoefficientWrites=trained.native?.changedCoefficientWrites??trained.native?.changedCoefficients??null;
  if(growthMode){assert.ok(Number.isInteger(trained.activatedGrowthOutputs)&&trained.activatedGrowthOutputs>=0,'OPEN_TEACHER_GROWTH_ACTIVATION_RECEIPT');
   const nextConfig=Object.fromEntries(Object.keys(config).map(key=>[key,trained.model.language[key]]));
   record.afterParameters=L.layout(nextConfig).parameterCount;record.addedParameters=record.afterParameters-L.layout(config).parameterCount;
   record.activatedGrowthOutputs=trained.activatedGrowthOutputs;assert.equal(record.afterParameters,record.capacity.afterParameters);}
  const wide=trained.validation;assert.ok(wide?.status==='PASS'&&wide.examples===24,'OPEN_TEACHER_WIDE_INCOMPLETE');
  const wideGate=P.causalKnowledgeRetention(before,wide,null,{requireNonRegression:true});
  record.guards.wide=wideGate.accepted&&wide.loss<=before.loss+1e-10;record.wideRejected=wideGate.rejected;
  if(factors){
   if(!(trained.afterLoss<trained.beforeLoss&&record.guards.wide))continue;
   record.delta=C.causalFactorChanges(source,trained.model,profile.gradientMask);
   if(!record.delta.coefficients||!record.delta.entries)continue;
  }
  await C.assertCausalWorkDeltaAsync(source,trained.model,workOptions(profile,trained));record.guards.fullWorkDelta=true;
  otherLane=openLane(trained.model);const fit=await score(otherLane,teacher);record.teacherTrain=metric(fit);
  record.fit=fit.loss<teacherBefore.loss&&trained.afterLoss<trained.beforeLoss&&(!growthMode||trained.activatedGrowthOutputs>0);
  if(record.guards.wide){
   const next=await score(otherLane,fixed.anchorValidation),gate=P.causalKnowledgeRetention(beforeAnchor,next,anchors);
   record.guards.anchor=gate.accepted;record.anchorRejected=gate.rejected;
   if(gate.accepted){
    const discovery=await score(otherLane,fixed.discoveryValidation);
    record.guards.discovery=discovery.loss<=beforeDiscovery.loss+1e-10&&(beforeDiscovery.accuracy!==1||discovery.accuracy===1);
    record.guards.retention=true;
    if(record.guards.discovery){
     const primary=await C.evaluateAsync(trained.model,primaryData.validation,opts());
     assert.ok(primary.status==='PASS'&&primary.metricsComplete===true&&primary.examples===64,'OPEN_TEACHER_PRIMARY_INCOMPLETE');
     const gate=C.retentionCheck(primaryBefore,primary);record.primaryRejected=gate.rejected;
     record.guards.primary=gate.accepted&&primary.loss<=primaryBefore.loss+1e-10&&(primaryBefore.accuracy!==1||primary.accuracy===1);
     if(profile.gradientMask==='norm')assert.ok(isDeepStrictEqual(metric(primaryBefore),metric(primary)),'OPEN_TEACHER_NORM_PRIMARY_CHANGED');
    }
   }
  }
  record.guardsComplete=Object.values(record.guards).every(value=>typeof value==='boolean');
  record.qualified=record.fit&&record.guardsComplete&&Object.values(record.guards).every(value=>value);
  if(record.qualified&&(!selected||fit.loss<selected.teacherTrain.loss))selected={profile,model:trained.model,teacherTrain:fit,
   ...(growthMode?{addedParameters:record.addedParameters,activatedGrowthOutputs:trained.activatedGrowthOutputs}:{})};
  otherLane.session.close();otherLane=null;lane.session.discard();
 }
 summary.candidateUpdates=summary.profiles.reduce((sum,row)=>sum+row.updates,0);assert.ok(summary.candidateUpdates<=summary.plan.candidateUpdateLimit);
 summary.candidatesTested=summary.profiles.length;summary.fitCandidates=summary.profiles.filter(row=>row.fit).length;
 summary.guardQualifiedCandidates=summary.profiles.filter(row=>row.qualified).length;
 if(!selected){summary.status='COMPLETE';summary.verdict='NO_SAFE_CANDIDATE';summary.qualified=false;}
 else{
  summary.selectedProfile={...selected.profile,...(growthMode?{growth:growthOf(selected.profile),
   addedParameters:selected.addedParameters,activatedGrowthOutputs:selected.activatedGrowthOutputs}:{})};
  // The heldout panel is first opened only after this immutable TRAIN/guard
  // selection. Neither its targets nor its scores select a profile/rate.
  lane.session.discard();const control=await lane.session.run(growthMode?'causal-grow-train':'causal-train',
   {examples:rehearsal},trainOptions(selected.profile));
  assert.ok(control.status==='PASS'&&control.model&&control.updates===steps,'OPEN_TEACHER_CONTROL_INCOMPLETE');
  await C.assertCausalWorkDeltaAsync(source,control.model,workOptions(selected.profile,control));
  summary.teacherHoldoutScoringStarted=true;
  const scoreHoldout=async selectedLane=>{const out={};for(const[name,rows]of[['qwen',qwenHoldout],['deepSeek',deepSeekHoldout]]){
   out[name]=await score(selectedLane,rows.map(rowOf));summary.teacherHoldoutPanelsScored++;}return out;};
  otherLane=openLane(control.model);
  if(factors)summary.qwenTrain={before:metric(teacherBefore),control:metric(await score(otherLane,teacher)),after:metric(selected.teacherTrain)};
  const controlHoldout=await scoreHoldout(otherLane);otherLane.session.close();otherLane=null;
  const holdoutBefore=await scoreHoldout(lane);otherLane=openLane(selected.model);const holdoutAfter=await scoreHoldout(otherLane);
  otherLane.session.close();otherLane=null;summary.teacherHoldoutScored=true;
  summary.teacherHoldout=Object.fromEntries(['qwen','deepSeek'].map(name=>[name,
   {before:metric(holdoutBefore[name]),control:metric(controlHoldout[name]),after:metric(holdoutAfter[name])}]));
  summary.baseOnlyControl={...selected.profile,updates:steps,trainExamples:rehearsal.length,fullWorkDelta:true,...(growthMode?{
   growth:growthOf(selected.profile),activatedGrowthOutputs:control.activatedGrowthOutputs,sameGrownArchitecture:true}:{})};
  let admittedReplay=null,admission;try{const result=O.addMaterial(replay,teacherMaterial,{vocab:source.vocab,context:source.context});
   admittedReplay=result.session;
   admission={accepted:result.admission.accepted,evictedMaterials:result.admission.evictedMaterials,bytes:result.admission.bytes,
    allOriginalMaterialsPreserved:replay.materials.every(material=>result.session.materials.some(next=>isDeepStrictEqual(next,material)))};}
  catch(error){admission={accepted:false,evictedMaterials:null,allOriginalMaterialsPreserved:false,reason:/^[A-Z_]{1,100}$/.test(error?.message??'')?error.message:'MATERIAL_ADMISSION_FAILED'};}
  summary.teacherReplayAdmission=admission;
  if(admission.accepted&&admission.evictedMaterials===0&&admission.allOriginalMaterialsPreserved){
   const packed=await packModel(selected.model,{learningState:admittedReplay,shouldCancel:()=>performance.now()>=deadline});
   if(factors){
    const restored=await unpackModel(packed.bytes),seen=new Set();
    assert.deepEqual(restored.model,selected.model);assert.deepEqual(restored.learningState,admittedReplay);
    for(let round=0;round<teacher.length*restored.learningState.materials.length;round++){
     const row=O.causalKnowledgeDataset(restored.learningState,{...settings,round}).train.find(row=>row.group==='replay');
     if(row&&teacher.some(old=>isDeepStrictEqual(row,old)))seen.add(encoded(row));
    }
    summary.restoredTeacherCoverage=seen.size;assert.equal(seen.size,teacher.length,'OPEN_TEACHER_REPLAY_INCOMPLETE');
   }
   summary.studentBytes.after=packed.byteLength;summary.studentBytes.limitSatisfied=packed.byteLength<=4*1024*1024;
   summary.studentBytes.afterScope='Compact selected student plus actual teacher-admitted rehearsal; all original materials retained.';
  }else{summary.studentBytes.after=null;summary.studentBytes.limitSatisfied=false;summary.studentBytes.afterScope='Not packed: teacher rehearsal was not admissible without losing original materials.';}
  const lossBetter=name=>holdoutAfter[name].loss+1e-8<holdoutBefore[name].loss&&holdoutAfter[name].loss+1e-8<controlHoldout[name].loss,
   accuracyBetter=name=>holdoutAfter[name].accuracy>holdoutBefore[name].accuracy&&holdoutAfter[name].accuracy>controlHoldout[name].accuracy,
   deepSeekNonRegression=holdoutAfter.deepSeek.loss<=holdoutBefore.deepSeek.loss+1e-10&&holdoutAfter.deepSeek.loss<=controlHoldout.deepSeek.loss+1e-10
    &&holdoutAfter.deepSeek.accuracy>=holdoutBefore.deepSeek.accuracy&&holdoutAfter.deepSeek.accuracy>=controlHoldout.deepSeek.accuracy;
  summary.evidence={trainFit:true,qwen:{holdoutLossBeatsBaselineAndControl:lossBetter('qwen'),holdoutAccuracyBeatsBaselineAndControl:accuracyBetter('qwen')},
   deepSeek:{holdoutNonRegression:deepSeekNonRegression,holdoutLossBeatsBaselineAndControl:lossBetter('deepSeek'),holdoutAccuracyBeatsBaselineAndControl:accuracyBetter('deepSeek')}};
  summary.qualified=lossBetter('qwen')&&accuracyBetter('qwen')&&deepSeekNonRegression&&summary.studentBytes.limitSatisfied&&admission.accepted
   &&admission.evictedMaterials===0&&admission.allOriginalMaterialsPreserved;
  summary.status='COMPLETE';summary.verdict=summary.qualified?'USABLE_NARROW_QWEN_QUESTION_TRANSFER'
   :!admission.accepted||admission.evictedMaterials!==0||!admission.allOriginalMaterialsPreserved?'REHEARSAL_STORAGE_REJECTED'
   :!summary.studentBytes.limitSatisfied?'STUDENT_SIZE_LIMIT':!deepSeekNonRegression?'DEEPSEEK_RETENTION_REJECTED'
   :lossBetter('qwen')?'QWEN_PROBABILITY_SHIFT_ONLY':'FIT_WITHOUT_QWEN_TRANSFER';
 }
}catch(error){summary.status='INCONCLUSIVE';summary.reason=/^[A-Z][A-Z0-9_]{0,100}$/.test(error?.message??'')?error.message:'OPEN_TEACHER_EXECUTION_ERROR';summary.qualified=false;}
finally{
 summary.candidateUpdates=summary.profiles.reduce((sum,row)=>sum+row.updates,0);
 summary.candidateUpdateRequests=summary.profiles.length*steps;
 summary.candidatesTested=summary.profiles.length;summary.fitCandidates=summary.profiles.filter(row=>row.fit).length;
 summary.guardQualifiedCandidates=summary.profiles.filter(row=>row.qualified).length;
 if(factors){
  summary.trainLossGains=summary.profiles.filter(row=>row.trainAfterLoss<row.trainBeforeLoss).length;
  summary.wideAndTrainGains=summary.profiles.filter(row=>row.guards.wide&&row.trainAfterLoss<row.trainBeforeLoss).length;
  summary.profiles=summary.profiles.filter(row=>row.qualified).slice(0,4);
 }
 if(lane){summary.sessionUnchanged=isDeepStrictEqual(lane.session.snapshot(),sourceCopy);lane.session.discard();lane.session.close();}
 otherLane?.session.close();
 if(sourceCopy)summary.sourceUnchanged=isDeepStrictEqual(source,sourceCopy);
 if(original)summary.originalCheckpointModelUnchanged=isDeepStrictEqual(entry.model,original);
 if(replayCopy)summary.replayUnchanged=isDeepStrictEqual(replay,replayCopy);
 if(lease)C.releaseGuestLearningView(lease);if(binary)try{createRequire(import.meta.url)(binary).close();}catch{}
 if([summary.sessionUnchanged,summary.sourceUnchanged,summary.originalCheckpointModelUnchanged,summary.replayUnchanged].some(value=>value===false)){
  summary.status='INCONCLUSIVE';summary.reason='OPEN_TEACHER_SOURCE_CHANGED';summary.qualified=false;}
 summary.wallMs=performance.now()-began;
}
let output=JSON.stringify(summary);if(Buffer.byteLength(output)>32768)output=JSON.stringify({status:'INCONCLUSIVE',reason:'OPEN_TEACHER_OUTPUT_BUDGET',adopted:false,checkpointWritten:false});
process.stdout.write(output);
"""


@unittest.skipUnless(os.environ.get('GG_CAUSAL_OPEN_TEACHER_PILOT') == '1', 'Explicit RAM-only real-teacher pilot required')
class RelationCloudCausalOpenTeacherPilotTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('GG_CAUSAL_QWEN_FACTORS') == '1', 'Explicit Qwen4-only factor follow-up required')
    def test_qwen4_teacher_on_saved_factors_without_adoption(self):
        result = self._run_trial(growth=False, qwen_factors=True)
        self.assertEqual(result['status'], 'COMPLETE', result.get('reason'))
        self.assertEqual(result['candidateUpdates'], 2 * result['plan']['pairs'])
        self.assertEqual(result['examples']['qwenTrain'], 12)
        self.assertEqual(result['examples']['deepSeekTrain'], 0)
        if result['guardQualifiedCandidates']:
            self.assertEqual(result['teacherHoldoutPanelsScored'], 6)
            self.assertEqual(result['restoredTeacherCoverage'], 12)
            self.assertTrue(result['studentBytes']['limitSatisfied'])
            self.assertTrue(result['teacherReplayAdmission']['allOriginalMaterialsPreserved'])
            self.assertEqual(result['teacherReplayAdmission']['evictedMaterials'], 0)
            self.assertLess(result['qwenTrain']['after']['loss'], result['qwenTrain']['before']['loss'])
            qwen, deep = (result['teacherHoldout'][key] for key in ('qwen', 'deepSeek'))
            self.assertEqual(result['qualified'], all(
                qwen['after']['loss'] + 1e-8 < qwen[ref]['loss']
                and qwen['after']['accuracy'] > qwen[ref]['accuracy']
                and deep['after']['loss'] <= deep[ref]['loss'] + 1e-10
                and deep['after']['accuracy'] >= deep[ref]['accuracy']
                for ref in ('before', 'control')))

    @unittest.skipIf(os.environ.get('GG_CAUSAL_QWEN_FACTORS') == '1', 'Qwen-only trial excludes the original profiles')
    @unittest.skipIf(os.environ.get('GG_CAUSAL_OPEN_TEACHER_GROWTH') == '1', 'Original profiles are not rerun by the growth follow-up')
    def test_one_actual_checkpoint_open_teacher_trial_without_adoption(self):
        self._run_trial(growth=False)

    @unittest.skipUnless(os.environ.get('GG_CAUSAL_OPEN_TEACHER_GROWTH') == '1', 'Explicit growth follow-up required')
    @unittest.skipIf(os.environ.get('GG_CAUSAL_OPEN_TEACHER_LAYER') == '1', 'FFN profiles are not rerun by the layer follow-up')
    def test_one_actual_checkpoint_open_teacher_growth_trial_without_adoption(self):
        self._run_trial(growth=True)

    @unittest.skipUnless(os.environ.get('GG_CAUSAL_OPEN_TEACHER_LAYER') == '1', 'Explicit final layer follow-up required')
    def test_one_actual_checkpoint_open_teacher_layer_trial_without_adoption(self):
        self._run_trial(growth=True, layer=True)

    def _run_trial(self, *, growth, layer=False, qwen_factors=False):
        result = probe_actual_checkpoint_open_teacher_distillation(growth=growth, layer=layer, qwen_factors=qwen_factors)
        self.assertIn(result['status'], ('COMPLETE', 'INCONCLUSIVE'))
        self.assertTrue(result['stableSourceRead'])
        self.assertTrue(result['scratchCleaned'])
        self.assertFalse(result['adopted'])
        self.assertFalse(result['checkpointWritten'])
        self.assertFalse(result.get('candidateExported', False))
        if result['status'] == 'COMPLETE':
            for name in ('sourceUnchanged', 'sessionUnchanged', 'originalCheckpointModelUnchanged', 'replayUnchanged'):
                self.assertTrue(result[name])
            self.assertLessEqual(result['candidateUpdates'], 896 if qwen_factors else 16 if layer else 32)
            if result['verdict'] == 'NO_SAFE_CANDIDATE':
                self.assertFalse(result['teacherHoldoutScored'])
        print('Actual saved-learner open-teacher pilot: '+json.dumps(result, separators=(',', ':')), flush=True)
        return result


NATIVE_LEARNING_DIRECTIONS_PROBE = r"""
import assert from'node:assert/strict';import{readFile}from'node:fs/promises';import{createRequire}from'node:module';
import{isDeepStrictEqual}from'node:util';
import*as C from'./qml/components/engine/RelationCloudGeometricComputer.js';
import*as O from'./qml/components/engine/RelationCloudOmni.js';
import*as P from'./qml/components/engine/RelationCloudTrainingPolicy.js';
import{causalKnowledgeRetention}from'./qml/components/engine/RelationCloudGeometricWorkbench.js';
import{unpackModel}from'./qml/components/engine/RelationCloudModelCodec.js';
import{createNativeSession}from'./native/cloud-causal/bridge.js';
const binary=__DLL__,entry=await unpackModel(new Uint8Array(await readFile(__FILE__))),source=entry.model,
 original=structuredClone(source),session=createNativeSession(binary,source,{directMath:true}),replay=entry.learningState??O.initSession(),
 domains=O.CAUSAL_KNOWLEDGE_DOMAINS,rounds=__ROUNDS__,rates=__RATES__??[...P.AUTOMATIC_RATES],steps=[1,2,4],masks=['norm','all'],
 packet=round=>O.causalKnowledgeDataset(replay,{round,context:source.language.context,examplesPerDomain:4,
  trainingSelection:'spread',progressiveStage:0,validationPerDomain:4,anchorValidation:true}),
 fixed=packet(0),summaries={},qualified=[],best=[],prefilter=[],failures={},heldout=new Set(),began=performance.now();
let cases=0,widePassed=0,anchorPassed=0,discoveryPassed=0,retentionPassed=0,primaryChecked=0,primaryPassed=0,coreAdmitted=0;
const deltas=(score,before)=>Object.fromEntries(domains.map(name=>[name,score.groups[name].loss-before.groups[name].loss])),
 score=(lane,examples)=>lane.run('causal-score',{examples},{budgetMs:15000});
try{
 const baseline=await score(session,fixed.validation),anchorBaseline=await score(session,fixed.anchorValidation),
  discoveryBaseline=fixed.discoveryValidation.length?await score(session,fixed.discoveryValidation):null,
  retentionBaseline=fixed.discoveryRetentionValidation.length?await score(session,fixed.discoveryRetentionValidation):null,
  anchors=source.language.knowledgeAnchors??Object.fromEntries(domains.map(name=>[name,anchorBaseline.groups[name].loss]));
 for(const value of [baseline,anchorBaseline,discoveryBaseline,retentionBaseline].filter(Boolean))assert.equal(value.status,'PASS');
 for(let stage=0;stage<4;stage++){
  const data=O.causalKnowledgeDataset(replay,{round:0,context:source.language.context,examplesPerDomain:4,trainingSelection:'spread',
   progressiveStage:stage,validationPerDomain:4,anchorValidation:true});
  for(const row of [...data.validation,...data.anchorValidation,...data.discoveryValidation,...data.discoveryRetentionValidation])heldout.add(row.input);
 }
 const primaryReplay={...replay,materials:replay.materials.filter(material=>O.requiredSymbols({...replay,materials:[material]},
   {vocab:source.vocab,context:source.context}).length===0)},
  primaryData=source.sharedFeatures?await O.prepareDatasetAsync(primaryReplay,
   {vocab:source.vocab,context:source.context,maxExamples:64,trainRound:0}):null,
  primaryBaseline=primaryData?await C.evaluateAsync(source,primaryData.validation,{budgetMs:15000}):null;
 if(primaryBaseline){assert.equal(primaryBaseline.status,'PASS');assert.equal(primaryBaseline.metricsComplete,true);
  assert.equal(primaryBaseline.examples,primaryData.validation.count);}
 const batches=new Map(rounds.map(round=>[round,packet(round)]));
 for(const data of batches.values()){
  assert.ok(isDeepStrictEqual(data.validation,fixed.validation),'DIAGNOSTIC_WIDE_PANEL_CHANGED');
  assert.ok(isDeepStrictEqual(data.anchorValidation,fixed.anchorValidation),'DIAGNOSTIC_ANCHOR_PANEL_CHANGED');
  assert.ok(isDeepStrictEqual(data.discoveryValidation,fixed.discoveryValidation),'DIAGNOSTIC_DISCOVERY_PANEL_CHANGED');
  assert.ok(data.train.every(row=>!heldout.has(row.input)),'DIAGNOSTIC_TRAIN_HELDOUT_OVERLAP');
 }
 outer:for(const trialSteps of steps)for(const learningRate of rates)for(const gradientMask of masks)for(const round of rounds){
  if(cases>=__MAX_CASES__)break outer;
  const data=batches.get(round),gradientStrategy='domain-minnorm',trainingSelection='spread',
   options={gradientStrategy,gradientMask,learningRate,trialSteps,budgetMs:15000},
   trained=await session.run('causal-train',{examples:data.train,validationExamples:fixed.validation},options);
  cases++;const summary=summaries[gradientMask]??={cases:0,trainImproved:0,qualified:0,failures:{}},
   record={trainingSelection,round,gradientStrategy,gradientMask,learningRate,trialSteps,trainExamples:data.train.length},
   complete=trained.status==='PASS'&&trained.validation?.status==='PASS';summary.cases++;
  let failure=complete?null:'BUDGET';
  if(complete){
   assert.equal(trained.updates,trialSteps);record.trainDelta=trained.afterLoss-trained.beforeLoss;
   record.validationDelta=trained.validation.loss-baseline.loss;record.deltas=deltas(trained.validation,baseline);
   record.maxRegression=Math.max(...Object.values(record.deltas));
   record.changedCoefficients=trained.native.changedCoefficientWrites??trained.native.changedCoefficients??null;
   const wideGate=causalKnowledgeRetention(baseline,trained.validation,null,{requireNonRegression:true});record.rejected=[...wideGate.rejected];
   if(record.trainDelta<0)summary.trainImproved++;else failure='TRAIN';
   if(!failure&&(!wideGate.accepted||trained.validation.loss>baseline.loss+1e-10))failure='WIDE';
   if(!failure){widePassed++;const candidate=createNativeSession(binary,trained.model,{directMath:true});
    try{
     const anchor=await score(candidate,fixed.anchorValidation);record.anchorDeltas=anchor.status==='PASS'?deltas(anchor,anchorBaseline):null;
     if(anchor.status!=='PASS')failure='ANCHOR_BUDGET';
     else if(!causalKnowledgeRetention(anchorBaseline,anchor,anchors).accepted)failure='ANCHOR';
     else{anchorPassed++;
      if(discoveryBaseline){const discovery=await score(candidate,fixed.discoveryValidation);
       record.discoveryDelta=discovery.status==='PASS'?discovery.loss-discoveryBaseline.loss:null;
       record.discoveryDeltas=discovery.status==='PASS'?deltas(discovery,discoveryBaseline):null;
       if(discovery.status!=='PASS')failure='DISCOVERY_BUDGET';
       else if(discovery.loss>discoveryBaseline.loss+1e-10)failure='DISCOVERY';
       else if(discoveryBaseline.accuracy===1&&discovery.accuracy!==1)failure='CURRENT_EXACT';}
      if(!failure){discoveryPassed++;
       if(retentionBaseline){const retained=await score(candidate,fixed.discoveryRetentionValidation);
        if(retained.status!=='PASS')failure='RETENTION_BUDGET';else if(retained.accuracy!==1)failure='RETENTION';}
       if(!failure){retentionPassed++;
        if(primaryBaseline){primaryChecked++;const primary=await C.evaluateAsync(trained.model,primaryData.validation,{budgetMs:15000});
         if(primary.status!=='PASS'||primary.metricsComplete!==true||primary.examples!==primaryData.validation.count)failure='PRIMARY_BUDGET';
         else{record.primaryDelta=primary.loss-primaryBaseline.loss;record.primaryGroupDeltas=Object.fromEntries(Object.keys(primaryBaseline.groupedMetrics)
           .map(name=>[name,primary.groupedMetrics[name].loss-primaryBaseline.groupedMetrics[name].loss]));
          if(!C.retentionCheck(primaryBaseline,primary).accepted||primary.loss>primaryBaseline.loss+1e-10
           ||primaryBaseline.accuracy===1&&primary.accuracy!==1)failure='PRIMARY';}}
        if(!failure){if(primaryBaseline)primaryPassed++;
         await C.assertCausalWorkDeltaAsync(source,trained.model,{trialSteps});coreAdmitted++;
         summary.qualified++;if(qualified.length<16)qualified.push({...record,coreDeltaAdmitted:true});}
       }
      }
     }
    }finally{candidate.close();}
    if(prefilter.length<24)prefilter.push({...record,failure});
   }
   best.push({...record,failure});best.sort((a,b)=>a.maxRegression-b.maxRegression||a.validationDelta-b.validationDelta);
   if(best.length>12)best.length=12;
  }
  failures[failure??'QUALIFIED']=(failures[failure??'QUALIFIED']??0)+1;
  summary.failures[failure??'QUALIFIED']=(summary.failures[failure??'QUALIFIED']??0)+1;
  session.discard();
 }
 assert.ok(isDeepStrictEqual(session.snapshot(),original)&&isDeepStrictEqual(source,original),'DIAGNOSTIC_SOURCE_CHANGED');
 const plannedCases=steps.length*rates.length*masks.length*rounds.length;
 console.log(JSON.stringify({scope:'Frozen private current-policy TRAIN proposals, never adoption or checkpoint writes. Original group metadata, checkpoint rehearsal session, stage0 procedural TRAIN/discovery/retention, exact wide24 and original12 historical language guards. Shared primary64 global nonregression/domain10%/perfect-accuracy guard uses frozen current primary anchors as a fresh controller; live UI private historical bests are unavailable. Only numeric summaries retained; no speed claim.',
 source:{hidden:source.hidden,primarySteps:C.describe(source).steps,languageSteps:source.language.steps,
  parameters:C.describe(source).language.parameterCount,shared:!!source.sharedFeatures},
 plan:{progressiveStage:0,gradientStrategy:'domain-minnorm',trainingSelection:'spread',rounds,rates,steps,masks,
  plannedCases,caseCap:__MAX_CASES__,truncated:cases<plannedCases,trainCounts:[...new Set([...batches.values()].map(data=>data.train.length))]},
 coverage:{wide:fixed.validation.length,anchor:fixed.anchorValidation.length,discovery:fixed.discoveryValidation.length,
  retention:fixed.discoveryRetentionValidation.length,primary:primaryData?.validation.count??0,trainHeldoutDisjoint:true,
  curriculum:{...fixed.curriculumCoverage},replayMaterials:replay.materials.length,primaryHistorical:'Current frozen baseline; fresh-controller scope only.'},
 cases,widePassed,anchorPassed,discoveryPassed,retentionPassed,primaryChecked,primaryPassed,coreAdmitted,failures,
 baseline:{loss:baseline.loss,groups:baseline.groups},anchorBaseline:{loss:anchorBaseline.loss,groups:anchorBaseline.groups},
 discoveryBaseline:discoveryBaseline?{loss:discoveryBaseline.loss,accuracy:discoveryBaseline.accuracy}:null,
 primaryBaseline:primaryBaseline?{loss:primaryBaseline.loss,accuracy:primaryBaseline.accuracy}:null,historicalAnchors:anchors,
 summaries,qualified,best,prefilter,sourceUnchanged:true,adopted:false,wallMs:performance.now()-began}));
}finally{session.close();createRequire(import.meta.url)(binary).close();}
"""


@unittest.skipUnless(os.name == 'nt' and fixture.NODE, 'Installed Windows native runtime and Node required')
class RelationCloudCausalLearningDiagnosticTests(unittest.TestCase):
    def test_owned_current_gate_diagnostic_checks_primary_and_rejects_discovery_false_positive(self):
        import base64
        from unittest.mock import patch
        from backend.game_engine_cloud_causal import native_binary

        # Invalid options fail before touching even the supplied nonexistent
        # source. The transport's rate bound is1, despite Core's wider API.
        for options in ({'rates': (1.01,)}, {'rates': (True,)}, {'rates': (float('nan'),)},
                        {'rates': (.1, .1)}, {'rounds': ()}, {'rounds': (True,)}, {'max_cases': True}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                probe_native_learning_directions('DOES_NOT_EXIST.ggmodel', **options)
        seed_program = r"""
import assert from'node:assert/strict';
import*as C from'./qml/components/engine/RelationCloudGeometricComputer.js';
import*as O from'./qml/components/engine/RelationCloudOmni.js';
import*as S from'./qml/components/engine/RelationCloudLanguageScene.js';
import*as G from'./qml/components/engine/RelationCloudGeometry.js';
import*as M from'./qml/components/engine/RelationCloudMath.js';
import{packModel}from'./qml/components/engine/RelationCloudModelCodec.js';
const scene=S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:256,layout:'central',distribution:'volume'}),{normalize:true}),.2),
 replay=O.initSession(),primary=C.createModel(scene,O.OMNI_VOCAB,{hidden:4,context:16,seed:42}),
 enabled=(await C.enableCausalLanguageAsync(C.attachFactorizedTensor(primary,{rows:4194304,columns:4194304,rank:2}),
  {width:8,layers:1,heads:2,ffn:8,context:32,factorRank:2,seed:20261204})).model,
 source=(await C.enableSharedFeaturesAsync(enabled)).model,
 data=await O.prepareDatasetAsync(replay,{vocab:source.vocab,context:16,maxExamples:64}),
 train=O.causalKnowledgeDataset(replay,{round:1,context:32,examplesPerDomain:4,trainingSelection:'spread',progressiveStage:0,
  validationPerDomain:4,anchorValidation:true}),
 norm=await C.trainCausalKnowledgeAsync(source,train.train,{gradientStrategy:'domain-minnorm',gradientMask:'norm',
  validationExamples:train.validation,budgetMs:15000}),
 before=await C.evaluateAsync(source,data.validation,{budgetMs:15000}),
 after=await C.evaluateAsync(norm.model,data.validation,{budgetMs:15000});
assert.equal(norm.status,'PASS');
for(const key of ['loss','accuracy','examples','groupedMetrics'])assert.deepEqual(after[key],before[key]);
process.stdout.write((await packModel(source,{learningState:replay})).base64);
"""
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            seeded=subprocess.run([fixture.NODE,'--input-type=module'],input=seed_program,cwd=fixture.PROJECT,
                capture_output=True,text=True,encoding='utf-8',timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(seeded.returncode,0,seeded.stderr[-2000:])
            original=base64.b64decode(seeded.stdout,validate=True)
            source=scratch.path/'owned-learning-diagnostic.ggmodel';source.write_bytes(original)
            with patch('backend.game_engine_cloud_causal.native_binary',wraps=native_binary) as installed:
                positive=probe_native_learning_directions(source,max_cases=2,rounds=(1,))
                installed.assert_called_once_with()  # No copied SDK/runtime or scratch compiler cache.
            self.assertEqual(positive['cases'],2)
            self.assertEqual(positive['coverage']['wide'],24)
            self.assertEqual(positive['coverage']['anchor'],12)
            self.assertEqual(positive['coverage']['discovery'],6)
            self.assertEqual(positive['coverage']['primary'],64)
            self.assertTrue(positive['coverage']['trainHeldoutDisjoint'])
            self.assertEqual(positive['plan']['trainCounts'],[30])
            self.assertIn(.2,positive['plan']['rates'])
            self.assertIn(.00078125,positive['plan']['rates'])
            self.assertEqual(sum(positive['failures'].values()),2)
            self.assertEqual(positive['primaryChecked'],1)
            self.assertEqual(positive['primaryPassed'],1)
            self.assertEqual(positive['coreAdmitted'],1)
            self.assertEqual(len(positive['qualified']),1)
            self.assertEqual(positive['qualified'][0]['primaryDelta'],0)
            self.assertTrue(positive['sourceUnchanged'])
            self.assertFalse(positive['adopted'])
            self.assertIn('fresh-controller',positive['coverage']['primaryHistorical'])

            # Keep the actual owned source, TRAIN update, wider24 and12 anchor
            # passes above. A RAM-only diagnostic shadow then makes only the
            # real candidate's procedural metrics worse, coherently in mean
            # and groups. This negative policy fixture must never be reported
            # as a qualifying proposal or reach primary admission.
            marker='const discovery=await score(candidate,fixed.discoveryValidation);'
            self.assertEqual(NATIVE_LEARNING_DIRECTIONS_PROBE.count(marker),1)
            controlled=NATIVE_LEARNING_DIRECTIONS_PROBE.replace(marker,marker+"\n"
                "       discovery.loss+=1;for(const value of Object.values(discovery.groups))value.loss+=1;",1)
            node,binary=native_binary()
            controlled=controlled.replace('__DLL__',json.dumps(str(binary))).replace('__FILE__',json.dumps(str(source)))
            controlled=controlled.replace('__MAX_CASES__','2').replace('__ROUNDS__','[1]').replace('__RATES__','[0.1]')
            result=subprocess.run([node,'--max-old-space-size=256','--input-type=module'],input=controlled,cwd=fixture.PROJECT,
                capture_output=True,text=True,encoding='utf-8',timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(result.returncode,0,result.stderr[-2000:])
            negative=json.loads(result.stdout)
            self.assertEqual(negative['widePassed'],1)
            self.assertEqual(negative['anchorPassed'],1)
            self.assertEqual(negative['failures'].get('DISCOVERY'),1)
            self.assertEqual(negative['discoveryPassed'],0)
            self.assertEqual(negative['primaryChecked'],0)
            self.assertEqual(negative['coreAdmitted'],0)
            self.assertEqual(negative['qualified'],[])
            self.assertGreater(negative['prefilter'][0]['discoveryDelta'],0)
            self.assertTrue(negative['sourceUnchanged'])
            self.assertFalse(negative['adopted'])
            self.assertTrue(source.read_bytes()==original)
            scratch.check_budget()


NATIVE_SESSION_PROBE = r"""

import assert from'node:assert/strict';import{readFile}from'node:fs/promises';import{createRequire}from'node:module';
import*as C from'./qml/components/engine/RelationCloudGeometricComputer.js';import*as L from'./qml/components/engine/RelationCloudCausalLanguage.js';import*as O from'./qml/components/engine/RelationCloudOmni.js';import*as G from'./qml/components/engine/RelationCloudGeometry.js';import*as P from'./qml/components/engine/RelationCloudPagedGeometry.js';import{unpackModel}from'./qml/components/engine/RelationCloudModelCodec.js';import{createNativeSession}from'./native/cloud-causal/bridge.js';
const source=(await unpackModel(new Uint8Array(await readFile(PATH)))).model,initial=structuredClone(source),
 packet=O.causalKnowledgeDataset(O.initSession(),{round:1,context:source.language.context,examplesPerDomain:4}),
 seedBegan=performance.now(),session=createNativeSession(DLL,source),sessionSeedMs=performance.now()-seedBegan,
 addon=createRequire(import.meta.url)(DLL),retained=session.stats().retainedArrayBytes,
 expectedFields=['status','updates','examples','groups','beforeLoss','afterLoss','before','after','validation','gradNorm','activatedGrowthOutputs'],
 same=(actual,expected)=>{for(const key of expectedFields)assert.deepEqual(actual[key],expected[key],key);assert.deepEqual(actual.model,expected.model);};
const controls=[];
const mathProof=[];
async function capturedCoreJob(callback){
 const records=[[],[]],original=[Math.exp,Math.log];
 Math.exp=x=>{assert.ok(records[0].length<2000000);records[0].push(x);return original[0](x);};
 Math.log=x=>{assert.ok(records[1].length<2000000);records[1].push(x);return original[1](x);};
 let result;try{result=await callback();}finally{[Math.exp,Math.log]=original;}
 if(addon.directMathAvailable===1)for(let op=0;op<2;op++){
  const input=Float64Array.from(records[op]),expected=input.map(original[op]),actual=addon.v8Math(op,input);
  assert.deepEqual(new Uint8Array(actual.buffer),new Uint8Array(expected.buffer),'Every actual Core transcendental bit must match installed V8 export');
 }
 mathProof.push({exp:records[0].length,log:records[1].length,exactBits:addon.directMathAvailable===1});return result;
}
function salt(word,axis){let x=(word+Math.imul(axis+1,0x9e3779b1))>>>0;x^=x>>>16;x=Math.imul(x,0x7feb352d)>>>0;x^=x>>>15;x=Math.imul(x,0x846ca68b)>>>0;x^=x>>>16;return x&(axis===2?1023:2047);}
function observed(cell,word){return ((((cell&2047)-salt(word,0))&2047)|(((((cell>>>11)&2047)-salt(word,1))&2047)<<11)|((((cell>>>22)-salt(word,2))&1023)<<22))>>>0;}
try{
 for(const mask of ['all','norm']){
  const options={learningRate:.1,gradientStrategy:'domain-minnorm',gradientMask:mask,budgetMs:15000},
   expected=await capturedCoreJob(()=>C.trainCausalKnowledgeAsync(initial,packet.train,{...options,validationExamples:packet.validation})),
   result=await session.run('causal-train',{examples:packet.train,validationExamples:packet.validation},options);
  same(result,expected);assert.deepEqual(session.snapshot(),initial);
  const event=result.registerSample,pose=G.observeGeometry(initial.scene.geometry,initial.scene.time).pose,
   count=L.layout(Object.fromEntries(['width','layers','heads','ffn','context','factorRank'].map(k=>[k,initial.language[k]]))).parameterCount,
   copy=P.cloneMemory(initial.tensor.memory,{admitted:true}),handle=P.prepareMemory(copy,pose,{admitted:true,scratch:{weightOffset:initial.language.offset,weightCount:count}});
  assert.equal(event.addressSpace,'tensor-packed-scratch');assert.ok(event.cells.length>0&&event.cells.length<=256);
  const occupied=new Set(initial.tensor.memory.pages.map(p=>p.index));
  for(let i=0;i<event.cells.length;i++){
   const address=event.addresses[i];assert.ok(!occupied.has(Math.floor(address/P.PAGE_BYTES)));assert.ok(address>=event.scratchBaseWord*4&&address<initial.tensor.memory.byteLength);
   assert.equal(event.clouds[i],Math.floor(address/P.PAGE_BYTES)%9);
   const value=observed(event.cells[i],address/4);P.write32(handle,address,value);assert.equal(P.read32(handle,address),value);
   const page=copy.pages.find(p=>p.index===Math.floor(address/P.PAGE_BYTES));
   if(page)assert.equal(page.cells[address/4%1024],event.cells[i]);
   else{assert.equal(value,0);const word=address/4;assert.equal((salt(word,0)|(salt(word,1)<<11)|(salt(word,2)<<22))>>>0,event.cells[i]);}
  }
  P.releaseMemory(handle);
  assert.ok(result.virtualTransitions>0&&result.native.spanPasses===result.virtualTransitions);
  result.model.scene.geometry.localPositions.fill(NaN);result.registerSample.cells.fill(0);
  assert.deepEqual(session.snapshot({candidate:true}),expected.model);
  session.settle(false);assert.equal(session.stats().retainedArrayBytes,retained);
  const samples=[];for(let i=0;i<5;i++){const value=await session.run('causal-train',{examples:packet.train,validationExamples:packet.validation},options);same(value,expected);samples.push({wholeSessionMs:value.cpuMs,kernelMs:value.nativeKernelMs,spanPasses:value.native.spanPasses,workers:value.native.workers,parallelDomainGroups:value.native.parallelDomainGroups,mathPolicy:value.native.mathPolicy,codecPolicy:value.native.codecPolicy,mathHostCallbacks:value.native.mathHostCallbacks,mathCalls:value.native.mathCalls,mathValues:value.native.mathValues,phaseElapsedMs:Array.from(addon.profile()),rowOperandsPeakBytes:value.native.rowOperandsPeakBytes,stageWeightOperandBytes:value.native.stageWeightOperandBytes});session.discard();}
  controls.push({mask,exactCanonicalModel:true,exactSixDomainMetrics:true,independentSourceAndExports:true,
   changedCoefficients:result.native.changedCoefficients,trainAfterRows:result.native.trainAfterRows,heldoutRows:result.native.heldoutRows,
   firstKernelMs:result.nativeKernelMs,firstSessionMs:result.cpuMs,idleNativeArrayBytes:addon.retainedBytes(),samples});
 }
 const growth={kind:'ffn',add:1,featureRow:0,seed:7},grown=await C.growCausalLanguageAsync(initial,growth,{budgetMs:15000}),
  growthBase={ffn:initial.language.ffn,layers:initial.language.layers},
  expected=await capturedCoreJob(()=>C.trainCausalKnowledgeAsync(grown.model,packet.train,{learningRate:.1,gradientStrategy:'domain-minnorm',gradientMask:'norm-growth',growthBase,validationExamples:packet.validation,budgetMs:15000})),
  result=await session.run('causal-grow-train',{examples:packet.train,validationExamples:packet.validation},{growth,learningRate:.1,gradientStrategy:'domain-minnorm',gradientMask:'norm-growth',budgetMs:15000});
 same(result,expected);assert.deepEqual(session.snapshot(),initial);assert.equal(result.growth.afterParameters>result.growth.beforeParameters,true);
 session.discard();const growthRetained=session.stats().retainedArrayBytes;
 assert.equal(growthRetained,retained+session.stats().growthOwnerArrayBytes);assert.equal(session.stats().growthOwnerArrayBytes,0);
 const growthAgain=await session.run('causal-grow-train',{examples:packet.train,validationExamples:packet.validation},{growth,learningRate:.1,gradientStrategy:'domain-minnorm',gradientMask:'norm-growth',budgetMs:15000});
 same(growthAgain,expected);session.discard();assert.equal(session.stats().retainedArrayBytes,growthRetained);
 controls.push({mask:'norm-growth',exactCanonicalModel:true,exactSixDomainMetrics:true,activatedGrowthOutputs:result.activatedGrowthOutputs,
  firstKernelMs:result.nativeKernelMs,firstSessionMs:result.cpuMs,warmKernelMs:growthAgain.nativeKernelMs,
  warmSessionMs:growthAgain.cpuMs,growthOwnerArrayBytes:session.stats().growthOwnerArrayBytes});
 assert.deepEqual(source,initial);
 let checks=0;await assert.rejects(session.run('causal-train',{examples:packet.train},{shouldCancel:()=>++checks>2}),/GEOMETRIC_CANCELLED/);
 assert.equal(session.stats().busy,false);assert.deepEqual(session.snapshot(),initial);
 session.close();assert.equal(session.stats().retainedArrayBytes,0);
}catch(error){session.close();throw error;}
process.stdout.write(JSON.stringify({status:'PASS',sourceUnchanged:true,sessionSeedMs,mathProof,controls,scope:'Actual generic V2 native session against full Core canonical model and six domain before/after/heldout metrics for all/norm and function-preserving norm-growth; genuine tensor scratch addresses and private export/discard/close/cancel checks. Session wall includes marshal/clone/candidate construction; kernel includes strict C+codec+declared V8 math policy. First kernel includes cold pool initialization; idleNativeArrayBytes excludes OS thread/runtime memory. No pure-address table or decoded weights persist between jobs. Excludes outer Qt/process transport/checkpoint/parent terminal admission; not 5ms acceptance.'}));

"""


NATIVE_BATCH_PROBE = r"""

import assert from'node:assert/strict';import{createRequire}from'node:module';import{readFile}from'node:fs/promises';import*as C from'./qml/components/engine/RelationCloudGeometricComputer.js';import*as L from'./qml/components/engine/RelationCloudCausalLanguage.js';import*as O from'./qml/components/engine/RelationCloudOmni.js';import*as G from'./qml/components/engine/RelationCloudGeometry.js';import*as P from'./qml/components/engine/RelationCloudPagedGeometry.js';import{unpackModel}from'./qml/components/engine/RelationCloudModelCodec.js';
const native=createRequire(import.meta.url)(DLL),source=(await unpackModel(new Uint8Array(await readFile(PATH)))).model,initial=structuredClone(source),
 config=Object.fromEntries(['width','layers','heads','ffn','context','factorRank'].map(k=>[k,source.language[k]])),N=L.layout(config).parameterCount,
 packet=O.causalKnowledgeDataset(O.initSession(),{round:1,context:config.context,examplesPerDomain:4}),groups=packet.groups,examples=[...packet.train,...packet.validation],
 rows=examples.map(row=>{const prefix=new TextEncoder().encode(row.input),answer=new TextEncoder().encode(row.target);return{tokens:Uint16Array.from([L.BOS,...prefix,...answer]),start:prefix.length,count:answer.length,group:groups.indexOf(row.group)};}),
 T=Math.max(...rows.map(r=>r.tokens.length-1)),head=config.width/config.heads,rc=T*head/2,rope=new Float64Array(rc*4),pose=G.observeGeometry(source.scene.geometry,source.scene.time).pose,
 text=await readFile(new URL('./qml/components/engine/RelationCloudPagedGeometry.js',import.meta.url),'utf8'),check=await import('data:text/javascript;base64,'+Buffer.from(text+'\nexport const __packNative=encodePacked;export const __nativePoseSafe=(p,c)=>preparePose(p,{fixedCloud:c}).packedProof.safe;').toString('base64'));
assert.equal(rows.length,36);assert.ok(Array.from({length:9},(_,i)=>check.__nativePoseSafe(pose,i)).every(Boolean));
const packed=new Uint32Array(Math.ceil((source.language.offset+N)/2));for(let w=0;w<packed.length;w++){const page=source.tensor.memory.pages.find(p=>p.index===Math.floor(w/1024));packed[w]=page?page.cells[w%1024]:check.__packNative(0,w);}
for(let t=0;t<T;t++)for(let i=0;i<head;i+=2){const a=t*10000**(-i/head),at=t*head/2+i/2;rope[at]=Math.cos(a);rope[rc+at]=Math.sin(a);rope[rc*2+at]=Math.cos(a*-1);rope[rc*3+at]=Math.sin(a*-1);}
const flat=Uint16Array.from(rows.flatMap(r=>Array.from(r.tokens))),info=[];let offset=0;for(const r of rows){info.push(offset,r.tokens.length,r.start,r.count,r.group);offset+=r.tokens.length;}
const cfg=Int32Array.from([config.width,config.layers,config.heads,config.ffn,config.factorRank??0,24,12,N,source.language.offset,T,0,...info]),
 out=new Float64Array(N+64),workspace=new Float64Array(8192),math=(op,values)=>{for(let i=0;i<values.length;i++)values[i]=op===0?Math.exp(values[i]):Math.log(values[i]);},
 run=()=>{assert.equal(native.batch(packed,flat,cfg,rope,workspace,out,math),0);return out;},bits=a=>Buffer.from(a.buffer,a.byteOffset,a.byteLength),controls=[];
for(const mask of ['all','norm']){
 cfg[10]=Number(mask==='norm');run();const weights=Int16Array.from(out.subarray(0,N));
 const expected=await C.trainCausalKnowledgeAsync(source,packet.train,{learningRate:.1,gradientStrategy:'domain-minnorm',gradientMask:mask,validationExamples:packet.validation,budgetMs:15000});assert.equal(expected.status,'PASS');
 const h=P.prepareMemory(expected.model.tensor.memory,pose,{admitted:true});let reference;try{reference=Int16Array.from(P.read16Batch(h,Uint32Array.from({length:N},(_,i)=>2*(source.language.offset+i))));}finally{P.releaseMemory(h);}
 assert.deepEqual(bits(weights),bits(reference),'Int16 coefficient cells differ for '+mask);
 for(const [stage,key]of ['before','after','validation'].entries()){const metric=expected[key];assert.equal(out[N+stage*2],metric.loss,key+' macro loss');assert.equal(out[N+stage*2+1],metric.accuracy,key+' macro accuracy');for(let g=0;g<6;g++){const x=metric.groups[groups[g]],base=N+10+stage*18+g*3;assert.equal(out[base],x.loss,groups[g]+' '+key+' loss');assert.equal(out[base+1],x.accuracy);assert.equal(out[base+2],x.examples);}}
 assert.equal(out[N+6],expected.gradNorm,'gradNorm');
 const candidate=C.cloneModel(source),handle=P.prepareMemory(candidate.tensor.memory,pose,{admitted:true});try{for(let first=0;first<N;first+=1024){const count=Math.min(1024,N-first);P.write16Batch(handle,Uint32Array.from({length:count},(_,i)=>2*(source.language.offset+first+i)),Uint16Array.from(weights.subarray(first,first+count)));}}finally{P.releaseMemory(handle);}candidate.language.steps++;C.validateModel(candidate);assert.deepEqual(candidate,expected.model,'Entire canonical model differs for '+mask);assert.deepEqual(source,initial);
 for(let i=0;i<2;i++)run();const samples=[];for(let i=0;i<5;i++){const t=performance.now();run();samples.push(performance.now()-t);}
 controls.push({mask,exactInt16Model:true,exactSixDomainMetricsAndGradNorm:true,samplesMs:samples,coreColdReferenceMs:expected.cpuMs,nativePackedWrites:out[N+8],nativePackedReads:out[N+9]});
}
process.stdout.write(JSON.stringify({status:'PASS',parameters:N,train:24,heldout:12,afterScoreTrain:24,sourceUnchanged:true,controls,scope:'Complete C+NAPI causal numeric batch with bounded row pool:24 training derivatives, six domain means/full Gram/2048 bounded minnorm/balanced update with all or norm mask, actual canonical packed weight update,24 train-after+12heldout scores. Native includes per-job allocation/codec/V8 Math callbacks; excludes model admission, checkpoint, Qt transport/UI. Independent Core entire canonical model and all six domain before/after/heldout metrics+gradient norm exact. Nine packed pose proofs and unchanged source verified. Not5ms/fullQt acceptance.'}));

"""

