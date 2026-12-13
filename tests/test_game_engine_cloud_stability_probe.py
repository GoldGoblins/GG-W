"""Bounded reproducible stability probes for the actual geometric models.

Installed Node runs the production learner and geometry modules in RAM. The
probe retains only scalar summaries/short trajectories, never model dumps,
corpora, frames or profiles. Its Node memory samples are process measurements,
not GPU VRAM or the complete desktop application's memory consumption.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')
SOURCE = r"""
import assert from 'node:assert/strict';
import * as N from './qml/components/engine/RelationCloudNeural.js';
import * as V from './qml/components/engine/RelationCloudNeuralView.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import * as M from './qml/components/engine/RelationCloudMath.js';
import * as L from './qml/components/engine/RelationCloudLanguage.js';
import * as C from './qml/components/engine/RelationCloudModelCodec.js';

const SIZE=512,PATTERNS=32,SWEEPS=8;
const memory=()=>{globalThis.gc?.();const m=process.memoryUsage();
 return {rss:m.rss,heapUsed:m.heapUsed,heapTotal:m.heapTotal,external:m.external,arrayBuffers:m.arrayBuffers};};
const typedBytes=value=>Object.values(value).reduce((sum,array)=>sum+(ArrayBuffer.isView(array)?array.byteLength:0),0);
const parity=value=>{let p=0;for(;value;value>>>=1)p^=value&1;return p;};
const patterns=ternary=>Array.from({length:PATTERNS},(_,mu)=>Uint8Array.from({length:SIZE},(_,i)=>
 ternary&&i%4===0?90:parity(mu&(ternary?Math.floor(i/4)*3+i%4-1:i))?180:0));
const same=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);
const mismatch=(a,b)=>a.reduce((n,x,i)=>n+(x!==b[i]),0);
function fromResult(result){return {schema:N.MODEL_SCHEMA,neurons:result.neurons,factorCount:result.factorCount,
 factors:result.factors,states:result.states};}
function partial(pattern,fraction,seed){
 const out=pattern.slice(),indices=Uint16Array.from({length:SIZE},(_,i)=>i);let s=seed>>>0;
 for(let i=0;i<Math.floor(SIZE*fraction);i++){
  s=(Math.imul(s,1664525)+1013904223)>>>0;const j=i+s%(SIZE-i),at=indices[j];indices[j]=indices[i];indices[i]=at;out[at]=90;
 }
 return out;
}
function recall(model,input,sweeps=SWEEPS){return N.referenceNeural(N.createRequest(model,{operation:'recall',input,sweeps,threshold:0}));}
function radius(p,at=0){return Math.hypot(p[at],p[at+1],p[at+2]);}
function minimumPairDistance(positions){let value=Infinity;
 for(let i=0;i<positions.length/3;i++)for(let j=i+1;j<positions.length/3;j++)
  value=Math.min(value,Math.hypot(positions[i*3]-positions[j*3],positions[i*3+1]-positions[j*3+1],positions[i*3+2]-positions[j*3+2]));
 return value;
}
function boundLanguage(model,sample){
 let coefficientMax=0,radiusMax=0;for(const name of L.ARRAY_FIELDS){for(const x of model[name])assert.ok(Number.isFinite(x));}
 for(const name of ['input','hiddenBias','output','outputBias','generator'])for(const x of model[name])coefficientMax=Math.max(coefficientMax,Math.abs(x));
 for(let i=0;i<model.hidden;i++)radiusMax=Math.max(radiusMax,radius(model.positions,i*3));
 let activationMin=Infinity,activationMax=-Infinity,saturated=0;
 for(const x of sample.activations){assert.ok(Number.isFinite(x));activationMin=Math.min(activationMin,x);activationMax=Math.max(activationMax,x);saturated+=Math.abs(x)>.99;}
 return {coefficientMax,radiusMax,activationMin,activationMax,saturated};
}

