"""Measured view telemetry and bounded controls, using installed Node in RAM.

No renderer, profile, dependency download or retained test artifact is needed.
The clock and completed work are supplied by independent test observations.
"""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import unittest


PROJECT=Path(__file__).resolve().parents[1]
MODULE=PROJECT/'qml/components/engine/RelationCloudDashboard.js'
NODE=shutil.which('node')


@unittest.skipUnless(NODE,'Installed Node required for actual dashboard module checks')
class RelationCloudDashboardTests(unittest.TestCase):
    def run_js(self,body):
        script="""
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const source=readFileSync(process.argv[1],'utf8');
const D=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
"""+body
        result=subprocess.run([NODE,'--input-type=module','-e',script,str(MODULE)],
            cwd=PROJECT,capture_output=True,text=True,timeout=30,check=False)
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    def test_rendered_frame_count_uses_elapsed_window_and_measured_cpu_mean(self):
        self.run_js("""
const h=new D.TelemetryHistory();h.setActive(true,0);
for(let i=1;i<=60;i++)h.recordFrame({timestamp:i*1000/60,frameMs:1+(i%3)});
// Render requests that produced no frame do not count as sixty-Hz work.
h.recordFrame({timestamp:1000,frameMs:900,rendered:false});
const first=h.sample(1000,{playing:true});
assert.equal(first.frames,60);assert.equal(first.fps,60);assert.equal(first.frameMs,2);
assert.equal(first.mode,'ANIMERAR');
for(let i=1;i<=20;i++)h.recordFrame({timestamp:1000+i*10,frameMs:1.25});
const second=h.sample(1250,{playing:true});
assert.equal(second.frames,20);assert.equal(second.fps,80);assert.equal(second.frameMs,1.25);
assert.equal(second.elapsedMs,250);
assert.equal(h.status().operationCount,0);assert.equal(h.status().lastOperation,null);
""")

    def test_idle_and_hidden_time_do_not_invent_frames_or_average_hidden_seconds(self):
        self.run_js("""
const h=new D.TelemetryHistory();h.setActive(true,0);
assert.equal(h.sample(0),null);assert.equal(h.samples().length,0);
let idle=h.sample(1000,{playing:false});
assert.equal(idle.fps,0);assert.equal(idle.frameMs,null);assert.equal(idle.mode,'PAUSAD');
const stalled=h.sample(2000,{playing:true});
assert.equal(stalled.fps,0);assert.equal(stalled.frameMs,null);assert.equal(stalled.mode,'ANIMERAR');
h.setActive(false,2000);
assert.equal(h.recordFrame({timestamp:2500,frameMs:2}),false);
assert.equal(h.sample(10000),null);assert.equal(h.samples().length,2);
h.setActive(true,10000);
for(let i=1;i<=30;i++)h.recordFrame({timestamp:10000+i*1000/30,frameMs:3});
const resumed=h.sample(11000,{playing:true});
assert.equal(resumed.fps,30);assert.equal(resumed.elapsedMs,1000);assert.equal(resumed.frameMs,3);
assert.equal(resumed.gapBefore,true);
h.recordOperation({kind:'program',cpuMs:8.5,units:256,errors:0,timestamp:11001});
assert.equal(h.status().lastOperation.cpuMs,8.5);
""")

    def test_histories_remain_bounded_and_only_actual_operations_enter_work_series(self):
        self.run_js("""
const h=new D.TelemetryHistory();h.setActive(true,0);
for(let second=1;second<=1000;second++)h.sample(second*1000);
assert.equal(h.samples().length,60);assert.equal(h.samples()[0].timestamp,941000);
assert.equal(h.samples().at(-1).timestamp,1000000);assert.equal(h.operations().length,0);
for(let i=0;i<1000;i++)h.recordOperation({kind:'read',cpuMs:i/10,timestamp:i});
assert.equal(h.operations().length,32);assert.equal(h.operations()[0].cpuMs,96.8);
assert.equal(h.status().totalOperations,1000);assert.equal(h.status().operationCount,32);
const copy=h.samples();copy[0].fps=900;
assert.equal(h.samples()[0].fps,0);
const operationCopy=h.operations();operationCopy[0].cpuMs=9999;
assert.equal(h.operations()[0].cpuMs,96.8);
""")

    def test_invalid_observations_do_not_mutate_valid_history(self):
        self.run_js("""
const h=new D.TelemetryHistory();h.setActive(true,10);
for(const bad of [{timestamp:NaN,frameMs:1},{timestamp:20,frameMs:Infinity},
 {timestamp:20,frameMs:-1},{timestamp:9,frameMs:1},{timestamp:20,frameMs:1,rendered:'yes'}])
 assert.throws(()=>h.recordFrame(bad));
for(const bad of [{kind:'program',cpuMs:NaN},{kind:'',cpuMs:1},
 {kind:'program',cpuMs:1,units:-1},{kind:'program',cpuMs:1,errors:1.5}])
 assert.throws(()=>h.recordOperation(bad));
assert.equal(h.status().sampleCount,0);assert.equal(h.status().operationCount,0);
assert.throws(()=>h.sample(9));
assert.equal(h.sample(20).fps,0);assert.equal(h.status().latest.frameMs,null);
h.recordFrame({timestamp:30,frameMs:1});
assert.throws(()=>h.sample(29));
assert.equal(h.status().sampleCount,1);
assert.throws(()=>new D.TelemetryHistory({samples:61}));
assert.throws(()=>new D.TelemetryHistory({operations:33}));
""")

    def test_plot_gaps_are_absent_observations_not_fake_zero_cpu_time(self):
        self.run_js("""
const p=D.seriesPath([0,60,null,30],{floor:60});
assert.equal(p.max,60);assert.equal(p.observations,3);
assert.equal((p.path.match(/M/g)||[]).length,2);
assert.equal(p.path,'M2.00 46.00 L100.67 2.00 M298.00 24.00');
assert.ok(!/NaN|Infinity/.test(p.path));
assert.equal(D.seriesPath([null,null],{floor:1}).path,'');
assert.equal(D.seriesPath([],{floor:60}).observations,0);
assert.equal((D.seriesPath([60,60],{floor:60,breakBefore:[false,true]}).path.match(/M/g)||[]).length,2);
assert.throws(()=>D.seriesPath([Infinity]));assert.throws(()=>D.seriesPath([-1]));
assert.throws(()=>D.seriesPath(new Array(61).fill(0)));
""")

    def test_completed_pack_wall_history_is_bounded_and_isolates_caller_metrics(self):
        self.run_js("""
const h=new D.PackHistory();
const metrics={contentRecords:8,uniqueContentRecords:8,deduplicatedContentRecords:0,
 hashedRecords:0,reusedRecords:9,hashedBytes:0,reusedBytes:65536,hashBatches:0,
 cacheEntries:9,cacheSerializedBytes:81920};
for(let i=0;i<100;i++)h.record({engine:'gpu',packMs:1000-i,prepareMs:12.5,
 archiveMs:2.5,compactReused:true,metrics,privatePayload:'never retained'});
assert.equal(h.status().packCount,32);assert.equal(h.status().totalPacks,100);
assert.equal(h.entries()[0].packMs,932);assert.equal(h.status().lastPack.packMs,901);
metrics.reusedRecords=0;
const copy=h.entries();copy[0].metrics.reusedRecords=500;copy[0].packMs=10000;
const last=h.status().lastPack;last.metrics.cacheEntries=0;
assert.equal(h.entries()[0].metrics.reusedRecords,9);
assert.equal(h.entries()[0].packMs,932);assert.equal(h.status().lastPack.metrics.cacheEntries,9);
assert.equal(h.status().lastPack.privatePayload,undefined);
""")

    def test_invalid_pack_wall_samples_cannot_change_existing_observations(self):
        self.run_js("""
const h=new D.PackHistory(),event={engine:'cpu',packMs:100,prepareMs:5,archiveMs:30,
 compactReused:false,metrics:{contentRecords:2,uniqueContentRecords:1,deduplicatedContentRecords:1,
 hashedRecords:2,reusedRecords:0,hashedBytes:2000,reusedBytes:0,hashBatches:0,
 cacheEntries:2,cacheSerializedBytes:2100}};
h.record(event);
for(const bad of [{...event,engine:'automatic'}, {...event,packMs:NaN},
 {...event,prepareMs:-1}, {...event,archiveMs:Infinity}, {...event,compactReused:1},
 {...event,metrics:{}}, {...event,metrics:{...event.metrics,hashedBytes:-1}},
 {...event,metrics:{...event.metrics,reusedRecords:1.5}}])
 assert.throws(()=>h.record(bad));
assert.equal(h.status().packCount,1);assert.equal(h.status().totalPacks,1);
assert.equal(h.status().lastPack.packMs,100);
assert.throws(()=>new D.PackHistory({capacity:33}));assert.throws(()=>new D.PackHistory({capacity:0}));
""")

    def test_shell_lines_preserve_exact_vertices_without_per_vertex_temporaries(self):
        self.run_js("""
const view=readFileSync('qml/components/engine/RelationCloud.js','utf8'),
 begin=view.indexOf('        const boundsCircle='),end=view.indexOf('        function rebuildGeometry()',begin);
assert.ok(begin>=0&&end>begin);
const build=new Function('math','model','snapshot','cloudRadii','isMotionView',
 view.slice(begin,end)+';return boundsLines;');
const math={TAU:2*Math.PI};let seed=20261206;
const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296;};
function reference(model,snapshot,radii,motion,out=null,override=null){
 const data=out||new Float32Array(model.clouds*3*64*2*3),pose=override||snapshot.pose||model;
 const v={x:0,y:0,z:0,set(x,y,z){this.x=x;this.y=y;this.z=z;}};let at=0;
 for(let c=0;c<model.clouds;c++)for(let plane=0;plane<3;plane++)for(let j=0;j<64;j++)for(const k of [j,j+1]){
  const a=k*math.TAU/64,q=[0,0,0],radius=motion?1:radii[c];
  q[plane]=radius*1.04*Math.cos(a);q[(plane+1)%3]=radius*1.04*Math.sin(a);
  v.set(pose.centers[c*3],pose.centers[c*3+1],pose.centers[c*3+2]);
  for(let axis=0;axis<3;axis++){
   v.x+=pose.frames[c*9+axis*3]*q[axis];v.y+=pose.frames[c*9+axis*3+1]*q[axis];v.z+=pose.frames[c*9+axis*3+2]*q[axis];
  }
  data[at++]=v.x;data[at++]=v.y;data[at++]=v.z;
 }
 return data;
}
function pose(clouds,identity=false){
 const centers=Float32Array.from({length:clouds*3},()=>identity?0:(random()*2-1)*8),frames=new Float32Array(clouds*9);
 for(let c=0;c<clouds;c++){
  const x=identity?0:random()*math.TAU,y=identity?0:random()*math.TAU,z=identity?0:random()*math.TAU,
   cx=Math.cos(x),sx=Math.sin(x),cy=Math.cos(y),sy=Math.sin(y),cz=Math.cos(z),sz=Math.sin(z);
  frames.set([cz*cy,sz*cy,-sy,cz*sy*sx-sz*cx,sz*sy*sx+cz*cx,cy*sx,cz*sy*cx+sz*sx,sz*sy*cx-cz*sx,cy*cx],c*9);
 }
 return {centers,frames};
}
const exact=(actual,expected)=>assert.deepEqual(new Uint32Array(actual.buffer,actual.byteOffset,actual.length),
 new Uint32Array(expected.buffer,expected.byteOffset,expected.length));
for(let trial=0;trial<48;trial++){
 const clouds=[1,9,16][trial%3],model={clouds,...pose(clouds,trial===0)},snapshot={pose:pose(clouds)},
  radii=Array.from({length:clouds},(_,c)=>trial===0?0:c===0?-0:random()*4),motion=!!(trial%2),
  lines=build(math,model,snapshot,radii,()=>motion),override=trial%3===0?pose(clouds):null;
 if(trial%5===0)delete snapshot.pose;
 const expected=reference(model,snapshot,radii,motion,null,override),actual=lines(null,override);
 exact(actual,expected);assert.notEqual(actual,lines(null,override));
 const output=new Float32Array(actual.length+7).fill(123.25),referenceOutput=output.slice();
 assert.equal(lines(output,override),output);reference(model,snapshot,radii,motion,referenceOutput,override);exact(output,referenceOutput);
 // Pose/radius edits must affect the next draw; only the unit circle is fixed.
 (override||snapshot.pose||model).centers[0]+=0.125;radii[0]=0.75;
 exact(lines(null,override),reference(model,snapshot,radii,motion,null,override));
}
""")

    def test_private_status_and_metrics_count_current_bytes_without_readmitting_geometry(self):
        self.run_js(r"""
const view=readFileSync('qml/components/engine/RelationCloud.js','utf8'),
 slice=(begin,end)=>{const a=view.indexOf(begin),b=view.indexOf(end,a);assert.ok(a>=0&&b>a);return view.slice(a,b);},
 helper=slice('        function geometryArrayBytes(','        function renderBytes('),
 statusBody=slice('        function status() {','        function safely('),
 metricsBody=slice('        function syncSceneMetrics(','        function syncSceneSource('),
 priorMetrics=process.env.GG_METRICS_PRIOR_FUNCTION?readFileSync(process.env.GG_METRICS_PRIOR_FUNCTION,'utf8'):null,
 restoreBody=slice('        function restoreSharedScene(','        function installGeometricScene('),
 geometryURL=new URL('./qml/components/engine/RelationCloudGeometry.js',import.meta.url),
 sceneURL=new URL('./qml/components/engine/RelationCloudLanguageScene.js',import.meta.url),
 absolute=(text,url)=>text.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href)),
 load=text=>import('data:text/javascript;base64,'+Buffer.from(text).toString('base64'));
let geometryText=readFileSync(geometryURL,'utf8');const anchor='function validate(state,pointOnly=null){';assert.ok(geometryText.includes(anchor));
geometryText=absolute(geometryText.replace(anchor,anchor+'if(pointOnly===null)globalThis.__viewAdmissions++;'),geometryURL);
const geometryData='data:text/javascript;base64,'+Buffer.from(geometryText).toString('base64'),G=await import(geometryData);
let sceneText=absolute(readFileSync(sceneURL,'utf8'),sceneURL);
sceneText=sceneText.replace(JSON.stringify(geometryURL.href),JSON.stringify(geometryData));const S=await load(sceneText),
 M=await import('./qml/components/engine/RelationCloudMath.js'),C=await import('./qml/components/engine/RelationCloudGeometricComputer.js'),
 O=await import('./qml/components/engine/RelationCloudOmni.js');
globalThis.__viewAdmissions=0;
const payload=M.createModel({clouds:9,pointsPerCloud:576,layout:'central',distribution:'volume'}),
 installation=S.captureScene(G.createGeometry(payload,{normalize:true}),.2),
 machine=C.createModel(installation,O.OMNI_VOCAB,{hidden:94,context:16,seed:42}),report=C.describe(machine),
 current=S.cloneScene(machine.scene),preview=S.cloneScene(machine.scene),observation=G.observeGeometry(preview.geometry,preview.time),
 arrayBytes=state=>S.GEOMETRY_ARRAY_FIELDS.reduce((sum,key)=>sum+state[key].byteLength,0),
 observationBytes=observation.positions.byteLength+observation.references.byteLength+observation.pose.centers.byteLength+observation.pose.frames.byteLength;
let textWrites=0,hiddenWrites=0;
function node(){let content='',hidden=false;return {get textContent(){return content;},set textContent(value){textWrites++;content=String(value);},
 get hidden(){return hidden;},set hidden(value){hiddenWrites++;hidden=!!value;},title:'',style:{},dataset:{},classList:{toggle(){}},
 children:new Map(),setAttribute(key,value){this[key]=value;},querySelector(key){if(!this.children.has(key))this.children.set(key,node());return this.children.get(key);}};}
function environment(){
 const nodes=new Map(),getNode=id=>{if(!nodes.has(id))nodes.set(id,node());return nodes.get(id);},
  state={...report,worldPoints:machine.scene.geometry.count,service:{running:true,workerInputArrayBytes:3072,cpuMs:10,attemptedUpdates:2},guest:{assetBytes:3,kernelBytes:5,nativeMemoryBytes:7}};
 return {nodes,ready:true,active:true,frames:37,selected:0,model:payload,playing:false,time:.2,busy:false,targetHz:60,inspect:()=>({index:0}),
  cloudRadii:Array(9).fill(1),sceneRadius:12,target:{toArray:()=>[0,0,0]},geometryState:S.cloneScene(current).geometry,
  snapshot:observation,trailPoses:[],math:M,sceneModule:S,geometryModule:G,renderBytes:()=>16384,
  renderer:{info:{render:{calls:1}},capabilities:{isWebGL2:true},getContext:()=>({RENDERER:1,getParameter:()=> 'owned-fixture'})},
  readResult:null,lastBundle:null,archiveBytes:0,workbench:null,dashboard:null,dynamics:null,ai:null,neural:null,aiKind:'geometric',language:null,
  geometric:{status:()=>state},geometricPreview:{verified:true,phase:'OUTPUT',updates:2,scoring:false,time:preview.time,scene:preview,admittedObservation:observation},
  geometricPreviewHold:null,geometricPreviewFrames:3,geometricPhaseRenderFrames:2,geometricObservationReuses:2,geometricTrail:[[0,0,0]],
  geometryTime:current.time,guestScreen:null,guestFrameSequence:0,guestFramesRendered:0,guestPointMesh:{visible:false},
  guestPointGeometry:{attributes:{position:{count:0}}},document:{activeElement:null,body:{classList:{toggle(){}}},querySelectorAll:()=>[]},
  matrix:null,rotor:null,dynamicsKind:'physical',computer:null,computerView:null,geometryRevision:1,sharedOwner:'geometric',yaw:0,pitch:0,distance:20,
  pointGeometry:{attributes:{position:{array:new Float32Array(payload.count*3)}}},payloadStamp:null,matrixMode:'geometry32',geometryClockStatus:()=>({running:false}),
  dynamicsView:{workMotionStatus:()=>({kind:'idle'}),dispose(){}},neuralView:{setVisible(){}},languageView:{setVisible(){}},
  motionOnlyFrames:0,geometryUpdates:2,packCacheStatus:()=>({}),lastPack:null,lastSceneMetrics:-Infinity,performance,
  $:getNode,activeSample:()=>null,isGeometricView:()=>true,isGeometryView:()=>false,isNeuralView:()=>false,isLanguageView:()=>false,
  formatBytes:value=>String(value),theme:{negative:'negative',positive:'positive'},aiVisible:false,dynamicsVisible:false,rotorVisible:false,
  stopGeometryClock(){},languagePresented:false,dynamicsSample:null,viewDistribution:'volume',pairTarget:0,
  syncConfig(){},rebuildGeometry(){},updateGeometry(){},invalidate(){},geometryClock:{reset(){}},
  ensureGeometry(){return this.geometryState;}};
}
function build(env,retired=false,reference=false){
 let status=statusBody,metrics=reference?priorMetrics:metricsBody;assert.ok(metrics);
 if(retired){
  status=status.replace('geometryArrayBytes(geometricPreview.scene.geometry)','sceneModule.sceneBytes(geometricPreview.scene)')
   .replace('geometryArrayBytes(geometryState)','geometryModule.storageBytes(geometryState)');
  metrics=metrics.replaceAll('geometryArrayBytes(ensureGeometry())','geometryModule.storageBytes(ensureGeometry())')
   .replace('geometryArrayBytes(geometricPreview.scene.geometry)','sceneModule.sceneBytes(geometricPreview.scene)');
 }
 // Execute the actual lexical production bodies with only browser/DOM hooks
 // supplied here. The geometry/scene modules and admission boundaries are real.
 return new Function('env',`with(env){${helper}${status}${metrics}${restoreBody};return {status,syncSceneMetrics,restoreSharedScene};}`)(env);
}
try{
 const priorEnv=environment(),liveEnv=environment(),prior=build(priorEnv,true),live=build(liveEnv);
 priorEnv.ensureGeometry=()=>priorEnv.geometryState;liveEnv.ensureGeometry=()=>liveEnv.geometryState;
 const expected=prior.status();prior.syncSceneMetrics();assert.ok(__viewAdmissions>=4,'retired reporting must really execute full geometry admissions');
 __viewAdmissions=0;
 for(let poll=0;poll<120;poll++)assert.deepEqual(live.status(),expected);
 live.syncSceneMetrics();assert.equal(__viewAdmissions,0,'status and byte labels must not readmit already-owned coordinates');
 const observed=live.status();assert.equal(observed.geometricVisualization.previewBytes,arrayBytes(preview.geometry));
 assert.equal(observed.geometryComputer.stateBytes,arrayBytes(liveEnv.geometryState));
 for(const [id,value]of priorEnv.nodes){const actual=liveEnv.nodes.get(id);assert.ok(actual,id);
  for(const key of ['textContent','title','hidden','dataset','style'])assert.deepEqual(actual[key],value[key],id+':'+key);}
 const expectedResident=M.storageBytes(payload).typedArrayBytes+arrayBytes(liveEnv.geometryState)+report.modelBytes+15
  +arrayBytes(preview.geometry)+observationBytes+3072;
 assert.equal(liveEnv.nodes.get('resident').textContent,String(expectedResident));
 assert.equal(liveEnv.nodes.get('lab-ram').textContent,String(expectedResident+16384));
 for(const mode of ['geometry','neural','language','rotor']){
  const left=environment(),right=environment();
  for(const env of [left,right]){
   env.ensureGeometry=()=>env.geometryState;env.isGeometricView=()=>false;
   env.isGeometryView=()=>mode==='geometry';env.isNeuralView=()=>mode==='neural';env.isLanguageView=()=>mode==='language';
   env.neural={status:()=>({neurons:16,factorCount:8,modelBytes:256})};env.neuralView.status=()=>({pointCount:16,layer:-1});
   env.language={status:()=>({hidden:8,modelBytes:128,vocabulary:64,context:16,running:false})};
   env.languageView.status=()=>({hidden:8,edgeCount:16,captureTime:.2});env.rotorVisible=mode==='rotor';
   env.rotor={status:()=>({bound:true,count:payload.count,bits:16,codecLayoutBytes:32,cpuCheckpointBytes:64,phaseRegisterBytes:128})};
  }
  build(left,true).syncSceneMetrics();__viewAdmissions=0;build(right).syncSceneMetrics();
  assert.equal(__viewAdmissions,0,mode+' byte labels must not trigger full coordinate admission');
  for(const [id,value]of left.nodes)for(const key of ['textContent','title','hidden','dataset','style'])
   assert.deepEqual(right.nodes.get(id)[key],value[key],mode+':'+id+':'+key);
 }
 // The prior production function can be supplied from owned scratch for a
 // complete differential during an edit. Routine runs retain the same real
 // geometry/byte assertions plus final-label and mutation invariants below.
 const modes=['base','geometry','neural','language','omni','dynamics','ai','rotor','geometric','guest','program','registers','held','rejected'];
 function modeEnvironment(mode){
  const env=environment(),state=env.geometric.status();env.ensureGeometry=()=>env.geometryState;
  env.isGeometricView=()=>['geometric','guest','program','registers','held','rejected'].includes(mode);
  env.isGeometryView=()=>mode==='geometry';env.isNeuralView=()=>mode==='neural';env.isLanguageView=()=>mode==='language'||mode==='omni';
  env.neural={status:()=>({neurons:16,factorCount:8,modelBytes:256})};env.neuralView.status=()=>({pointCount:16,layer:-1});
  env.language={status:()=>({hidden:8,modelBytes:128,vocabulary:64,context:16,running:mode==='omni',omni:mode==='omni'?{replayBytes:12,pendingBytes:4}:null})};
  env.languageView.status=()=>({hidden:8,edgeCount:16,captureTime:.2});env.rotorVisible=mode==='rotor';
  env.rotor={status:()=>({bound:true,count:payload.count,bits:16,codecLayoutBytes:32,cpuCheckpointBytes:64,phaseRegisterBytes:128})};
  if(mode==='dynamics'||mode==='ai'){
   const sample={request:{mode:mode==='ai'?'ai':'logic',nodeCount:3,caseCount:2},degrees:new Uint32Array(6),positions:new Float32Array(18),completedTicks:4};
   env.activeSample=()=>sample;env.ai={status:()=>({trainedPatterns:7,lastReceipt:{completedTicks:4,engine:'cpu',readout:{text:'abc'}}})};
   env.dynamics={status:()=>({lastReceipt:{completedTicks:4,readout:{value:3,matches:false,minMargin:.125}}})};
  }
  if(['geometric','registers','held','rejected','guest','program'].includes(mode))state.language={parameterCount:35872,layers:3,ffn:161,width:16,
   factorRank:16,factorParameterCount:31632,effectiveParameterCount:30600,steps:658};
  if(mode==='guest')state.service={...state.service,kind:'guest',retiredInstructions:12345,frameHz:60,gameTicHz:35,frames:12,rasterPixels:1000,rasterCalls:9,governor:{instructionLimit:64,pixelLimit:99}};
  if(mode==='program'){state.service.running=false;state.lastReceipt={operation:'GEOMETRISKT PROGRAM',elapsedMs:5,retiredInstructions:1234};}
  if(mode==='registers')Object.assign(env.geometricPreview,{source:'geometric-registers',virtualTransitions:42,registerBytes:16,registerCacheBytes:8,
   registerSample:{positions:new Float32Array(6),addresses:new Uint32Array(2),clouds:new Uint8Array(2)}});
  if(mode==='held')env.geometricPreviewHold='PREPARING';
  if(mode==='rejected'){env.geometricPreview.scoring=true;env.geometricPreview.phase='BACKWARD';state.service.activity='RETAINED_BEST';}
  return env;
 }
 for(const mode of modes){
  const left=modeEnvironment(mode),right=modeEnvironment(mode),current=build(right);let old;
  if(priorMetrics){old=build(left,false,true);old.syncSceneMetrics();}
  current.syncSceneMetrics();
  const arrays=Number(right.nodes.get('resident').textContent);
  assert.equal(right.nodes.get('render-bytes').textContent,'16384',mode);
  assert.equal(right.nodes.get('lab-ram').textContent,String(arrays+16384),mode);
  if(old)for(const [id,value]of left.nodes)for(const key of ['textContent','title','hidden','dataset','style'])
   assert.deepEqual(right.nodes.get(id)?.[key],value[key],mode+':prior:'+id+':'+key);
  assert.match(right.nodes.get('scene-label').textContent,/GEMENSAMMA PUNKTER$/);
  assert.match(right.nodes.get('pair-count').textContent,/en geometri för data, rörelse, matris och AI$/);
  textWrites=hiddenWrites=0;current.syncSceneMetrics();
  assert.equal(textWrites,0,mode+' stable forced metrics must not replace any text node');
  assert.equal(hiddenWrites,0,mode+' stable forced metrics must not toggle visibility');
  if(mode==='geometric'){
   const value=right.nodes.get('resident').textContent;right.geometric.status().service.workerInputArrayBytes+=37;
   current.syncSceneMetrics();assert.equal(Number(right.nodes.get('resident').textContent),Number(value)+37,'Fresh working bytes change immediately');
   assert.equal(Number(right.nodes.get('lab-ram').textContent),arrays+16384+37,'Count new work once');
  }
 }
 // Byte lengths are sampled, never cached: changing a private owned buffer's
 // extent is visible immediately even though reporting supplies no proof.
 const original=liveEnv.geometricPreview;liveEnv.geometricPreview=null;
 assert.equal(live.status().geometricVisualization.previewBytes,0);liveEnv.geometricPreview=original;
 const old=liveEnv.geometryState.frames,beforeBytes=live.status().geometryComputer.stateBytes;
 liveEnv.geometryState.frames=new Float32Array(old.length+9);
 assert.equal(live.status().geometryComputer.stateBytes,beforeBytes+36);liveEnv.geometryState.frames=old;
 // Public input still crosses the real validating, copying installation
 // boundary. A caller cannot borrow the view's earlier admission by identity.
 const external=S.cloneScene(current);__viewAdmissions=0;live.restoreSharedScene(external);assert.ok(__viewAdmissions>0);
 assert.notEqual(liveEnv.geometryState.localPositions,external.geometry.localPositions);
 const installed=liveEnv.geometryState;external.geometry.localPositions.fill(NaN);
 assert.ok(installed.localPositions.every(Number.isFinite));__viewAdmissions=0;live.status();live.syncSceneMetrics();assert.equal(__viewAdmissions,0);
 assert.throws(()=>live.restoreSharedScene(external),/GEOMETRY_POINT_POSITION_INVALID/);assert.equal(liveEnv.geometryState,installed);
 assert.throws(()=>S.cloneScene(external),/GEOMETRY_POINT_POSITION_INVALID/);
 const malformed=structuredClone(machine);malformed.scene.geometry.localPositions[malformed.scene.geometry.localPositions.length-1]=NaN;
 assert.throws(()=>C.describe(malformed,{includeObservation:true}),/GEOMETRY_POINT_POSITION_INVALID/);
 assert.match(view,/geometryModule\.storageBytes\(candidate\)/,'rotor publication must retain its independent geometric check');
}finally{delete globalThis.__viewAdmissions;}
""")

    def test_dashboard_timer_tools_theme_and_disposal_without_real_jobs(self):
        self.run_js("""
class Element {
 constructor(doc){this.doc=doc;this.attrs={};this.handlers=new Map();this.hidden=false;this.textContent='';
  this.style={setProperty:(name,value)=>{this.style[name]=value;}};
  this.classList={toggle:()=>{}};this.child=null;}
 setAttribute(key,value){this.attrs[key]=String(value);}getAttribute(key){return this.attrs[key]??null;}
 addEventListener(name,fn){if(!this.handlers.has(name))this.handlers.set(name,[]);this.handlers.get(name).push(fn);}
 removeEventListener(name,fn){this.handlers.set(name,(this.handlers.get(name)||[]).filter(x=>x!==fn));}
 emit(name,event={}){for(const fn of this.handlers.get(name)||[])fn(event);}
 querySelector(){return this.child;}appendChild(child){this.child=child;}insertBefore(child){this.child=child;}
 focus(){this.doc.activeElement=this;}
}
const ids=['frame-chart','frame-value','frame-note','time-chart','time-value','time-note',
 'work-chart','work-value','work-note','telemetry-state','tool-point','tool-data','tool-program','tool-merkle',
 'clear-pack-cache','pack-cache-size','pack-summary','pack-total-value','pack-total-chart','pack-total-note'];
const doc={hidden:false,nodes:new Map(),buttons:[],bars:[],handlers:new Map(),
 getElementById(id){return this.nodes.get(id)||null;},
 querySelectorAll(selector){return selector==='[data-tool]'?this.buttons:selector==='[data-byte-value]'?this.bars:[];},
 createElementNS(){return new Element(this);},
 addEventListener:Element.prototype.addEventListener,removeEventListener:Element.prototype.removeEventListener,
 emit:Element.prototype.emit};
doc.documentElement=new Element(doc);
for(const id of ids)doc.nodes.set(id,new Element(doc));
for(const key of ['point','data','program','merkle']){const el=new Element(doc);el.setAttribute('data-tool',key);doc.buttons.push(el);}
for(const key of ['model','packed','render','archive']){const el=new Element(doc);el.setAttribute('data-byte-value',key);doc.bars.push(el);}
let time=0,live=true,id=0,clears=0;const timers=new Map();
const state={playing:false,busy:false,targetHz:60,bytes:{typedArrayBytes:100,packedPayloadBytes:25},renderBytes:200,archiveBytes:0,
 packCache:{entries:9,serializedBytes:81920,compactSerializedBytes:8192,maxEntries:64,maxBytes:2097152}};
const board=D.createDashboard({document:doc,status:()=>state,isLive:()=>live,now:()=>time,
 setTimer:(fn,delay)=>{assert.equal(delay,1000);timers.set(++id,fn);return id;},
 clearTimer:id=>timers.delete(id),clearPackCache:()=>{clears++;state.packCache.entries=0;
  state.packCache.serializedBytes=0;state.packCache.compactSerializedBytes=0;}});
assert.equal(timers.size,1);assert.equal(board.status().sampleCount,0);
assert.equal(doc.getElementById('work-value').textContent,'—');
assert.equal(doc.getElementById('work-note').textContent,'Inga körningar ännu');
assert.equal(board.status().packCount,0);assert.equal(board.status().lastPack,null);
assert.equal(doc.getElementById('pack-total-value').textContent,'—');
assert.equal(doc.getElementById('clear-pack-cache').disabled,false);assert.equal(clears,0);
time=1000;[...timers.values()][0]();
assert.equal(board.status().latest.fps,0);assert.equal(doc.getElementById('frame-value').textContent,'0.0');
assert.equal(doc.getElementById('time-value').textContent,'—');
board.recordOperation({kind:'program',cpuMs:8.5,units:128,errors:0});
assert.equal(doc.getElementById('work-value').textContent,'8.50');
assert.equal(board.status().operationCount,1);
const metrics={contentRecords:8,uniqueContentRecords:8,deduplicatedContentRecords:0,
 hashedRecords:9,reusedRecords:0,hashedBytes:65536,reusedBytes:0,hashBatches:2,
 cacheEntries:9,cacheSerializedBytes:81920};
board.recordPack({engine:'gpu',packMs:2000,prepareMs:30,archiveMs:20,compactReused:false,metrics});
board.recordPack({engine:'gpu',packMs:75,prepareMs:12,archiveMs:2,compactReused:true,
 metrics:{...metrics,hashedRecords:0,reusedRecords:9,hashedBytes:0,reusedBytes:65536,hashBatches:0}});
assert.equal(board.status().packCount,2);assert.equal(board.status().lastPack.packMs,75);
assert.equal(doc.getElementById('pack-total-value').textContent,'75.00 ms');
assert.match(doc.getElementById('pack-summary').textContent,/0 nyhashade.*9 återanvända/);
assert.match(doc.getElementById('pack-summary').textContent,/GPU-jobb 0/);
assert.equal(doc.getElementById('pack-total-chart').getAttribute('data-observations'),'2');
assert.match(doc.getElementById('pack-total-chart').getAttribute('aria-label'),/Total väggtid/);
assert.equal(board.status().operationCount,1,'pack elapsed time must never enter CPU work');
assert.equal(doc.getElementById('work-value').textContent,'8.50');assert.equal(timers.size,1);
state.busy=true;board.refresh();assert.equal(doc.getElementById('clear-pack-cache').disabled,true);
doc.getElementById('clear-pack-cache').emit('click');assert.equal(clears,0);
state.busy=false;board.refresh();doc.getElementById('clear-pack-cache').emit('click');
assert.equal(clears,1);assert.equal(doc.getElementById('clear-pack-cache').disabled,true);
assert.equal(board.status().packCount,2,'clearing reuse retains the measured comparison history');
board.activateTool('data');assert.equal(doc.getElementById('tool-data').hidden,false);
assert.equal(doc.getElementById('tool-point').hidden,true);
assert.equal(doc.buttons[1].getAttribute('aria-selected'),'true');
let prevented=false;doc.buttons[1].emit('keydown',{key:'ArrowRight',preventDefault(){prevented=true;}});
assert.ok(prevented);assert.equal(board.status().activeTool,'program');assert.equal(doc.activeElement,doc.buttons[2]);
const applied=board.setTheme({base:'#111111',info:'#87afd7',bad:'#ffffff',accent:'url(secret)'});
assert.equal(applied,2);assert.equal(doc.documentElement.style['--info'],'#87afd7');
assert.equal(doc.documentElement.style['--bad'],undefined);
board.setActive(false);assert.equal(timers.size,0);const samples=board.status().sampleCount;
time=10000;assert.equal(board.sample(),null);assert.equal(board.status().sampleCount,samples);
board.setActive(true);assert.equal(timers.size,1);
doc.hidden=true;doc.emit('visibilitychange');assert.equal(timers.size,0);assert.equal(board.status().active,false);
doc.hidden=false;doc.emit('visibilitychange');assert.equal(timers.size,1);
board.dispose();assert.equal(timers.size,0);assert.equal(board.status().active,false);
assert.equal(board.status().timerActive,false);assert.equal(doc.handlers.get('visibilitychange').length,0);
assert.ok(doc.buttons.every(button=>(button.handlers.get('click')||[]).length===0));
assert.equal(doc.getElementById('clear-pack-cache').handlers.get('click').length,0);
assert.equal(board.recordPack({}),null,'disposed dashboard accepts no observations');
""")

    def test_sliding_charts_preserve_observations_with_damped_scale_and_sparse_completion_curve(self):
        self.run_js(r"""
class Element{
 constructor(){this.attrs={};this.children=[];this.handlers=new Map();this.textContent='';this.style={setProperty(){}};this.classList={toggle(){}};}
 setAttribute(key,value){this.attrs[key]=String(value);}getAttribute(key){return this.attrs[key]??null;}
 querySelector(selector){return this.children.find(child=>selector==='[data-series="primary"]'?child.attrs['data-series']==='primary':Object.hasOwn(child.attrs,'data-last-point'))||null;}
 appendChild(child){this.children.push(child);}insertBefore(child,before){this.children.splice(this.children.indexOf(before),0,child);}
 addEventListener(name,fn){if(!this.handlers.has(name))this.handlers.set(name,[]);this.handlers.get(name).push(fn);}
 removeEventListener(name,fn){this.handlers.set(name,(this.handlers.get(name)||[]).filter(value=>value!==fn));}
}
const doc={hidden:false,nodes:new Map(),documentElement:new Element(),
 getElementById(id){if(!this.nodes.has(id))this.nodes.set(id,new Element());return this.nodes.get(id);},
 querySelectorAll:()=>[],createElementNS:()=>new Element(),addEventListener(){},removeEventListener(){}},
 node=id=>doc.getElementById(id),path=id=>node(id).querySelector('[data-series="primary"]').getAttribute('d'),
 vertices=id=>(path(id).match(/[MC][^MC]*/g)||[]).map(part=>{const n=part.slice(1).trim().split(/\s+/).map(Number);return {command:part[0],x:n.at(-2),y:n.at(-1)};});
let time=0,reads=0;const board=D.createDashboard({document:doc,status:()=>{reads++;return {targetHz:60};},now:()=>time,
 setTimer:()=>1,clearTimer(){}});
// Below30FPS leaves unused reduction buckets, not pauses. Values near bucket
// edges previously changed membership every time the viewport advanced.
for(const [timestamp,frameMs]of [[3,1],[68,2],[127,9],[203,3],[267,4],[331,2]]){
 time=timestamp;board.recordFrame({timestamp,frameMs});board.tick();
}
time=1000;board.tick();const beforeTime=vertices('time-chart'),beforeFPS=vertices('frame-chart'),
 extent=Number(node('time-chart').getAttribute('data-scale-max')),frameSamples=board.status().graphFrameSamples;
assert.equal(beforeTime.length,6);assert.equal(beforeTime.filter(v=>v.command==='M').length,1,
 'empty buckets cannot fragment sparse actual observations');
assert.ok(extent>=9&&extent<=10.8);assert.ok(node('time-scale').textContent.startsWith('0–'));
assert.equal(node('time-chart').getAttribute('data-window-ms'),'3000');
assert.equal(board.status().graphWindowMs,3000);
assert.ok(Math.abs((beforeTime.at(-1).x-beforeTime[0].x)-296*(331-3)/3000)<.011,
 'the same measured peaks use the requested3s horizontal window');
const beforeScales=new Map(['time-chart','frame-chart'].map(id=>[id,Number(node(id).getAttribute('data-scale-max'))]));
for(let stamp=1020;stamp<=1220;stamp+=20){time=stamp;board.tick();
 for(const [id,before]of [['time-chart',beforeTime],['frame-chart',beforeFPS]]){
  const after=vertices(id);assert.equal(after.length,before.length);
  after.forEach((v,i)=>{const actual=(46-v.y)/44*Number(node(id).getAttribute('data-scale-max')),
   expected=(46-before[i].y)/44*beforeScales.get(id);
   assert.ok(Math.abs(actual-expected)<.02,'axis easing cannot alter historical measured values');
   assert.ok(Math.abs((v.x-before[i].x)+296*(stamp-1000)/3000)<.011,'only the time-axis translation changes');});
 }
}
assert.equal(board.status().graphFrameSamples,frameSamples);assert.equal(reads,1);
// Peaks survive later values in the same bucket; an expired peak lets the
// scale release gently instead of flattening every subsequent measurement.
time=10001;board.recordFrame({timestamp:time,frameMs:1});board.tick();
time=10150;board.recordFrame({timestamp:time,frameMs:4});board.tick();
time=10160;board.recordFrame({timestamp:time,frameMs:1});board.tick();
time=10180;board.tick();assert.ok(Math.abs((46-vertices('time-chart').at(-1).y)/44*Number(node('time-chart').getAttribute('data-scale-max'))-4)<.01,
 'a later small value must not erase the4ms peak in its bucket');
time=10200;board.tick();assert.ok(Number(node('time-chart').getAttribute('data-scale-max'))<10.8);
assert.ok(vertices('time-chart').some(v=>v.command==='M'),'long actual draw gaps split runs');
for(const [timestamp,cpuMs]of [[11000,8],[11100,2],[11900,4]]){
 time=timestamp;board.recordOperation({kind:'program',timestamp,cpuMs});
}
const work=vertices('work-chart');assert.equal(work.length,3);assert.deepEqual(work.map(v=>v.command),['M','C','C']);
assert.deepEqual(work.map(v=>v.x),[271.36,274.32,298]);
assert.equal(node('work-chart').getAttribute('data-observations'),'3');
assert.equal(node('work-chart').getAttribute('data-window-ms'),'10000');
time=17900;board.tick();assert.equal(node('work-chart').getAttribute('data-observations'),'3',
 'sparse job observations older than5s must retain their independent10s window');
assert.match(node('work-chart').getAttribute('aria-label'),/inte löpande CPU/);
const count=board.status().totalOperations;time=21950;board.tick();
assert.equal(node('work-chart').getAttribute('data-observations'),'0');
assert.ok(Number(node('work-chart').getAttribute('data-scale-max'))<9.6);assert.equal(board.status().totalOperations,count);
board.dispose();
// Numeric counters use an explicitly labelled1s mean at most4Hz; the raw
// graph still shows the real per-frame spikes rather than a smoothed trace.
time=0;const live=D.createDashboard({document:doc,status:()=>({targetHz:60}),now:()=>time,setTimer:()=>1,clearTimer(){}});
for(let i=1;i<=30;i++){
 time=i*20;live.recordFrame({timestamp:time,frameMs:i%2?1:3});live.tick();
 if(i===14){assert.equal(node('frame-value').textContent,'50.0');assert.equal(node('time-value').textContent,(25/13).toFixed(2));}
 if(i===15){assert.equal(node('time-value').textContent,(25/13).toFixed(2),'a new raw sample does not immediately flash the numeric label');}
}
time=750;live.tick();assert.equal(node('frame-value').textContent,'50.0');assert.equal(node('time-value').textContent,'2.00');
assert.match(node('time-note').textContent,/1 s snitt/);
assert.equal(node('frame-chart').getAttribute('data-scale-max'),'60','floating arithmetic must not enlarge the target scale');
assert.ok(new Set(vertices('time-chart').map(v=>v.y)).size>1,'raw measured spikes remain in the curve');
time=1750;live.tick();assert.equal(node('frame-value').textContent,'0.0');assert.equal(node('time-value').textContent,'—');
live.dispose();
// A hidden interval shorter than one reduction bucket still splits runs.
// The pre-hide9ms peak cannot win the resumed run's representative.
time=0;const gap=D.createDashboard({document:doc,status:()=>({targetHz:60}),now:()=>time,setTimer:()=>1,clearTimer(){}});
time=80;gap.recordFrame({timestamp:time,frameMs:1});gap.tick();
time=100;gap.recordFrame({timestamp:time,frameMs:9});gap.tick();
time=101;gap.setActive(false);time=105;gap.setActive(true);
time=110;gap.recordFrame({timestamp:time,frameMs:1});gap.tick();
time=140;gap.recordFrame({timestamp:time,frameMs:1});gap.tick();time=160;gap.tick();
assert.deepEqual(vertices('time-chart').map(v=>v.command),['M','M','C']);
assert.equal(vertices('time-chart')[1].x,293.07,'the resumed segment starts at110ms, not the pre-hide100ms peak');
assert.equal(gap.status().graphFrameSamples,4,'reduction never rewrites the raw measured samples');gap.dispose();
// Reproduce a startup50ms spike followed by0.6ms work: the graph must regain
// useful height after the spike expires, rather than keep a lifetime high.
time=0;const adaptive=D.createDashboard({document:doc,status:()=>({targetHz:60}),now:()=>time,setTimer:()=>1,clearTimer(){}});
time=20;adaptive.recordFrame({timestamp:time,frameMs:50});adaptive.tick();let releaseStart=0;
for(let i=1;i<=800;i++){
 time=20+i*20;adaptive.recordFrame({timestamp:time,frameMs:.6});adaptive.tick();
 const scale=Number(node('time-chart').getAttribute('data-scale-max'));assert.ok(scale>=.6&&Number.isFinite(scale));
 if(i===150){releaseStart=scale;assert.ok(scale>=50,'visible startup peak must fit');}
 if(i===160){assert.ok(scale<releaseStart&&scale>1,'expired peak releases softly instead of snapping');}
}
assert.ok(Number(node('time-chart').getAttribute('data-scale-max'))<1,'ordinary0.6ms work must fill a useful fraction of the chart');
assert.ok(vertices('time-chart').at(-1).y<12);assert.equal(adaptive.status().graphFrameSamples,801);
// Every cubic handle remains between its two real endpoints, so visual hills
// cannot fabricate overshoot. Separate raw runs keep separate filled areas.
let previous=null;
for(const part of path('time-chart').match(/[MC][^MC]*/g)||[]){
 const n=part.slice(1).trim().split(/\s+/).map(Number),point={x:n.at(-2),y:n.at(-1)};
 if(part[0]==='C'){
  assert.ok(n[0]>=previous.x&&n[2]<=point.x&&n[0]<=n[2]);
  for(const t of [.1,.5,.9]){const y=(1-t)**3*previous.y+3*(1-t)**2*t*n[1]+3*(1-t)*t*t*n[3]+t**3*point.y;
   assert.ok(y>=Math.min(previous.y,point.y)-1e-8&&y<=Math.max(previous.y,point.y)+1e-8);}
 }
 previous=point;
}
adaptive.dispose();
// Every admitted finite completed-job duration must produce finite SVG and
// scale state, even beyond real service ranges and after the peak expires.
time=0;const huge=D.createDashboard({document:doc,status:()=>({targetHz:60}),now:()=>time,setTimer:()=>1,clearTimer(){}});
time=20;huge.recordOperation({kind:'program',timestamp:time,cpuMs:Number.MAX_VALUE});huge.tick();
for(let i=1;i<=660;i++){
 time=20+i*20;huge.tick();assert.ok(Number.isFinite(Number(node('work-chart').getAttribute('data-scale-max'))));
 assert.ok(!/NaN|Infinity/.test(path('work-chart')));
}
huge.dispose();
""")

    def test_live_charts_follow_display_time_without_inventing_frames_or_completed_jobs(self):
        self.run_js(r"""
class Element{
 constructor(){this.attrs={};this.children=[];this.handlers=new Map();this.textContent='';this.style={setProperty(){}};this.classList={toggle(){}};}
 setAttribute(key,value){this.attrs[key]=String(value);}getAttribute(key){return this.attrs[key]??null;}
 querySelector(selector){return this.children.find(child=>selector==='[data-series="primary"]'?child.attrs['data-series']==='primary':Object.hasOwn(child.attrs,'data-last-point'))||null;}
 appendChild(child){this.children.push(child);}insertBefore(child,before){this.children.splice(this.children.indexOf(before),0,child);}
 addEventListener(name,fn){if(!this.handlers.has(name))this.handlers.set(name,[]);this.handlers.get(name).push(fn);}
 removeEventListener(name,fn){this.handlers.set(name,(this.handlers.get(name)||[]).filter(value=>value!==fn));}
 emit(name){for(const fn of this.handlers.get(name)||[])fn();}
}
const doc={hidden:false,nodes:new Map(),handlers:new Map(),documentElement:new Element(),
 getElementById(id){if(!this.nodes.has(id))this.nodes.set(id,new Element());return this.nodes.get(id);},
 querySelectorAll:()=>[],createElementNS:()=>new Element(),
 addEventListener:Element.prototype.addEventListener,removeEventListener:Element.prototype.removeEventListener,emit:Element.prototype.emit};
let time=0,live=true,slowReads=0,id=0;const timers=new Map(),state={playing:true,busy:true,targetHz:60},
 board=D.createDashboard({document:doc,status:()=>{slowReads++;return state;},isLive:()=>live,now:()=>time,
  setTimer:(fn,delay)=>{assert.equal(delay,1000);timers.set(++id,fn);return id;},clearTimer:id=>timers.delete(id)}),
 node=id=>doc.getElementById(id),path=id=>node(id).querySelector('[data-series="primary"]').getAttribute('d');
assert.equal(timers.size,1);assert.match(node('telemetry-state').textContent,/upp till 60 Hz/);
const reads=slowReads,initialPaints=board.status().graphPaintCount;
for(let frame=1;frame<=60;frame++){
 time=frame*1000/60;assert.equal(board.recordFrame({timestamp:time,frameMs:frame===35?9:2}),true);board.tick(time);
}
assert.equal(board.status().graphFrameSamples,60);assert.equal(board.status().graphPaintCount-initialPaints,60);
assert.equal(slowReads,reads,'display ticks must not perform full status/pack/tool refresh');
assert.equal(node('frame-value').textContent,'60.0');assert.equal(node('time-value').textContent,'2.12');
assert.match(node('frame-note').textContent,/1 s snitt.*16\.67 ms.*3 s/);assert.match(node('time-chart').getAttribute('aria-label'),/3 sekunder/);
assert.ok(Number(node('frame-chart').getAttribute('data-observations'))<=91);
assert.equal(board.recordFrame({timestamp:time,frameMs:0,rendered:false}),false);assert.equal(board.status().graphFrameSamples,60);
for(const [timestamp,cpuMs]of [[1100,8.5],[1400,3.25],[1900,12.5]]){time=timestamp;board.recordOperation({kind:'program',timestamp,cpuMs});}
assert.equal(board.status().operationCount,3);assert.equal(node('work-value').textContent,'12.50');
const points=(path('work-chart').match(/[MC][^MC]*/g)||[]).map(part=>Number(part.slice(1).trim().split(/\s+/).at(-2)));
assert.deepEqual(points,[274.32,283.2,298],'curve vertices must represent actual completion times, not equally spaced jobs');
assert.equal((path('work-chart').match(/M/g)||[]).length,1);assert.equal((path('work-chart').match(/C/g)||[]).length,2);
const frames=board.status().graphFrameSamples,operations=board.status().totalOperations,lastValue=node('work-value').textContent;
for(let frame=1;frame<=60;frame++){time=1900+frame*1000/60;board.tick(time);}
assert.equal(board.status().graphFrameSamples,frames,'held model display ticks are not actual draw observations');
assert.equal(board.status().totalOperations,operations);assert.equal(node('work-value').textContent,lastValue);
assert.equal(node('work-chart').getAttribute('data-observations'),'3');assert.ok(Number(node('work-chart').querySelector('[data-last-point]').getAttribute('cx'))<298);
const paints=board.status().graphPaintCount;
for(let frame=1;frame<=120;frame++){time=2900+frame*1000/120;board.tick(time);}
assert.equal(board.status().graphPaintCount-paints,60,'a120Hz caller may paint charts at most60Hz');
assert.equal(slowReads,reads+3,'only real completed operation refreshes may request slow state');
assert.equal(board.tick(time-1000),false);assert.throws(()=>board.tick(NaN));
doc.hidden=true;doc.emit('visibilitychange');const hiddenPaints=board.status().graphPaintCount;
time=5000;assert.equal(board.tick(),false);assert.equal(board.recordFrame({timestamp:time,frameMs:2}),false);
assert.equal(board.status().graphPaintCount,hiddenPaints);assert.equal(timers.size,0);
doc.hidden=false;time=6000;doc.emit('visibilitychange');assert.equal(timers.size,1);
time=6100;board.recordFrame({timestamp:time,frameMs:4});board.tick();assert.equal(node('frame-value').textContent,'—','hidden time is not a measured frame interval');
time=6150;board.recordFrame({timestamp:time,frameMs:3});board.tick();
time=6250;board.tick();assert.equal(node('frame-value').textContent,'20.0');
assert.equal((path('time-chart').match(/M/g)||[]).length,1,'the pre-hide run has left the3s viewport');
assert.equal(node('work-chart').getAttribute('data-observations'),'3','jobs older than5s remain in their10s viewport');
for(let frame=1;frame<=2400;frame++)board.recordFrame({timestamp:6150+frame*1000/120,frameMs:2});
time=26150;board.tick();assert.equal(board.status().graphFrameSamples,1200,'raw frame retention must remain bounded');
assert.ok(Number(node('frame-chart').getAttribute('data-observations'))<=91);
assert.equal(node('work-chart').getAttribute('data-observations'),'0','completed markers leave the10s viewport without adding fake jobs');
assert.equal(node('work-value').textContent,lastValue);assert.equal(board.status().totalOperations,3);
live=false;board.tick(time+20);assert.equal(timers.size,0);assert.equal(board.status().active,false);
live=true;board.setActive(true);assert.equal(timers.size,1);board.setActive(false);assert.equal(timers.size,0);
board.dispose();const disposed=board.status().graphPaintCount;assert.equal(board.tick(time+1000),false);
assert.equal(board.recordFrame({timestamp:time+1000,frameMs:2}),false);assert.equal(board.status().graphPaintCount,disposed);
assert.equal(doc.handlers.get('visibilitychange').length,0);assert.equal(timers.size,0);
const view=readFileSync('qml/components/engine/RelationCloud.js','utf8'),start=view.indexOf('        function frame(stamp)'),end=view.indexOf('        function schedule()',start),body=view.slice(start,end);
assert.ok(body.indexOf('dashboard?.tick(performance.now())')<body.indexOf('if(!framePacer.due'));
assert.ok(body.indexOf('dashboard?.tick(performance.now())')<body.indexOf('if(dataChanged||workActive)'));
assert.ok(body.indexOf('dashboard?.recordFrame(')>body.indexOf('renderer.render(scene,camera)'),'only actual renders record a frame');
assert.equal(source.includes('requestAnimationFrame'),false,'dashboard must reuse the view display callback, not start another loop');
// Completed zero-frame windows replace current counters without deleting the
// historical observations, and visible resume cannot revive an old sample.
time=0;const idle=D.createDashboard({document:doc,status:()=>state,isLive:()=>live,now:()=>time,
 setTimer:fn=>{timers.set(++id,fn);return id;},clearTimer:id=>timers.delete(id)});
time=100;idle.recordFrame({timestamp:time,frameMs:2});time=116.7;idle.recordFrame({timestamp:time,frameMs:3});
time=250;idle.tick();assert.equal(node('frame-value').textContent,'59.9');time=1000;idle.sample();
time=2000;const noFrames=idle.sample();assert.equal(noFrames.frames,0);
assert.equal(node('frame-value').textContent,'0.0');assert.equal(node('time-value').textContent,'—');
assert.equal(idle.status().graphFrameSamples,2,'idle samples must not manufacture frame observations');
time=2500;idle.recordFrame({timestamp:time,frameMs:4});
assert.equal(node('frame-value').textContent,(1000/(2500-116.7)).toFixed(1),'an actual visible resume interval must include its real draw gap');
time=2516.7;idle.recordFrame({timestamp:time,frameMs:2});
time=2750;idle.tick();assert.equal(node('frame-value').textContent,(2000/(2516.7-116.7)).toFixed(1),
 'the labelled recent-interval average retains the actual long draw gap');
time=3000;doc.hidden=true;doc.emit('visibilitychange');time=10000;doc.hidden=false;doc.emit('visibilitychange');
assert.equal(node('frame-value').textContent,'—','resume before a new draw must not fall back to an oldFPS window');
assert.equal(node('time-value').textContent,'—');assert.equal(idle.status().graphFrameSamples,4);
time=10016.7;idle.recordFrame({timestamp:time,frameMs:2});assert.equal(node('frame-value').textContent,'—');
time=10033.4;idle.recordFrame({timestamp:time,frameMs:2});time=10250;idle.tick();assert.equal(node('frame-value').textContent,'59.9');
idle.dispose();assert.equal(timers.size,0);
// Use the actual0.1ms clock granularity and small callback jitter that an
// exact1/60 fake clock would hide. Every nominal slot still gets one paint.
time=0;const quantized=D.createDashboard({document:doc,status:()=>state,isLive:()=>live,now:()=>time,
 setTimer:fn=>{timers.set(++id,fn);return id;},clearTimer:id=>timers.delete(id)}),
 quantize=value=>Math.round(value*10)/10,jitter=[.2,-.2,.1,-.1];
let before=quantized.status().graphPaintCount;
for(let frame=1;frame<=60;frame++){time=quantize(frame*1000/60);assert.equal(quantized.tick(time),true);}
assert.equal(quantized.status().graphPaintCount-before,60,'quantized60Hz callbacks must not alias into30/45Hz');
before=quantized.status().graphPaintCount;
for(let frame=1;frame<=60;frame++){time=quantize(1000+frame*1000/60+jitter[frame%jitter.length]);assert.equal(quantized.tick(time),true);}
assert.equal(quantized.status().graphPaintCount-before,60,'bounded display jitter must keep the original nominal slots');
before=quantized.status().graphPaintCount;const origin=time;
for(let frame=1;frame<=120;frame++){time=quantize(origin+frame*1000/120);quantized.tick(time);}
assert.equal(quantized.status().graphPaintCount-before,60,'tolerance must not double-paint for a120Hz caller');
assert.equal(quantized.tick(time),false);assert.equal(quantized.tick(time-.1),false);
before=quantized.status().graphPaintCount;time=10000;assert.equal(quantized.tick(time),true);
assert.equal(quantized.status().graphPaintCount,before+1,'missed slots are skipped, never replayed');
assert.equal(quantized.tick(time+.1),false);quantized.dispose();assert.equal(timers.size,0);
""")


    def test_fast_completed_jobs_keep_the_full_time_window_with_actual_bounded_extrema(self):
        self.run_js(r"""
class Element{
 constructor(){this.attrs={};this.children=[];this.handlers=new Map();this.textContent='';this.style={setProperty(){}};this.classList={toggle(){}};}
 setAttribute(key,value){this.attrs[key]=String(value);}getAttribute(key){return this.attrs[key]??null;}
 querySelector(selector){return this.children.find(child=>selector==='[data-series="primary"]'?child.attrs['data-series']==='primary':Object.hasOwn(child.attrs,'data-last-point'))||null;}
 appendChild(child){this.children.push(child);}insertBefore(child,before){this.children.splice(this.children.indexOf(before),0,child);}
 addEventListener(name,fn){if(!this.handlers.has(name))this.handlers.set(name,[]);this.handlers.get(name).push(fn);}
 removeEventListener(name,fn){this.handlers.set(name,(this.handlers.get(name)||[]).filter(value=>value!==fn));}
}
const doc={hidden:false,nodes:new Map(),documentElement:new Element(),getElementById(id){if(!this.nodes.has(id))this.nodes.set(id,new Element());return this.nodes.get(id);},
 querySelectorAll:()=>[],createElementNS:()=>new Element(),addEventListener(){},removeEventListener(){}},
 node=id=>doc.getElementById(id),observed=new Map();
let time=0;const board=D.createDashboard({document:doc,status:()=>({targetHz:60}),now:()=>time,setTimer:()=>1,clearTimer(){}}),
 vertices=()=>{const scale=Number(node('work-chart').getAttribute('data-scale-max'));
  return(node('work-chart').querySelector('[data-series="primary"]').getAttribute('d').match(/[MC][^MC]*/g)||[]).map(part=>{
   const fields=part.slice(1).trim().split(/\s+/).map(Number),x=fields.at(-2),y=fields.at(-1);
   return{x,y,timestamp:time-10000+(x-2)*10000/296,value:(46-y)*scale/44};});},
 record=(timestamp,cpuMs)=>{time=timestamp;observed.set(timestamp,cpuMs);board.recordOperation({kind:'program',timestamp,cpuMs});},
 painted=()=>{time+=20;board.tick();return vertices();};
for(let index=1;index<=500;index++)record(index*30,2+(index*37)%71);
let points=painted();assert.equal(node('work-chart').getAttribute('data-window-ms'),'10000');
assert.ok(points.length>32&&points.length<=248);
assert.ok(points[0].x<8&&points.at(-1).x>296,'30ms completions must cover the real10s viewport, not only its right10%');
assert.equal(board.status().operationCount,32,'diagnostic operation history remains unchanged');
assert.equal(board.status().totalOperations,500);assert.equal(board.status().graphWorkWindowMs,10000);
function exactObserved(actual){for(const point of actual){
 const match=[...observed].find(([timestamp,value])=>Math.abs(timestamp-point.timestamp)<.18&&Math.abs(value-point.value)<.025);
 assert.ok(match,'every plotted endpoint must match a real observed completion: '+JSON.stringify(point));
 assert.ok(match[0]>=time-10000&&match[0]<=time);
}}
exactObserved(points);
// First/min/max/last retain a very short real spike and dip even when the
// same fixed bucket also receives ordinary intermediate completions.
for(const [timestamp,value]of [[15021,50],[15022,1],[15023,100],[15024,2],[15035,3]])record(timestamp,value);
points=painted();exactObserved(points);
for(const timestamp of [15022,15023,15035])assert.ok(points.some(point=>Math.abs(point.timestamp-timestamp)<.18));
const bytes=board.status().graphWorkHistoryBytes;assert.ok(bytes<=12*1024);assert.equal(board.status().graphWorkPointCapacity,248);
const total=board.status().totalOperations;
assert.throws(()=>board.recordOperation({kind:'program',timestamp:time,cpuMs:NaN}));
assert.equal(board.status().totalOperations,total);
// The retained plot budget depends on time buckets, not how many genuine
// completions arrive. Hidden recording avoids unrelated DOM paints here.
board.setActive(false);
for(let index=1;index<=5000;index++)record(16000+index*2,index%13===0?90:index%7===0?1:20);
board.setActive(true);time+=20;board.tick();points=vertices();
assert.ok(points.length<=248&&points.length>32);assert.ok(points[0].x<8&&points.at(-1).x>296);
exactObserved(points);assert.equal(board.status().graphWorkHistoryBytes,bytes);
assert.equal(board.status().totalOperations,5505);assert.equal(board.status().operationCount,32);
const count=board.status().totalOperations;time+=10001;board.tick();
assert.equal(node('work-chart').getAttribute('data-observations'),'0','old real completions must expire without extending or inventing the curve');
assert.equal(board.status().totalOperations,count);assert.equal(board.status().graphWorkHistoryBytes,bytes);
board.dispose();
""")


if __name__=='__main__':
    unittest.main()