const processStart=memory(),families=[];
for(const ternary of [false,true]){
 const rows=patterns(ternary);let model=N.createModel(SIZE);const growth=[];
 for(let mu=0;mu<PATTERNS;mu++){
  model=fromResult(N.referenceNeural(N.createRequest(model,{operation:'train',patterns:[rows[mu]]})));
  assert.equal(model.factorCount,mu+1);assert.equal(model.factors.byteLength,(mu+1)*SIZE);
  let exact=0,symbolErrors=0;
  for(let i=0;i<=mu;i++){
   const result=recall(model,N.makeNoisyInput(rows[i],.1,20261204+i));
   exact+=same(result.states,rows[i]);symbolErrors+=mismatch(result.states,rows[i]);
  }
  growth.push({factors:mu+1,modelArrayBytes:typedBytes(model),testedPatterns:mu+1,
   exactRecall:exact,exactRecallRate:exact/(mu+1),symbolErrorRate:symbolErrors/((mu+1)*SIZE)});
 }
 const carrierState=G.createGeometry(M.createModel({clouds:9,pointsPerCloud:64,layout:'central',distribution:'volume'}),{normalize:true});
 const layout=V.createNeuralLayout(SIZE,carrierState.clouds);let carrier=G.observeGeometry(carrierState,0),snapshot=V.projectNeuralGeometry(carrier,rows[0],layout);
 const positionsIdentity=snapshot.positions,referencesIdentity=snapshot.references,carrierIdentity=carrier.positions;
 const directions=new Float32Array(SIZE*3),initialRadius=Float64Array.from({length:carrierState.count},(_,i)=>radius(carrierState.localPositions,i*3));
 let readErrors=0,decodedSymbols=0,maxRadiusDrift=0,maxFrameDotError=0,minFrameDeterminant=Infinity,minReferenceArm=Infinity,minOrthogonalFraction=Infinity;
 function checkLayer(codes){
  V.projectNeuralGeometry(carrier,codes,layout,snapshot);const observed=N.readDirections(V.observeNeuralGeometry(snapshot,directions));
  readErrors+=mismatch(observed,codes);decodedSymbols+=SIZE;
  for(let i=0;i<SIZE;i++){
   const at=i*9,r=snapshot.references,ux=r[at+3]-r[at],uy=r[at+4]-r[at+1],uz=r[at+5]-r[at+2],vx=r[at+6]-r[at],vy=r[at+7]-r[at+1],vz=r[at+8]-r[at+2];
   const ru=Math.hypot(ux,uy,uz),rv=Math.hypot(vx,vy,vz),cross=Math.hypot(uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx);
   minReferenceArm=Math.min(minReferenceArm,ru,rv);minOrthogonalFraction=Math.min(minOrthogonalFraction,cross/(ru*rv));
  }
 }
 // Every stored layer is genuinely encoded and independently read back.
 for(const row of rows)checkLayer(row);
 const geometryMemoryBefore=memory(),geometryByteSamples=[];
 for(let step=0;step<1000;step++){
  const time=step/999*60;carrier=G.observeGeometry(carrierState,time,carrier);checkLayer(rows[step%PATTERNS]);
  assert.equal(snapshot.positions,positionsIdentity);assert.equal(snapshot.references,referencesIdentity);assert.equal(carrier.positions,carrierIdentity);
  for(let i=0;i<carrierState.count;i++){
   const cloud=Math.floor(i/carrierState.pointsPerCloud),p=i*3,c=cloud*3;
   const rr=Math.hypot(carrier.positions[p]-carrier.pose.centers[c],carrier.positions[p+1]-carrier.pose.centers[c+1],carrier.positions[p+2]-carrier.pose.centers[c+2]);
   maxRadiusDrift=Math.max(maxRadiusDrift,Math.abs(rr-initialRadius[i]));
  }
  for(let cloud=0;cloud<carrierState.clouds;cloud++){
   const f=carrier.pose.frames.subarray(cloud*9,cloud*9+9);
   for(let a=0;a<3;a++)for(let b=0;b<3;b++){let dot=0;for(let j=0;j<3;j++)dot+=f[a*3+j]*f[b*3+j];maxFrameDotError=Math.max(maxFrameDotError,Math.abs(dot-(a===b?1:0)));}
   const det=f[0]*(f[4]*f[8]-f[7]*f[5])-f[3]*(f[1]*f[8]-f[7]*f[2])+f[6]*(f[1]*f[5]-f[4]*f[2]);minFrameDeterminant=Math.min(minFrameDeterminant,det);
  }
  if([0,249,499,749,999].includes(step))geometryByteSamples.push({step:step+1,
   carrierBytes:typedBytes(carrier)+typedBytes(carrier.pose),projectionBytes:typedBytes(snapshot)+directions.byteLength,
   nodeProcess:memory()});
 }
 for(const row of rows)checkLayer(row);
 assert.equal(readErrors,0);assert.ok(maxRadiusDrift<2e-6);assert.ok(maxFrameDotError<2e-6);assert.ok(minFrameDeterminant>.99999);assert.ok(minOrthogonalFraction>.99999);
 const paths=[],failedCases=[];let energyIncreases=0,nontrivialCycles=0,exact=0,symbolErrors=0,fixed=0;
 for(const kind of ['noise10','erased25'])for(let i=0;i<PATTERNS;i++){
  let states=kind==='noise10'?N.makeNoisyInput(rows[i],.1,20261204+i):partial(rows[i],.25,20261204+i);
  let previousEnergy=N.energyTwice(model,states),fixedAt=null,cycleLength=null;const seen=[states.slice()],energies=[previousEnergy],changes=[];
  for(let step=0;step<SWEEPS;step++){
   const result=recall(model,states,1),nextEnergy=result.energyAfter;energyIncreases+=nextEnergy>previousEnergy;changes.push(result.changes);energies.push(nextEnergy);
   if(same(result.states,states)&&fixedAt===null)fixedAt=step+1;
   if(fixedAt===null&&cycleLength===null){const index=seen.findIndex(x=>same(x,result.states));if(index>=0){cycleLength=step+1-index;nontrivialCycles++;}}
   seen.push(result.states.slice());states=result.states;previousEnergy=nextEnergy;
  }
  const wrongSymbols=mismatch(states,rows[i]);exact+=wrongSymbols===0;symbolErrors+=wrongSymbols;fixed+=fixedAt!==null;
  if(wrongSymbols)failedCases.push({pattern:i,kind,seed:20261204+i,wrongSymbols});
  paths.push({pattern:i,kind,energies,changes,fixedAt,cycleLength});
 }
 assert.equal(energyIncreases,0);
 const geometryMemoryAfter=memory();
 families.push({family:ternary?'ternaryWalshCommonZero25':'binaryWalsh',neurons:SIZE,patterns:PATTERNS,training:growth,
  motion:{updates:1000,simulationSeconds:60,allFactorLayersAtStartAndEnd:true,decodedSymbols,readbackErrors:readErrors,
   maxRadiusDrift,maxFrameDotError,minFrameDeterminant,minReferenceArm,minOrthogonalFraction,
   reusedCarrierAndProjectionBuffers:true,geometryStateBytes:typedBytes(carrierState),layoutBytes:typedBytes(layout),
   carrierBytes:typedBytes(carrier)+typedBytes(carrier.pose),projectionPositionBytes:snapshot.positions.byteLength,
   referenceBytes:snapshot.references.byteLength,observerDirectionBytes:directions.byteLength,
   explicitGeometryArrayBytes:typedBytes(carrierState)+typedBytes(layout)+typedBytes(carrier)+typedBytes(carrier.pose)+typedBytes(snapshot)+directions.byteLength,
   benchmarkPatternCorpusBytes:rows.reduce((sum,row)=>sum+row.byteLength,0),
   geometryByteSamples,processBefore:geometryMemoryBefore,processAfter:geometryMemoryAfter},
  recall:{conditions:['noise10','erased25'],cases:paths.length,exactPatterns:exact,symbolAccuracy:1-symbolErrors/(paths.length*SIZE),
   sweeps:SWEEPS,energyIncreases,nontrivialCycles,fixedPointsReached:fixed,failedCases,
   sweepPaths:paths.filter(x=>[0,8,16,24].includes(x.pattern))},modelArrayBytes:typedBytes(model)});
}

const languageDataset=L.prepareDataset(L.builtinCorpus(),{context:4,maxExamples:2048}),languageInitial=L.createModel(languageDataset.vocab,{hidden:16,context:4,seed:20261204});
const languageStart=memory(),trajectory=[],validationTrajectory=[],bounds=[];
const trained=await L.trainAsync(languageInitial,languageDataset,{updates:1500,learningRate:.35,budgetMs:30000,
 yieldControl:async()=>{},onProgress:e=>{
  L.validateModel(e.model);const bound=boundLanguage(e.model,e.sample);
  trajectory.push({updates:e.updates,minibatchLoss:e.loss});bounds.push(bound);
  if(e.updates===1||e.updates%125===0||e.updates===1500){const value=L.evaluate(e.model,languageDataset.validation);validationTrajectory.push({updates:e.updates,loss:value.loss,accuracy:value.accuracy});}
 }});
assert.equal(trained.status,'PASS');assert.equal(trained.updates,1500);assert.ok(trained.after.validation.loss<trained.before.validation.loss);
const growthTrajectory=[];
const grown=await L.growCandidateAsync(trained.model,languageDataset,{add:16,updates:500,learningRate:.25,minDelta:.002,budgetMs:30000,
 yieldControl:async()=>{},onProgress:e=>{L.validateModel(e.model);growthTrajectory.push({phase:e.phase,updates:e.updates,minibatchLoss:e.loss,hidden:e.model.hidden});}});
assert.equal(grown.status,'PASS');assert.equal(grown.trainingOrderMatched,true);
if(grown.accepted)assert.ok(grown.candidate.loss+.002<grown.control.loss&&grown.candidate.loss+.002<grown.before.loss);
const test=await L.evaluateAsync(grown.model,languageDataset.test,{budgetMs:30000,yieldControl:async()=>{}});assert.equal(test.status,'PASS');
const finalSample=L.snapshot(grown.model,'solen '),finalBounds=boundLanguage(grown.model,finalSample),packed=await C.packModel(grown.model,{label:'32 pattern stability probe'});
let minibatchLossIncreases=0,validationLossIncreases=0;
for(let i=1;i<trajectory.length;i++)minibatchLossIncreases+=trajectory[i].minibatchLoss>trajectory[i-1].minibatchLoss;
for(let i=1;i<validationTrajectory.length;i++)validationLossIncreases+=validationTrajectory[i].loss>validationTrajectory[i-1].loss;
const languageEnd=memory();
const language={context:languageInitial.context,vocabulary:languageInitial.vocab.length,hiddenBefore:languageInitial.hidden,hiddenAfter:grown.model.hidden,
 trainingUpdates:trained.updates,trajectory,validationTrajectory,growthTrajectory,
 initial:trained.before,trained:trained.after,growth:{accepted:grown.accepted,reason:grown.reason,control:grown.control,candidate:grown.candidate,
  updates:grown.updates,matchedTrainingOrder:grown.trainingOrderMatched},finalTest:test,
 minibatchLossIncreases,validationLossIncreases,
 maxObservedCoefficient:Math.max(...bounds.map(x=>x.coefficientMax)),maxObservedGeometryRadius:Math.max(...bounds.map(x=>x.radiusMax)),
 activationMin:Math.min(...bounds.map(x=>x.activationMin)),activationMax:Math.max(...bounds.map(x=>x.activationMax)),
 hiddenPositionMinDistanceBefore:minimumPairDistance(languageInitial.positions),hiddenPositionMinDistanceAfter:minimumPairDistance(grown.model.positions),
 allParametersAndActivationsFinite:true,finalBounds,modelBytesBefore:L.describe(languageInitial).modelBytes,modelBytesAfter:L.describe(grown.model).modelBytes,
 serializedCheckpointBytes:packed.byteLength,enumeratedTrainWorkBytes:trained.workingBytes,enumeratedGrowthWorkBytes:grown.workingBytes,
 processBefore:languageStart,processAfter:languageEnd,
 interpretation:'Stochastic minibatch loss may rise temporarily. Report full validation separately. Bounded parameters and positive frame margins do not establish global convergence.'};
console.log(JSON.stringify({status:'PASS',schema:'gg.cloud-stability-probe.v1',families,language,
 processStart,processEnd:memory(),scope:'Production CPU learners and moving coordinate codec in owned Node process. No renderer, GPU VRAM, or full-app RAM attribution; no comparative latency claim.'}));
"""


def run_stability_probe():
    if not NODE:
        raise RuntimeError('Installed Node required')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        result = subprocess.run([NODE, '--expose-gc', '--input-type=module', '-e', SOURCE],
            cwd=PROJECT, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=100)
        scratch.check_budget()
        if result.returncode:
            raise AssertionError(result.stderr[-7000:])
        if len(result.stdout.encode('utf-8')) > 256 * 1024:
            raise AssertionError('Stability summary exceeded bound')
        summary = json.loads(result.stdout)
        summary['sourceVersion'] = {name: hashlib.sha256((PROJECT / name).read_bytes()).hexdigest()
            for name in ('qml/components/engine/RelationCloudNeural.js',
                         'qml/components/engine/RelationCloudNeuralView.js',
                         'qml/components/engine/RelationCloudGeometry.js',
                         'qml/components/engine/RelationCloudLanguage.js',
                         'qml/components/engine/RelationCloudModelCodec.js',
                         'tests/test_game_engine_cloud_stability_probe.py')}
    summary['ownedScratchCleaned'] = not scratch.path.exists()
    return summary


@unittest.skipUnless(NODE, 'Installed Node required')
class RelationCloudStabilityProbeTests(unittest.TestCase):
    def test_actual_training_recall_motion_and_bounded_language_learning(self):
        summary = run_stability_probe()
        self.assertEqual(summary['status'], 'PASS')
        self.assertTrue(summary['ownedScratchCleaned'])
        for family in summary['families']:
            self.assertEqual(family['patterns'], 32)
            self.assertEqual(family['motion']['readbackErrors'], 0)
            self.assertEqual(family['recall']['energyIncreases'], 0)
            self.assertEqual(len(family['training']), 32)
        self.assertTrue(summary['language']['allParametersAndActivationsFinite'])
        self.assertLess(summary['language']['trained']['validation']['loss'],
                        summary['language']['initial']['validation']['loss'])


if __name__ == '__main__':
    unittest.main()
